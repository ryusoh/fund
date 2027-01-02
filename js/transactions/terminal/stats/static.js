import { publishedPoints as settledPoints, sessionReturns } from '../../sessionReturns.js';
import { isTradingDay, toLocalIsoDate } from '../../../utils/date.js';
import { logger } from '../../../utils/logger.js';
import { transactionState } from '../../state.js';
import { ensurePerformanceSeries, whenPerformanceRealtimeReady } from '../../dataLoader.js';
import { renderAsciiTable } from './formatting.js';
import { wrapTerminalText } from '../textWrap.js';

function _parseIsoUtcMs(dateStr) {
    if (typeof dateStr !== 'string') {
        return NaN;
    }
    const parts = dateStr.split('-').map(Number);
    if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) {
        return NaN;
    }
    return Date.UTC(parts[0], parts[1] - 1, parts[2]);
}

function _orderSeriesNames(keys) {
    return [...keys].sort((a, b) => {
        if (a === '^LZ') {
            return -1;
        }
        if (b === '^LZ') {
            return 1;
        }
        return a.localeCompare(b);
    });
}

function _formatPercent(value) {
    if (!Number.isFinite(value)) {
        return 'N/A';
    }
    return `${(value * 100).toFixed(2)}%`;
}

async function _getLivePerformanceSeries() {
    try {
        let seriesMap = transactionState.performanceSeries;
        if (!seriesMap || !Array.isArray(seriesMap['^LZ']) || seriesMap['^LZ'].length < 2) {
            if (typeof ensurePerformanceSeries === 'function') {
                seriesMap = await ensurePerformanceSeries();
            }
        }
        if (typeof whenPerformanceRealtimeReady === 'function') {
            await whenPerformanceRealtimeReady();
        }
        const resolved = seriesMap || transactionState.performanceSeries;
        if (!resolved || !Array.isArray(resolved['^LZ']) || resolved['^LZ'].length < 2) {
            return null;
        }
        return resolved;
    } catch (error) {
        logger.warn('Live performance series unavailable for stats:', error);
        return null;
    }
}

function validCagrEndpoints(name, series) {
    if (series.length < 2 || !(series[0].value > 0)) {
        return false;
    }
    const last = series[series.length - 1];
    if (!(last.value > 0 || (name === '^LZ' && last.value === 0))) {
        return false;
    }
    if (!US_PRICE_INDICES.has(name)) {
        return true;
    }
    const cutoff = _usSessionOnOrBefore(last.date);
    const close = series.find((p) => p.date === cutoff);
    return Boolean(close && !close.carried && !series[0].carried && !last.carried);
}

export function buildCagrTextFromSeries(seriesMap) {
    const baseSeries = settledPoints(seriesMap?.['^LZ']);
    if (!Array.isArray(baseSeries) || baseSeries.length < 2) {
        return null;
    }
    const startDate = baseSeries[0].date;
    const endDate = baseSeries[baseSeries.length - 1].date;
    const years = (_parseIsoUtcMs(endDate) - _parseIsoUtcMs(startDate)) / 86_400_000 / 365.25;
    if (!Number.isFinite(years) || years <= 0) {
        return null;
    }

    const orderedNames = _orderSeriesNames(Object.keys(seriesMap));
    const otherRanges = [];
    const dataRows = orderedNames.map((name) => {
        const series = settledPoints(seriesMap[name]);
        if (!validCagrEndpoints(name, series)) {
            return [name, 'N/A', 'N/A'];
        }
        const first = series[0];
        const last = series[series.length - 1];
        const span = (_parseIsoUtcMs(last.date) - _parseIsoUtcMs(first.date)) / 86_400_000 / 365.25;
        if (first.date !== startDate || last.date !== endDate) {
            otherRanges.push(`${name} ${first.date} → ${last.date}`);
        }
        const gross = last.value / first.value;
        const cagr = span > 0 && gross >= 0 ? Math.pow(gross, 1 / span) - 1 : NaN;
        return [name, _formatPercent(gross - 1), _formatPercent(cagr)];
    });

    const dataTable = renderAsciiTable({
        title: `PERFORMANCE CAGR (${startDate} → ${endDate}, ${years.toFixed(2)}y)`,
        headers: ['Series', 'Total Return (%)', 'CAGR (%)'],
        rows: dataRows,
        alignments: ['left', 'right', 'right'],
    });
    return ['', dataTable, ...otherRanges, ''].join('\n');
}

const US_PRICE_INDICES = new Set(['^GSPC', '^IXIC', '^DJI']);

function _usSessionOnOrBefore(iso) {
    const date = new Date(`${iso}T12:00:00`);
    while (Number.isFinite(date.getTime()) && !isTradingDay(date)) {
        date.setDate(date.getDate() - 1);
    }
    return toLocalIsoDate(date);
}

function _annualReturnsForSeries(name, points) {
    if (!Array.isArray(points) || points.length < 2) {
        return {};
    }
    const valid = settledPoints(points)
        .filter(
            (p) =>
                typeof p.date === 'string' &&
                Number.isFinite(p.value) &&
                (p.value > 0 || (name === '^LZ' && p.value === 0))
        )
        .sort((a, b) => a.date.localeCompare(b.date));
    if (valid.length === 0) {
        return {};
    }

    const usIndex = US_PRICE_INDICES.has(name);
    const levels = new Map();
    const ends = new Map();
    for (const point of valid) {
        levels.set(point.date, usIndex && point.carried ? NaN : point.value);
        ends.set(point.date.slice(0, 4), point.date);
    }

    const lastYear = valid[valid.length - 1].date.slice(0, 4);
    const result = {};
    let base = levels.get(valid[0].date);
    for (const [year, last] of ends) {
        // A missing US closing session also invalidates its weekend padding.
        const cutoff = year < lastYear ? `${year}-12-31` : last;
        const value = levels.get(usIndex ? _usSessionOnOrBefore(cutoff) : last) ?? NaN;
        result[year] = base > 0 ? value / base - 1 : NaN;
        base = value;
    }
    return result;
}

export function buildAnnualReturnTextFromSeries(seriesMap) {
    if (!seriesMap || typeof seriesMap !== 'object') {
        return null;
    }
    const annualData = {};
    const yearSet = new Set();
    const orderedNames = _orderSeriesNames(Object.keys(seriesMap));
    for (const name of orderedNames) {
        const returns = _annualReturnsForSeries(name, seriesMap[name]);
        annualData[name] = returns;
        for (const year of Object.keys(returns)) {
            yearSet.add(year);
        }
    }
    const allYears = [...yearSet].sort();
    if (allYears.length === 0) {
        return null;
    }

    const rows = allYears.map((year) => [
        year,
        ...orderedNames.map((name) => _formatPercent(annualData[name]?.[year])),
    ]);
    const table = renderAsciiTable({
        title: 'ANNUAL RETURNS',
        headers: ['Year', ...orderedNames],
        rows,
        alignments: ['left', ...orderedNames.map(() => 'right')],
    });
    return `\n${table}\n`;
}

export async function getCagrText() {
    const liveSeries = await _getLivePerformanceSeries();
    const liveText = liveSeries ? buildCagrTextFromSeries(liveSeries) : null;
    if (liveText) {
        return liveText;
    }
    try {
        const response = await fetch('../data/output/cagr.txt');
        if (!response.ok) {
            return 'Error loading CAGR data.';
        }
        return await response.text();
    } catch (error) {
        logger.warn('Terminal stats processing failed:', error);
        return 'Error loading CAGR data.';
    }
}

export async function getAnnualReturnText() {
    const liveSeries = await _getLivePerformanceSeries();
    const liveText = liveSeries ? buildAnnualReturnTextFromSeries(liveSeries) : null;
    if (liveText) {
        return liveText;
    }
    try {
        const response = await fetch('../data/output/annual_returns.txt');
        if (!response.ok) {
            return 'Error loading annual returns.';
        }
        return await response.text();
    } catch (error) {
        logger.warn('Terminal stats processing failed:', error);
        return 'Error loading annual returns.';
    }
}

const DEFAULT_RISK_FREE_RATE = 0.04;
const TRADING_DAYS_PER_YEAR = 252;
const SQRT_TRADING_DAYS = Math.sqrt(TRADING_DAYS_PER_YEAR);
const SQRT_2 = Math.SQRT2;
const BENCHMARK_SERIES_KEY = 'SPY';
const MIN_EXCESS_STD = 1e-12;
let rfDailyRatesPromise = null;

function _erf(x) {
    const sign = x < 0 ? -1 : 1;
    const ax = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * ax);
    const y =
        1 -
        ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t +
            0.254829592) *
            t *
            Math.exp(-ax * ax);
    return sign * y;
}

function _normalCdf(z) {
    return 0.5 * (1 + _erf(z / SQRT_2));
}

function _parseRfCsv(text) {
    if (typeof text !== 'string' || !text.trim()) {
        return null;
    }
    const lines = text.trim().split(/\r?\n/);
    const byDate = new Map();
    for (let i = 1; i < lines.length; i += 1) {
        const parts = lines[i].split(',');
        if (parts.length < 2) {
            continue;
        }
        const date = parts[0].trim();
        const rate = Number(parts[1].trim());
        if (date && Number.isFinite(rate)) {
            byDate.set(date, rate);
        }
    }
    if (byDate.size === 0) {
        return null;
    }
    return [...byDate.entries()]
        .sort((a, b) => a[0].localeCompare(b[0]))
        .map(([date, rate]) => ({ date, rate }));
}

async function _loadRfDailyRates() {
    if (!rfDailyRatesPromise) {
        rfDailyRatesPromise = (async () => {
            try {
                const response = await fetch('../data/rf_daily_rates.csv');
                if (!response.ok) {
                    return null;
                }
                return _parseRfCsv(await response.text());
            } catch (error) {
                logger.warn('Failed to load rf_daily_rates.csv for live ratios:', error);
                return null;
            }
        })();
    }
    const result = await rfDailyRatesPromise;
    if (!result) {
        rfDailyRatesPromise = null;
    }
    return result;
}

function _resolveDailyRf(dates, rfEntries) {
    if (!Array.isArray(rfEntries) || rfEntries.length === 0) {
        return dates.map(() => DEFAULT_RISK_FREE_RATE / TRADING_DAYS_PER_YEAR);
    }
    let rfIdx = 0;
    let lastSeen = null;
    return dates.map((date) => {
        while (rfIdx < rfEntries.length && rfEntries[rfIdx].date < date) {
            lastSeen = rfEntries[rfIdx];
            rfIdx += 1;
        }
        const annual =
            lastSeen && _parseIsoUtcMs(date) - _parseIsoUtcMs(lastSeen.date) <= 7 * 86400000
                ? lastSeen.rate
                : DEFAULT_RISK_FREE_RATE;
        return annual / TRADING_DAYS_PER_YEAR;
    });
}

function _mean(vals) {
    let sum = 0;
    for (let i = 0; i < vals.length; i += 1) {
        sum += vals[i];
    }
    return sum / vals.length;
}

function _sampleStats(vals) {
    const n = vals.length;
    if (n < 2) {
        return null;
    }
    const mean = _mean(vals);
    let sumSq = 0;
    for (let i = 0; i < n; i += 1) {
        const d = vals[i] - mean;
        sumSq += d * d;
    }
    return { n, mean, sumSq, sampleVar: sumSq / (n - 1), popVar: sumSq / n };
}

function _computePsr(excessVals) {
    const stats = _sampleStats(excessVals);
    if (!stats || stats.sampleVar <= 0 || stats.popVar <= 0) {
        return null;
    }
    const sampleSd = Math.sqrt(stats.sampleVar);
    const popSd = Math.sqrt(stats.popVar);
    if (sampleSd <= MIN_EXCESS_STD || popSd <= MIN_EXCESS_STD) {
        return null;
    }
    const srPeriod = stats.mean / sampleSd;
    let skewSum = 0;
    let kurtSum = 0;
    for (let i = 0; i < stats.n; i += 1) {
        const z = (excessVals[i] - stats.mean) / popSd;
        const z2 = z * z;
        skewSum += z2 * z;
        kurtSum += z2 * z2;
    }
    const skew = skewSum / stats.n;
    const kurt = kurtSum / stats.n;
    const varTerm = Math.max(1 - skew * srPeriod + ((kurt - 1) / 4) * srPeriod * srPeriod, 1e-12);
    const zScore = (srPeriod * Math.sqrt(stats.n - 1)) / Math.sqrt(varTerm);
    return Math.min(1, Math.max(0, _normalCdf(zScore)));
}

function _computeRelativeMetrics(returns, benchReturns, rfEntries) {
    if (!Array.isArray(benchReturns) || benchReturns.length < 2) {
        return { beta: null, alpha: null, infoRatio: null };
    }
    const benchByDate = new Map(benchReturns.map((r) => [r.date, r.value]));
    const alignedDates = [];
    const portVals = [];
    const benchVals = [];
    for (let i = 0; i < returns.length; i += 1) {
        const item = returns[i];
        if (benchByDate.has(item.date)) {
            alignedDates.push(item.date);
            portVals.push(item.value);
            benchVals.push(benchByDate.get(item.date));
        }
    }
    if (alignedDates.length < 2) {
        return { beta: null, alpha: null, infoRatio: null };
    }
    const rfDaily = _resolveDailyRf(alignedDates, rfEntries);
    const portExcess = portVals.map((v, i) => v - rfDaily[i]);
    const benchExcess = benchVals.map((v, i) => v - rfDaily[i]);
    const portStats = _sampleStats(portExcess);
    const benchStats = _sampleStats(benchExcess);
    let covSum = 0;
    for (let i = 0; i < alignedDates.length; i += 1) {
        covSum += (portExcess[i] - portStats.mean) * (benchExcess[i] - benchStats.mean);
    }
    const cov = covSum / (alignedDates.length - 1);
    // For [1, market], det(X.T @ X / n) is the population variance.
    const trace = 1 + benchStats.mean ** 2 + benchStats.popVar;
    const beta =
        benchStats.popVar > 2 * Number.EPSILON * trace ** 2 ? cov / benchStats.sampleVar : null;
    const alpha =
        beta !== null
            ? portStats.mean * TRADING_DAYS_PER_YEAR -
              beta * benchStats.mean * TRADING_DAYS_PER_YEAR
            : null;
    const active = portVals.map((v, i) => v - benchVals[i]);
    const activeStats = _sampleStats(active);
    const trackingError = Math.sqrt(activeStats.sampleVar) * SQRT_TRADING_DAYS;
    const infoRatio =
        trackingError > 1e-12 ? (activeStats.mean * TRADING_DAYS_PER_YEAR) / trackingError : null;
    return { beta, alpha, infoRatio };
}

function _computeSeriesRatios(returns, benchReturns, rfEntries) {
    const dates = returns.map((r) => r.date);
    const rfDaily = _resolveDailyRf(dates, rfEntries);
    const excessDaily = returns.map((r, i) => r.value - rfDaily[i]);
    const excessStats = _sampleStats(excessDaily);
    const excessReturn = excessStats.mean * TRADING_DAYS_PER_YEAR;
    const excessStd = Math.sqrt(excessStats.sampleVar);
    const sharpe =
        excessStd > MIN_EXCESS_STD ? excessReturn / (excessStd * SQRT_TRADING_DAYS) : null;

    let downsideSq = 0;
    for (let i = 0; i < excessDaily.length; i += 1) {
        const neg = Math.min(excessDaily[i], 0);
        downsideSq += neg * neg;
    }
    const downsideDev = Math.sqrt(downsideSq / excessDaily.length);
    const sortino = downsideDev > 0 ? excessReturn / (downsideDev * SQRT_TRADING_DAYS) : null;
    const psr = _computePsr(excessDaily);
    const { beta, alpha, infoRatio } = _computeRelativeMetrics(returns, benchReturns, rfEntries);
    return { sharpe, sortino, psr, beta, alpha, infoRatio };
}

function _fmtRatio(value, formatFn) {
    return value !== null && Number.isFinite(value) ? formatFn(value) : 'N/A';
}

function _fmtSignedPercent(value) {
    const pct = value * 100;
    return `${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%`;
}

function matchesPortfolio(comparison, benchmarkKey, portfolio) {
    if (!Array.isArray(portfolio)) {
        return false;
    }
    const settled = settledPoints(portfolio);
    const last = settled[settled.length - 1];
    return (
        comparison?.status === 'ok' &&
        comparison.primary === benchmarkKey &&
        Array.isArray(comparison.notes) &&
        last?.date === comparison.portfolioAsOf &&
        last?.value === comparison.portfolioLevel &&
        settled.some(
            (point) => point.date === comparison.end && point.value === comparison.endLevel
        )
    );
}

function matchedMetrics(row) {
    return {
        beta: row?.beta ?? null,
        alpha: row?.alpha ?? null,
        infoRatio: row?.info_ratio ?? null,
    };
}

export function buildRatioTextFromSeries(
    seriesMap,
    rfEntries = null,
    benchmarkKey = BENCHMARK_SERIES_KEY,
    comparison = null
) {
    if (!seriesMap || typeof seriesMap !== 'object') {
        return null;
    }
    const returnsBySeries = {};
    for (const [name, points] of Object.entries(seriesMap)) {
        returnsBySeries[name] = sessionReturns(points, undefined, name === '^LZ');
    }
    const benchReturns =
        benchmarkKey === BENCHMARK_SERIES_KEY ? null : returnsBySeries[benchmarkKey];
    const matched = matchesPortfolio(comparison, benchmarkKey, seriesMap['^LZ']);
    const orderedNames = _orderSeriesNames(Object.keys(returnsBySeries));
    const rows = [];
    for (const name of orderedNames) {
        const returns = returnsBySeries[name];
        if (returns.length < 2) {
            continue;
        }
        const m = _computeSeriesRatios(returns, benchReturns, rfEntries);
        if (matched) {
            Object.assign(m, matchedMetrics(comparison.relative?.[name]));
        }
        rows.push([
            name,
            _fmtRatio(m.sharpe, (v) => v.toFixed(3)),
            _fmtRatio(m.sortino, (v) => v.toFixed(3)),
            _fmtRatio(m.psr, (v) => `${(v * 100).toFixed(1)}%`),
            _fmtRatio(m.beta, (v) => v.toFixed(2)),
            _fmtRatio(m.alpha, _fmtSignedPercent),
            _fmtRatio(m.infoRatio, (v) => v.toFixed(3)),
        ]);
    }
    if (rows.length === 0) {
        return null;
    }
    const table = renderAsciiTable({
        title: 'RISK RATIOS',
        headers: ['Series', 'Sharpe', 'Sortino', 'PSR(>0)', 'Beta', 'Alpha', 'Info Ratio'],
        rows,
        alignments: ['left', 'right', 'right', 'right', 'right', 'right', 'right'],
    });
    const rfNote =
        Array.isArray(rfEntries) && rfEntries.length > 0
            ? `historical ^IRX risk-free rate, prior 7 days or 4% fallback (avg ${(_mean(rfEntries.map((r) => r.rate)) * 100).toFixed(2)}%, latest ${(rfEntries[rfEntries.length - 1].rate * 100).toFixed(2)}%)`
            : `${(DEFAULT_RISK_FREE_RATE * 100).toFixed(1)}% risk-free rate`;
    const indent = '  ';
    const notes = [
        `${indent}Note: US equity sessions, ${rfNote}, ${benchmarkKey} benchmark.`,
        `${indent}Historical returns estimate equity performance with gross distributions,`,
        `${indent}inferred funding and incomplete fees. Verify archive units before attribution.`,
        `${indent}Beta, alpha and information ratio use paired closes against ${benchmarkKey}.`,
        '',
        `${indent}- Sharpe: (Return - Risk-Free) / Volatility (Std. Dev. of daily excess returns)`,
        `${indent}- Sortino: (Return - Risk-Free) / Full-Sample Downside Semi-Deviation vs. r_f(t)/252`,
        `${indent}- PSR(>0): Probabilistic Sharpe Ratio vs. zero, adjusted for skew, kurtosis & N`,
        `${indent}  PSR assumes independent observations and omits strategy selection.`,
        `${indent}- Beta & Alpha: CAPM slope and annualized excess alpha vs. ${benchmarkKey}`,
        `${indent}- Info Ratio: Annualized active return vs. ${benchmarkKey} / Tracking Error`,
    ];
    if (matched) {
        notes.push('', ...comparison.notes);
    } else if (!benchReturns) {
        notes.push('', 'Matched SPY returns unavailable. Relative statistics withheld.');
    }
    return `\n${table}\n\n${wrapTerminalText(notes.join('\n'))}\n`;
}

async function loadMatchedComparison() {
    try {
        const response = await fetch('../data/output/capm.json');
        return response.ok ? await response.json() : null;
    } catch (error) {
        logger.warn('Unable to load matched CAPM estimates', error);
        return null;
    }
}

export async function getRatioText() {
    const liveSeries = await _getLivePerformanceSeries();
    if (liveSeries) {
        const [rfEntries, comparison] = await Promise.all([
            _loadRfDailyRates(),
            loadMatchedComparison(),
        ]);
        const liveText = buildRatioTextFromSeries(
            liveSeries,
            rfEntries,
            BENCHMARK_SERIES_KEY,
            comparison
        );
        if (liveText) {
            return liveText;
        }
    }
    try {
        const response = await fetch('../data/output/ratios.txt');
        if (!response.ok) {
            return 'Error loading Sharpe and Sortino ratios.';
        }
        return await response.text();
    } catch (error) {
        logger.warn('Terminal stats processing failed:', error);
        return 'Error loading Sharpe and Sortino ratios.';
    }
}
