import { transactionState } from '../../state.js';
import { convertValueToCurrency } from '../../utils.js';
import { getSplitAdjustment } from '../../calculations.js';
import { parseLocalDate, createTimeInterpolator } from '../helpers.js';

const contributionSeriesCache = new WeakMap();
const filteredBalanceSeriesCache = new WeakMap();
const settledBalanceSeriesCache = new WeakMap();

// Format a Date as YYYY-MM-DD using LOCAL calendar components. Never use
// toISOString() for day keys derived from local-midnight dates: in UTC+
// timezones it lands on the previous calendar day, which misaligns the
// balance series against the contribution series (appreciation then spikes
// by the buy amount at every transaction).
function toLocalISODate(date) {
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}

export function getContributionSeriesForTransactions(
    transactions,
    { includeSyntheticStart = false, padToDate = null, currency = null } = {}
) {
    if (!Array.isArray(transactions) || transactions.length === 0) {
        return [];
    }
    const splitHistoryRef = transactionState.splitHistory;
    const cached = contributionSeriesCache.get(transactions);
    const targetCurrency = currency || transactionState.selectedCurrency || 'USD';
    if (
        cached &&
        cached.splitHistory === splitHistoryRef &&
        cached.includeSyntheticStart === includeSyntheticStart &&
        cached.padToDate === padToDate &&
        cached.currency === targetCurrency
    ) {
        return cached.series;
    }
    const series = buildContributionSeriesFromTransactions(transactions, {
        includeSyntheticStart,
        padToDate,
        currency: targetCurrency,
    });
    contributionSeriesCache.set(transactions, {
        splitHistory: splitHistoryRef,
        includeSyntheticStart,
        padToDate,
        currency: targetCurrency,
        series,
    });
    return series;
}

function _normalizeAndSortTransactions(transactions) {
    const normalizedTransactions = transactions.map((t) => {
        const d = parseLocalDate(t.tradeDate);
        const isoDate = d ? toLocalISODate(d) : (t.tradeDate || '').trim();
        return { ...t, tradeDate: isoDate };
    });

    return normalizedTransactions.sort(
        (a, b) =>
            (a.tradeDate < b.tradeDate ? -1 : a.tradeDate > b.tradeDate ? 1 : 0) ||
            (a.transactionId ?? 0) - (b.transactionId ?? 0)
    );
}

function _consolidateTransactionsByDate(sortedTransactions) {
    const dailyMap = new Map();
    for (let i = 0; i < sortedTransactions.length; i++) {
        const t = sortedTransactions[i];
        const dateStr = t.tradeDate;
        if (!dailyMap.has(dateStr)) {
            dailyMap.set(dateStr, {
                netAmount: 0,
                orderTypes: new Set(),
                buyVolume: 0,
                sellVolume: 0,
            });
        }
        const entry = dailyMap.get(dateStr);
        const amount = Number.parseFloat(t.netAmount) || 0;
        entry.netAmount += amount;
        entry.orderTypes.add(t.orderType);

        const type = String(t.orderType).toLowerCase();
        if (type === 'buy') {
            entry.buyVolume += Math.abs(amount);
        } else if (type === 'sell') {
            entry.sellVolume += Math.abs(amount);
        }
    }

    // Bolt: Replaced Array.from(dailyMap.keys()).sort() with explicit pre-allocated array and manual iteration to reduce GC overhead
    const uniqueDates = new Array(dailyMap.size);
    let dateIdx = 0;
    for (const dateStr of dailyMap.keys()) {
        uniqueDates[dateIdx++] = dateStr;
    }
    uniqueDates.sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));

    return { dailyMap, uniqueDates };
}

function _determineOrderType(entry) {
    let orderType = 'mixed';
    if (entry.orderTypes.size === 1) {
        orderType = String(entry.orderTypes.values().next().value).toLowerCase();
    } else if (entry.orderTypes.size > 0) {
        let allBuy = true;
        let allSell = true;
        for (const t of entry.orderTypes) {
            const lowerT = String(t).toLowerCase();
            if (lowerT !== 'buy') {allBuy = false;}
            if (lowerT !== 'sell') {allSell = false;}
            if (!allBuy && !allSell) {break;}
        }
        if (allBuy) {
            orderType = 'buy';
        } else if (allSell) {
            orderType = 'sell';
        }
    }
    return orderType;
}

function _insertPaddingIfNeeded(series, cumulativeAmount, prevDateStr, currentDateStr) {
    const prevDate = new Date(prevDateStr);
    const currentDate = new Date(currentDateStr);

    // eslint-disable-next-line no-restricted-syntax -- UTC-domain (see above)
    if (prevDate.toISOString().split('T')[0] !== currentDate.toISOString().split('T')[0]) {
        const intermediateDate = new Date(currentDate);
        intermediateDate.setUTCDate(intermediateDate.getUTCDate() - 1);

        // Only add padding if there is actually a gap > 1 day
        if (intermediateDate > prevDate) {
            series.push({
                // eslint-disable-next-line no-restricted-syntax -- UTC-domain (see above)
                tradeDate: intermediateDate.toISOString().split('T')[0],
                amount: cumulativeAmount,
                value: cumulativeAmount,
                orderType: 'padding',
                netAmount: 0,
            });
        }
    }
}

function _buildSeriesCore(dailyMap, uniqueDates) {
    const series = [];
    let cumulativeAmount = 0;

    for (let index = 0; index < uniqueDates.length; index++) {
        const dateStr = uniqueDates[index];
        const entry = dailyMap.get(dateStr);
        const netDelta = entry.netAmount;

        if (index > 0) {
            // UTC-domain: uniqueDates are normalized YYYY-MM-DD strings, so
            // new Date() parses them as UTC midnight and toISOString() round-trips.
            _insertPaddingIfNeeded(series, cumulativeAmount, uniqueDates[index - 1], dateStr);
        }

        cumulativeAmount += netDelta;

        series.push({
            tradeDate: dateStr,
            amount: cumulativeAmount,
            value: cumulativeAmount,
            orderType: _determineOrderType(entry),
            netAmount: netDelta,
            buyVolume: entry.buyVolume,
            sellVolume: entry.sellVolume,
        });
    }
    return series;
}

function _padSeriesToDate(series, padToDate) {
    const lastPoint = series[series.length - 1];
    if (!lastPoint) {
        return;
    }

    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const targetDateRaw = padToDate ? new Date(padToDate) : today;
    const targetDate = Number.isNaN(targetDateRaw.getTime()) ? today : targetDateRaw;
    targetDate.setHours(0, 0, 0, 0);
    const clampedTarget = targetDate > today ? today : targetDate;
    const lastTransactionDate = parseLocalDate(lastPoint.tradeDate);

    if (lastTransactionDate && clampedTarget > lastTransactionDate) {
        series.push({
            tradeDate: toLocalISODate(clampedTarget),
            amount: lastPoint.amount,
            value: lastPoint.amount,
            orderType: 'padding',
            netAmount: 0,
        });
    }
}

function _shouldAddSyntheticStart(firstActual, epsilon) {
    const firstValue = Number(firstActual?.amount) || 0;
    if (Math.abs(firstValue) <= epsilon) {
        return null;
    }

    const firstDate = new Date(firstActual?.tradeDate || firstActual?.date);
    if (Number.isNaN(firstDate.getTime())) {
        return null;
    }

    return firstDate;
}

function _addSyntheticStart(series) {
    if (series.length === 0) {
        return;
    }
    const epsilon = 1e-6;
    const firstActual =
        series.find((point) => (point.orderType || '').toLowerCase() !== 'padding') ||
        series[0];

    const firstDate = _shouldAddSyntheticStart(firstActual, epsilon);
    if (firstDate) {
        const syntheticDate = new Date(firstDate);
        syntheticDate.setUTCDate(syntheticDate.getUTCDate() - 1);
        // eslint-disable-next-line no-restricted-syntax -- UTC-domain: tradeDate is a normalized YYYY-MM-DD string, parsed as UTC midnight
        const syntheticDateStr = syntheticDate.toISOString().split('T')[0];
        const existing = series.find((point) => point.tradeDate === syntheticDateStr);
        if (!existing) {
            series.unshift({
                tradeDate: syntheticDateStr,
                amount: 0,
                value: 0,
                orderType: 'padding',
                netAmount: 0,
                synthetic: true,
            });
        }
    }
}

function _applyCurrencyConversion(series, currency) {
    const selectedCurrency = currency || transactionState.selectedCurrency || 'USD';
    if (selectedCurrency === 'USD') {
        return series;
    }

    let cumulative = 0;
    return series.map((point) => {
        const dateRef = point.tradeDate || point.date;
        const convertedNet = convertValueToCurrency(point.netAmount, dateRef, selectedCurrency);
        cumulative += convertedNet;
        return {
            ...point,
            netAmount: convertedNet,
            amount: cumulative,
            value: cumulative,
            buyVolume: point.buyVolume
                ? convertValueToCurrency(point.buyVolume, dateRef, selectedCurrency)
                : point.buyVolume,
            sellVolume: point.sellVolume
                ? convertValueToCurrency(point.sellVolume, dateRef, selectedCurrency)
                : point.sellVolume,
        };
    });
}

export function buildContributionSeriesFromTransactions(
    transactions,
    { includeSyntheticStart = false, padToDate = null, currency = null } = {}
) {
    if (!Array.isArray(transactions) || transactions.length === 0) {
        return [];
    }

    const sortedTransactions = _normalizeAndSortTransactions(transactions);
    const { dailyMap, uniqueDates } = _consolidateTransactionsByDate(sortedTransactions);
    const series = _buildSeriesCore(dailyMap, uniqueDates);

    _padSeriesToDate(series, padToDate);

    if (includeSyntheticStart) {
        _addSyntheticStart(series);
    }

    return _applyCurrencyConversion(series, currency);
}

function normalizeSymbolForPricing(symbol) {
    if (typeof symbol !== 'string') {
        return symbol;
    }
    return symbol.replace(/-/g, '').toUpperCase();
}

function getPriceFromHistoricalData(historicalPrices, symbol, dateStr) {
    if (!historicalPrices || typeof historicalPrices !== 'object') {
        return null;
    }
    const normalized = normalizeSymbolForPricing(symbol);
    const priceSeries =
        historicalPrices[normalized] ||
        historicalPrices[symbol] ||
        historicalPrices[symbol?.toUpperCase?.()] ||
        null;
    if (!priceSeries) {
        return null;
    }
    if (priceSeries[dateStr] !== undefined) {
        return priceSeries[dateStr];
    }
    const fallbackDate = new Date(dateStr);
    if (Number.isNaN(fallbackDate.getTime())) {
        return null;
    }
    for (let i = 0; i < 10; i += 1) {
        fallbackDate.setUTCDate(fallbackDate.getUTCDate() - 1);
        // eslint-disable-next-line no-restricted-syntax -- UTC-domain: dateStr is a YYYY-MM-DD string, parsed as UTC midnight
        const priorStr = fallbackDate.toISOString().split('T')[0];
        if (priceSeries[priorStr] !== undefined) {
            return priceSeries[priorStr];
        }
    }
    return null;
}

// The sparse ledger has one split-only price per held calendar day.
// A filter that leaves an unexplained short or an incomplete basket has no
// verifiable equity value after that date.
function settledValue(holdings, prices, splits, day) {
    let total = 0;
    for (const [symbol, quantity] of holdings) {
        const shares = quantity * getSplitAdjustment(splits, symbol, day);
        if (Math.abs(shares) <= 0.01) {
            continue;
        }
        const close = prices?.[symbol]?.[day];
        if (shares < 0 || !Number.isFinite(shares) || !Number.isFinite(close) || close <= 0) {
            return null;
        }
        total += shares * close;
    }
    return total;
}

export function buildFilteredBalanceSeries(
    transactions,
    historicalPrices,
    splitHistory,
    { settledOnly = false } = {}
) {
    if (!Array.isArray(transactions) || transactions.length === 0) {
        return [];
    }

    // Identity-based cache: same (transactions, historicalPrices, splitHistory)
    // objects return the same computed series.
    const cache = settledOnly ? settledBalanceSeriesCache : filteredBalanceSeriesCache;
    const cachedSeries = _getFromBalanceCache(cache, transactions, historicalPrices, splitHistory);
    if (cachedSeries) {
        return cachedSeries;
    }

    const tsCache = new Map();
    const getTs = (t) => {
        let ts = tsCache.get(t);
        if (ts === undefined) {
            ts = parseLocalDate(t.tradeDate)?.getTime() ?? NaN;
            tsCache.set(t, ts);
        }
        return ts;
    };
    const sortedTransactions = [...transactions].sort(
        (a, b) => getTs(a) - getTs(b) || (a.transactionId ?? 0) - (b.transactionId ?? 0)
    );

    const firstDate = parseLocalDate(sortedTransactions[0].tradeDate);
    const lastTransactionDate = parseLocalDate(
        sortedTransactions[sortedTransactions.length - 1].tradeDate
    );
    if (!firstDate || !lastTransactionDate) {
        return [];
    }

    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const lastDate = today > lastTransactionDate ? today : lastTransactionDate;

    const splitsByDate = _prepareSplitsByDate(
        splitHistory,
        parseLocalDate,
        toLocalISODate,
        normalizeSymbolForPricing
    );
    const transactionsByDate = _prepareTransactionsByDate(
        sortedTransactions,
        parseLocalDate,
        toLocalISODate
    );

    const holdings = new Map();
    const lastKnownPrices = new Map(); // Track last known price from transactions
    const series = [];
    const iterationStart = new Date(firstDate);
    iterationStart.setDate(iterationStart.getDate() - 1);

    const iterDate = new Date(iterationStart);

    while (iterDate <= lastDate) {
        const dateStr = toLocalISODate(iterDate);

        _processDailySplits(splitsByDate.get(dateStr), holdings, lastKnownPrices);
        _processDailyTransactions(
            transactionsByDate.get(dateStr) || [],
            holdings,
            lastKnownPrices,
            normalizeSymbolForPricing
        );

        const totalValue = settledOnly
            ? settledValue(holdings, historicalPrices, splitHistory, dateStr)
            : _calculateDailyValue(
                  holdings,
                  historicalPrices,
                  splitHistory,
                  dateStr,
                  lastKnownPrices,
                  getPriceFromHistoricalData,
                  getSplitAdjustment
              );
        if (totalValue === null) {
            if (series.length <= 1) {
                return [];
            }
            break;
        }

        series.push({ date: dateStr, value: totalValue });
        iterDate.setDate(iterDate.getDate() + 1);
    }

    _adjustSyntheticStartForBalance(series);

    _setInBalanceCache(cache, transactions, historicalPrices, splitHistory, series);

    return series;
}

export function applyDrawdownToSeries(data, valueKey, initialPeak = -Infinity) {
    if (!Array.isArray(data) || data.length === 0) {
        return [];
    }
    // Sort by date first
    const sorted = [...data].sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
    let runningPeak = initialPeak;
    const len = sorted.length;
    // Bolt: Use pre-allocated Array and a standard loop instead of .map() to avoid closure allocations and eliminate array growth overhead.
    const result = new Array(len);
    for (let i = 0; i < len; i++) {
        const p = sorted[i];
        const val = p[valueKey];
        if (val > runningPeak) {
            runningPeak = val;
        }
        result[i] = {
            ...p,
            [valueKey]: val - runningPeak, // <= 0
        };
    }
    return result;
}

/**
 * Compute the appreciation series (balance − contribution) at aligned timestamps.
 * For each balance data point, the contribution value is matched exactly or
 * linearly interpolated from the contribution series.
 *
 * @param {Array<{date: Date, value: number}>} balanceData
 * @param {Array<{date: Date, amount: number}>} contributionData
 * @returns {Array<{date: Date, value: number}>}
 */
export function computeAppreciationSeries(balanceData, contributionData) {
    if (
        !Array.isArray(balanceData) ||
        balanceData.length === 0 ||
        !Array.isArray(contributionData) ||
        contributionData.length === 0
    ) {
        return [];
    }

    // Build exact-match map
    const contribByTime = new Map();
    for (let i = 0; i < contributionData.length; i++) {
        const item = contributionData[i];
        contribByTime.set(item.date.getTime(), item.amount);
    }

    // Sort contribution timestamps for interpolation
    const contribPoints = new Array(contributionData.length);
    for (let i = 0; i < contributionData.length; i++) {
        const item = contributionData[i];
        contribPoints[i] = { time: item.date.getTime(), value: item.amount };
    }
    const interpolateContrib = createTimeInterpolator(contribPoints);

    const result = [];
    for (let i = 0; i < balanceData.length; i++) {
        const balItem = balanceData[i];
        const t = balItem.date.getTime();
        let contribValue = contribByTime.get(t);
        if (contribValue === undefined) {
            contribValue = interpolateContrib(t);
        }
        if (
            contribValue !== null &&
            Number.isFinite(balItem.value) &&
            Number.isFinite(contribValue)
        ) {
            result.push({
                date: balItem.date,
                value: balItem.value - contribValue,
            });
        }
    }

    return result;
}

export function _buildDividendMap(yieldData, filterTickers) {
    const dividendMap = new Map();
    for (let i = 0; i < yieldData.length; i++) {
        const item = yieldData[i];
        let dividend = 0;

        if (filterTickers && filterTickers.length > 0) {
            if (item.daily_dividends_by_ticker) {
                for (let j = 0; j < filterTickers.length; j++) {
                    const ticker = filterTickers[j];
                    if (item.daily_dividends_by_ticker[ticker]) {
                        dividend += item.daily_dividends_by_ticker[ticker];
                    }
                }
            }
        } else if (item.daily_dividend) {
            dividend = item.daily_dividend;
        }

        const dividendNum = Number(dividend) || 0;
        if (dividendNum !== 0) {
            dividendMap.set(item.date, dividendNum);
        }
    }
    return dividendMap;
}

export function _mergeDividendMapIntoSeries(contributionSeries, dividendMap, currency, convertValueToCurrency) {
    const merged = new Array(contributionSeries.length);
    const seriesMap = new Map();
    for (let i = 0; i < contributionSeries.length; i++) {
        merged[i] = { ...contributionSeries[i] };
        seriesMap.set(merged[i].tradeDate, i);
    }

    for (const [dateStr, dividend] of dividendMap.entries()) {
        const convertedDividend =
            currency && currency !== 'USD'
                ? convertValueToCurrency(dividend, dateStr, currency)
                : dividend;

        if (seriesMap.has(dateStr)) {
            const idx = seriesMap.get(dateStr);
            const volume = convertedDividend < 0 ? 'buyVolume' : 'sellVolume';
            merged[idx][volume] = (merged[idx][volume] || 0) + Math.abs(convertedDividend);
            merged[idx].netAmount = (merged[idx].netAmount || 0) - convertedDividend;
        } else {
            merged.push({
                tradeDate: dateStr,
                amount: 0,
                value: 0,
                orderType: convertedDividend < 0 ? 'buy' : 'sell',
                netAmount: -convertedDividend,
                buyVolume: Math.max(0, -convertedDividend),
                sellVolume: Math.max(0, convertedDividend),
            });
        }
    }

    merged.sort((a, b) => (a.tradeDate < b.tradeDate ? -1 : a.tradeDate > b.tradeDate ? 1 : 0));

    let cumulative = 0;
    for (let i = 0; i < merged.length; i++) {
        const point = merged[i];
        cumulative += point.netAmount;
        point.amount = cumulative;
        point.value = cumulative;
    }

    return merged;
}

/**
 * Merge daily dividend data into a contribution series.
 * Dividends reduce the cumulative contribution (cash returned to investor).
 *
 * @param {Array} contributionSeries - from buildContributionSeriesFromTransactions
 * @param {Array|null} yieldData - from yield_data.json [{date, daily_dividend, ...}]
 * @param {string} currency - target currency
 * @param {Array|null} filterTickers - optional array of ticker symbols to filter by
 * @param {Array} transactions - trades selected for this balance series
 * @returns {Array} merged series with net cash income subtracted
 */
export function mergeDividendsIntoContribution(
    contributionSeries,
    yieldData,
    currency,
    filterTickers = null,
    transactions = []
) {
    const dividendMap = _buildDividendMap(Array.isArray(yieldData) ? yieldData : [], filterTickers);
    for (const trade of transactions) {
        if (Number.isFinite(trade.internalCash) && trade.internalCash !== 0) {
            const date = parseLocalDate(trade.tradeDate);
            if (date) {
                const day = toLocalISODate(date);
                dividendMap.set(day, (dividendMap.get(day) || 0) + trade.internalCash);
            }
        }
    }
    if (dividendMap.size === 0) {
        return contributionSeries;
    }

    return _mergeDividendMapIntoSeries(
        contributionSeries,
        dividendMap,
        currency,
        convertValueToCurrency
    );
}

export function _getFromBalanceCache(filteredBalanceSeriesCache, transactions, historicalPrices, splitHistory) {
    if (historicalPrices && splitHistory) {
        const byPrices = filteredBalanceSeriesCache.get(transactions);
        if (byPrices) {
            const bySplits = byPrices.get(historicalPrices);
            if (bySplits) {
                const cached = bySplits.get(splitHistory);
                if (cached) {
                    return cached;
                }
            }
        }
    }
    return null;
}

export function _setInBalanceCache(filteredBalanceSeriesCache, transactions, historicalPrices, splitHistory, series) {
    if (historicalPrices && splitHistory) {
        if (!filteredBalanceSeriesCache.has(transactions)) {
            filteredBalanceSeriesCache.set(transactions, new WeakMap());
        }
        const byPrices = filteredBalanceSeriesCache.get(transactions);
        if (!byPrices.has(historicalPrices)) {
            byPrices.set(historicalPrices, new WeakMap());
        }
        byPrices.get(historicalPrices).set(splitHistory, series);
    }
}

export function _prepareSplitsByDate(splitHistory, parseLocalDate, toLocalISODate, normalizeSymbolForPricing) {
    const splitsByDate = new Map();
    const splitArr = Array.isArray(splitHistory) ? splitHistory : [];
    for (let i = 0; i < splitArr.length; i++) {
        const split = splitArr[i];
        if (!split || !split.splitDate || !split.symbol) {
            continue;
        }
        const splitDate = parseLocalDate(split.splitDate);
        if (!splitDate) {
            continue;
        }
        const dateKey = toLocalISODate(splitDate);
        const multiplier = Number(split.splitMultiplier) || Number(split.split_multiplier) || 1;
        const symbolKey = normalizeSymbolForPricing(split.symbol);
        if (!splitsByDate.has(dateKey)) {
            splitsByDate.set(dateKey, []);
        }
        splitsByDate.get(dateKey).push({ symbol: symbolKey, multiplier });
    }
    return splitsByDate;
}

export function _prepareTransactionsByDate(sortedTransactions, parseLocalDate, toLocalISODate) {
    const transactionsByDate = new Map();
    for (let i = 0; i < sortedTransactions.length; i++) {
        const txn = sortedTransactions[i];
        const txnDate = parseLocalDate(txn.tradeDate);
        if (!txnDate) {
            continue;
        }
        const dateStr = toLocalISODate(txnDate);
        if (!transactionsByDate.has(dateStr)) {
            transactionsByDate.set(dateStr, []);
        }
        transactionsByDate.get(dateStr).push(txn);
    }
    return transactionsByDate;
}

export function _processDailySplits(splitsToday, holdings, lastKnownPrices) {
    if (!splitsToday) {
        return;
    }
    for (let i = 0; i < splitsToday.length; i++) {
        const { symbol, multiplier } = splitsToday[i];
        if (!Number.isFinite(multiplier) || multiplier <= 0) {
            continue;
        }
        const currentQty = holdings.get(symbol);
        if (currentQty !== undefined) {
            holdings.set(symbol, currentQty * multiplier);
        }
        // Adjust last known price for split
        const lastPrice = lastKnownPrices.get(symbol);
        if (lastPrice !== undefined && multiplier > 0) {
            lastKnownPrices.set(symbol, lastPrice / multiplier);
        }
    }
}

export function _processDailyTransactions(todaysTransactions, holdings, lastKnownPrices, normalizeSymbolForPricing) {
    for (let i = 0; i < todaysTransactions.length; i++) {
        const txn = todaysTransactions[i];
        const normalizedSymbol = normalizeSymbolForPricing(txn.security);
        const quantity = parseFloat(txn.quantity) || 0;
        const txnPrice = parseFloat(txn.price);
        if (!Number.isFinite(quantity) || quantity === 0) {
            continue;
        }
        // Update last known price from this transaction
        if (Number.isFinite(txnPrice) && txnPrice > 0) {
            lastKnownPrices.set(normalizedSymbol, txnPrice);
        }
        const isBuy = String(txn.orderType).toLowerCase() === 'buy';
        const currentQty = holdings.get(normalizedSymbol) || 0;
        const updatedQty = currentQty + (isBuy ? quantity : -quantity);
        if (Math.abs(updatedQty) < 1e-8) {
            holdings.delete(normalizedSymbol);
        } else {
            holdings.set(normalizedSymbol, updatedQty);
        }
    }
}

export function _calculateDailyValue(holdings, historicalPrices, splitHistory, dateStr, lastKnownPrices, getPriceFromHistoricalData, getSplitAdjustment) {
    let totalValue = 0;
    for (const [symbol, qty] of holdings.entries()) {
        if (!Number.isFinite(qty) || Math.abs(qty) < 1e-8) {
            continue;
        }
        let price = getPriceFromHistoricalData(historicalPrices, symbol, dateStr);
        // Fallback to last known transaction price if historical price unavailable
        if (price === null) {
            price = lastKnownPrices.get(symbol) ?? null;
        }
        if (price === null) {
            continue;
        }
        const adjustment = getSplitAdjustment(splitHistory, symbol, dateStr);
        totalValue += qty * price * adjustment;
    }
    return totalValue;
}

export function _adjustSyntheticStartForBalance(series) {
    const epsilon = 1e-6;
    let keepSyntheticStart = false;
    for (let i = 0; i < series.length; i += 1) {
        const point = series[i];
        if (!point || !Number.isFinite(point.value)) {
            continue;
        }
        if (Math.abs(point.value) > epsilon) {
            if (i > 0 && Math.abs(series[i - 1]?.value || 0) <= epsilon) {
                keepSyntheticStart = true;
            }
            break;
        }
    }

    if (keepSyntheticStart && series.length > 0) {
        series[0].synthetic = true;
    } else if (series.length > 0 && Math.abs(series[0].value || 0) <= epsilon) {
        series.shift();
    }
}
