import {
    transactionState,
    getShowChartLabels,
    setRunningAmountSeries,
    hasActiveTransactionFilters,
} from '../../state.js';
import {
    CONTRIBUTION_CHART_SETTINGS,
    CHART_MARKERS,
    mountainFill,
    CHART_LINE_WIDTHS,
} from '../../../config.js';
import { BALANCE_GRADIENTS, getChartPadding } from '../config.js';
import { drawAxes, drawStartValue, drawEndValue, drawMountainFill } from '../core.js';
import {
    drawSeriesGlow,
    scheduleContributionAnimation,
    stopContributionAnimation,
    stopPerformanceAnimation,
    stopFxAnimation,
    isAnimationEnabled,
    advanceContributionAnimation,
} from '../animation.js';
import { updateLegend, drawCrosshairOverlay, legendState } from '../interaction.js';
import { chartLayouts } from '../state.js';
import {
    getContributionSeriesForTransactions,
    buildFilteredBalanceSeries,
    applyDrawdownToSeries,
    computeAppreciationSeries,
    mergeDividendsIntoContribution,
} from '../data/contribution.js';
import {
    drawVolumeChart,
    drawContributionMarkers,
    createVolumeGetter,
} from './contributionComponents.js';
import { loadYieldData, getCachedYieldData } from './yield.js';
import {
    parseLocalDate,
    clampTime,
    createTimeInterpolator,
    getSmoothingConfig,
    getChartColors,
} from '../helpers.js';
import {
    formatCurrencyCompact,
    formatCurrencyInline,
    convertValueToCurrency,
} from '../../utils.js';
import {
    injectSyntheticStartPoint,
    injectCarryForwardStartPoint,
    constrainSeriesToRange,
} from '../helpers.js';
import { smoothFinancialData } from '../../../utils/smoothing.js';
import { toLocalIsoDate } from '../../../utils/date.js';
import { loadHistoricalPrices } from '../../dataLoader.js';

const pipelineCache = {
    key: null,
    data: null,
};

export function __resetContributionPipelineCache() {
    pipelineCache.key = null;
    pipelineCache.data = null;
}

function buildPipelineCacheKey(options) {
    const { drawdownMode = false } = options;
    const { chartVisibility } = transactionState;
    const yieldData = getCachedYieldData();
    const yieldDataLength = Array.isArray(yieldData) ? yieldData.length : 0;
    const yieldDataLast = yieldDataLength > 0 ? yieldData[yieldDataLength - 1] : null;
    return {
        filteredTransactions: transactionState.filteredTransactions,
        allTransactions: transactionState.allTransactions,
        portfolioSeries: transactionState.portfolioSeries,
        portfolioSeriesByCurrency: transactionState.portfolioSeriesByCurrency,
        runningAmountSeries: transactionState.runningAmountSeries,
        runningAmountSeriesByCurrency: transactionState.runningAmountSeriesByCurrency,
        selectedCurrency: transactionState.selectedCurrency,
        chartDateRange: transactionState.chartDateRange,
        activeFilterTerm: transactionState.activeFilterTerm,
        filtersActive:
            hasActiveTransactionFilters() &&
            transactionState.activeFilterTerm &&
            transactionState.activeFilterTerm.trim().length > 0,
        drawdownMode,
        showContribution: chartVisibility?.contribution !== false,
        showBalance: chartVisibility?.balance !== false,
        showAppreciation: chartVisibility?.appreciation !== false,
        showBuy: chartVisibility?.buy !== false,
        showSell: chartVisibility?.sell !== false,
        historicalPrices: transactionState.historicalPrices,
        splitHistory: transactionState.splitHistory,
        yieldData,
        yieldDataLength,
        yieldDataLast,
    };
}

function pipelineCacheKeysMatch(a, b) {
    if (!a || !b) {
        return false;
    }
    const refs = [
        'filteredTransactions',
        'allTransactions',
        'portfolioSeries',
        'portfolioSeriesByCurrency',
        'runningAmountSeries',
        'runningAmountSeriesByCurrency',
        'historicalPrices',
        'splitHistory',
        'yieldData',
        'yieldDataLast',
        'chartDateRange',
    ];
    for (const key of refs) {
        if (a[key] !== b[key]) {
            return false;
        }
    }
    const primitives = [
        'selectedCurrency',
        'activeFilterTerm',
        'filtersActive',
        'drawdownMode',
        'showContribution',
        'showBalance',
        'showAppreciation',
        'showBuy',
        'showSell',
        'yieldDataLength',
    ];
    for (const key of primitives) {
        if (a[key] !== b[key]) {
            return false;
        }
    }
    return true;
}

function filterDataByDateRange(data, filterFromStr, filterToStr) {
    return data.filter((item) => {
        const itemDate = item.date instanceof Date ? item.date : parseLocalDate(item.date);
        if (!itemDate) {
            return false;
        }

        // All three are local-midnight Dates, so format with local
        // components — toISOString() shifts them to the previous day in
        // UTC+ timezones.
        const itemDateStr = toLocalIsoDate(itemDate);

        // Check if item is within the filter range
        const withinStart = !filterFromStr || itemDateStr >= filterFromStr;
        const withinEnd = !filterToStr || itemDateStr <= filterToStr;

        // Preserve padding points that extend the series to the filter endpoint
        const isPadding = item.orderType && item.orderType.toLowerCase() === 'padding';
        if (isPadding && filterToStr) {
            // If it's a padding point, allow it if it matches the filter end
            // or if it's within the valid range (which is covered by withinStart && withinEnd)
            if (itemDateStr === filterToStr) {
                return withinStart;
            }
        }

        return withinStart && withinEnd;
    });
}

function resolveContributionInputSeries(inputCtx) {
    const { runningAmountSeries, filteredTransactions, allTransactions, filtersActive } = inputCtx;
    const contributionTransactions = filtersActive ? filteredTransactions : allTransactions;
    let contributionSource = [];
    let contributionFromTransactions = false;

    if (contributionTransactions.length > 0) {
        const today = parseLocalDate(new Date());
        const rangeTo = transactionState.chartDateRange?.to
            ? parseLocalDate(transactionState.chartDateRange.to)
            : null;
        let padToDate;
        if (rangeTo && today) {
            padToDate = Math.min(rangeTo.getTime(), today.getTime());
        } else if (today) {
            padToDate = today.getTime();
        } else {
            padToDate = rangeTo?.getTime() ?? Date.now();
        }
        contributionSource = getContributionSeriesForTransactions(contributionTransactions, {
            includeSyntheticStart: true,
            padToDate,
            currency: null,
        });
        contributionFromTransactions =
            filtersActive && Array.isArray(contributionSource) && contributionSource.length > 0;
        if (!filtersActive && contributionSource !== runningAmountSeries) {
            setRunningAmountSeries(contributionSource);
        }
    } else {
        const mappedSeries =
            transactionState.runningAmountSeriesByCurrency?.[inputCtx.selectedCurrency] || null;

        if (mappedSeries && mappedSeries === runningAmountSeries) {
            contributionSource = runningAmountSeries;
        } else if (mappedSeries) {
            contributionSource = mappedSeries;
            setRunningAmountSeries(mappedSeries);
        } else {
            contributionSource = runningAmountSeries;
        }
    }

    return { contributionSource, contributionFromTransactions };
}

function collectFilterTickers(transactions) {
    if (!Array.isArray(transactions)) {
        return null;
    }
    const tickerSet = new Set();
    for (let i = 0; i < transactions.length; i++) {
        const t = transactions[i];
        if (t.security) {
            tickerSet.add(t.security);
        }
    }
    return Array.from(tickerSet);
}

async function mergeYieldDividends(
    contributionSource,
    selectedCurrency,
    filtersActive,
    filteredTransactions
) {
    let yieldData = getCachedYieldData();
    if (!yieldData) {
        yieldData = await loadYieldData();
    }
    if (!yieldData || contributionSource.length === 0) {
        return contributionSource;
    }
    const activeTickers = filtersActive ? collectFilterTickers(filteredTransactions) : null;
    return mergeDividendsIntoContribution(
        contributionSource,
        yieldData,
        selectedCurrency,
        activeTickers,
        filtersActive ? filteredTransactions : transactionState.allTransactions
    );
}

async function resolveHistoricalPrices(filtersActive, filteredTransactions) {
    if (filtersActive) {
        // Single-flight per-ticker shard loader; falls back to the monolith once.
        return await loadHistoricalPrices(filteredTransactions);
    }
    return transactionState.historicalPrices || {};
}

function convertBalanceSourceCurrency(balanceSource, selectedCurrency, filtersActive) {
    // For filtered data, convert to target currency before any other transformations
    // (including drawdown which should calculate HWM in the target currency)
    if (selectedCurrency === 'USD' || !Array.isArray(balanceSource) || !filtersActive) {
        return balanceSource;
    }
    return [...balanceSource]
        .sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0))
        .map((entry) => ({
            ...entry,
            value: convertValueToCurrency(entry.value, entry.date, selectedCurrency),
        }));
}

function prepareBalanceSource(balanceCtx) {
    const { portfolioSeries, selectedCurrency, filtersActive, filteredTransactions } = balanceCtx;
    // For non-filter mode, use currency-specific portfolio series if available
    const currencyPortfolioSeries =
        transactionState.portfolioSeriesByCurrency?.[selectedCurrency] || portfolioSeries;

    const rawBalanceSource = filtersActive
        ? buildFilteredBalanceSeries(
              filteredTransactions,
              balanceCtx.historicalPrices,
              transactionState.splitHistory,
              { settledOnly: true }
          )
        : currencyPortfolioSeries;
    const balanceSource = convertBalanceSourceCurrency(
        rawBalanceSource,
        selectedCurrency,
        filtersActive
    );
    return {
        balanceSource,
        hasBalanceSeries: Array.isArray(balanceSource) && balanceSource.length > 0,
    };
}

function resolveContributionVisibility(hasBalanceSeries) {
    const { chartVisibility } = transactionState;
    const visibility = chartVisibility || {};
    return {
        showContribution: visibility.contribution !== false,
        showBalance: visibility.balance !== false && hasBalanceSeries,
        showAppreciation: visibility.appreciation !== false && hasBalanceSeries,
        showBuy: visibility.buy !== false,
        showSell: visibility.sell !== false,
    };
}

function resolveChartDateFilters() {
    const { chartDateRange } = transactionState;
    const filterFrom = chartDateRange.from ? parseLocalDate(chartDateRange.from) : null;
    const filterTo = chartDateRange.to ? parseLocalDate(chartDateRange.to) : null;
    return {
        filterFrom,
        filterTo,
        filterFromTime:
            filterFrom && Number.isFinite(filterFrom.getTime()) ? filterFrom.getTime() : null,
        filterToTime: filterTo && Number.isFinite(filterTo.getTime()) ? filterTo.getTime() : null,
        filterFromStr: filterFrom ? toLocalIsoDate(filterFrom) : null,
        filterToStr: filterTo ? toLocalIsoDate(filterTo) : null,
    };
}

function prepareRawBalanceData(balanceCtx) {
    const { balanceSource, shouldCalculateBalance, filterFromStr, filterToStr, filterFrom } =
        balanceCtx;
    const mappedBalanceSource = shouldCalculateBalance
        ? (balanceSource || [])
              .map((item) => ({ ...item, date: parseLocalDate(item.date) }))
              .filter((item) => item.date && !Number.isNaN(item.date.getTime()))
        : [];
    const rawBalanceData = shouldCalculateBalance
        ? injectSyntheticStartPoint(
              filterDataByDateRange(mappedBalanceSource, filterFromStr, filterToStr),
              balanceSource,
              filterFrom
          )
        : [];
    return { mappedBalanceSource, rawBalanceData };
}

function prepareRawContributionData(contributionCtx) {
    const { contributionSource, filterFromStr, filterToStr, filterFrom } = contributionCtx;
    // Map contribution data to use 'value' key for compatibility with helper functions
    const mappedContributionSource = (contributionSource || []).map((item) => ({
        ...item,
        date: item.tradeDate || item.date,
        value: item.amount,
    }));

    // Use injectCarryForwardStartPoint to carry forward cumulative contribution value at filter start
    const filteredContributionData = filterDataByDateRange(
        mappedContributionSource,
        filterFromStr,
        filterToStr
    );
    const rawContributionData = injectCarryForwardStartPoint(
        filteredContributionData,
        mappedContributionSource,
        filterFrom,
        'value'
    ).map((item) => ({ ...item, date: parseLocalDate(item.date), amount: item.value }));
    return { mappedContributionSource, rawContributionData };
}

function smoothPipelineSeries(smoothCtx) {
    const {
        rawContributionData,
        balanceDataWithinRange,
        contributionFromTransactions,
        filtersActive,
        rangeActive,
    } = smoothCtx;
    const contributionSmoothingConfig = getSmoothingConfig('contribution');
    const balanceSmoothingConfig = getSmoothingConfig('balance') || contributionSmoothingConfig;
    const shouldSmoothContribution =
        !rangeActive &&
        !contributionFromTransactions &&
        rawContributionData.length > 2 &&
        contributionSmoothingConfig;
    const contributionData = shouldSmoothContribution
        ? smoothFinancialData(
              rawContributionData.map((item) => ({ x: item.date.getTime(), y: item.amount })),
              contributionSmoothingConfig,
              true // preserveEnd - keep the last point unchanged
          ).map((p) => ({ date: new Date(p.x), amount: p.y }))
        : rawContributionData;

    const shouldSmoothBalance =
        !filtersActive && balanceDataWithinRange.length > 2 && balanceSmoothingConfig;
    const balanceData = shouldSmoothBalance
        ? smoothFinancialData(
              balanceDataWithinRange.map((item) => ({ x: item.date.getTime(), y: item.value })),
              balanceSmoothingConfig,
              true // preserveEnd - keep the last point unchanged
          ).map((p) => ({ date: new Date(p.x), value: p.y }))
        : balanceDataWithinRange;
    return { contributionData, balanceData };
}

function computePipelineTimeRange(rangeCtx) {
    const {
        rawContributionData,
        rawBalanceData,
        showBalance,
        contributionData,
        balanceData,
        filterFromTime,
        filterToTime,
    } = rangeCtx;

    // Bolt: Use explicit O(N) loop instead of chained .map() and Math.max(...spread) to eliminate GC overhead and avoid call stack limits
    const allTimes = new Array(contributionData.length + balanceData.length);
    let allTimesIndex = 0;
    let allTimesMin = Infinity;
    let allTimesMax = -Infinity;
    for (let i = 0; i < contributionData.length; i++) {
        const t = contributionData[i].date.getTime();
        allTimes[allTimesIndex++] = t;
        if (t < allTimesMin) {
            allTimesMin = t;
        }
        if (t > allTimesMax) {
            allTimesMax = t;
        }
    }
    for (let i = 0; i < balanceData.length; i++) {
        const t = balanceData[i].date.getTime();
        allTimes[allTimesIndex++] = t;
        if (t < allTimesMin) {
            allTimesMin = t;
        }
        if (t > allTimesMax) {
            allTimesMax = t;
        }
    }

    // Calculate effective min times based on actual data within filter range
    let minEffectiveTime = Infinity;
    let hasEffectiveTime = false;
    if (rawContributionData.length > 0) {
        // Use the first point (including synthetic start point) for consistency with balance data
        const t = rawContributionData[0].date.getTime();
        if (t < minEffectiveTime) {
            minEffectiveTime = t;
        }
        hasEffectiveTime = true;
    }

    if (showBalance && rawBalanceData.length > 0) {
        const t = rawBalanceData[0].date.getTime();
        if (t < minEffectiveTime) {
            minEffectiveTime = t;
        }
        hasEffectiveTime = true;
    }

    const fallbackMinTime = allTimes.length > 0 ? allTimesMin : Date.now();
    let minTime = hasEffectiveTime ? minEffectiveTime : fallbackMinTime;

    if (Number.isFinite(filterFromTime)) {
        // Ensure minTime is at least the filter start time, but don't extend before actual data
        minTime = Math.max(minTime, filterFromTime);
    }
    // Calculate maxTime - use filter end if specified (clamped to today), otherwise use data max
    let maxTime;
    if (Number.isFinite(filterToTime)) {
        // When filter is active, extend to min(filterEnd, today)
        // This handles both past periods (stops at filter end) and current periods (stops at today)
        maxTime = Math.min(filterToTime, Date.now());
    } else if (allTimes.length > 0) {
        // No filter: use the maximum time from the data (including padding points)
        maxTime = allTimesMax;
    } else {
        maxTime = Date.now();
    }
    return { minTime, maxTime };
}

function extendSeriesToMaxTime(contributionData, balanceData, maxTime) {
    // Force-extend series to maxTime to ensure the line reaches the right edge of the chart
    // This fixes issues where the line stops at the last transaction date instead of the filter end/today
    if (contributionData.length > 0) {
        const lastPoint = contributionData[contributionData.length - 1];
        if (lastPoint.date.getTime() < maxTime) {
            contributionData.push({
                date: new Date(maxTime),
                amount: lastPoint.amount,
            });
        }
    }

    if (balanceData.length > 0) {
        const lastPoint = balanceData[balanceData.length - 1];
        if (lastPoint.date.getTime() < maxTime) {
            balanceData.push({
                date: new Date(maxTime),
                value: lastPoint.value,
            });
        }
    }
}

function findContributionHistoricalPeak(mappedContributionSource, filterFrom) {
    const filterFromTime = filterFrom.getTime();
    let contributionHistoricalPeak = -Infinity;
    // Find peak in contribution data before filter start
    const cSrc = mappedContributionSource || [];
    for (let i = 0; i < cSrc.length; i++) {
        const item = cSrc[i];
        const itemDate = new Date(item.date);
        if (itemDate.getTime() < filterFromTime && Number.isFinite(item.value)) {
            contributionHistoricalPeak = Math.max(contributionHistoricalPeak, item.value);
        }
    }
    return contributionHistoricalPeak;
}

function findBalanceHistoricalPeak(mappedBalanceSource, filterFrom) {
    const filterFromTime = filterFrom.getTime();
    let balanceHistoricalPeak = -Infinity;
    // Find peak in balance data before filter start
    const bSrc = mappedBalanceSource || [];
    for (let i = 0; i < bSrc.length; i++) {
        const item = bSrc[i];
        const itemDate = item.date instanceof Date ? item.date : new Date(item.date);
        if (itemDate.getTime() < filterFromTime && Number.isFinite(item.value)) {
            balanceHistoricalPeak = Math.max(balanceHistoricalPeak, item.value);
        }
    }
    return balanceHistoricalPeak;
}

function applyDrawdownTransform(drawdownMode, pipeline) {
    if (!drawdownMode) {
        return {
            finalContributionData: pipeline.contributionData,
            finalBalanceData: pipeline.balanceData,
        };
    }

    // Calculate historical peak from full series (before filter) for accurate drawdown
    let contributionHistoricalPeak = -Infinity;
    let balanceHistoricalPeak = -Infinity;

    if (pipeline.filterFrom) {
        contributionHistoricalPeak = findContributionHistoricalPeak(
            pipeline.mappedContributionSource,
            pipeline.filterFrom
        );
        balanceHistoricalPeak = findBalanceHistoricalPeak(
            pipeline.mappedBalanceSource,
            pipeline.filterFrom
        );
    }

    return {
        finalContributionData: applyDrawdownToSeries(
            pipeline.contributionData,
            'amount',
            contributionHistoricalPeak
        ),
        finalBalanceData: applyDrawdownToSeries(
            pipeline.balanceData,
            'value',
            balanceHistoricalPeak
        ),
    };
}

// Bolt: Use explicit O(N) loop instead of chained .map() and Math.max(...spread) to eliminate GC overhead and avoid call stack limits
function computeCombinedValueExtents(finalContributionData, finalBalanceData, appreciationData) {
    const combinedValues = [];
    let rawMin = Infinity;
    let rawMax = -Infinity;

    for (let i = 0; i < finalContributionData.length; i++) {
        const val = finalContributionData[i].amount;
        if (Number.isFinite(val)) {
            combinedValues.push(val);
            if (val < rawMin) {
                rawMin = val;
            }
            if (val > rawMax) {
                rawMax = val;
            }
        }
    }
    for (let i = 0; i < finalBalanceData.length; i++) {
        const val = finalBalanceData[i].value;
        if (Number.isFinite(val)) {
            combinedValues.push(val);
            if (val < rawMin) {
                rawMin = val;
            }
            if (val > rawMax) {
                rawMax = val;
            }
        }
    }
    for (let i = 0; i < appreciationData.length; i++) {
        const val = appreciationData[i].value;
        if (Number.isFinite(val)) {
            combinedValues.push(val);
            if (val < rawMin) {
                rawMin = val;
            }
            if (val > rawMax) {
                rawMax = val;
            }
        }
    }

    const hasValues = combinedValues.length > 0;
    if (!hasValues) {
        rawMin = 0;
        rawMax = 0;
    }
    return { rawMin, rawMax, hasValues };
}

function applyEmptyValueFallback(drawdownMode) {
    const fallbackYMin = drawdownMode ? -1 : 0;
    const fallbackYMax = drawdownMode ? 0 : 1;
    return { fallbackYMin, fallbackYMax };
}

function computeYAxisRange(extentsCtx) {
    const { rawMin, rawMax, hasValues, drawdownMode } = extentsCtx;
    const {
        startYAxisAtZero = true,
        paddingRatio: configuredPaddingRatio = 0.05,
        minPaddingValue: configuredMinPadding = 0,
    } = CONTRIBUTION_CHART_SETTINGS || {};

    const paddingRatio = Number.isFinite(configuredPaddingRatio)
        ? Math.max(configuredPaddingRatio, 0)
        : 0.05;
    const minPaddingValue = Number.isFinite(configuredMinPadding)
        ? Math.max(configuredMinPadding, 0)
        : 0;

    let yMin = startYAxisAtZero ? Math.min(0, rawMin) : rawMin;
    let yMax = startYAxisAtZero ? Math.max(rawMax, 0) : rawMax;

    // In drawdown mode, force yMax to 0 and yMin to include all negative values
    if (drawdownMode) {
        yMax = 0;
        yMin = Math.min(rawMin, 0);
    }

    if (!hasValues) {
        const fallback = applyEmptyValueFallback(drawdownMode);
        yMin = fallback.fallbackYMin;
        yMax = fallback.fallbackYMax;
    }

    const range = yMax - yMin;
    const paddingDelta =
        range > 0
            ? Math.max(range * paddingRatio, minPaddingValue)
            : Math.max(Math.abs(yMax || yMin) * paddingRatio, minPaddingValue || 1);

    if (startYAxisAtZero) {
        yMax += paddingDelta;
    } else {
        yMin -= paddingDelta;
        yMax += paddingDelta;
    }

    if (yMax <= yMin) {
        const fallbackSpan = paddingDelta || 1;
        yMax = yMin + fallbackSpan;
    }
    return { yMin, yMax };
}

async function buildContributionPipeline(drawdownMode) {
    const runningAmountSeries = Array.isArray(transactionState.runningAmountSeries)
        ? transactionState.runningAmountSeries
        : [];
    const portfolioSeries = Array.isArray(transactionState.portfolioSeries)
        ? transactionState.portfolioSeries
        : [];
    const filteredTransactions = Array.isArray(transactionState.filteredTransactions)
        ? transactionState.filteredTransactions
        : [];
    const allTransactions = Array.isArray(transactionState.allTransactions)
        ? transactionState.allTransactions
        : [];

    const filtersActive =
        hasActiveTransactionFilters() &&
        transactionState.activeFilterTerm &&
        transactionState.activeFilterTerm.trim().length > 0;
    const selectedCurrency = transactionState.selectedCurrency || 'USD';

    let { contributionSource, contributionFromTransactions } = resolveContributionInputSeries({
        runningAmountSeries,
        filteredTransactions,
        allTransactions,
        filtersActive,
        selectedCurrency,
    });

    // Load yield data and merge dividends into contribution series
    contributionSource = await mergeYieldDividends(
        contributionSource,
        selectedCurrency,
        filtersActive,
        filteredTransactions
    );

    const historicalPrices = await resolveHistoricalPrices(filtersActive, filteredTransactions);
    const { balanceSource, hasBalanceSeries } = prepareBalanceSource({
        portfolioSeries,
        selectedCurrency,
        filtersActive,
        filteredTransactions,
        historicalPrices,
    });

    const { showContribution, showBalance, showAppreciation, showBuy, showSell } =
        resolveContributionVisibility(hasBalanceSeries);
    const { filterFrom, filterTo, filterFromTime, filterToTime, filterFromStr, filterToStr } =
        resolveChartDateFilters();

    const shouldCalculateBalance = showBalance || showAppreciation;

    const { mappedBalanceSource, rawBalanceData } = prepareRawBalanceData({
        balanceSource,
        shouldCalculateBalance,
        filterFromStr,
        filterToStr,
        filterFrom,
    });

    const { mappedContributionSource, rawContributionData } = prepareRawContributionData({
        contributionSource,
        filterFromStr,
        filterToStr,
        filterFrom,
    });

    const balanceDataWithinRange =
        (filterFrom || filterTo) && rawBalanceData.length > 0
            ? constrainSeriesToRange(rawBalanceData, filterFrom, filterTo)
            : rawBalanceData;

    // Apply smoothing to contribution and balance data
    const { contributionData, balanceData } = smoothPipelineSeries({
        rawContributionData,
        balanceDataWithinRange,
        contributionFromTransactions,
        filtersActive,
        rangeActive: Boolean(filterFrom || filterTo),
    });

    if (contributionData.length === 0 && balanceData.length === 0) {
        return { empty: true };
    }

    const { minTime, maxTime } = computePipelineTimeRange({
        rawContributionData,
        rawBalanceData,
        showBalance,
        contributionData,
        balanceData,
        filterFromTime,
        filterToTime,
    });
    extendSeriesToMaxTime(contributionData, balanceData, maxTime);

    // Apply drawdown transformation if in drawdown mode
    const { finalContributionData, finalBalanceData } = applyDrawdownTransform(drawdownMode, {
        contributionData,
        balanceData,
        mappedContributionSource,
        mappedBalanceSource,
        filterFrom,
    });

    // Compute appreciation data: balance − contribution at aligned timestamps
    const appreciationData =
        !drawdownMode && showAppreciation
            ? computeAppreciationSeries(finalBalanceData, finalContributionData)
            : [];

    const { rawMin, rawMax, hasValues } = computeCombinedValueExtents(
        finalContributionData,
        finalBalanceData,
        appreciationData
    );
    const { yMin, yMax } = computeYAxisRange({ rawMin, rawMax, hasValues, drawdownMode });

    return {
        empty: false,
        hasBalanceSeries,
        finalContributionData,
        finalBalanceData,
        rawContributionData,
        rawBalanceData,
        appreciationData,
        minTime,
        maxTime,
        yMin,
        yMax,
        filterFromTime,
        selectedCurrency,
        showContribution,
        showBalance,
        showAppreciation,
        showBuy,
        showSell,
        drawdownMode,
    };
}

function resolveContributionPanelGeometry(canvas) {
    const isMobile = window.innerWidth <= 768;
    const padding = getChartPadding(isMobile);
    const plotWidth = canvas.offsetWidth - padding.left - padding.right;
    const totalPlotHeight = canvas.offsetHeight - padding.top - padding.bottom;
    const volumeGap = isMobile ? 10 : 16;
    const minMainHeight = isMobile ? 120 : 180;
    const minVolumeHeight = isMobile ? 50 : 80;
    const availableHeight = Math.max(totalPlotHeight - volumeGap, 0);

    let mainPlotHeight = 0;
    let volumeHeight = 0;

    if (availableHeight <= 0) {
        mainPlotHeight = Math.max(totalPlotHeight, 0);
    } else if (availableHeight < minMainHeight + minVolumeHeight) {
        const scale = availableHeight / (minMainHeight + minVolumeHeight);
        mainPlotHeight = minMainHeight * scale;
        volumeHeight = minVolumeHeight * scale;
    } else {
        mainPlotHeight = Math.max(minMainHeight, availableHeight * 0.7);
        volumeHeight = availableHeight - mainPlotHeight;
        if (volumeHeight < minVolumeHeight) {
            volumeHeight = minVolumeHeight;
            mainPlotHeight = availableHeight - volumeHeight;
        }
    }

    return {
        isMobile,
        padding,
        plotWidth,
        plotHeight: mainPlotHeight,
        volumeHeight,
        volumeTop: padding.top + mainPlotHeight + (volumeHeight > 0 ? volumeGap : 0),
        volumeGap,
    };
}

function buildAnimatedSeries(seriesCtx) {
    const {
        showContribution,
        showBalance,
        showAppreciation,
        finalContributionData,
        finalBalanceData,
        appreciationData,
        filterStartTime,
        colors,
    } = seriesCtx;
    const animatedSeries = [];

    if (showContribution && finalContributionData.length > 0) {
        // Bolt: Replaced chained .filter().map() with a single loop to eliminate intermediate array and closure allocations
        const contribData = [];
        for (let i = 0; i < finalContributionData.length; i++) {
            const item = finalContributionData[i];
            const time = item.date.getTime();
            if (!filterStartTime || time >= filterStartTime) {
                contribData.push({ time, value: item.amount });
            }
        }
        animatedSeries.push({
            key: 'contribution',
            color: colors.contribution,
            lineWidth: CHART_LINE_WIDTHS.contribution ?? 2,
            order: 1,
            data: contribData,
        });
    }

    if (showBalance && finalBalanceData.length > 0) {
        // Bolt: Replaced chained .filter().map() with a single loop to eliminate intermediate array and closure allocations
        const balData = [];
        for (let i = 0; i < finalBalanceData.length; i++) {
            const item = finalBalanceData[i];
            const time = item.date.getTime();
            if (!filterStartTime || time >= filterStartTime) {
                balData.push({ time, value: item.value });
            }
        }
        animatedSeries.push({
            key: 'balance',
            color: colors.portfolio,
            lineWidth: CHART_LINE_WIDTHS.balance ?? 2,
            order: 2,
            data: balData,
        });
    }

    if (showAppreciation && appreciationData.length > 0) {
        const appreciationGradient = BALANCE_GRADIENTS['appreciation'];
        // Bolt: Replaced chained .filter().map() with a single loop to eliminate intermediate array and closure allocations
        const apprecData = [];
        for (let i = 0; i < appreciationData.length; i++) {
            const item = appreciationData[i];
            const time = item.date.getTime();
            if (!filterStartTime || time >= filterStartTime) {
                apprecData.push({ time, value: item.value });
            }
        }
        animatedSeries.push({
            key: 'appreciation',
            color: appreciationGradient ? appreciationGradient[1] : '#FF8E53',
            lineWidth: CHART_LINE_WIDTHS.appreciation ?? 1,
            order: 1.5,
            data: apprecData,
        });
    }

    return animatedSeries;
}

function buildSeriesCoords(animatedSeries, xScale, yScale) {
    for (let sIdx = 0; sIdx < animatedSeries.length; sIdx++) {
        const series = animatedSeries[sIdx];
        const coords = new Array(series.data.length);
        for (let i = 0; i < series.data.length; i++) {
            const point = series.data[i];
            coords[i] = {
                x: xScale(point.time),
                y: yScale(point.value),
                time: point.time,
                value: point.value,
            };
        }

        series.coords = coords;
    }
}

function drawVolumeDivider(ctx, padding, plotHeight, plotWidth, volumeGap, volumeHeight) {
    // Draw divider line between line chart and volume chart
    if (volumeHeight <= 0) {
        return;
    }
    const dividerY = padding.top + plotHeight + volumeGap / 2;
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(padding.left, dividerY);
    ctx.lineTo(padding.left + plotWidth, dividerY);
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.2)';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.restore();
}

function strokeAnimatedSeriesLine(ctx, series, coords, drawCtx) {
    const { padding, plotWidth, chartBounds, areaBaselineY, drawdownMode } = drawCtx;
    // Apply gradient effect for balance chart lines
    const gradientStops = BALANCE_GRADIENTS[series.key];
    if (gradientStops) {
        const gradient = ctx.createLinearGradient(padding.left, 0, padding.left + plotWidth, 0);
        gradient.addColorStop(0, gradientStops[0]);
        gradient.addColorStop(1, gradientStops[1]);
        ctx.strokeStyle = gradient;
    } else {
        ctx.strokeStyle = series.color;
    }

    if (mountainFill.enabled) {
        const fillStops = BALANCE_GRADIENTS[series.key];
        const colorStops =
            fillStops && fillStops.length === 2 ? fillStops : [series.color, series.color];

        drawMountainFill(ctx, coords, areaBaselineY, {
            color: series.color,
            colorStops,
            opacityTop: drawdownMode ? 0 : 0.35,
            opacityBottom: drawdownMode ? 0.35 : 0,
            bounds: chartBounds,
        });
    }

    ctx.beginPath();
    for (let coordIndex = 0; coordIndex < coords.length; coordIndex++) {
        const coord = coords[coordIndex];
        if (coordIndex === 0) {
            ctx.moveTo(coord.x, coord.y);
        } else {
            ctx.lineTo(coord.x, coord.y);
        }
    }
    ctx.lineWidth = series.lineWidth;
    ctx.stroke();
}

function drawAnimatedSeriesGlow(ctx, series, coords, index, drawCtx) {
    // Use gradient end color for glow effect
    const gradientStops = BALANCE_GRADIENTS[series.key];
    const glowColor = gradientStops ? gradientStops[1] : series.color;
    drawSeriesGlow(
        ctx,
        { coords, color: glowColor, lineWidth: series.lineWidth },
        {
            basePhase: drawCtx.animationPhase,
            seriesIndex: index,
            isMobile: drawCtx.isMobile,
            chartKey: 'contribution',
        }
    );
}

function drawAnimatedSeriesLines(ctx, sortedSeries, drawCtx) {
    let hasAnimatedSeries = false;

    for (let index = 0; index < sortedSeries.length; index++) {
        const series = sortedSeries[index];
        const coords = series.coords || [];
        if (coords.length === 0) {
            continue;
        }

        strokeAnimatedSeriesLine(ctx, series, coords, drawCtx);

        if (drawCtx.contributionAnimationEnabled) {
            drawAnimatedSeriesGlow(ctx, series, coords, index, drawCtx);
            hasAnimatedSeries = true;
        }
    }
    return hasAnimatedSeries;
}

function scheduleContributionAnim(chartManager, contributionAnimationEnabled, hasAnimatedSeries) {
    if (contributionAnimationEnabled && hasAnimatedSeries) {
        scheduleContributionAnimation(chartManager);
    } else {
        stopContributionAnimation();
    }
}

function queueStartLabel(startLabelsToDraw, label) {
    startLabelsToDraw.push({
        y: label.y,
        draw: (existingBounds) =>
            drawStartValue(
                label.ctx,
                label.x,
                label.y,
                label.value,
                label.color,
                label.isMobile,
                label.padding,
                label.plotWidth,
                label.plotHeight,
                label.formatValue,
                true,
                existingBounds
            ),
    });
}

function drawSeriesEndLabel(ctx, endLabelBounds, label) {
    const endBounds = drawEndValue(
        ctx,
        label.x,
        label.y,
        label.value,
        label.color,
        label.isMobile,
        label.padding,
        label.plotWidth,
        label.plotHeight,
        label.formatValue,
        true,
        endLabelBounds
    );
    if (endBounds) {
        endLabelBounds.push(endBounds);
    }
}

function queueContributionLabels(labelCtx) {
    const {
        showChartLabels,
        showContribution,
        labelContributionData,
        startLabelsToDraw,
        endLabelBounds,
    } = labelCtx;
    if (!showChartLabels || !showContribution || labelContributionData.length === 0) {
        return;
    }
    const contributionGradient = BALANCE_GRADIENTS['contribution'];
    const contributionStartColor = contributionGradient
        ? contributionGradient[0]
        : labelCtx.colors.contribution;
    const contributionEndColor = contributionGradient
        ? contributionGradient[1]
        : labelCtx.colors.contribution;

    const firstContribution =
        labelContributionData.find((item) => item.synthetic) ||
        labelContributionData.find((item) => {
            if (typeof item.orderType !== 'string') {
                return true;
            }
            return item.orderType.toLowerCase() !== 'padding';
        }) ||
        labelContributionData[0];
    if (firstContribution && Math.abs(firstContribution.amount) >= 0.01) {
        queueStartLabel(startLabelsToDraw, {
            ctx: labelCtx.ctx,
            x: labelCtx.xScale(firstContribution.date.getTime()),
            y: labelCtx.yScale(firstContribution.amount),
            value: firstContribution.amount,
            color: contributionStartColor,
            isMobile: labelCtx.isMobile,
            padding: labelCtx.padding,
            plotWidth: labelCtx.plotWidth,
            plotHeight: labelCtx.plotHeight,
            formatValue: labelCtx.formatContributionAnnotationValue,
        });
    }

    const lastContribution = labelContributionData[labelContributionData.length - 1];
    drawSeriesEndLabel(labelCtx.ctx, endLabelBounds, {
        x: labelCtx.xScale(lastContribution.date.getTime()),
        y: labelCtx.yScale(lastContribution.amount),
        value: lastContribution.amount,
        color: contributionEndColor,
        isMobile: labelCtx.isMobile,
        padding: labelCtx.padding,
        plotWidth: labelCtx.plotWidth,
        plotHeight: labelCtx.plotHeight,
        formatValue: labelCtx.formatContributionAnnotationValue,
    });
}

function queueBalanceLabels(labelCtx) {
    const { showChartLabels, showBalance, labelBalanceData, startLabelsToDraw, endLabelBounds } =
        labelCtx;
    if (!showChartLabels || !showBalance || labelBalanceData.length === 0) {
        return;
    }
    const balanceGradient = BALANCE_GRADIENTS['balance'];
    const balanceStartColor = balanceGradient ? balanceGradient[0] : labelCtx.colors.portfolio;
    const balanceEndColor = balanceGradient ? balanceGradient[1] : labelCtx.colors.portfolio;

    const firstBalance = labelBalanceData[0];
    if (Math.abs(firstBalance.value) >= 0.01) {
        queueStartLabel(startLabelsToDraw, {
            ctx: labelCtx.ctx,
            x: labelCtx.xScale(firstBalance.date.getTime()),
            y: labelCtx.yScale(firstBalance.value),
            value: firstBalance.value,
            color: balanceStartColor,
            isMobile: labelCtx.isMobile,
            padding: labelCtx.padding,
            plotWidth: labelCtx.plotWidth,
            plotHeight: labelCtx.plotHeight,
            formatValue: labelCtx.formatBalanceValue,
        });
    }

    const lastBalance = labelBalanceData[labelBalanceData.length - 1];
    drawSeriesEndLabel(labelCtx.ctx, endLabelBounds, {
        x: labelCtx.xScale(lastBalance.date.getTime()),
        y: labelCtx.yScale(lastBalance.value),
        value: lastBalance.value,
        color: balanceEndColor,
        isMobile: labelCtx.isMobile,
        padding: labelCtx.padding,
        plotWidth: labelCtx.plotWidth,
        plotHeight: labelCtx.plotHeight,
        formatValue: labelCtx.formatBalanceValue,
    });
}

function queueAppreciationLabels(labelCtx) {
    const {
        showChartLabels,
        showAppreciation,
        drawdownMode,
        appreciationData,
        startLabelsToDraw,
        endLabelBounds,
    } = labelCtx;
    // Draw appreciation labels (only in non-drawdown mode)
    if (!showChartLabels || !showAppreciation || drawdownMode || appreciationData.length === 0) {
        return;
    }
    const appreciationGradient = BALANCE_GRADIENTS['appreciation'];
    const appreciationStartColor = appreciationGradient ? appreciationGradient[0] : '#FF8E53';
    const appreciationEndColor = appreciationGradient ? appreciationGradient[1] : '#FF8E53';

    const firstAppreciation = appreciationData[0];
    if (Math.abs(firstAppreciation.value) >= 0.01) {
        queueStartLabel(startLabelsToDraw, {
            ctx: labelCtx.ctx,
            x: labelCtx.xScale(firstAppreciation.date.getTime()),
            y: labelCtx.yScale(firstAppreciation.value),
            value: firstAppreciation.value,
            color: appreciationStartColor,
            isMobile: labelCtx.isMobile,
            padding: labelCtx.padding,
            plotWidth: labelCtx.plotWidth,
            plotHeight: labelCtx.plotHeight,
            formatValue: labelCtx.formatBalanceValue,
        });
    }

    const lastAppreciation = appreciationData[appreciationData.length - 1];
    drawSeriesEndLabel(labelCtx.ctx, endLabelBounds, {
        x: labelCtx.xScale(lastAppreciation.date.getTime()),
        y: labelCtx.yScale(lastAppreciation.value),
        value: lastAppreciation.value,
        color: appreciationEndColor,
        isMobile: labelCtx.isMobile,
        padding: labelCtx.padding,
        plotWidth: labelCtx.plotWidth,
        plotHeight: labelCtx.plotHeight,
        formatValue: labelCtx.formatBalanceValue,
    });
}

function updateContributionLegendIfDirty(legendCtx) {
    const { hasBalanceSeries, drawdownMode, colors, chartManager } = legendCtx;
    if (!legendState.contributionDirty) {
        return;
    }
    // Use gradient end colors for legend
    const contributionGradient = BALANCE_GRADIENTS['contribution'];
    const balanceGradient = BALANCE_GRADIENTS['balance'];
    const legendSeries = [
        {
            key: 'contribution',
            name: 'Contribution',
            color: contributionGradient ? contributionGradient[1] : colors.contribution,
        },
    ];
    if (hasBalanceSeries) {
        legendSeries.push({
            key: 'balance',
            name: 'Balance',
            color: balanceGradient ? balanceGradient[1] : colors.portfolio,
        });
    }
    if (hasBalanceSeries && !drawdownMode) {
        const appreciationGradient = BALANCE_GRADIENTS['appreciation'];
        legendSeries.push({
            key: 'appreciation',
            name: 'Appreciation',
            color: appreciationGradient ? appreciationGradient[1] : '#FF8E53',
        });
    }
    legendSeries.push({ key: 'buy', name: 'Buy', color: colors.buy });
    legendSeries.push({ key: 'sell', name: 'Sell', color: colors.sell });
    updateLegend(legendSeries, chartManager);
    legendState.contributionDirty = false;
}

function buildContributionCrosshairLayout(layoutCtx) {
    const {
        drawdownMode,
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        animatedSeries,
        buyVolumeMap,
        sellVolumeMap,
        colors,
        formatBalanceValue,
    } = layoutCtx;

    const seriesDisplayLabels = {
        balance: 'Balance',
        contribution: 'Contribution',
        appreciation: 'Appreciation',
    };

    const baseSeries = animatedSeries.map((series) => {
        const displayLabel = seriesDisplayLabels[series.key] || series.key;
        let displayColor = series.color;
        if (series.key === 'balance') {
            displayColor =
                (BALANCE_GRADIENTS.balance && BALANCE_GRADIENTS.balance[1]) || colors.portfolio;
        } else if (series.key === 'contribution') {
            displayColor =
                (BALANCE_GRADIENTS.contribution && BALANCE_GRADIENTS.contribution[1]) ||
                colors.contribution;
        } else if (series.key === 'appreciation') {
            displayColor =
                (BALANCE_GRADIENTS.appreciation && BALANCE_GRADIENTS.appreciation[1]) || '#FF8E53';
        }
        return {
            key: series.key,
            label: displayLabel,
            color: displayColor,
            getValueAtTime: createTimeInterpolator(series.data),
            formatValue: formatBalanceValue,
            formatDelta: (delta) => formatCurrencyInline(delta),
        };
    });

    const volumeSeries = [];

    volumeSeries.push({
        key: 'buyVolume',
        label: 'Buy',
        color: colors.buy,
        getValueAtTime: createVolumeGetter(buyVolumeMap),
        formatValue: formatCurrencyInline,
        includeInRangeSummary: false,
        drawMarker: false,
    });

    volumeSeries.push({
        key: 'sellVolume',
        label: 'Sell',
        color: colors.sell,
        getValueAtTime: createVolumeGetter(sellVolumeMap),
        formatValue: formatCurrencyInline,
        includeInRangeSummary: false,
        drawMarker: false,
    });

    const layoutKey = drawdownMode ? 'drawdownAbs' : 'contribution';
    return {
        key: layoutKey,
        minTime,
        maxTime,
        valueType: 'currency',
        padding,
        chartBounds,
        xScale,
        yScale,
        invertX: (pixelX) => {
            if (!Number.isFinite(pixelX)) {
                return minTime;
            }
            const clampedX = Math.max(padding.left, Math.min(padding.left + plotWidth, pixelX));
            if (plotWidth <= 0 || maxTime === minTime) {
                return minTime;
            }
            const ratio = (clampedX - padding.left) / plotWidth;
            return clampTime(minTime + ratio * (maxTime - minTime), minTime, maxTime);
        },
        series: [...baseSeries, ...volumeSeries],
    };
}

function renderContributionPipeline(ctx, chartManager, timestamp, pipeline, drawdownMode) {
    const {
        hasBalanceSeries,
        finalContributionData,
        finalBalanceData,
        rawContributionData,
        rawBalanceData,
        appreciationData,
        minTime,
        maxTime,
        yMin,
        yMax,
        filterFromTime,
        selectedCurrency,
        showContribution,
        showBalance,
        showAppreciation,
        showBuy,
        showSell,
    } = pipeline;

    const { isMobile, padding, plotWidth, plotHeight, volumeHeight, volumeTop, volumeGap } =
        resolveContributionPanelGeometry(ctx.canvas);

    // Remove debug object
    if (/** @type {any} */ (window).DEBUG_CHART) {
        delete (/** @type {any} */ (window).DEBUG_CHART);
    }

    const xScale = (t) =>
        padding.left +
        (maxTime === minTime ? plotWidth / 2 : ((t - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (v) => padding.top + plotHeight - ((v - yMin) / (yMax - yMin)) * plotHeight;

    const mainAxesResult = drawAxes(
        ctx,
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        yMin,
        yMax,
        xScale,
        yScale,
        formatCurrencyCompact,
        false, // isPerformanceChart
        volumeHeight > 0 ? { drawXAxis: false } : {},
        selectedCurrency
    );

    const rootStyles = window.getComputedStyle(document.documentElement);
    const colors = getChartColors(rootStyles);
    const contributionAnimationEnabled = isAnimationEnabled('contribution');
    const animationPhase = advanceContributionAnimation(timestamp);

    const animatedSeries = buildAnimatedSeries({
        showContribution,
        showBalance,
        showAppreciation,
        finalContributionData,
        finalBalanceData,
        appreciationData,
        filterStartTime: Number.isFinite(filterFromTime) ? filterFromTime : null,
        colors,
    });

    buildSeriesCoords(animatedSeries, xScale, yScale);

    drawVolumeDivider(ctx, padding, plotHeight, plotWidth, volumeGap, volumeHeight);

    const { buyVolumeMap, sellVolumeMap } = drawVolumeChart(ctx, rawContributionData, {
        showBuy,
        showSell,
        minTime,
        maxTime,
        volumeHeight,
        volumeTop,
        padding,
        plotWidth,
        xScale,
        formatCurrencyCompact,
        selectedCurrency: selectedCurrency,
        volumeGap,
        avoidY: mainAxesResult?.selectedTicks?.map((t) => t.y) || [],
    });

    const chartBounds = {
        top: padding.top,
        bottom: volumeHeight > 0 ? volumeTop : padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };

    drawContributionMarkers(ctx, rawContributionData, {
        showMarkersConfig: CHART_MARKERS?.showContributionMarkers !== false,
        showBuy,
        showSell,
        minTime,
        maxTime,
        xScale,
        yScale,
        bounds: chartBounds,
        colors,
    });

    const sortedSeries = animatedSeries
        .map((series) => ({ ...series }))
        .sort((a, b) => (a.order ?? 0) - (b.order ?? 0));

    const areaBaselineY = drawdownMode ? yScale(0) : chartBounds.bottom;

    const drawCtx = {
        padding,
        plotWidth,
        chartBounds,
        areaBaselineY,
        contributionAnimationEnabled,
        animationPhase,
        isMobile,
        drawdownMode,
    };
    const hasAnimatedSeries = drawAnimatedSeriesLines(ctx, sortedSeries, drawCtx);

    scheduleContributionAnim(chartManager, contributionAnimationEnabled, hasAnimatedSeries);

    // Draw start and end values using raw data to ensure accuracy (or transformed data for drawdown)
    // Use separate bounds for start vs end labels so they don't interfere across chart sides
    const startLabelBounds = [];
    const endLabelBounds = [];

    // Collect start labels to draw them in sorted order.
    // This fixed stacking order when multiple lines start near 0.
    const startLabelsToDraw = [];

    const formatBalanceValue = (value) =>
        formatCurrencyCompact(value, { currency: selectedCurrency });

    const formatContributionAnnotationValue = (value) => {
        const amount = Number.isFinite(Number(value)) ? Number(value) : 0;
        if (Math.abs(amount) < 1) {
            return formatBalanceValue(amount);
        }
        const currency = selectedCurrency;
        return formatCurrencyCompact(amount, { currency });
    };

    const showChartLabels = getShowChartLabels();

    const labelCtx = {
        ctx,
        xScale,
        yScale,
        isMobile,
        padding,
        plotWidth,
        plotHeight,
        colors,
        showChartLabels,
        showContribution,
        showBalance,
        showAppreciation,
        drawdownMode,
        labelContributionData: drawdownMode ? finalContributionData : rawContributionData,
        labelBalanceData: drawdownMode ? finalBalanceData : rawBalanceData,
        appreciationData,
        formatBalanceValue,
        formatContributionAnnotationValue,
        startLabelsToDraw,
        endLabelBounds,
    };
    queueContributionLabels(labelCtx);
    queueBalanceLabels(labelCtx);
    queueAppreciationLabels(labelCtx);

    // --- Sort and Draw Starts ---
    drawSortedStartLabels(startLabelsToDraw, startLabelBounds);

    ctx.restore(); // Restore the global clip

    updateContributionLegendIfDirty({ hasBalanceSeries, drawdownMode, colors, chartManager });

    const layout = buildContributionCrosshairLayout({
        drawdownMode,
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        animatedSeries,
        buyVolumeMap,
        sellVolumeMap,
        colors,
        formatBalanceValue,
    });
    chartLayouts[layout.key] = layout;

    drawCrosshairOverlay(ctx, chartLayouts[layout.key]);

    scheduleContributionAnim(chartManager, contributionAnimationEnabled, hasAnimatedSeries);
}

export async function drawContributionChart(ctx, chartManager, timestamp, options = {}) {
    const { drawdownMode = false } = options;
    stopPerformanceAnimation();
    stopFxAnimation();

    const cacheKey = buildPipelineCacheKey(options);
    let cachedPipeline = null;
    if (pipelineCache.key && pipelineCacheKeysMatch(pipelineCache.key, cacheKey)) {
        cachedPipeline = pipelineCache.data;
    }

    if (!cachedPipeline) {
        cachedPipeline = await buildContributionPipeline(drawdownMode);
    }

    pipelineCache.key = cacheKey;
    pipelineCache.data = cachedPipeline;

    const emptyState = document.getElementById('runningAmountEmpty');
    if (cachedPipeline.empty) {
        if (emptyState) {
            emptyState.style.display = '';
        }
        stopContributionAnimation();
        return;
    }
    if (emptyState) {
        emptyState.style.display = 'none';
    }

    renderContributionPipeline(ctx, chartManager, timestamp, cachedPipeline, drawdownMode);
}

/**
 * Sorts start labels by Y-position (descending, i.e., bottom-up) and draws them.
 * This ensures correct visual stacking when labels are constrained at the bottom.
 *
 * @param {Array<{y: number, draw: (existingBounds: Array) => object}>} items
 * @param {Array} startLabelBounds
 */
export function drawSortedStartLabels(items, startLabelBounds) {
    if (!items || items.length === 0) {
        return;
    }

    // Sort by Y descending (largest Y = bottom of screen first)
    items.sort((a, b) => b.y - a.y);

    for (const item of items) {
        const bounds = item.draw(startLabelBounds);
        if (bounds) {
            startLabelBounds.push(bounds);
        }
    }
}
