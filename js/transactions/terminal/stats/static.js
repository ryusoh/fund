import { logger } from '../../../utils/logger.js';
import { transactionState } from '../../state.js';
import { ensurePerformanceSeries, whenPerformanceRealtimeReady } from '../../dataLoader.js';
import { renderAsciiTable } from './formatting.js';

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

export function buildCagrTextFromSeries(seriesMap) {
    const baseSeries = seriesMap?.['^LZ'];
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
    const dataRows = orderedNames.map((name) => {
        const series = seriesMap[name];
        const hasRange = Array.isArray(series) && series.length > 1 && series[0].value > 0;
        const totalReturn = hasRange ? series[series.length - 1].value / series[0].value - 1 : NaN;
        const cagr =
            hasRange && series[series.length - 1].value > 0
                ? Math.pow(series[series.length - 1].value / series[0].value, 1 / years) - 1
                : NaN;
        return [name, _formatPercent(totalReturn), _formatPercent(cagr)];
    });

    const dataTable = renderAsciiTable({
        title: `PERFORMANCE CAGR (${startDate} → ${endDate}, ${years.toFixed(2)}y)`,
        headers: ['Series', 'Total Return (%)', 'CAGR (%)'],
        rows: dataRows,
        alignments: ['left', 'right', 'right'],
    });
    return `\n${dataTable}\n`;
}

function _annualReturnsForSeries(points) {
    if (!Array.isArray(points) || points.length < 2) {
        return {};
    }
    const valid = points
        .filter((p) => p && typeof p.date === 'string' && Number.isFinite(p.value) && p.value > 0)
        .sort((a, b) => a.date.localeCompare(b.date));
    if (valid.length === 0) {
        return {};
    }

    const firstByYear = new Map();
    const lastByYear = new Map();
    for (let i = 0; i < valid.length; i += 1) {
        const year = valid[i].date.slice(0, 4);
        if (!firstByYear.has(year)) {
            firstByYear.set(year, valid[i].value);
        }
        lastByYear.set(year, valid[i].value);
    }

    const years = [...lastByYear.keys()].sort();
    const result = {};
    let prevValue = null;
    for (let i = 0; i < years.length; i += 1) {
        const year = years[i];
        const value = lastByYear.get(year);
        const base = prevValue === null ? firstByYear.get(year) : prevValue;
        if (Number.isFinite(base) && base > 0) {
            result[year] = value / base - 1;
        }
        prevValue = value;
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
        const returns = _annualReturnsForSeries(seriesMap[name]);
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

export async function getRatioText() {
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
