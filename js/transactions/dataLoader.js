import { logger } from '@utils/logger.js';

let sectorsSnapshotPromise = null;
let geographySnapshotPromise = null;
let marketcapSnapshotPromise = null;
let compositionSnapshotPromise = null;

export async function loadSectorsSnapshotData() {
    if (!sectorsSnapshotPromise) {
        sectorsSnapshotPromise = (async () => {
            try {
                const response = await fetch('../data/output/figures/sectors.json');
                if (!response.ok) {
                    logger.warn('figures/sectors.json not found');
                    return null;
                }
                return await response.json();
            } catch (error) {
                logger.warn('Failed to load sectors snapshot:', error);
                return null;
            }
        })();
    }
    return sectorsSnapshotPromise;
}

export async function loadGeographySnapshotData() {
    if (!geographySnapshotPromise) {
        geographySnapshotPromise = (async () => {
            try {
                const response = await fetch('../data/output/figures/geography.json');
                if (!response.ok) {
                    logger.warn('figures/geography.json not found');
                    return null;
                }
                return await response.json();
            } catch (error) {
                logger.warn('Failed to load geography snapshot:', error);
                return null;
            }
        })();
    }
    return geographySnapshotPromise;
}

export async function loadMarketcapSnapshotData() {
    if (!marketcapSnapshotPromise) {
        marketcapSnapshotPromise = (async () => {
            try {
                const response = await fetch('../data/output/figures/marketcap.json');
                if (!response.ok) {
                    logger.warn('figures/marketcap.json not found');
                    return null;
                }
                return await response.json();
            } catch (error) {
                logger.warn('Failed to load market cap snapshot:', error);
                return null;
            }
        })();
    }
    return marketcapSnapshotPromise;
}

import { parseCSV, clearSplitAdjustmentCache } from './calculations.js';
import { parseCSVLine, clearFxRateCache } from './utils.js';

const SERIES_SYMBOL_ALIASES = {
    '^SSE': '^SSEC',
};

const TICKER_ALIAS_MAP = {
    BRK: 'BRKB',
    'BRK-B': 'BRKB',
    BRKB: 'BRKB',
};

function normalizeTicker(ticker) {
    if (typeof ticker !== 'string') {
        return ticker;
    }
    const cleaned = ticker.trim().toUpperCase();
    return TICKER_ALIAS_MAP[cleaned] || cleaned;
}

function normalizeSeriesKey(name, fallback) {
    const trimmed = typeof name === 'string' ? name.trim() : '';
    if (!trimmed) {
        return fallback;
    }
    return SERIES_SYMBOL_ALIASES[trimmed] || trimmed;
}

export async function loadSplitHistory() {
    try {
        const response = await fetch('../data/split_history.csv');
        if (!response.ok) {
            logger.warn('Split history file not found, continuing without split adjustments');
            return [];
        }
        const csvText = await response.text();
        const lines = csvText.trim().split('\n');
        const splits = [];
        for (let i = 1; i < lines.length; i += 1) {
            const values = parseCSVLine(lines[i]);
            if (values.length >= 4) {
                splits.push({
                    symbol: values[0],
                    splitDate: values[1],
                    splitRatio: values[2],
                    splitMultiplier: parseFloat(values[3]) || 1.0,
                });
            }
        }
        // Clear cache when split history is reloaded
        clearSplitAdjustmentCache();
        return splits;
    } catch (error) {
        logger.error('Error loading split history:', error);
        return [];
    }
}

export async function loadTransactionData() {
    const response = await fetch('../data/transactions.csv');
    if (!response.ok) {
        throw new Error('Failed to load transactions.csv');
    }
    const csvText = await response.text();
    return parseCSV(csvText);
}

import { fetchRealTimeData } from './realtimeData.js';
import {
    transactionState,
    setHistoricalPrices,
    hasActiveTransactionFilters,
    setPerformanceSeries,
    trackPerformanceDataLoad,
} from './state.js';

let balanceSeriesPayloadPromise = null;
const balanceSlicePromises = new Map();

function loadBalanceSeriesMonolith() {
    if (!balanceSeriesPayloadPromise) {
        balanceSeriesPayloadPromise = fetch('../data/output/balance_series.json')
            .then((response) => (response.ok ? response.json() : null))
            .catch(() => null);
    }
    return balanceSeriesPayloadPromise;
}

/**
 * Load one currency's balance series, preferring the per-currency slice written
 * by scripts/ratios/series_slices.py. The monolith stays as the fallback for
 * deployments that predate the slices.
 */
function loadBalanceSeriesPayload(currency = 'USD') {
    const cached = balanceSlicePromises.get(currency);
    if (cached) {
        return cached;
    }
    const promise = (async () => {
        try {
            const response = await fetch(`../data/output/series/balance_series-${currency}.json`);
            if (response.ok) {
                const body = await response.json();
                // Tolerate a deployment serving the full map at the slice URL.
                if (Array.isArray(body)) {
                    return { [currency]: body };
                }
                if (body && typeof body === 'object' && body[currency]) {
                    return { [currency]: body[currency] };
                }
                return body;
            }
        } catch (error) {
            logger.warn('balance series slice unavailable, falling back to monolith:', error);
        }
        const monolith = await loadBalanceSeriesMonolith();
        if (monolith && !Array.isArray(monolith) && monolith[currency]) {
            return { [currency]: monolith[currency] };
        }
        return monolith;
    })();
    balanceSlicePromises.set(currency, promise);
    return promise;
}

const PRICE_MANIFEST_URL = '../data/historical_prices/index.json';
const PRICE_MONOLITH_URL = '../data/historical_prices.json';
const PRICE_SHARD_FILENAME_REGEX = /^[0-9a-f]{64}\.json$/;

let priceManifestPromise = null;
let priceMonolithPromise = null;
const priceShardPromises = new Map();

function normalizePriceSymbol(security) {
    if (typeof security !== 'string') {
        return null;
    }
    const cleaned = security.trim().toUpperCase().replace(/-/g, '');
    return cleaned || null;
}

function collectPriceSymbols(transactions) {
    const symbols = new Set();
    if (!Array.isArray(transactions)) {
        return symbols;
    }
    for (const transaction of transactions) {
        const symbol = normalizePriceSymbol(transaction?.security);
        if (symbol) {
            symbols.add(symbol);
        }
    }
    return symbols;
}

function isValidPriceManifest(manifest) {
    if (!manifest || typeof manifest !== 'object' || manifest.schema_version !== 1) {
        return false;
    }
    if (!manifest.symbols || typeof manifest.symbols !== 'object') {
        return false;
    }
    for (const entry of Object.values(manifest.symbols)) {
        if (
            !entry ||
            typeof entry !== 'object' ||
            typeof entry.file !== 'string' ||
            !PRICE_SHARD_FILENAME_REGEX.test(entry.file)
        ) {
            return false;
        }
    }
    return true;
}

function loadPriceManifest() {
    if (!priceManifestPromise) {
        priceManifestPromise = (async () => {
            try {
                const response = await fetch(PRICE_MANIFEST_URL, { cache: 'no-cache' });
                if (!response.ok) {
                    return null;
                }
                const manifest = await response.json();
                return isValidPriceManifest(manifest) ? manifest : null;
            } catch (error) {
                logger.warn('Failed to load historical price manifest:', error);
                return null;
            }
        })();
    }
    return priceManifestPromise;
}

function loadPriceMonolith() {
    if (!priceMonolithPromise) {
        priceMonolithPromise = (async () => {
            try {
                const response = await fetch(PRICE_MONOLITH_URL, { cache: 'no-cache' });
                if (!response.ok) {
                    return null;
                }
                const payload = await response.json();
                if (!payload || typeof payload !== 'object') {
                    return null;
                }
                setHistoricalPrices(payload);
                return payload;
            } catch (error) {
                logger.warn('Failed to load historical prices monolith:', error);
                return null;
            }
        })();
    }
    return priceMonolithPromise;
}

function loadPriceShard(symbol, entry) {
    if (!priceShardPromises.has(symbol)) {
        priceShardPromises.set(
            symbol,
            (async () => {
                try {
                    const response = await fetch(`../data/historical_prices/${entry.file}`, {
                        cache: 'no-cache',
                    });
                    if (!response.ok) {
                        return null;
                    }
                    const dateMap = await response.json();
                    if (!dateMap || typeof dateMap !== 'object' || Array.isArray(dateMap)) {
                        return null;
                    }
                    return dateMap;
                } catch (error) {
                    logger.warn(`Failed to load historical price shard for ${symbol}:`, error);
                    return null;
                }
            })()
        );
    }
    return priceShardPromises.get(symbol);
}

export async function ensureFilteredPricesLoaded() {
    // Mirrors the filtersActive condition used by the drawdown snapshot so
    // prices are settled before its synchronous state read.
    const filtersActive =
        hasActiveTransactionFilters() && transactionState.activeFilterTerm?.trim().length > 0;
    if (!filtersActive) {
        return;
    }
    await loadHistoricalPrices(transactionState.filteredTransactions || []);
}

export async function loadHistoricalPrices(transactions) {
    const requested = collectPriceSymbols(transactions);
    if (requested.size === 0) {
        return transactionState.historicalPrices;
    }

    const missing = [];
    for (const symbol of requested) {
        if (!transactionState.historicalPrices[symbol]) {
            missing.push(symbol);
        }
    }
    if (missing.length === 0) {
        return transactionState.historicalPrices;
    }

    const manifest = await loadPriceManifest();
    if (!manifest) {
        await loadPriceMonolith();
        return transactionState.historicalPrices;
    }

    let needsMonolithFallback = false;
    const arrivals = [];
    await Promise.all(
        missing.map(async (symbol) => {
            const entry = manifest.symbols[symbol];
            if (!entry) {
                // Symbol absent from a valid manifest: a no-data result, no fallback.
                return;
            }
            const dateMap = await loadPriceShard(symbol, entry);
            if (dateMap) {
                arrivals.push([symbol, dateMap]);
            } else {
                needsMonolithFallback = true;
            }
        })
    );

    if (needsMonolithFallback) {
        await loadPriceMonolith();
        return transactionState.historicalPrices;
    }

    const fresh = arrivals.filter(([symbol]) => !transactionState.historicalPrices[symbol]);
    if (fresh.length > 0) {
        // No await between reading the latest state and setting the merge, so
        // concurrent completions cannot remove one another's symbols.
        setHistoricalPrices({ ...transactionState.historicalPrices, ...Object.fromEntries(fresh) });
    }

    return transactionState.historicalPrices;
}

/**
 * Append the realtime balance point into a per-currency series map. Pure: the
 * caller owns the stored map. Only currencies already present are touched, so a
 * single-currency slice never gets fabricated neighbours.
 */
export function mergeRealtimeIntoPortfolioSeries(seriesMap, realtime) {
    if (!seriesMap || !realtime || !realtime.balance || realtime.balance <= 0) {
        return seriesMap;
    }
    const result = { ...seriesMap };
    const date = realtime.date;
    const usdBalance = realtime.balance;

    const mergePoint = (series, val) => {
        const last = series[series.length - 1];
        if (last && last.date === date) {
            last.value = val;
        } else {
            series.push({ date, value: val });
        }
    };

    if (result.USD) {
        mergePoint(result.USD, usdBalance);
    }
    if (realtime.fxRates) {
        // Bolt: Replaced Object.entries().forEach with standard for...of loop
        for (const [code, rate] of Object.entries(realtime.fxRates)) {
            if (code === 'USD' || !result[code]) {
                continue;
            }
            mergePoint(result[code], usdBalance * rate);
        }
    }
    return result;
}

/**
 * @param {string} [currency] Fetch only this currency's pre-computed slice.
 *   Omit to load the full per-currency map (historical behaviour).
 * @param {{ realtime?: boolean }} [options] Set realtime:false to skip the
 *   cross-origin realtime fetch (the terminal boot path merges it separately).
 */
export async function loadPortfolioSeries(currency, options = {}) {
    try {
        const [payload, realtime] = await Promise.all([
            currency ? loadBalanceSeriesPayload(currency) : loadBalanceSeriesMonolith(),
            options.realtime === false
                ? Promise.resolve(null)
                : fetchRealTimeData().catch((err) => {
                      logger.warn('Real-time data fetch failed:', err);
                      return null;
                  }),
        ]);

        if (!payload) {
            logger.warn('balance_series.json not found; portfolio balance line disabled');
            return [];
        }
        const normalizeSeries = (entries) =>
            (Array.isArray(entries) ? entries : [])
                .map((entry) => ({
                    date: typeof entry.date === 'string' ? entry.date : null,
                    value: Number(entry.value),
                }))
                .filter((entry) => typeof entry.date === 'string' && Number.isFinite(entry.value));

        let result = { USD: [] };

        if (Array.isArray(payload)) {
            result = { USD: normalizeSeries(payload) };
        } else if (payload && typeof payload === 'object') {
            result = {};
            // Bolt: Replaced Object.entries().forEach with standard for...of loop
            for (const [currency, entries] of Object.entries(payload)) {
                result[currency] = normalizeSeries(entries);
            }
        }

        return mergeRealtimeIntoPortfolioSeries(result, realtime);
    } catch (error) {
        logger.warn('Failed to load balance series:', error);
        return { USD: [] };
    }
}

/**
 * @param {string} [currency] Fetch only this currency's pre-computed slice.
 *   Omit to load the full per-currency map (historical behaviour).
 */
export async function loadContributionSeries(currency) {
    try {
        let payload = null;
        if (currency) {
            try {
                const slice = await fetch(
                    `../data/output/series/contribution_series-${currency}.json`
                );
                if (slice.ok) {
                    payload = { [currency]: await slice.json() };
                }
            } catch (error) {
                logger.warn(
                    'contribution series slice unavailable, falling back to monolith:',
                    error
                );
            }
        }
        if (!payload) {
            const response = await fetch('../data/output/contribution_series.json');
            if (!response.ok) {
                logger.warn('contribution_series.json not found; contribution chart disabled');
                return { USD: [] };
            }
            payload = await response.json();
        }
        const normalizeSeries = (entries) =>
            (Array.isArray(entries) ? entries : [])
                .map((entry) => ({
                    tradeDate: typeof entry.tradeDate === 'string' ? entry.tradeDate : null,
                    amount: Number(entry.amount),
                    orderType: typeof entry.orderType === 'string' ? entry.orderType : 'padding',
                    netAmount: Number(entry.netAmount || 0),
                }))
                .filter(
                    (entry) =>
                        typeof entry.tradeDate === 'string' &&
                        Number.isFinite(entry.amount) &&
                        Number.isFinite(entry.netAmount)
                );

        if (Array.isArray(payload)) {
            return { USD: normalizeSeries(payload) };
        }
        if (payload && typeof payload === 'object') {
            const result = {};
            // Bolt: Replaced Object.entries().forEach with standard for...of loop
            for (const [currency, entries] of Object.entries(payload)) {
                result[currency] = normalizeSeries(entries);
            }
            return result;
        }
        return { USD: [] };
    } catch (error) {
        logger.warn('Failed to load contribution series:', error);
        return { USD: [] };
    }
}

export function _parsePerformancePayload(payload) {
    if (!payload || typeof payload !== 'object') {
        return {};
    }
    const seriesMap = {};
    for (const [rawKey, points] of Object.entries(payload)) {
        if (!Array.isArray(points) || points.length === 0) {
            continue;
        }

        const normalizedPoints = [];
        for (let i = 0; i < points.length; i++) {
            const point = points[i];
            if (typeof point.date === 'string' && Number.isFinite(Number(point.value))) {
                normalizedPoints.push({
                    date: point.date,
                    value: Number(point.value),
                });
            }
        }

        if (normalizedPoints.length === 0) {
            continue;
        }

        const key = normalizeSeriesKey(rawKey, rawKey);
        seriesMap[key] = normalizedPoints;
    }
    return seriesMap;
}

export async function _estimateRealtimePerformance(seriesMap, realtime) {
    if (!realtime || !seriesMap['^LZ'] || seriesMap['^LZ'].length === 0) {
        return;
    }
    try {
        const balPayload = await loadBalanceSeriesPayload();
        const usdOpen = Array.isArray(balPayload)
            ? balPayload[balPayload.length - 1]
            : balPayload.USD
              ? balPayload.USD[balPayload.USD.length - 1]
              : null;

        if (usdOpen && usdOpen.value > 0) {
            const lastTwrrPoint = seriesMap['^LZ'][seriesMap['^LZ'].length - 1];
            const dailyReturn = realtime.balance / usdOpen.value; // e.g. 1.01

            // The series may already carry today's point from the batch job;
            // only append when the real-time date is new.
            if (lastTwrrPoint.date !== realtime.date) {
                const newTwrrValue = lastTwrrPoint.value * dailyReturn;
                seriesMap['^LZ'].push({
                    date: realtime.date,
                    value: newTwrrValue,
                });
            }
        }
    } catch (error) {
        logger.warn('Data loading failed:', error);
        // Ignore complexity if balance fetch fails
    }
}

export async function loadPerformanceSeries() {
    try {
        const [response, realtime] = await Promise.all([
            fetch('../data/output/performance_series.json'),
            fetchRealTimeData().catch((error) => {
                logger.warn('Data loading failed:', error);
                return null;
            }),
        ]);

        if (!response.ok) {
            logger.warn('performance_series.json not found; performance chart disabled');
            return {};
        }

        const payload = await response.json();
        const seriesMap = _parsePerformancePayload(payload);

        await _estimateRealtimePerformance(seriesMap, realtime);

        return seriesMap;
    } catch (error) {
        logger.warn('Failed to load performance series:', error);
        return {};
    }
}

let performanceSeriesPromise = null;

/**
 * Lazily fetch the performance series and store it. The performance chart and
 * the beta/drawdown/rolling/volatility charts all need it, so it is only pulled
 * on first use instead of competing with the chart-critical series at boot.
 */
export function ensurePerformanceSeries() {
    if (!performanceSeriesPromise) {
        performanceSeriesPromise = loadPerformanceSeries().then((seriesMap) => {
            setPerformanceSeries(seriesMap);
            return seriesMap;
        });
        trackPerformanceDataLoad(performanceSeriesPromise);
    }
    return performanceSeriesPromise;
}

export async function loadFxDailyRates() {
    try {
        const response = await fetch('../data/output/fx_daily_rates.json');
        if (!response.ok) {
            logger.warn('fx_daily_rates.json not found; currency conversion disabled');
            return null;
        }
        const payload = await response.json();
        if (!payload || typeof payload !== 'object' || !payload.rates) {
            return null;
        }
        // Clear FX cache when rates are reloaded
        clearFxRateCache();
        return payload;
    } catch (error) {
        logger.warn('Failed to load FX daily rates:', error);
        return null;
    }
}

function mergeRealtimeCompositionValues(composition, realtime, targetIndex) {
    // Pre-compute real-time map for O(1) lookups
    const rtMap = new Map();
    const rtLen = realtime.composition.length;
    for (let i = 0; i < rtLen; i++) {
        const rtItem = realtime.composition[i];
        rtMap.set(normalizeTicker(rtItem.ticker), rtItem.percent);
    }

    // For each ticker in historical composition, update/add point
    const compKeys = Object.keys(composition);
    const compLen = compKeys.length;
    for (let i = 0; i < compLen; i++) {
        const ticker = compKeys[i];
        if (!Array.isArray(composition[ticker])) {
            continue;
        }
        // Find real-time percent for this ticker
        const rtPercent = rtMap.has(ticker) ? rtMap.get(ticker) : 0;
        composition[ticker][targetIndex] = rtPercent;
    }

    // Add new tickers found in real-time but not history
    for (let i = 0; i < rtLen; i++) {
        const rtItem = realtime.composition[i];
        const normalizedTicker = normalizeTicker(rtItem.ticker);
        if (Math.abs(rtItem.percent) > 0.001) {
            // Only if significant
            if (!composition[normalizedTicker]) {
                // Backfill with 0s up to targetIndex
                composition[normalizedTicker] = new Array(targetIndex).fill(0);
                composition[normalizedTicker][targetIndex] = rtItem.percent;
            } else {
                // Ensure it has value at targetIndex (handled in loop above if key existed)
                // If key didn't exist in composition before loop, it enters this block.
                // If it partially existed but loop missed it? No, Object.keys covers existing.
                // So this block is strictly for NEW keys.
                composition[normalizedTicker][targetIndex] = rtItem.percent;
            }
        }
    }
}

function mergeRealtimeComposition(data, realtime) {
    // Append date
    if (!data.dates) {
        return;
    }
    const lastDate = data.dates[data.dates.length - 1];
    // Update if dates match (intraday) or append if new date
    if (!(lastDate === realtime.date || lastDate < realtime.date)) {
        return;
    }
    let targetIndex = data.dates.length;
    if (lastDate === realtime.date) {
        targetIndex = data.dates.length - 1;
    } else {
        data.dates.push(realtime.date);
    }

    // Update/Append total balance
    if (Array.isArray(data.total_values) && Number.isFinite(realtime.balance)) {
        data.total_values[targetIndex] = realtime.balance;
    }

    // Merge composition values
    const composition = data.composition || data.series; // Support flexibility
    if (composition) {
        mergeRealtimeCompositionValues(composition, realtime, targetIndex);
    }
}

/**
 * @param {{ realtime?: boolean }} [options] Set realtime:false for chart paths
 *   that must not wait on the cross-origin Worker chain.
 */
export async function loadCompositionSnapshotData(options = {}) {
    if (!compositionSnapshotPromise) {
        compositionSnapshotPromise = (async () => {
            try {
                const [response, realtime] = await Promise.all([
                    fetch('../data/output/figures/composition.json'),
                    options.realtime === false
                        ? Promise.resolve(null)
                        : fetchRealTimeData().catch((error) => {
                              logger.warn('Data loading failed:', error);
                              return null;
                          }),
                ]);

                if (!response.ok) {
                    logger.warn('figures/composition.json not found');
                    return null;
                }

                const data = await response.json();

                // Merge real-time composition
                if (realtime && realtime.composition && realtime.date) {
                    mergeRealtimeComposition(data, realtime);
                }

                return data;
            } catch (error) {
                logger.warn('Failed to load composition snapshot:', error);
                return null;
            }
        })();
    }
    return compositionSnapshotPromise;
}
