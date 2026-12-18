import { getNumberFormatter } from '../../../utils/formatting.js';
import { transactionState } from '../../state.js';
import { getSplitAdjustment } from '../../calculations.js';
import { loadCompositionSnapshotData } from '../../dataLoader.js';
import {
    renderAsciiTable,
    formatDurationLabel,
    formatYearsValue,
    formatShareValueShort,
    formatPercent,
    formatTicker,
} from './formatting.js';
import { logger } from '@utils/logger.js';

const MS_IN_DAY = 24 * 60 * 60 * 1000;

function parseDateStrict(value) {
    if (!value) {
        return null;
    }
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
}

function normalizeTickerKey(ticker) {
    if (typeof ticker !== 'string') {
        return '';
    }
    return ticker.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
}

function computeWeightedMedian(entries, weightGetter, valueGetter) {
    const normalized = [];
    let totalWeight = 0;
    for (let i = 0; i < entries.length; i += 1) {
        const entry = entries[i];
        const weight = weightGetter(entry);
        const value = valueGetter(entry);
        if (Number.isFinite(weight) && weight > 0 && Number.isFinite(value)) {
            normalized.push({ weight, value });
            totalWeight += weight;
        }
    }

    if (totalWeight <= 0) {
        return null;
    }

    normalized.sort((a, b) => a.value - b.value);

    let cumulative = 0;
    for (let i = 0; i < normalized.length; i += 1) {
        cumulative += normalized[i].weight;
        if (cumulative >= totalWeight / 2) {
            return normalized[i].value;
        }
    }
    return normalized.length ? normalized[normalized.length - 1].value : null;
}

function isValidCompositionData(data) {
    return data && typeof data === 'object' && Array.isArray(data.dates) && data.dates.length > 0;
}

function hasValuesAtIndex(compositionSeries, index) {
    return Object.values(compositionSeries).some((values) => {
        const seriesValues = Array.isArray(values) ? values : [];
        const percent = Number(seriesValues[index] ?? 0);
        return Number.isFinite(percent) && percent > 0;
    });
}

function parseCompositionHoldings(compositionSeries, targetIndex) {
    const holdings = [];
    Object.entries(compositionSeries).forEach(([ticker, values]) => {
        const seriesValues = Array.isArray(values) ? values : [];
        const percent = Number(seriesValues[targetIndex] ?? 0);
        if (Number.isFinite(percent) && percent > 0) {
            holdings.push({
                ticker,
                percent,
                weight: percent / 100,
            });
        }
    });

    holdings.sort((a, b) => b.weight - a.weight);
    return holdings;
}

async function getLatestCompositionSnapshot() {
    const data = await loadCompositionSnapshotData();
    if (!isValidCompositionData(data)) {
        return null;
    }
    const compositionSeries = data.composition || data.series;
    if (!compositionSeries || typeof compositionSeries !== 'object') {
        return null;
    }

    let targetIndex = data.dates.length - 1;
    while (targetIndex >= 0 && !hasValuesAtIndex(compositionSeries, targetIndex)) {
        targetIndex -= 1;
    }

    if (targetIndex < 0) {
        return null;
    }

    const holdings = parseCompositionHoldings(compositionSeries, targetIndex);

    return {
        dateLabel: data.dates[targetIndex],
        holdings,
    };
}

/**
 * ETF internal HHI values loaded from data/etf_hhi.json.
 * Populated asynchronously when the module loads.
 */
let ETF_INTERNAL_HHI = {};

/**
 * Load ETF HHI data from JSON file.
 * This data is calculated from sector/country/marketcap allocations.
 */
async function loadETFHHIData() {
    if (Object.keys(ETF_INTERNAL_HHI).length > 0) {
        return ETF_INTERNAL_HHI; // Already loaded
    }

    try {
        const response = await fetch('../data/etf_hhi.json');
        if (!response.ok) {
            logger.warn('ETF HHI data not found, using fallback values');
            // Fallback to minimal set
            ETF_INTERNAL_HHI = {
                VT: 4019,
                VOO: 6488,
                QQQ: 7398,
                SPY: 1733,
                VTI: 4050,
            };
            return ETF_INTERNAL_HHI;
        }

        const data = await response.json();
        // Filter to just the numeric HHI values (exclude metadata keys)
        ETF_INTERNAL_HHI = Object.fromEntries(
            Object.entries(data).filter(
                ([key, value]) => !key.startsWith('_') && typeof value === 'number'
            )
        );

        return ETF_INTERNAL_HHI;
    } catch (error) {
        logger.warn('Failed to load ETF HHI data:', error);
        // Fallback to minimal set
        ETF_INTERNAL_HHI = {
            VT: 4019,
            VOO: 6488,
            QQQ: 7398,
            SPY: 1733,
            VTI: 4050,
        };
        return ETF_INTERNAL_HHI;
    }
}

/**
 * Calculate adjusted HHI contribution for a holding.
 * For ETFs, we adjust by their internal diversification.
 * For individual stocks, HHI contribution = weight².
 * For ETFs, HHI contribution = weight² × (ETF_HHI / 10000).
 */
function calculateAdjustedHhiContribution(ticker, normalizedWeight) {
    const etfHhi = ETF_INTERNAL_HHI[ticker];
    if (etfHhi) {
        // ETF: adjust by internal HHI
        return normalizedWeight * normalizedWeight * (etfHhi / 10000);
    }
    // Individual stock: full weight squared
    return normalizedWeight * normalizedWeight;
}

function parseLotTransaction(transaction, splitHistory) {
    const rawSymbol = typeof transaction.security === 'string' ? transaction.security : '';
    const normalizedTicker = normalizeTickerKey(rawSymbol);
    if (!rawSymbol || !normalizedTicker) {
        return null;
    }
    const tradeDate = parseDateStrict(transaction.tradeDate);
    if (!tradeDate) {
        return null;
    }
    const quantity = parseFloat(transaction.quantity);
    if (!Number.isFinite(quantity) || quantity <= 0) {
        return null;
    }
    const adjustment = getSplitAdjustment(splitHistory, rawSymbol, transaction.tradeDate);
    const adjustedQty = quantity * (Number.isFinite(adjustment) ? adjustment : 1);
    if (!Number.isFinite(adjustedQty) || adjustedQty <= 0) {
        return null;
    }
    return { normalizedTicker, tradeDate, adjustedQty };
}

function applyBuyToLots(normalizedTicker, adjustedQty, tradeDate, lotsState) {
    const { lotsByTicker, currentPeriodStart, currentPeriodShares } = lotsState;
    const lots = lotsByTicker.get(normalizedTicker) || [];
    lots.push({ qty: adjustedQty, date: tradeDate });
    lotsByTicker.set(normalizedTicker, lots);
    if (!currentPeriodStart.has(normalizedTicker)) {
        currentPeriodStart.set(normalizedTicker, tradeDate);
        currentPeriodShares.set(normalizedTicker, 0);
    }
    const periodTotal = currentPeriodShares.get(normalizedTicker) || 0;
    currentPeriodShares.set(normalizedTicker, periodTotal + adjustedQty);
}

function applySellToLots(normalizedTicker, adjustedQty, tradeDate, lotsState) {
    const { lotsByTicker, closedSales, currentPeriodStart, currentPeriodShares, closedPeriods } =
        lotsState;
    const lots = lotsByTicker.get(normalizedTicker) || [];
    let remaining = adjustedQty;
    while (remaining > 0 && lots.length > 0) {
        const lot = lots[0];
        const used = Math.min(remaining, lot.qty);
        const holdingDays =
            lot.date && tradeDate ? Math.max(0, (tradeDate - lot.date) / MS_IN_DAY) : null;
        if (Number.isFinite(holdingDays) && used > 0) {
            closedSales.push({
                ticker: normalizedTicker,
                qty: used,
                days: holdingDays,
                opened: lot.date,
                closed: tradeDate,
            });
        }
        lot.qty -= used;
        remaining -= used;
        if (lot.qty <= 1e-8) {
            lots.shift();
        }
    }
    if (lots.length > 0) {
        lotsByTicker.set(normalizedTicker, lots);
    } else {
        lotsByTicker.delete(normalizedTicker);
        const periodStart = currentPeriodStart.get(normalizedTicker);
        if (periodStart instanceof Date) {
            const totalShares = currentPeriodShares.get(normalizedTicker) || 0;
            closedPeriods.push({
                ticker: normalizedTicker,
                start: periodStart,
                end: tradeDate,
                shares: totalShares,
            });
        }
        currentPeriodStart.delete(normalizedTicker);
        currentPeriodShares.delete(normalizedTicker);
    }
}

function processLedgerTransaction(transaction, splitHistory, lotsState) {
    const parsed = parseLotTransaction(transaction, splitHistory);
    if (!parsed) {
        return;
    }
    const rawOrderType = typeof transaction.orderType === 'string' ? transaction.orderType : '';
    const normalizedOrderType = rawOrderType.toLowerCase();
    if (normalizedOrderType === 'buy') {
        applyBuyToLots(parsed.normalizedTicker, parsed.adjustedQty, parsed.tradeDate, lotsState);
    } else if (normalizedOrderType === 'sell') {
        applySellToLots(parsed.normalizedTicker, parsed.adjustedQty, parsed.tradeDate, lotsState);
    }
}

export function buildLotSnapshots() {
    const transactions = Array.isArray(transactionState.allTransactions)
        ? [...transactionState.allTransactions]
        : [];
    if (!transactions.length) {
        return {
            lotsByTicker: null,
            closedSales: [],
            currentPeriodStart: new Map(),
            closedPeriods: [],
        };
    }
    const rawTransactions = transactions;
    const splitHistory = Array.isArray(transactionState.splitHistory)
        ? transactionState.splitHistory
        : [];
    const sorted = rawTransactions.sort((a, b) => {
        const timeA = parseDateStrict(a.tradeDate)?.getTime() ?? 0;
        const timeB = parseDateStrict(b.tradeDate)?.getTime() ?? 0;
        if (timeA !== timeB) {
            return timeA - timeB;
        }
        const idA = Number(a.transactionId) || 0;
        const idB = Number(b.transactionId) || 0;
        return idA - idB;
    });

    const lotsByTicker = new Map();
    const closedSales = [];
    const currentPeriodStart = new Map();
    const currentPeriodShares = new Map();
    const closedPeriods = [];

    const lotsState = {
        lotsByTicker,
        closedSales,
        currentPeriodStart,
        currentPeriodShares,
        closedPeriods,
    };

    sorted.forEach((transaction) => {
        processLedgerTransaction(transaction, splitHistory, lotsState);
    });

    return {
        lotsByTicker,
        closedSales,
        currentPeriodStart,
        closedPeriods,
    };
}

function buildOpenDurationEntries(snapshot, normalizedLots, baselineDate) {
    return snapshot.holdings
        .map((holding) => {
            const normalizedTicker = normalizeTickerKey(holding.ticker);
            const lots = normalizedLots.get(normalizedTicker);
            if (!lots || lots.length === 0) {
                return null;
            }
            let totalQty = 0;
            for (let i = 0; i < lots.length; i++) {
                totalQty += lots[i].qty;
            }
            if (totalQty <= 0) {
                return null;
            }
            let ageDaysSum = 0;
            for (let i = 0; i < lots.length; i++) {
                const diffMs = Math.max(0, baselineDate - lots[i].date);
                ageDaysSum += lots[i].qty * (diffMs / MS_IN_DAY);
            }
            const avgAgeDays = ageDaysSum / totalQty;
            return {
                ticker: formatTicker(holding.ticker),
                weight: holding.weight,
                percent: holding.percent,
                avgAgeDays,
                openShares: totalQty,
            };
        })
        .filter(Boolean);
}

function calculateClosedDurationStats(closedSales, hasClosedData) {
    let totalClosedQty = 0;
    if (hasClosedData) {
        for (let i = 0; i < closedSales.length; i++) {
            totalClosedQty += Number(closedSales[i].qty) || 0;
        }
    }
    let closedDaysSum = 0;
    if (totalClosedQty > 0) {
        for (let i = 0; i < closedSales.length; i++) {
            closedDaysSum += (Number(closedSales[i].qty) || 0) * (Number(closedSales[i].days) || 0);
        }
    }
    const weightedClosedAvgDays = totalClosedQty > 0 ? closedDaysSum / totalClosedQty : null;
    return { totalClosedQty, weightedClosedAvgDays };
}

function calculateWeightedAvgDays(entries) {
    let totalWeight = 0;
    for (let i = 0; i < entries.length; i++) {
        totalWeight += entries[i].weight;
    }
    let weightedAvgDaysSum = 0;
    for (let i = 0; i < entries.length; i++) {
        weightedAvgDaysSum += entries[i].weight * entries[i].avgAgeDays;
    }
    return totalWeight > 0 ? weightedAvgDaysSum / totalWeight : null;
}

function calculateWeightedAvgAll(entries, totalClosedQty, weightedClosedAvgDays) {
    let totalOpenShareWeight = 0;
    for (let i = 0; i < entries.length; i++) {
        totalOpenShareWeight += entries[i].openShares;
    }
    let openShareWeightedSum = 0;
    for (let i = 0; i < entries.length; i++) {
        openShareWeightedSum += entries[i].openShares * entries[i].avgAgeDays;
    }
    const allDenominator = totalOpenShareWeight + totalClosedQty;
    return allDenominator > 0
        ? (openShareWeightedSum + (weightedClosedAvgDays || 0) * totalClosedQty) / allDenominator
        : null;
}

function buildDurationSummaryRows(snapshotDateLabel, entries, hasClosedData, closedStats) {
    const weightedAvgDays = calculateWeightedAvgDays(entries);
    const medianDays = computeWeightedMedian(
        entries,
        (entry) => entry.weight,
        (entry) => entry.avgAgeDays
    );

    const summaryRows = [['Snapshot Date', snapshotDateLabel || 'Latest']];
    if (entries.length) {
        summaryRows.push([
            'Weighted Avg Age (Open)',
            Number.isFinite(weightedAvgDays)
                ? `${getNumberFormatter(undefined, 0, 0).format(Math.round(weightedAvgDays))} days (${formatDurationLabel(weightedAvgDays)})`
                : 'N/A',
        ]);
        summaryRows.push([
            'Weighted Median Age (Open)',
            Number.isFinite(medianDays)
                ? `${getNumberFormatter(undefined, 0, 0).format(Math.round(medianDays))} days (${formatDurationLabel(medianDays)})`
                : 'N/A',
        ]);
    }

    const { totalClosedQty, weightedClosedAvgDays } = closedStats;
    if (Number.isFinite(weightedClosedAvgDays)) {
        summaryRows.push([
            'Weighted Avg Age (Closed)',
            `${getNumberFormatter(undefined, 0, 0).format(Math.round(weightedClosedAvgDays))} days (${formatDurationLabel(
                weightedClosedAvgDays
            )})`,
        ]);
    }

    const weightedAvgAll = calculateWeightedAvgAll(entries, totalClosedQty, weightedClosedAvgDays);
    if (Number.isFinite(weightedAvgAll)) {
        summaryRows.push([
            'Weighted Avg Age (All)',
            `${getNumberFormatter(undefined, 0, 0).format(Math.round(weightedAvgAll))} days (${formatDurationLabel(
                weightedAvgAll
            )})`,
        ]);
    }

    return summaryRows;
}

/**
 * Render `stats duration` (FIFO lot age: current open lots in Open, all sold lots in Closed).
 * @returns {Promise<string>}
 */
export async function getDurationStatsText() {
    const snapshot = await getLatestCompositionSnapshot();
    if (!snapshot) {
        return 'Composition snapshot unavailable. Run `plot composition` first to generate this data.';
    }

    const { lotsByTicker, closedSales } = buildLotSnapshots();
    const hasOpenData = lotsByTicker instanceof Map;
    const hasClosedData = Array.isArray(closedSales) && closedSales.length > 0;
    if (!hasOpenData && !hasClosedData) {
        return 'Transaction history not loaded yet, unable to compute holding durations.';
    }

    const normalizedLots = hasOpenData ? lotsByTicker : new Map();
    const baselineDate = parseDateStrict(snapshot.dateLabel) || new Date();

    const entries = buildOpenDurationEntries(snapshot, normalizedLots, baselineDate);
    const closedStats = calculateClosedDurationStats(closedSales, hasClosedData);
    const summaryRows = buildDurationSummaryRows(
        snapshot.dateLabel,
        entries,
        hasClosedData,
        closedStats
    );

    const summaryTable = renderAsciiTable({
        title: 'HOLDING DURATION',
        headers: [],
        rows: summaryRows,
        alignments: ['left', 'right'],
    });

    const detailRows = entries
        .slice()
        .sort((a, b) => b.weight - a.weight)
        .slice(0, Math.min(entries.length, 8))
        .map((entry) => [
            entry.ticker,
            `${entry.percent.toFixed(2)}%`,
            getNumberFormatter(undefined, 0, 0).format(Math.round(entry.avgAgeDays)),
            formatYearsValue(entry.avgAgeDays),
        ]);

    const detailTable = detailRows.length
        ? renderAsciiTable({
              title: 'WEIGHTED HOLDING AGES (TOP POSITIONS)',
              headers: ['Ticker', 'Weight', 'Avg Days', 'Avg Years'],
              rows: detailRows,
              alignments: ['left', 'right', 'right', 'right'],
          })
        : '';

    const note =
        'Method: FIFO lot ages (split-adjusted) derived from the transaction ledger, weighted by the latest portfolio composition.';

    let result = `
${summaryTable}`;
    if (detailTable) {
        result += `

${detailTable}`;
    }
    result += `

${note}`;
    return result;
}
function _hasLifespanData(currentPeriodStart, closedPeriods) {
    const hasOpenData = currentPeriodStart instanceof Map ? currentPeriodStart.size > 0 : false;
    const hasClosedData = Array.isArray(closedPeriods) && closedPeriods.length > 0;
    return { hasOpenData, hasClosedData };
}

function _buildClosedDaysByTicker(closedPeriods) {
    const closedDaysByTicker = new Map();
    if (!Array.isArray(closedPeriods)) {
        return closedDaysByTicker;
    }
    for (let i = 0; i < closedPeriods.length; i++) {
        const period = closedPeriods[i];
        if (!(period.start instanceof Date) || !(period.end instanceof Date)) {
            continue;
        }
        const key = normalizeTickerKey(period.ticker || '');
        if (!key) {
            continue;
        }
        const spanDays = Math.max(0, (period.end.getTime() - period.start.getTime()) / MS_IN_DAY);
        closedDaysByTicker.set(key, (closedDaysByTicker.get(key) || 0) + spanDays);
    }
    return closedDaysByTicker;
}

function _computeOpenEntry(
    holding,
    baselineDate,
    currentPeriodStart,
    lotsByTicker,
    closedDaysByTicker
) {
    const normalizedTicker = normalizeTickerKey(holding.ticker);
    const startDate = currentPeriodStart?.get(normalizedTicker);
    if (!(startDate instanceof Date)) {
        return null;
    }
    const lots = lotsByTicker?.get(normalizedTicker) || [];
    let openShares = 0;
    for (let i = 0; i < lots.length; i++) {
        openShares += lots[i].qty;
    }
    if (!Number.isFinite(openShares) || openShares <= 0) {
        return null;
    }
    const currentSpanDays = Math.max(0, (baselineDate.getTime() - startDate.getTime()) / MS_IN_DAY);
    const priorSpanDays = closedDaysByTicker?.get(normalizedTicker) || 0;
    const spanDays = currentSpanDays + priorSpanDays;
    return {
        ticker: formatTicker(holding.ticker),
        spanDays,
        openShares,
    };
}

function _buildLifespanOpenEntries(
    snapshot,
    baselineDate,
    currentPeriodStart,
    lotsByTicker,
    closedDaysByTicker
) {
    return snapshot.holdings
        .map((holding) =>
            _computeOpenEntry(
                holding,
                baselineDate,
                currentPeriodStart,
                lotsByTicker,
                closedDaysByTicker
            )
        )
        .filter(Boolean)
        .sort((a, b) => b.spanDays - a.spanDays);
}

function _buildLifespanOpenTable(openEntries) {
    const openRows = openEntries
        .slice(0, Math.min(openEntries.length, 8))
        .map((entry) => [
            entry.ticker,
            formatShareValueShort(entry.openShares),
            getNumberFormatter(undefined, 0, 0).format(Math.round(entry.spanDays)),
            formatYearsValue(entry.spanDays),
        ]);

    return openRows.length
        ? renderAsciiTable({
              title: 'POSITION LIFESPAN (OPEN TICKERS)',
              headers: ['Ticker', 'Open Shares', 'Span Days', 'Span Years'],
              rows: openRows,
              alignments: ['left', 'right', 'right', 'right'],
          })
        : '';
}

function _buildLifespanClosedEntries(closedPeriods, openTickerSet) {
    return (Array.isArray(closedPeriods) ? closedPeriods : [])
        .filter((period) => !openTickerSet.has(normalizeTickerKey(period.ticker || '')))
        .map((period) => ({
            ticker: formatTicker(period.ticker),
            shares: Number(period.shares) || 0,
            spanDays:
                period.start instanceof Date && period.end instanceof Date
                    ? Math.max(0, (period.end - period.start) / MS_IN_DAY)
                    : null,
        }))
        .filter((entry) => Number.isFinite(entry.spanDays) && entry.spanDays !== null)
        .sort((a, b) => b.spanDays - a.spanDays);
}

function _buildLifespanClosedTable(closedEntries) {
    const closedRows = closedEntries
        .slice(0, Math.min(closedEntries.length, 8))
        .map((entry) => [
            entry.ticker,
            formatShareValueShort(entry.shares),
            getNumberFormatter(undefined, 0, 0).format(Math.round(entry.spanDays)),
            formatYearsValue(entry.spanDays),
        ]);

    return closedRows.length
        ? renderAsciiTable({
              title: 'POSITION LIFESPAN (CLOSED TICKERS)',
              headers: ['Ticker', 'Closed Shares', 'Span Days', 'Span Years'],
              rows: closedRows,
              alignments: ['left', 'right', 'right', 'right'],
          })
        : '';
}

function _computeWeightedAverages(openEntries, closedEntries) {
    let openShareSum = 0;
    for (let i = 0; i < openEntries.length; i++) {
        openShareSum += openEntries[i].openShares;
    }
    let openWeightedSpanSum = 0;
    for (let i = 0; i < openEntries.length; i++) {
        openWeightedSpanSum += openEntries[i].spanDays * openEntries[i].openShares;
    }
    const weightedAvgOpen = openShareSum > 0 ? openWeightedSpanSum / openShareSum : null;
    let closedShareSum = 0;
    for (let i = 0; i < closedEntries.length; i++) {
        closedShareSum += closedEntries[i].shares;
    }
    let closedWeightedSpanSum = 0;
    for (let i = 0; i < closedEntries.length; i++) {
        closedWeightedSpanSum += closedEntries[i].spanDays * closedEntries[i].shares;
    }
    const weightedAvgClosed = closedShareSum > 0 ? closedWeightedSpanSum / closedShareSum : null;
    const combinedDenominator = openShareSum + closedShareSum;
    const weightedAvgAll =
        combinedDenominator > 0
            ? (openWeightedSpanSum + closedWeightedSpanSum) / combinedDenominator
            : null;

    return { weightedAvgOpen, weightedAvgClosed, weightedAvgAll };
}

function _buildLifespanSummaryRows(snapshot, openEntries, closedEntries) {
    const summaryRows = [['Snapshot Date', snapshot.dateLabel || 'Latest']];
    const { weightedAvgOpen, weightedAvgClosed, weightedAvgAll } = _computeWeightedAverages(
        openEntries,
        closedEntries
    );

    if (Number.isFinite(weightedAvgOpen)) {
        summaryRows.push([
            'Weighted Avg (Open)',
            `${getNumberFormatter(undefined, 0, 0).format(Math.round(weightedAvgOpen))} days (${formatDurationLabel(
                weightedAvgOpen
            )})`,
        ]);
    }
    if (Number.isFinite(weightedAvgClosed)) {
        summaryRows.push([
            'Weighted Avg (Closed)',
            `${getNumberFormatter(undefined, 0, 0).format(Math.round(weightedAvgClosed))} days (${formatDurationLabel(
                weightedAvgClosed
            )})`,
        ]);
    }
    if (Number.isFinite(weightedAvgAll)) {
        summaryRows.push([
            'Weighted Avg (All)',
            `${getNumberFormatter(undefined, 0, 0).format(Math.round(weightedAvgAll))} days (${formatDurationLabel(
                weightedAvgAll
            )})`,
        ]);
    }
    if (openEntries.length) {
        summaryRows.push([
            'Longest Open Position',
            `${openEntries[0].ticker} · ${getNumberFormatter(undefined, 0, 0).format(Math.round(openEntries[0].spanDays))} days`,
        ]);
    }
    if (closedEntries.length) {
        summaryRows.push([
            'Longest Closed Position',
            `${closedEntries[0].ticker} · ${getNumberFormatter(undefined, 0, 0).format(Math.round(closedEntries[0].spanDays))} days`,
        ]);
    }
    if (!openEntries.length && !closedEntries.length) {
        summaryRows.push(['Positions', 'No lifespan data available']);
    }

    return summaryRows;
}

/**
 * Render `stats lifespan` (cumulative ticker days held across periods, excluding unheld gaps).
 * @returns {Promise<string>}
 */
export async function getLifespanStatsText() {
    const snapshot = await getLatestCompositionSnapshot();
    if (!snapshot) {
        return 'Composition snapshot unavailable. Run `plot composition` first to generate this data.';
    }
    const { lotsByTicker, currentPeriodStart, closedPeriods } = buildLotSnapshots();
    const { hasOpenData, hasClosedData } = _hasLifespanData(currentPeriodStart, closedPeriods);
    if (!hasOpenData && !hasClosedData) {
        return 'Transaction history not loaded yet, unable to compute holding lifespans.';
    }

    const baselineDate = parseDateStrict(snapshot.dateLabel) || new Date();
    const closedDaysByTicker = _buildClosedDaysByTicker(closedPeriods);
    const openEntries = _buildLifespanOpenEntries(
        snapshot,
        baselineDate,
        currentPeriodStart,
        lotsByTicker,
        closedDaysByTicker
    );
    const openTable = _buildLifespanOpenTable(openEntries);

    const openTickerSet = new Set(
        snapshot.holdings.map((holding) => normalizeTickerKey(holding.ticker))
    );
    const closedEntries = _buildLifespanClosedEntries(closedPeriods, openTickerSet);
    const closedTable = _buildLifespanClosedTable(closedEntries);

    const summaryRows = _buildLifespanSummaryRows(snapshot, openEntries, closedEntries);

    const summaryTable = renderAsciiTable({
        title: 'HOLDING LIFESPAN',
        headers: [],
        rows: summaryRows,
        alignments: ['left', 'right'],
    });

    const sections = [`\n${summaryTable}`];
    if (openTable) {
        sections.push(openTable);
    }
    if (closedTable) {
        sections.push(closedTable);
    }

    const note =
        'Method: measures cumulative days held across all periods excluding unheld gaps (for open tickers) or completed holding periods (for closed tickers).';

    return sections.length > 1
        ? `${sections.join('\n\n')}\n\n${note}`
        : `${sections[0]}\n\n${note}`;
}

export async function getConcentrationText() {
    // Ensure ETF HHI data is loaded
    await loadETFHHIData();

    const snapshot = await getLatestCompositionSnapshot();
    if (!snapshot) {
        return 'Composition snapshot unavailable. Run `plot composition` first to generate this data.';
    }

    const holdings = snapshot.holdings.filter(
        (item) => Number.isFinite(item.weight) && item.weight > 0
    );
    if (holdings.length === 0) {
        return 'No positive weights in composition data.';
    }

    let totalWeight = 0;
    for (let i = 0; i < holdings.length; i++) {
        totalWeight += holdings[i].weight;
    }
    if (totalWeight <= 0) {
        return 'No positive weights in composition data.';
    }

    const normalized = holdings
        .map((item) => ({
            ...item,
            ticker: formatTicker(item.ticker),
            normalizedWeight: item.weight / totalWeight,
        }))
        .sort((a, b) => b.normalizedWeight - a.normalizedWeight);

    // Calculate adjusted HHI using ETF internal diversification
    let hhi = 0;
    for (let i = 0; i < normalized.length; i++) {
        hhi += calculateAdjustedHhiContribution(
            normalized[i].ticker,
            normalized[i].normalizedWeight
        );
    }
    const effectiveHoldings = hhi > 0 ? 1 / hhi : null;
    let top3Weight = 0;
    let top5Weight = 0;
    const len = Math.min(normalized.length, 5);
    for (let i = 0; i < len; i += 1) {
        if (i < 3) {
            top3Weight += normalized[i].normalizedWeight;
        }
        top5Weight += normalized[i].normalizedWeight;
    }
    const topHolding = normalized[0];

    const summaryRows = [
        ['Snapshot Date', snapshot.dateLabel || 'Latest'],
        [
            'Equivalent Holdings',
            Number.isFinite(effectiveHoldings) ? effectiveHoldings.toFixed(2) : 'N/A',
        ],
        ['HHI (0-1)', Number.isFinite(hhi) ? hhi.toFixed(3) : 'N/A'],
        [
            'Top Holding',
            topHolding
                ? `${topHolding.ticker} · ${formatPercent(topHolding.normalizedWeight)}`
                : 'N/A',
        ],
        ['Top 3 Weight', formatPercent(top3Weight)],
        ['Top 5 Weight', formatPercent(top5Weight)],
    ];

    const summaryTable = renderAsciiTable({
        title: 'PORTFOLIO CONCENTRATION',
        headers: [],
        rows: summaryRows,
        alignments: ['left', 'right'],
    });

    const detailRows = normalized.slice(0, Math.min(normalized.length, 10)).map((item) => {
        const adjustedContribution = calculateAdjustedHhiContribution(
            item.ticker,
            item.normalizedWeight
        );
        const etfHhi = ETF_INTERNAL_HHI[item.ticker];

        // For ETFs, mark with footnote
        if (etfHhi) {
            return [
                `${item.ticker}¹`,
                formatPercent(item.normalizedWeight),
                `${(adjustedContribution * 100).toFixed(2)}`,
            ];
        }

        return [
            item.ticker,
            formatPercent(item.normalizedWeight),
            `${(adjustedContribution * 100).toFixed(2)}`,
        ];
    });

    const detailTable = renderAsciiTable({
        title: 'HHI CONTRIBUTION (TOP 10)',
        headers: ['Ticker', 'Weight', 'Adj. w² (pts)'],
        rows: detailRows,
        alignments: ['left', 'right', 'right'],
    });

    // Build footnote with only ETFs in top 10
    const etfsInTop10 = normalized
        .slice(0, 10)
        .filter((item) => ETF_INTERNAL_HHI[item.ticker])
        .map((item) => `${item.ticker}=${ETF_INTERNAL_HHI[item.ticker]}`);

    const etfFootnote =
        etfsInTop10.length > 0
            ? `¹ ETF-adjusted: ${etfsInTop10.join(', ')}. Values reflect ETF's internal diversification.\n`
            : '';

    const note = [
        etfFootnote,
        'Method: HHI = Σ wᵢ² (with ETF adjustment). For ETFs: wᵢ² × (ETF_HHI/10000). Equivalent holdings = 1 / HHI.',
    ]
        .filter(Boolean)
        .join('\n');

    return `\n${summaryTable}\n\n${detailTable}\n\n${note}`;
}
