import { logger } from '@utils/logger.js';
import {
    transactionState,
    setAllTransactions,
    setSplitHistory,
    resetSortState,
    setFilteredTransactions,
    setPortfolioSeries,
    setPortfolioSeriesMap,
    setRunningAmountSeries,
    setRunningAmountSeriesMap,
    setSelectedCurrency,
    setFxRatesByCurrency,
    getActiveFilterTerm,
    setChartDateRange,
    trackTransactionDataLoad,
    whenTransactionDataReady,
} from '@js/transactions/state.js';
import { convertValueToCurrency } from '@js/transactions/utils.js';
import {
    TABLE_GLASS_EFFECT,
    TERMINAL_BACKGROUND_EFFECT,
    TERMINAL_GLASS_MAGNIFICATION,
    INITIAL_CHART_DATE_RANGE,
    UI_BREAKPOINTS,
} from '../../config.js';
import { TableGlassEffect } from '@ui/tableGlassEffect.js';
import { initBackgroundSweepEffect } from '@ui/backgroundSweep.js';

function _hasNetAmount(series, len) {
    for (let i = 0; i < len; i += 1) {
        if (Object.prototype.hasOwnProperty.call(series[i], 'netAmount')) {
            return true;
        }
    }
    return false;
}

function _convertNetAmounts(series, len, targetCurrency) {
    const resultSeries = new Array(len);
    let cumulative = 0;
    for (let i = 0; i < len; i += 1) {
        const item = series[i];
        const dateRef = item.tradeDate || item.date;
        const convertedNet = convertValueToCurrency(item.netAmount, dateRef, targetCurrency);
        cumulative += convertedNet;
        const result = { ...item, netAmount: convertedNet };
        if (Object.prototype.hasOwnProperty.call(item, 'amount')) {
            result.amount = cumulative;
        }
        if (item.synthetic && item.orderType === 'padding') {
            result.amount = cumulative;
        }
        resultSeries[i] = result;
    }
    return resultSeries;
}

function _convertValues(series, len, targetCurrency) {
    const resultSeries = new Array(len);
    for (let i = 0; i < len; i += 1) {
        const item = series[i];
        const result = { ...item };
        if ('value' in item) {
            result.value = convertValueToCurrency(item.value, item.date, targetCurrency);
        }
        resultSeries[i] = result;
    }
    return resultSeries;
}

// Helper function to convert currency series
function convertCurrencySeries(series, targetCurrency) {
    if (!Array.isArray(series) || targetCurrency === 'USD') {
        return series;
    }

    const len = series.length;
    if (_hasNetAmount(series, len)) {
        return _convertNetAmounts(series, len, targetCurrency);
    }
    return _convertValues(series, len, targetCurrency);
}
import {
    loadSplitHistory,
    loadTransactionData,
    loadPortfolioSeries,
    loadContributionSeries,
    loadFxDailyRates,
    ensurePerformanceSeries,
    mergeRealtimeIntoFxRates,
    mergeRealtimeIntoPortfolioSeries,
} from '@js/transactions/dataLoader.js';
import { fetchRealTimeData } from '@js/transactions/realtimeData.js';
import { initTable } from '@js/transactions/table.js';
import { createChartManager } from '@js/transactions/chart.js';
import { createUiController } from '@js/transactions/ui.js';
import { initTerminal, updateTerminalCrosshair } from '@js/transactions/terminal.js';
import { adjustMobilePanels } from '@js/transactions/layout.js';
import { initCurrencyToggle, cycleCurrency, getStoredCurrency } from '@ui/currencyToggleManager.js';
import { initMobileControls } from './mobileControls.js';
import { showOnlyTerminalPane } from '@js/transactions/paneVisibility.js';

let chartManager;
let tableController;
let uiController;
let triggerTerminalSweep = null;

const ZERO_EPSILON = 1e-6;
const SUPPORTED_CURRENCIES = ['USD', 'CNY', 'JPY', 'KRW'];

function ensureSyntheticStart(series, { dateKey, valueKey, zeroProps = {} }) {
    if (series && typeof series === 'object' && !Array.isArray(series)) {
        const result = {};
        Object.entries(series).forEach(([key, entries]) => {
            result[key] = ensureSyntheticStart(entries, { dateKey, valueKey, zeroProps });
        });
        return result;
    }
    if (!Array.isArray(series) || series.length === 0) {
        return Array.isArray(series) ? series : [];
    }

    const first = series[0];
    const firstValue = Number(first?.[valueKey]);
    if (!Number.isFinite(firstValue)) {
        return series;
    }

    const clonePoint = (point, dateValue) => {
        const base = { ...point, ...zeroProps };
        base[valueKey] = 0;
        if (valueKey !== 'amount' && 'amount' in base) {
            base.amount = 0;
        } else if (valueKey === 'amount') {
            base.amount = 0;
        }
        if (valueKey !== 'value' && 'value' in base) {
            base.value = 0;
        } else if (valueKey === 'value') {
            base.value = 0;
        }
        base.synthetic = true;
        if (point?.transactionId !== undefined) {
            delete base.transactionId;
        }
        if (dateValue instanceof Date) {
            base[dateKey] = new Date(dateValue);
        } else {
            base[dateKey] = dateValue;
        }
        return base;
    };

    if (Math.abs(firstValue) <= ZERO_EPSILON) {
        if (first.synthetic) {
            return series;
        }
        const rawDate = first?.[dateKey];
        const preservedDate = rawDate instanceof Date ? new Date(rawDate) : rawDate;
        const updatedFirst = clonePoint(first, preservedDate);
        return [updatedFirst, ...series.slice(1)];
    }

    const rawDate = first?.[dateKey];
    // Parse as UTC if it's a string to avoid timezone shifts
    const firstDate =
        rawDate instanceof Date
            ? new Date(rawDate)
            : new Date(rawDate + (rawDate.includes('T') ? '' : 'T00:00:00Z'));
    if (Number.isNaN(firstDate.getTime())) {
        return series;
    }
    const syntheticDate = new Date(firstDate);
    syntheticDate.setUTCDate(syntheticDate.getUTCDate() - 1);
    const formattedDate =
        // eslint-disable-next-line no-restricted-syntax -- UTC-domain: string branch parses with explicit 'T00:00:00Z' above
        rawDate instanceof Date ? syntheticDate : syntheticDate.toISOString().split('T')[0];

    const syntheticPoint = clonePoint(first, formattedDate);
    return [syntheticPoint, ...series];
}

function buildFxRateMaps(fxPayload) {
    if (!fxPayload || typeof fxPayload !== 'object' || !fxPayload.rates) {
        return {};
    }
    const fxRates = {};
    // Use explicit index-based loops to prevent closure allocation and object creation overhead
    const dateKeys = Object.keys(fxPayload.rates);
    const numDates = dateKeys.length;
    for (let i = 0; i < numDates; i++) {
        const date = dateKeys[i];
        const rateMap = fxPayload.rates[date];
        const timestamp = Date.parse(date);

        if (!rateMap) {
            continue;
        }
        const currencyKeys = Object.keys(rateMap);
        const numCurrencies = currencyKeys.length;
        for (let j = 0; j < numCurrencies; j++) {
            const currency = currencyKeys[j];
            const rateValue = rateMap[currency];
            const normalizedCurrency = currency.toUpperCase();
            const rateNumber = Number(rateValue);
            if (!Number.isFinite(rateNumber)) {
                continue;
            }
            const entry = fxRates[normalizedCurrency] || { map: new Map(), sorted: [] };
            if (!entry.map.has(date)) {
                entry.sorted.push({
                    date,
                    ts: Number.isFinite(timestamp) ? timestamp : Date.parse(date),
                });
            }
            entry.map.set(date, rateNumber);
            fxRates[normalizedCurrency] = entry;
        }
    }
    const fxRatesValues = Object.values(fxRates);
    const numRates = fxRatesValues.length;
    for (let k = 0; k < numRates; k++) {
        fxRatesValues[k].sorted.sort((a, b) => a.ts - b.ts);
    }
    if (!fxRates.USD) {
        fxRates.USD = { map: new Map(), sorted: [] };
    }
    if (fxRates.USD.sorted.length === 0) {
        fxRates.USD.map.set('1970-01-01', 1);
        fxRates.USD.sorted.push({ date: '1970-01-01', ts: 0 });
    }
    return fxRates;
}

async function loadTransactions() {
    try {
        const storedCurrency = getStoredCurrency();
        const requestedCurrency =
            storedCurrency && SUPPORTED_CURRENCIES.includes(storedCurrency)
                ? storedCurrency
                : 'USD';

        const [transactions, splits, portfolioSeriesMap, runningSeriesMap, fxRatesPayload] =
            await Promise.all([
                loadTransactionData(),
                loadSplitHistory(),
                loadPortfolioSeries(requestedCurrency, { realtime: false }),
                loadContributionSeries(requestedCurrency),
                loadFxDailyRates(),
            ]);

        setAllTransactions(transactions);
        setFilteredTransactions(transactions);
        setSplitHistory(splits);
        const normalizedPortfolioSeriesMap = ensureSyntheticStart(portfolioSeriesMap, {
            dateKey: 'date',
            valueKey: 'value',
        });
        const normalizedRunningSeriesMap = ensureSyntheticStart(runningSeriesMap, {
            dateKey: 'tradeDate',
            valueKey: 'amount',
            zeroProps: { orderType: 'padding', netAmount: 0 },
        });
        setPortfolioSeriesMap(normalizedPortfolioSeriesMap);
        setRunningAmountSeriesMap(normalizedRunningSeriesMap);

        const fxRatesByCurrency = buildFxRateMaps(fxRatesPayload);
        setFxRatesByCurrency(fxRatesByCurrency);

        const defaultCurrency = SUPPORTED_CURRENCIES.find(
            (currency) => normalizedPortfolioSeriesMap?.[currency]?.length
        );
        const initialCurrency = requestedCurrency || defaultCurrency || 'USD';
        setSelectedCurrency(initialCurrency);
        setPortfolioSeries(normalizedPortfolioSeriesMap[initialCurrency] || []);
        setRunningAmountSeries(normalizedRunningSeriesMap[initialCurrency] || []);

        const transactionTable = document.getElementById('transactionTable');
        if (transactionTable) {
            transactionTable.style.display = 'table';
        }

        // Now that all data is loaded, perform the initial render
        if (tableController && typeof tableController.filterAndSort === 'function') {
            tableController.filterAndSort('');
        }
        adjustMobilePanels();
        scheduleCurrencySlicePrefetch(initialCurrency);

        // "Today"'s balance point arrives on the cross-origin Worker path
        // (holdings → prices → market ratios); awaiting it here would stall the
        // first chart. Merge it in once it lands and repaint the active chart.
        fetchRealTimeData()
            .catch(() => null)
            .then((realtime) => {
                if (!realtime) {
                    return;
                }
                let updated = false;
                if (realtime.balance > 0) {
                    const merged = mergeRealtimeIntoPortfolioSeries(
                        transactionState.portfolioSeriesByCurrency || {},
                        realtime
                    );
                    setPortfolioSeriesMap(merged);
                    const active = transactionState.selectedCurrency;
                    if (active && merged[active]) {
                        setPortfolioSeries(merged[active]);
                    }
                    updated = true;
                }
                if (realtime.fxRates && transactionState.fxRatesByCurrency) {
                    const mergedFx = mergeRealtimeIntoFxRates(
                        transactionState.fxRatesByCurrency,
                        realtime
                    );
                    if (mergedFx !== transactionState.fxRatesByCurrency) {
                        setFxRatesByCurrency(mergedFx);
                        updated = true;
                    }
                }
                if (updated && chartManager && transactionState.activeChart) {
                    chartManager.update();
                }
            });
    } catch (error) {
        const errorDiv = document.getElementById('error');
        if (errorDiv) {
            errorDiv.style.display = 'block';
            errorDiv.textContent = `Failed to load critical data: ${error.message}`;
        }
        logger.error('Error during initial data load:', error);
    }
}

// Mobile carousel: append one per-ticker valuation chart after the 19 plot
// charts, once the valuation lab has loaded its tracked symbols.
async function loadMobileValuationCharts(controls) {
    if (!controls || typeof controls.setValuationCharts !== 'function') {
        return;
    }
    const { prewarmAnalysis } = await import('@js/transactions/terminal/handlers/analysis.js');
    const symbols = await prewarmAnalysis();
    if (Array.isArray(symbols) && symbols.length > 0) {
        controls.setValuationCharts(symbols.map((symbol) => ({ symbol })));
    }
}

function isMobileViewport() {
    return (
        typeof window.matchMedia === 'function' &&
        window.matchMedia(`(max-width: ${UI_BREAKPOINTS.MOBILE}px)`).matches
    );
}

function initialize() {
    // Initialize glass effects for terminal pane, chart card, and transaction table.
    // Each pane gets backdrop refraction with a lighter frost than the stylesheet
    // fallback, so the lensing and dispersion stay visible through the glass.
    const glassTargets = [
        {
            selector: '.terminal',
            opts: {
                excludeHeader: false,
                refraction: {
                    ...TABLE_GLASS_EFFECT.refraction,
                    frost: 'blur(14px) saturate(1.7)',
                    magnification: TERMINAL_GLASS_MAGNIFICATION,
                },
            },
        },
        {
            selector: '.chart-card',
            opts: {
                excludeHeader: false,
                refraction: {
                    ...TABLE_GLASS_EFFECT.refraction,
                    bezelWidth: 16,
                    frost: 'blur(20px) saturate(1.7)',
                    magnification: TERMINAL_GLASS_MAGNIFICATION,
                },
            },
        },
        {
            selector: '#analysisSection',
            opts: {
                excludeHeader: false,
                refraction: {
                    ...TABLE_GLASS_EFFECT.refraction,
                    bezelWidth: 16,
                    frost: 'blur(20px) saturate(1.7)',
                    magnification: TERMINAL_GLASS_MAGNIFICATION,
                },
            },
        },
        {
            selector: '.table-responsive-container',
            opts: {
                excludeHeader: true,
                refraction: {
                    ...TABLE_GLASS_EFFECT.refraction,
                    bezelWidth: 16,
                    frost: 'blur(20px) saturate(1.7)',
                    magnification: TERMINAL_GLASS_MAGNIFICATION,
                },
            },
        },
    ];
    for (const { selector, opts } of glassTargets) {
        try {
            new TableGlassEffect(selector, { ...TABLE_GLASS_EFFECT, ...opts });
        } catch (e) {
            logger.error(`Failed to initialize glass effect for ${selector}:`, e);
        }
    }

    chartManager = createChartManager({
        crosshairCallbacks: {
            onUpdate: updateTerminalCrosshair,
        },
    });

    const sweepController = initBackgroundSweepEffect({
        selector: '#terminalSweepOverlay',
        effectConfig: {
            ...TERMINAL_BACKGROUND_EFFECT,
            targetElement: '#terminalSweepOverlay',
        },
    });
    triggerTerminalSweep = sweepController.triggerSweep;
    tableController = initTable({
        onFilterChange: () => {
            if (chartManager && typeof chartManager.update === 'function') {
                if (transactionState.activeChart) {
                    chartManager.update();
                }
            }
        },
    });
    uiController = createUiController({ chartManager });

    initCurrencyToggle();
    initTerminal({
        filterAndSort: tableController.filterAndSort,
        toggleTable: uiController.toggleTable,
        closeAllFilterDropdowns: tableController.closeAllFilterDropdowns,
        resetSortState,
        chartManager,
        onCommandExecuted: () => {
            if (typeof triggerTerminalSweep === 'function') {
                triggerTerminalSweep();
            }
        },
    });

    // Set default date filter from config (e.g., 'from Q4 2023')
    // Users can clear this with 'alltime' or 'all' commands
    if (INITIAL_CHART_DATE_RANGE) {
        setChartDateRange(INITIAL_CHART_DATE_RANGE);
    }

    trackTransactionDataLoad(loadTransactions());

    // Mobile (chart-first view): CSS hides the terminal pane and table, so the
    // chart is the whole page — reveal it once the data has loaded.
    if (isMobileViewport()) {
        const mobileControls = initMobileControls({ chartManager });
        whenTransactionDataReady().then(() => {
            showOnlyTerminalPane('plot');
            if (chartManager && typeof chartManager.update === 'function') {
                chartManager.update();
            }
            adjustMobilePanels();
            loadMobileValuationCharts(mobileControls).catch(() => null);
        });
    }

    adjustMobilePanels();
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initialize);
} else {
    initialize();
}

window.addEventListener('resize', () => {
    adjustMobilePanels();
});

/** @type {Map<string, Promise<void>>} */
const inFlightCurrencySlices = new Map();

/**
 * Initial load fetches only one currency's slices; pull a currency's series on
 * first switch (or during background prefetch) so the chart keeps the
 * pipeline-computed values instead of a client-side conversion.
 */
async function ensureCurrencySlices(currency) {
    if (transactionState.runningAmountSeriesByCurrency?.[currency]) {
        return;
    }
    const existing = inFlightCurrencySlices.get(currency);
    if (existing) {
        await existing;
        return;
    }
    const loadPromise = (async () => {
        try {
            const [contribution, balance] = await Promise.all([
                loadContributionSeries(currency),
                loadPortfolioSeries(currency),
            ]);
            setRunningAmountSeriesMap({
                ...(transactionState.runningAmountSeriesByCurrency || {}),
                ...contribution,
            });
            setPortfolioSeriesMap({
                ...(transactionState.portfolioSeriesByCurrency || {}),
                ...balance,
            });
        } finally {
            inFlightCurrencySlices.delete(currency);
        }
    })();
    inFlightCurrencySlices.set(currency, loadPromise);
    await loadPromise;
}

function scheduleCurrencySlicePrefetch(activeCurrency) {
    const remaining = SUPPORTED_CURRENCIES.filter((c) => c !== activeCurrency);
    if (remaining.length === 0) {
        return;
    }
    const runPrefetch = async () => {
        await ensurePerformanceSeries().catch(() => null);
        for (const currency of remaining) {
            await ensureCurrencySlices(currency).catch(() => null);
        }
    };
    if (typeof window !== 'undefined' && typeof window.requestIdleCallback === 'function') {
        window.requestIdleCallback(() => {
            void runPrefetch();
        });
    } else if (typeof setTimeout === 'function') {
        setTimeout(() => {
            void runPrefetch();
        }, 1500);
    }
}

function refreshTableOrChartAfterCurrencyChange() {
    const tableVisible =
        tableController && typeof tableController.isVisible === 'function'
            ? tableController.isVisible()
            : true;
    if (tableVisible && tableController && typeof tableController.filterAndSort === 'function') {
        tableController.filterAndSort(getActiveFilterTerm());
        return;
    }
    if (!tableVisible && tableController?.markTableRefreshPending) {
        tableController.markTableRefreshPending();
    }
    if (chartManager && typeof chartManager.update === 'function') {
        chartManager.update();
    }
}

document.addEventListener('performanceRealtimeUpdated', () => {
    if (chartManager && typeof chartManager.update === 'function') {
        chartManager.update();
    }
});

document.addEventListener('currencyChangedGlobal', async (event) => {
    const newCurrency = /** @type {CustomEvent} */ (event)?.detail?.currency;
    if (!newCurrency) {
        return;
    }
    const normalized = newCurrency.toUpperCase();
    if (!SUPPORTED_CURRENCIES.includes(normalized)) {
        return;
    }

    // Always switch to the requested currency, even if pre-computed series doesn't exist
    setSelectedCurrency(normalized);

    await ensureCurrencySlices(normalized);

    // Get the USD source data first
    const usdRunningSeries = transactionState.runningAmountSeriesByCurrency?.['USD'] || [];
    const usdBalanceSeries = transactionState.portfolioSeriesByCurrency?.['USD'] || [];

    // Use pre-computed series if available for the target currency, otherwise convert from USD
    const runningSeries =
        transactionState.runningAmountSeriesByCurrency?.[normalized] ||
        convertCurrencySeries(usdRunningSeries, normalized);
    const balanceSeries =
        transactionState.portfolioSeriesByCurrency?.[normalized] ||
        convertCurrencySeries(usdBalanceSeries, normalized);

    setRunningAmountSeries(runningSeries);
    setPortfolioSeries(balanceSeries);

    refreshTableOrChartAfterCurrencyChange();

    adjustMobilePanels();
});

function shouldIgnoreKeyboardEvent(activeElement) {
    if (!activeElement) {
        return false;
    }
    return (
        activeElement.tagName === 'INPUT' ||
        activeElement.tagName === 'TEXTAREA' ||
        activeElement.tagName === 'SELECT' ||
        activeElement.isContentEditable
    );
}

function handleCurrencyCycleEvent(event) {
    const isArrow = event.key === 'ArrowLeft' || event.key === 'ArrowRight';
    if (!isArrow) {
        return;
    }

    const active = document.activeElement;
    if (shouldIgnoreKeyboardEvent(active)) {
        if (active.id === 'terminalInput') {
            return;
        }
        return;
    }

    event.preventDefault();
    cycleCurrency(event.key === 'ArrowRight' ? 1 : -1);
}

window.addEventListener('keydown', handleCurrencyCycleEvent);

export const __terminalTesting = {
    buildFxRateMaps,
    ensureSyntheticStart,
    convertCurrencySeries,
};
