import { liveWealth, performanceLevel } from './performanceCurrency.js';
import { matchesLiveSession } from '@services/dataService.js';
import { liveFxRates } from '@utils/fxObservation.js';
import { nextSessionAfter } from './sessionReturns.js';
import { logger } from '@utils/logger.js';
import { fetchSeriesJson } from './seriesTransport.js';

let sectorsSnapshotPromise = null;
let geographySnapshotPromise = null;
let marketcapSnapshotPromise = null;
let compositionSnapshotPromise = null;

const optionalJsonPromises = new Map();

function fetchOptionalJson(url) {
    if (!optionalJsonPromises.has(url)) {
        const promise = fetch(url)
            .then((res) => (res && res.ok ? res.json() : null))
            .catch(() => null);
        optionalJsonPromises.set(url, promise);
    }
    return optionalJsonPromises.get(url);
}

function addWeightedBreakdown(totals, breakdown, value, normalizeKeyFn) {
    let sum = 0;
    const entries = Object.entries(breakdown);
    for (let i = 0; i < entries.length; i++) {
        const [k, v] = entries[i];
        if (!k.startsWith('_') && Number.isFinite(v) && v > 0) {
            sum += v;
        }
    }
    if (sum <= 0) {
        return false;
    }
    for (let i = 0; i < entries.length; i++) {
        const [rawKey, v] = entries[i];
        if (rawKey.startsWith('_') || !Number.isFinite(v) || v <= 0) {
            continue;
        }
        const key = normalizeKeyFn ? normalizeKeyFn(rawKey) : rawKey;
        totals[key] = (totals[key] || 0) + (value * v) / sum;
    }
    return true;
}

const SECTOR_ALIASES = {
    'Information Technology': 'Technology',
    'Health Care': 'Healthcare',
    Communication: 'Communication Services',
    'Basic Material': 'Basic Materials',
    'Financial Services': 'Financials',
};

function resolveTickerSector(ticker, tickerMetadata) {
    const meta = tickerMetadata?.[ticker] || {};
    let sector = meta.sector || meta.quoteType || 'Unknown';
    if (sector === 'ETF' || sector === 'MUTUALFUND') {
        sector = 'ETF';
    } else if (sector === 'EQUITY') {
        sector = 'Other Stocks';
    }
    return SECTOR_ALIASES[sector] || sector;
}

const COUNTRY_ALIASES = {
    usa: 'United States',
    us: 'United States',
    'united states': 'United States',
    'united states of america': 'United States',
    uk: 'United Kingdom',
    'united kingdom': 'United Kingdom',
    'great britain': 'United Kingdom',
    china: 'China',
    prc: 'China',
    'hong kong': 'Hong Kong',
    hongkong: 'Hong Kong',
    japan: 'Japan',
    germany: 'Germany',
    france: 'France',
    switzerland: 'Switzerland',
    canada: 'Canada',
    australia: 'Australia',
    india: 'India',
    'south korea': 'South Korea',
    korea: 'South Korea',
    taiwan: 'Taiwan',
    singapore: 'Singapore',
    netherlands: 'Netherlands',
    sweden: 'Sweden',
    denmark: 'Denmark',
    norway: 'Norway',
    finland: 'Finland',
    spain: 'Spain',
    italy: 'Italy',
    brazil: 'Brazil',
    mexico: 'Mexico',
    israel: 'Israel',
    ireland: 'Ireland',
    luxembourg: 'Luxembourg',
    'cayman islands': 'Cayman Islands',
    bermuda: 'Bermuda',
};

const SPECIAL_GEO_COUNTRIES = {
    PDD: 'China',
    BABA: 'China',
    JD: 'China',
    BIDU: 'China',
    NIO: 'China',
    XPEV: 'China',
    LI: 'China',
    BRKB: 'United States',
};

function normalizeCountryName(country) {
    if (!country || typeof country !== 'string') {
        return 'Other';
    }
    const trimmed = country.trim();
    return COUNTRY_ALIASES[trimmed.toLowerCase()] || trimmed;
}

function classifyMarketCap(capUsd) {
    const billions = capUsd / 1e9;
    if (billions >= 200) {
        return 'Mega Cap';
    }
    if (billions >= 10) {
        return 'Large Cap';
    }
    if (billions >= 2) {
        return 'Mid Cap';
    }
    if (billions >= 0.3) {
        return 'Small Cap';
    }
    return 'Cash/Other';
}

function _applyCategoryPercentagesToSeries(series, pctMap, targetIndex) {
    for (const cat of Object.keys(series)) {
        if (Array.isArray(series[cat])) {
            series[cat][targetIndex] = pctMap[cat] || 0;
        }
    }
    for (const [cat, pct] of Object.entries(pctMap)) {
        if (!series[cat] && pct > 0.001) {
            series[cat] = new Array(targetIndex).fill(0);
            series[cat][targetIndex] = pct;
        }
    }
}

function mergeRealtimeCategorySnapshot(data, realtime, categoryTotals) {
    if (!data?.dates?.length || !realtime?.date || !categoryTotals) {
        return false;
    }
    const lastDate = data.dates[data.dates.length - 1];
    if (!(lastDate === realtime.date || lastDate < realtime.date)) {
        return false;
    }
    const totalValue = Object.values(categoryTotals).reduce((acc, v) => acc + v, 0);
    if (!(totalValue > 0)) {
        return false;
    }
    const targetIndex = lastDate === realtime.date ? data.dates.length - 1 : data.dates.length;
    if (lastDate !== realtime.date) {
        data.dates.push(realtime.date);
    }
    if (Array.isArray(data.total_values) && Number.isFinite(realtime.balance)) {
        data.total_values[targetIndex] = realtime.balance;
    }
    const pctMap = {};
    for (const [cat, val] of Object.entries(categoryTotals)) {
        pctMap[cat] = (val / totalValue) * 100;
    }
    _applyCategoryPercentagesToSeries(data.series || {}, pctMap, targetIndex);
    return true;
}

async function mergeRealtimeSectors(data, realtime) {
    if (!Array.isArray(realtime?.composition)) {
        return false;
    }
    const [fundAllocs, tickerMeta] = await Promise.all([
        fetchOptionalJson('../data/fund_sector_allocations.json'),
        fetchOptionalJson('../data/ticker_metadata.json'),
    ]);
    if (!fundAllocs && !tickerMeta) {
        return false;
    }
    const totals = {};
    for (let i = 0; i < realtime.composition.length; i++) {
        const { ticker, value } = realtime.composition[i];
        if (!(value > 0)) {
            continue;
        }
        const t = normalizeTicker(ticker);
        const alloc = fundAllocs?.[t];
        if (alloc && addWeightedBreakdown(totals, alloc, value, (s) => SECTOR_ALIASES[s] || s)) {
            continue;
        }
        const sector = resolveTickerSector(t, tickerMeta);
        totals[sector] = (totals[sector] || 0) + value;
    }
    return mergeRealtimeCategorySnapshot(data, realtime, totals);
}

async function mergeRealtimeGeography(data, realtime) {
    if (!Array.isArray(realtime?.composition)) {
        return false;
    }
    const [fundAllocs, tickerMeta] = await Promise.all([
        fetchOptionalJson('../data/fund_country_allocations.json'),
        fetchOptionalJson('../data/ticker_metadata.json'),
    ]);
    if (!fundAllocs && !tickerMeta) {
        return false;
    }
    const totals = {};
    for (let i = 0; i < realtime.composition.length; i++) {
        const { ticker, value } = realtime.composition[i];
        if (!(value > 0)) {
            continue;
        }
        const t = normalizeTicker(ticker);
        const alloc = fundAllocs?.[t];
        if (alloc && addWeightedBreakdown(totals, alloc, value, normalizeCountryName)) {
            continue;
        }
        const rawCountry = SPECIAL_GEO_COUNTRIES[t] || tickerMeta?.[t]?.country || 'Other';
        const country = normalizeCountryName(rawCountry);
        totals[country] = (totals[country] || 0) + value;
    }
    return mergeRealtimeCategorySnapshot(data, realtime, totals);
}

async function mergeRealtimeMarketcap(data, realtime) {
    if (!Array.isArray(realtime?.composition)) {
        return false;
    }
    const [fundMc, stockMc] = await Promise.all([
        fetchOptionalJson('../data/fund_marketcap_breakdown.json'),
        fetchOptionalJson('../data/market_caps.json'),
    ]);
    if (!fundMc && !stockMc) {
        return false;
    }
    const totals = {};
    for (let i = 0; i < realtime.composition.length; i++) {
        const { ticker, value } = realtime.composition[i];
        if (!(value > 0)) {
            continue;
        }
        const t = normalizeTicker(ticker);
        if (t === 'OTHERS' || t === 'CASH' || t === 'NET_OTHER_ASSETS') {
            totals['Cash/Other'] = (totals['Cash/Other'] || 0) + value;
        } else if (fundMc?.[t] && addWeightedBreakdown(totals, fundMc[t], value, null)) {
            continue;
        } else if (Number.isFinite(stockMc?.[t])) {
            const cat = classifyMarketCap(stockMc[t]);
            totals[cat] = (totals[cat] || 0) + value;
        } else {
            totals['Large Cap'] = (totals['Large Cap'] || 0) + value;
        }
    }
    return mergeRealtimeCategorySnapshot(data, realtime, totals);
}

const sectorsRealtimeState = { realtimePromise: null, onUpdate: null };
const geographyRealtimeState = { realtimePromise: null, onUpdate: null };
const marketcapRealtimeState = { realtimePromise: null, onUpdate: null };

async function loadFigureSnapshotWithRealtime(
    url,
    label,
    promiseRef,
    setPromise,
    mergeFn,
    rtState,
    options = {}
) {
    let activePromise = promiseRef;
    if (!activePromise) {
        activePromise = (async () => {
            try {
                const response = await fetch(url);
                if (!response.ok) {
                    logger.warn(`${label} not found`);
                    return null;
                }
                return await response.json();
            } catch (error) {
                logger.warn(`Failed to load ${label}:`, error);
                return null;
            }
        })();
        setPromise(activePromise);
    }
    const data = await activePromise;
    if (!data) {
        return null;
    }
    if (options.realtime === false) {
        if (typeof options.onRealtimeUpdate === 'function') {
            scheduleRealtimeSnapshotMerge(data, mergeFn, options.onRealtimeUpdate, rtState);
        }
        return data;
    }
    await scheduleRealtimeSnapshotMerge(data, mergeFn, options.onRealtimeUpdate, rtState);
    return data;
}

export async function loadSectorsSnapshotData(options = {}) {
    return loadFigureSnapshotWithRealtime(
        '../data/output/figures/sectors.json',
        'sectors snapshot',
        sectorsSnapshotPromise,
        (p) => {
            sectorsSnapshotPromise = p;
        },
        mergeRealtimeSectors,
        sectorsRealtimeState,
        options
    );
}

export async function loadGeographySnapshotData(options = {}) {
    return loadFigureSnapshotWithRealtime(
        '../data/output/figures/geography.json',
        'geography snapshot',
        geographySnapshotPromise,
        (p) => {
            geographySnapshotPromise = p;
        },
        mergeRealtimeGeography,
        geographyRealtimeState,
        options
    );
}

export async function loadMarketcapSnapshotData(options = {}) {
    return loadFigureSnapshotWithRealtime(
        '../data/output/figures/marketcap.json',
        'market cap snapshot',
        marketcapSnapshotPromise,
        (p) => {
            marketcapSnapshotPromise = p;
        },
        mergeRealtimeMarketcap,
        marketcapRealtimeState,
        options
    );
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

function parseSplit(line, hasMultiplier) {
    const [ticker, splitDate, splitRatio, raw] = parseCSVLine(line).map((value) => value.trim());
    const symbol = normalizePriceSymbol(ticker);
    const [numerator, denominator, extra] = (splitRatio || '').split(':').map(Number);
    const splitMultiplier = numerator / denominator;
    const time = Date.parse(splitDate);
    const reported = hasMultiplier ? Number(raw) : splitMultiplier;
    if (
        !symbol ||
        !Number.isFinite(time) ||
        new Date(time).toISOString().slice(0, 10) !== splitDate ||
        !(numerator > 0 && denominator > 0) ||
        extra !== undefined ||
        !Number.isFinite(splitMultiplier) ||
        !(splitMultiplier > 0) ||
        !Number.isFinite(reported) ||
        Math.abs(reported / splitMultiplier - 1) > 1e-10
    ) {
        throw new Error(`Invalid split history for ${ticker}`);
    }
    return { symbol, splitDate, splitRatio, splitMultiplier };
}

function adjacentSplitDates(a, b) {
    const [earlier, later] = a < b ? [a, b] : [b, a];
    if (earlier < '2018-01-01') {
        return Date.parse(later) - Date.parse(earlier) <= 86400000;
    }
    return later <= nextSessionAfter(earlier);
}

export async function loadSplitHistory() {
    const response = await fetch('../data/split_history.csv');
    if (!response.ok) {
        throw new Error('Failed to load split history');
    }
    const [header, ...lines] = (await response.text()).trim().split('\n');
    const fields = parseCSVLine(header).map((name) => name.trim().replace(/ /g, '').toLowerCase());
    if (
        fields[0] !== 'symbol' ||
        fields[1] !== 'splitdate' ||
        !['splitratio', 'ratio'].includes(fields[2])
    ) {
        throw new Error('Invalid split history header');
    }
    const hasMultiplier = ['splitmultiplier', 'multiplier'].includes(fields[3]);
    const splits = [];
    const days = new Map();
    for (const line of lines) {
        const split = parseSplit(line, hasMultiplier);
        const key = split.symbol + '|' + split.splitMultiplier;
        const seen = days.get(key) ?? new Set();
        if (seen.has(split.splitDate)) {
            continue;
        }
        if ([...seen].some((day) => adjacentSplitDates(split.splitDate, day))) {
            throw new Error(`Ambiguous split dates for ${split.symbol}`);
        }
        seen.add(split.splitDate);
        days.set(key, seen);
        splits.push(split);
    }
    clearSplitAdjustmentCache();
    return splits;
}

export async function loadTransactionData() {
    const response = await fetch('../data/transactions.csv');
    if (!response.ok) {
        throw new Error('Failed to load transactions.csv');
    }
    const csvText = await response.text();
    return parseCSV(csvText);
}

import { fetchRealTimeData, fetchRealtimeBenchmarks } from './realtimeData.js';
import {
    transactionState,
    setFxRatesByCurrency,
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
            const body = await fetchSeriesJson(
                `../data/output/series/balance_series-${currency}.json`
            );
            if (body !== null) {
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

const PRICE_MANIFEST_URL = '../data/historical_prices/held/index.json';
const PRICE_MONOLITH_URL = '../data/checkpoints/holding_closes.json';
const PRICE_SHARD_FILENAME_REGEX = /^[0-9a-f]{64}\.json$/;

let priceManifestPromise = null;
let priceMonolithPromise = null;
const priceShardPromises = new Map();

function normalizePriceSymbol(security) {
    if (typeof security !== 'string') {
        return null;
    }
    const cleaned = security.toUpperCase().replace(/[\s-]+/g, '');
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
                    const response = await fetch(`../data/historical_prices/held/${entry.file}`, {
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

function ratesForSession(realtime) {
    return liveFxRates(
        {
            rates: realtime.fxRates,
            observations: realtime.fxObservations,
            last_updated: realtime.fxObservedAt,
        },
        realtime.date
    );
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

    for (const [code, rate] of Object.entries(ratesForSession(realtime))) {
        if (result[code]) {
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

        /** @type {Record<string, any[]>} */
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
                const slice = await fetchSeriesJson(
                    `../data/output/series/contribution_series-${currency}.json`
                );
                if (slice !== null) {
                    payload = { [currency]: slice };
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
            const value = performanceLevel(point?.value);
            if (typeof point?.date === 'string' && Number.isFinite(value)) {
                normalizedPoints.push({
                    date: point.date,
                    value,
                    ...(point.carried === true ? { carried: true } : {}),
                    ...(rawKey === '^LZ' && point.wealth
                        ? { wealth: point.wealth, closingFx: point.closingFx }
                        : {}),
                    ...(point.closingWeights ? { closingWeights: point.closingWeights } : {}),
                    ...(point.closingPrices ? { closingPrices: point.closingPrices } : {}),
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

function _findLastPointBefore(series, targetDate) {
    if (!Array.isArray(series) || series.length === 0) {
        return null;
    }
    for (let i = series.length - 1; i >= 0; i--) {
        if (series[i] && (!series[i].date || series[i].date < targetDate)) {
            return series[i];
        }
    }
    return null;
}

function livePositionMarks(realtime, base, opening, symbol) {
    const shares = Number(realtime.holdings?.[symbol]?.shares);
    const close = Number(base.closingPrices[symbol]);
    const live = Number(realtime.prices?.[symbol]);
    if (![shares, close, live].every((x) => Number.isFinite(x) && x > 0)) {
        return null;
    }
    const quote = realtime.quotes?.[symbol];
    const weight = base.closingWeights?.[symbol];
    if (
        !validBenchmarkQuote(quote) ||
        !matchesLiveSession(quote, realtime.date) ||
        quote.price !== live ||
        Math.abs(quote.prevClose - close) > 0.01 ||
        !Number.isFinite(weight) ||
        weight <= 0 ||
        Math.abs((shares * close) / opening.value - weight) > 1e-6
    ) {
        return null;
    }
    return { prior: shares * close, live: shares * quote.price };
}

// The live feed has quotes and current positions, but no verified intraday
// transaction ledger. Reprice only an unchanged basket after the last close.
function livePriceFactor(realtime, base, opening) {
    const symbols = Object.keys(base.closingPrices || {});
    if (!symbols.length || !opening || opening.date !== base.date || !(opening.value > 0)) {
        return null;
    }
    const held = Object.keys(realtime.holdings || {}).filter(
        (key) => Number(realtime.holdings[key]?.shares) > 0
    );
    if (held.length !== symbols.length) {
        return null;
    }
    let priorMark = 0;
    let liveMark = 0;
    for (const symbol of symbols) {
        const marks = livePositionMarks(realtime, base, opening, symbol);
        if (!marks) {
            return null;
        }
        priorMark += marks.prior;
        liveMark += marks.live;
    }
    // Holdings files round fractional shares. A material difference means
    // today's share basis or funding no longer reconciles to the last close.
    if (Math.abs(priorMark / opening.value - 1) > 1e-6 || !Number.isFinite(liveMark)) {
        return null;
    }
    return liveMark / priorMark;
}

export async function _estimateRealtimePerformance(seriesMap, realtime) {
    const series = seriesMap?.['^LZ'];
    const base = series?.[series.length - 1];
    if (
        !realtime?.date ||
        !base?.closingPrices ||
        base.provisional ||
        !(base.value > 0) ||
        nextSessionAfter(base.date) !== realtime.date
    ) {
        return;
    }
    try {
        const balPayload = await loadBalanceSeriesPayload();
        const usdSeries = Array.isArray(balPayload) ? balPayload : balPayload?.USD;
        const opening = _findLastPointBefore(usdSeries, realtime.date);
        // Use the same quote snapshot as the basket, even across a session rollover.
        const factor = livePriceFactor(realtime, base, opening);
        if (factor !== null && Number.isFinite(base.value * factor) && series.at(-1) === base) {
            series.push({
                date: realtime.date,
                value: base.value * factor,
                provisional: true,
                ...liveWealth(base, factor, ratesForSession(realtime)),
            });
        }
    } catch (error) {
        logger.warn('Data loading failed:', error);
    }
}

function validBenchmarkQuote(quote) {
    return (
        quote &&
        Number.isFinite(quote.price) &&
        quote.price > 0 &&
        Number.isFinite(quote.prevClose) &&
        quote.prevClose > 0 &&
        typeof quote.date === 'string' &&
        quote.date.length > 0
    );
}

function benchmarkLevel(symbol, series, lastPoint, quote) {
    if (!lastPoint || quote.date < lastPoint.date || !nextSessionAfter(quote.date)) {
        return null;
    }
    const basePoint = _findLastPointBefore(series, quote.date);
    const base = basePoint?.settledValue ?? (basePoint?.provisional ? null : basePoint?.value);
    if (!(base > 0) || basePoint.carried) {
        return null;
    }
    if (
        ['^GSPC', '^DJI', '^IXIC'].includes(symbol) &&
        ((lastPoint.date === quote.date && !lastPoint.provisional) ||
            nextSessionAfter(basePoint.date) !== quote.date)
    ) {
        return null;
    }
    const nextValue = base * (quote.price / quote.prevClose);
    if (!Number.isFinite(nextValue) || nextValue <= 0) {
        return null;
    }
    return nextValue;
}

/**
 * Merge live benchmark quotes into performance_series using each index's own
 * exchange-local quote date and regularMarketPreviousClose baseline so
 * multi-timezone indices (^HSI, ^N225, ^SSEC) never double-count or shift dates.
 * @param {Record<string, Array<{ date: string, value: number, provisional?: boolean, settledValue?: number }>>} seriesMap
 * @param {Record<string, { price: number, prevClose: number | null, date: string | null }> | null} benchmarkQuotes
 * @returns {boolean} True when any benchmark series was appended or updated.
 */
export function _mergeRealtimeBenchmarks(seriesMap, benchmarkQuotes) {
    if (!seriesMap || !benchmarkQuotes || typeof benchmarkQuotes !== 'object') {
        return false;
    }
    let updated = false;
    for (const [symbol, quote] of Object.entries(benchmarkQuotes)) {
        const series = seriesMap[symbol];
        if (
            symbol === '^LZ' ||
            !Array.isArray(series) ||
            !series.length ||
            !validBenchmarkQuote(quote)
        ) {
            continue;
        }
        const lastPoint = series[series.length - 1];
        const nextValue = benchmarkLevel(symbol, series, lastPoint, quote);
        if (nextValue === null) {
            continue;
        }
        if (lastPoint.date === quote.date) {
            if (lastPoint.value !== nextValue) {
                if (!lastPoint.provisional) {
                    lastPoint.settledValue ??= lastPoint.value;
                    lastPoint.provisional = true;
                }
                lastPoint.value = nextValue;
                updated = true;
            }
        } else {
            series.push({ date: quote.date, value: nextValue, provisional: true });
            updated = true;
        }
    }
    return updated;
}

export async function loadPerformanceSeries() {
    try {
        const payload = await fetchSeriesJson('../data/output/performance_series.json');

        if (payload === null) {
            logger.warn('performance_series.json not found; performance chart disabled');
            return {};
        }
        const seriesMap = _parsePerformancePayload(payload);

        // Merge today's estimated ^LZ point and live benchmark points in the
        // background so the initial performance chart renders immediately
        // without blocking on the Worker.
        const benchmarksPromise =
            typeof fetchRealtimeBenchmarks === 'function'
                ? fetchRealtimeBenchmarks().catch((error) => {
                      logger.warn('Benchmark quote fetch failed:', error);
                      return null;
                  })
                : Promise.resolve(null);
        performanceRealtimePromise = Promise.all([
            fetchRealTimeData().catch((error) => {
                logger.warn('Data loading failed:', error);
                return null;
            }),
            benchmarksPromise,
        ])
            .then(async ([realtime, benchmarkQuotes]) => {
                let updated = false;
                if (realtime) {
                    const beforeLen = Array.isArray(seriesMap['^LZ']) ? seriesMap['^LZ'].length : 0;
                    const beforeLast =
                        beforeLen > 0 ? seriesMap['^LZ'][beforeLen - 1]?.value : null;
                    await _estimateRealtimePerformance(seriesMap, realtime);
                    const afterLen = Array.isArray(seriesMap['^LZ']) ? seriesMap['^LZ'].length : 0;
                    const afterLast = afterLen > 0 ? seriesMap['^LZ'][afterLen - 1]?.value : null;
                    if (afterLen !== beforeLen || afterLast !== beforeLast) {
                        updated = true;
                    }
                }
                if (benchmarkQuotes && _mergeRealtimeBenchmarks(seriesMap, benchmarkQuotes)) {
                    updated = true;
                }
                if (updated && typeof document !== 'undefined') {
                    document.dispatchEvent(new CustomEvent('performanceRealtimeUpdated'));
                }
            })
            .catch(() => null);

        return seriesMap;
    } catch (error) {
        logger.warn('Failed to load performance series:', error);
        return {};
    }
}

let performanceSeriesPromise = null;
let performanceRealtimePromise = null;

/**
 * Resolves once the background realtime ^LZ and benchmark merge for
 * performance_series completes (no-op if not started yet).
 */
export async function whenPerformanceRealtimeReady() {
    if (performanceRealtimePromise) {
        await performanceRealtimePromise;
    }
}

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

/**
 * Merge today's realtime FX rates into fxRatesByCurrency (in-place on each currency map/sorted).
 * Clears the FX lookup cache and returns a new top-level map reference when any rate changes
 * so memoized derived series (getCachedSeriesData) recompute for non-USD currencies.
 * @param {Record<string, {map: Map<string, number>, sorted: Array<{date: string, ts: number}>}>} fxRatesByCurrency
 * @param {{date?: string, fxRates?: Record<string, number>, fxObservedAt?: string | null, fxObservations?: Record<string, {date?: string}>} | null} realtime
 */
export function mergeRealtimeIntoFxRates(fxRatesByCurrency, realtime) {
    if (!fxRatesByCurrency || !realtime || !realtime.fxRates || !realtime.date) {
        return fxRatesByCurrency;
    }
    const ts = Date.parse(realtime.date);
    if (!Number.isFinite(ts)) {
        return fxRatesByCurrency;
    }
    let mutated = false;
    for (const [code, rate] of Object.entries(ratesForSession(realtime))) {
        const entry = fxRatesByCurrency[code];
        if (!entry) {
            continue;
        }
        const lastSorted = entry.sorted[entry.sorted.length - 1];
        if (lastSorted && lastSorted.date > realtime.date) {
            continue;
        }
        const isNewDate = !entry.map.has(realtime.date);
        if (isNewDate) {
            entry.sorted.push({ date: realtime.date, ts });
        }
        if (isNewDate || entry.map.get(realtime.date) !== rate) {
            entry.map.set(realtime.date, rate);
            mutated = true;
        }
    }
    if (mutated) {
        clearFxRateCache();
        return { ...fxRatesByCurrency };
    }
    return fxRatesByCurrency;
}

export async function loadFxDailyRates() {
    try {
        const payload = await fetchSeriesJson('../data/output/fx_daily_rates.json');
        if (payload === null) {
            logger.warn('fx_daily_rates.json not found; currency conversion disabled');
            return null;
        }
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
    if (!data.dates || !realtime || !realtime.composition || !realtime.date) {
        return false;
    }
    const lastDate = data.dates[data.dates.length - 1];
    // Update if dates match (intraday) or append if new date
    if (!(lastDate === realtime.date || lastDate < realtime.date)) {
        return false;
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
    return true;
}

const compositionRealtimeState = { realtimePromise: null, onUpdate: null };

// A single snapshot backs all currency selections, including later switches.
function prepareSnapshotFx(realtime) {
    const rates = ratesForSession(realtime);
    const history = transactionState.fxRatesByCurrency;
    const required = ['CNY', 'JPY', 'KRW'];
    if (!required.every((code) => rates[code] > 0 && history[code]?.map && history[code]?.sorted)) {
        return false;
    }
    const merged = mergeRealtimeIntoFxRates(history, realtime);
    if (merged !== history) {
        setFxRatesByCurrency(merged);
    }
    return required.every((code) => merged[code].map.get(realtime.date) === rates[code]);
}

function scheduleRealtimeSnapshotMerge(data, mergeFn, onRealtimeUpdate, state) {
    if (!data) {
        return null;
    }
    if (typeof onRealtimeUpdate === 'function') {
        state.onUpdate = onRealtimeUpdate;
    }
    if (!state.realtimePromise) {
        state.realtimePromise = fetchRealTimeData()
            .then(async (realtime) => {
                if (!realtime || !prepareSnapshotFx(realtime)) {
                    // Retry on the next request after FX or the initial map load recovers.
                    state.realtimePromise = null;
                    return data;
                }
                if ((await mergeFn(data, realtime)) && typeof state.onUpdate === 'function') {
                    state.onUpdate(data);
                }
                return data;
            })
            .catch((error) => {
                logger.warn('Data loading failed:', error);
                return data;
            });
    }
    return state.realtimePromise;
}

/**
 * @param {{ realtime?: boolean, onRealtimeUpdate?: (data: any) => void }} [options]
 *   Set realtime:false with onRealtimeUpdate to render immediately and repaint
 *   once the background realtime merge completes.
 */
export async function loadCompositionSnapshotData(options = {}) {
    if (!compositionSnapshotPromise) {
        compositionSnapshotPromise = (async () => {
            try {
                const response = await fetch('../data/output/figures/composition.json');
                if (!response.ok) {
                    logger.warn('figures/composition.json not found');
                    return null;
                }
                return await response.json();
            } catch (error) {
                logger.warn('Failed to load composition snapshot:', error);
                return null;
            }
        })();
    }
    const data = await compositionSnapshotPromise;
    if (!data) {
        return null;
    }
    if (options.realtime === false) {
        if (typeof options.onRealtimeUpdate === 'function') {
            scheduleRealtimeSnapshotMerge(
                data,
                mergeRealtimeComposition,
                options.onRealtimeUpdate,
                compositionRealtimeState
            );
        }
        return data;
    }
    await scheduleRealtimeSnapshotMerge(
        data,
        mergeRealtimeComposition,
        options.onRealtimeUpdate,
        compositionRealtimeState
    );
    return data;
}
