import { CHART_SMOOTHING } from '../../config.js';
import { logger } from '../../utils/logger.js';

// Bolt: Cache Intl.DateTimeFormat instance to prevent expensive recreation
const getCrosshairDateFormatter = (() => {
    let formatter = null;
    return () => {
        if (!formatter && typeof Intl !== 'undefined') {
            formatter = new Intl.DateTimeFormat('en-US', {
                year: 'numeric',
                month: 'short',
                day: '2-digit',
            });
        }
        return formatter;
    };
})();

const DEFAULT_MONO_FONT = "'JetBrains Mono','IBM Plex Mono','Menlo',monospace";

// Color parsing context
const COLOR_PARSER_CONTEXT = (() => {
    if (typeof document === 'undefined') {
        return null;
    }
    const canvas = document.createElement('canvas');
    canvas.width = 1;
    canvas.height = 1;
    return canvas.getContext('2d');
})();

function _getRoundedNiceFraction(fraction) {
    if (fraction < 1.5) {
        return 1;
    }
    if (fraction < 3) {
        return 2;
    }
    if (fraction < 7) {
        return 5;
    }
    return 10;
}

function _getExactNiceFraction(fraction) {
    if (fraction <= 1) {
        return 1;
    }
    if (fraction <= 2) {
        return 2;
    }
    if (fraction <= 5) {
        return 5;
    }
    return 10;
}

export function niceNumber(range, round) {
    if (!Number.isFinite(range) || range === 0) {
        return 1;
    }
    const exponent = Math.floor(Math.log10(Math.abs(range)));
    const fraction = Math.abs(range) / 10 ** exponent;

    const niceFraction = round
        ? _getRoundedNiceFraction(fraction)
        : _getExactNiceFraction(fraction);

    return (range < 0 ? -1 : 1) * niceFraction * 10 ** exponent;
}

export function parseLocalDate(value) {
    if (value instanceof Date) {
        return new Date(value.getFullYear(), value.getMonth(), value.getDate());
    }
    if (typeof value === 'number') {
        const temp = new Date(value);
        if (!Number.isNaN(temp.getTime())) {
            return new Date(temp.getFullYear(), temp.getMonth(), temp.getDate());
        }
        return null;
    }
    if (typeof value === 'string') {
        const parts = value.split('-');
        if (parts.length >= 3) {
            const year = Number(parts[0]);
            const month = Number(parts[1]) - 1;
            const day = Number(parts[2]);
            if (Number.isFinite(year) && Number.isFinite(month) && Number.isFinite(day)) {
                return new Date(year, month, day);
            }
        }
        const parsed = new Date(value);
        if (!Number.isNaN(parsed.getTime())) {
            return new Date(parsed.getFullYear(), parsed.getMonth(), parsed.getDate());
        }
    }
    return null;
}

export function clampTime(value, min, max) {
    if (!Number.isFinite(value)) {
        return min;
    }
    if (!Number.isFinite(min) || !Number.isFinite(max)) {
        return value;
    }
    if (value < min) {
        return min;
    }
    if (value > max) {
        return max;
    }
    return value;
}

export function createTimeInterpolator(points) {
    if (!Array.isArray(points) || points.length === 0) {
        return () => null;
    }
    const sorted = points.slice().sort((a, b) => a.time - b.time);
    return (time) => {
        if (!Number.isFinite(time)) {
            return null;
        }
        const clampedTime = clampTime(time, sorted[0].time, sorted[sorted.length - 1].time);
        let low = 0;
        let high = sorted.length - 1;
        while (low <= high) {
            const mid = Math.floor((low + high) / 2);
            const midTime = sorted[mid].time;
            if (midTime === clampedTime) {
                return sorted[mid].value;
            }
            if (midTime < clampedTime) {
                low = mid + 1;
            } else {
                high = mid - 1;
            }
        }
        const leftIndex = Math.max(0, Math.min(sorted.length - 1, high));
        const rightIndex = Math.max(0, Math.min(sorted.length - 1, low));
        const leftPoint = sorted[leftIndex];
        const rightPoint = sorted[rightIndex] || leftPoint;
        if (!leftPoint || !rightPoint) {
            return null;
        }
        if (leftPoint.time === rightPoint.time) {
            return leftPoint.value;
        }
        const ratio = (clampedTime - leftPoint.time) / (rightPoint.time - leftPoint.time || 1e-12);
        return leftPoint.value + (rightPoint.value - leftPoint.value) * ratio;
    };
}

export function getMonoFontFamily() {
    if (typeof window !== 'undefined' && window.getComputedStyle) {
        const value = window
            .getComputedStyle(document.documentElement)
            .getPropertyValue('--font-family-mono');
        if (value && value.trim()) {
            return value.trim();
        }
    }
    return DEFAULT_MONO_FONT;
}

export const formatPercentInline = (value) => {
    if (!Number.isFinite(value)) {
        return '0%';
    }
    const sign = value > 0 ? '+' : value < 0 ? '−' : '';
    return `${sign}${Math.abs(value).toFixed(2)}%`;
};

export function formatFxValue(value) {
    if (!Number.isFinite(value)) {
        return '–';
    }
    const absValue = Math.abs(value);
    if (absValue >= 100) {
        return value.toFixed(1);
    }
    if (absValue >= 10) {
        return value.toFixed(2);
    }
    if (absValue >= 1) {
        return value.toFixed(3);
    }
    return value.toFixed(4);
}

export function formatCrosshairDateLabel(time) {
    if (!Number.isFinite(time)) {
        return '';
    }
    const date = new Date(time);
    if (Number.isNaN(date.getTime())) {
        return '';
    }
    const formatter = getCrosshairDateFormatter();
    if (formatter) {
        return formatter.format(date);
    }
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${date.getFullYear()}-${month}-${day}`;
}

// Color Utility Functions
export function clamp01(value) {
    if (!Number.isFinite(value)) {
        return 0;
    }
    return Math.min(1, Math.max(0, value));
}

function componentFromChannel(channel) {
    const trimmed = channel.trim();
    if (trimmed.endsWith('%')) {
        const percentage = parseFloat(trimmed.slice(0, -1));
        if (!Number.isFinite(percentage)) {
            return 0;
        }
        return Math.round((percentage / 100) * 255);
    }
    const numeric = parseFloat(trimmed);
    return Number.isFinite(numeric) ? Math.round(numeric) : 0;
}

function extractHexComponents(hexStr) {
    let hex = hexStr;
    if (hex.length === 3) {
        hex = hex
            .split('')
            .map((char) => char + char)
            .join('');
    }
    const intVal = parseInt(hex, 16);
    return {
        r: (intVal >> 16) & 255,
        g: (intVal >> 8) & 255,
        b: intVal & 255,
    };
}

function extractRgbComponents(rgbStr) {
    const parts = rgbStr.split(',');
    if (parts.length >= 3) {
        return {
            r: componentFromChannel(parts[0]),
            g: componentFromChannel(parts[1]),
            b: componentFromChannel(parts[2]),
        };
    }
    return null;
}

function resolveCanvasColor(baseColor) {
    if (!COLOR_PARSER_CONTEXT) {
        return null;
    }

    const ctx = COLOR_PARSER_CONTEXT;
    ctx.save();
    try {
        ctx.fillStyle = '#000000';
        ctx.fillStyle = baseColor;
        const computed1 = ctx.fillStyle;

        ctx.fillStyle = '#ffffff';
        ctx.fillStyle = baseColor;
        const computed2 = ctx.fillStyle;

        ctx.restore();

        if (computed1 !== computed2) {
            return null;
        }

        if (computed1 && computed1 !== baseColor) {
            return parseColorToRgb(computed1);
        }
    } catch (error) {
        logger.warn('Chart helpers execution failed:', error);
        ctx.restore();
        return null;
    }
    return null;
}

export function parseColorToRgb(baseColor) {
    if (typeof baseColor !== 'string' || baseColor.length === 0) {
        return null;
    }

    const hexMatch = baseColor.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
    if (hexMatch) {
        return extractHexComponents(hexMatch[1]);
    }

    const rgbMatch = baseColor.match(/^rgba?\(([^)]+)\)$/i);
    if (rgbMatch) {
        const rgb = extractRgbComponents(rgbMatch[1]);
        if (rgb) {
            return rgb;
        }
    }

    return resolveCanvasColor(baseColor);
}

function _applyAlphaToHex(match, alpha) {
    let hex = match[1];
    if (hex.length === 3) {
        hex = hex
            .split('')
            .map((char) => char + char)
            .join('');
    }
    const intVal = parseInt(hex, 16);
    const r = (intVal >> 16) & 255;
    const g = (intVal >> 8) & 255;
    const b = intVal & 255;
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function _applyAlphaToRgb(match, alpha) {
    const parts = match[1].split(',');
    if (parts.length >= 3) {
        const r = componentFromChannel(parts[0]);
        const g = componentFromChannel(parts[1]);
        const b = componentFromChannel(parts[2]);
        return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }
    return null;
}

function _applyAlphaToCanvasColor(baseColor, alpha) {
    if (COLOR_PARSER_CONTEXT) {
        const ctx = COLOR_PARSER_CONTEXT;
        ctx.save();
        ctx.fillStyle = baseColor;
        const computed = ctx.fillStyle;
        ctx.restore();
        if (computed && computed !== baseColor) {
            return colorWithAlpha(computed, alpha);
        }
    }
    return null;
}

export function colorWithAlpha(baseColor, alpha) {
    const normalizedAlpha = clamp01(alpha);
    if (normalizedAlpha <= 0) {
        return 'rgba(0, 0, 0, 0)';
    }

    if (typeof baseColor !== 'string' || baseColor.length === 0) {
        return baseColor;
    }

    const hexMatch = baseColor.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
    if (hexMatch) {
        return _applyAlphaToHex(hexMatch, normalizedAlpha);
    }

    const rgbMatch = baseColor.match(/^rgba?\(([^)]+)\)$/i);
    if (rgbMatch) {
        const rgbColor = _applyAlphaToRgb(rgbMatch, normalizedAlpha);
        if (rgbColor) {
            return rgbColor;
        }
    }

    const canvasColor = _applyAlphaToCanvasColor(baseColor, normalizedAlpha);
    if (canvasColor) {
        return canvasColor;
    }

    return baseColor;
}

export function lightenColor(baseColor, amount = 0.3) {
    const components = parseColorToRgb(baseColor);
    if (!components) {
        return baseColor;
    }
    const ratio = clamp01(amount);
    const mixChannel = (value) => Math.round(value + (255 - value) * ratio);
    const r = mixChannel(components.r);
    const g = mixChannel(components.g);
    const b = mixChannel(components.b);
    return `rgb(${r}, ${g}, ${b})`;
}

export function darkenColor(baseColor, amount = 0.3) {
    const components = parseColorToRgb(baseColor);
    if (!components) {
        return baseColor;
    }
    const ratio = clamp01(amount);
    const mixChannel = (value) => Math.round(value * (1 - ratio));
    const r = mixChannel(components.r);
    const g = mixChannel(components.g);
    const b = mixChannel(components.b);
    return `rgb(${r}, ${g}, ${b})`;
}

export function getChartColors(rootStyles) {
    if (!rootStyles) {
        return {};
    }
    return {
        portfolio: rootStyles.getPropertyValue('--portfolio-line').trim() || '#7a7a7a',
        contribution: rootStyles.getPropertyValue('--contribution-line').trim() || '#b3b3b3',
        sp500: rootStyles.getPropertyValue('--sp500-line').trim() || '#ef553b',
        nasdaq: rootStyles.getPropertyValue('--nasdaq-line').trim() || '#00d5ff',
        dji: rootStyles.getPropertyValue('--dji-line').trim() || '#ab63fa',
        ssec: rootStyles.getPropertyValue('--sse-line').trim() || '#ffa15a',
        hsi: rootStyles.getPropertyValue('--hsi-line').trim() || '#19d3f3',
        nikkei: rootStyles.getPropertyValue('--n225-line').trim() || '#ff6692',
        buy: 'rgba(48, 209, 88, 0.8)',
        sell: 'rgba(255, 69, 58, 0.8)',
        buyFill: 'rgba(48, 209, 88, 0.45)',
        sellFill: 'rgba(255, 69, 58, 0.45)',
        buyBarFill: 'rgba(48, 209, 88, 0.75)',
        sellBarFill: 'rgba(255, 69, 58, 0.75)',
    };
}

export function getSmoothingConfig(chartType) {
    if (!CHART_SMOOTHING.enabled) {
        return null; // Smoothing disabled
    }

    const methodName = CHART_SMOOTHING.charts[chartType] || 'balanced';
    const methodConfig = CHART_SMOOTHING.methods[methodName] || CHART_SMOOTHING.methods.balanced;
    if (!methodConfig || methodConfig.method === 'none') {
        return null;
    }
    return methodConfig;
}

function _extractFirstFilteredTime(filteredData) {
    if (!Array.isArray(filteredData) || filteredData.length === 0) {
        return null;
    }
    const firstFiltered = filteredData[0];
    const firstTime =
        firstFiltered && firstFiltered.date instanceof Date
            ? firstFiltered.date.getTime()
            : new Date(firstFiltered.date).getTime();
    return Number.isFinite(firstTime) ? firstTime : null;
}

function _findMatchingIndex(fullSeries, firstTime) {
    if (!Array.isArray(fullSeries) || fullSeries.length === 0) {
        return -1;
    }
    return fullSeries.findIndex((item) => {
        if (!item) {
            return false;
        }
        const itemDate = new Date(item.date);
        return !Number.isNaN(itemDate.getTime()) && itemDate.getTime() === firstTime;
    });
}

function _createClampedPoint(previousPoint, filterFrom, firstTime) {
    if (Math.abs(firstTime - filterFrom.getTime()) < 1000) {
        return null;
    }
    return {
        ...previousPoint,
        date: new Date(filterFrom),
        synthetic: true,
    };
}

function _createStandardSyntheticPoint(previousPoint, prevDate, filteredData, filterFrom) {
    const prevValue = Number(previousPoint.value);
    const epsilon = 1e-6;
    if (!Number.isFinite(prevValue) || Math.abs(prevValue) > epsilon) {
        return null;
    }

    if (
        filteredData[0].date instanceof Date &&
        filteredData[0].date.getTime() === prevDate.getTime()
    ) {
        return null;
    }

    if (filterFrom && prevDate < filterFrom) {
        return null;
    }

    return {
        date: prevDate,
        value: Number.isFinite(prevValue) ? prevValue : 0,
        synthetic: true,
    };
}

function _processSyntheticPoint(previousPoint, filterFrom, firstTime, filteredData) {
    const prevDate = new Date(previousPoint.date);
    if (Number.isNaN(prevDate.getTime())) {
        return null;
    }

    if (filterFrom && prevDate < filterFrom) {
        const clampedPoint = _createClampedPoint(previousPoint, filterFrom, firstTime);
        return clampedPoint ? [clampedPoint, ...filteredData] : null;
    }

    const standardPoint = _createStandardSyntheticPoint(
        previousPoint,
        prevDate,
        filteredData,
        filterFrom
    );
    return standardPoint ? [standardPoint, ...filteredData] : null;
}

export function injectSyntheticStartPoint(filteredData, fullSeries, filterFrom = null) {
    const firstTime = _extractFirstFilteredTime(filteredData);
    if (firstTime === null) {
        return filteredData;
    }

    const matchingIndex = _findMatchingIndex(fullSeries, firstTime);
    if (matchingIndex <= 0) {
        return filteredData;
    }

    const previousPoint = fullSeries[matchingIndex - 1];
    if (!previousPoint || !previousPoint.synthetic) {
        return filteredData;
    }

    const result = _processSyntheticPoint(previousPoint, filterFrom, firstTime, filteredData);
    return result || filteredData;
}

/**
 * Injects a carry-forward point at the filter start date for cumulative series like contribution.
 * If the filter starts after the first data point and there's history before the filter,
 * this will inject a point at filterFrom with the last value before the filter range.
 */
export function injectCarryForwardStartPoint(
    filteredData,
    fullSeries,
    filterFrom,
    valueKey = 'value'
) {
    if (!filterFrom || !Array.isArray(filteredData)) {
        return filteredData;
    }
    if (!Array.isArray(fullSeries) || fullSeries.length === 0) {
        return filteredData;
    }

    const filterFromTime = filterFrom.getTime();
    if (!Number.isFinite(filterFromTime)) {
        return filteredData;
    }

    // Find the last point in fullSeries that is before filterFrom
    let lastPointBeforeFilter = null;
    for (let i = fullSeries.length - 1; i >= 0; i--) {
        const item = fullSeries[i];
        if (!item) {
            continue;
        }
        const itemDate = new Date(item.date);
        if (Number.isNaN(itemDate.getTime())) {
            continue;
        }
        if (itemDate.getTime() < filterFromTime) {
            lastPointBeforeFilter = item;
            break;
        }
    }

    if (!lastPointBeforeFilter) {
        return filteredData;
    }

    // Check if first filtered point is at or before filterFrom (no need to inject)
    if (filteredData.length > 0) {
        const firstFiltered = filteredData[0];
        const firstFilteredDate =
            firstFiltered.date instanceof Date ? firstFiltered.date : new Date(firstFiltered.date);
        if (firstFilteredDate.getTime() <= filterFromTime) {
            return filteredData;
        }
    }

    // Inject a carry-forward point at filterFrom with the last value before filter
    const carryForwardValue = Number(lastPointBeforeFilter[valueKey]);
    if (!Number.isFinite(carryForwardValue)) {
        return filteredData;
    }

    const carryForwardPoint = {
        ...lastPointBeforeFilter,
        date: new Date(filterFrom),
        [valueKey]: carryForwardValue,
        synthetic: true,
        carryForward: true,
    };

    return [carryForwardPoint, ...filteredData];
}

export function constrainSeriesToRange(series, rangeStart, rangeEnd) {
    if (!Array.isArray(series) || (!rangeStart && !rangeEnd)) {
        return series;
    }

    const startTime =
        rangeStart instanceof Date && Number.isFinite(rangeStart.getTime())
            ? rangeStart.getTime()
            : null;
    const endTime =
        rangeEnd instanceof Date && Number.isFinite(rangeEnd.getTime()) ? rangeEnd.getTime() : null;

    if (!Number.isFinite(startTime) && !Number.isFinite(endTime)) {
        return series;
    }

    return series.filter((point) => {
        if (!point) {
            return false;
        }
        const pointDate = point.date instanceof Date ? point.date : new Date(point.date);
        const time = pointDate.getTime();
        if (Number.isNaN(time)) {
            return false;
        }
        if (Number.isFinite(startTime) && time < startTime) {
            return false;
        }
        if (Number.isFinite(endTime) && time > endTime) {
            return false;
        }
        return true;
    });
}

/** @type {WeakMap<Array<any>, Map<string, { len: number, lastDate: any, lastVal: any, fxRef: any, extraRef: any, data: any }>>} */
const derivedSeriesCache = new WeakMap();

/**
 * Memoize derived per-series data (currency-converted or rolling metrics) across
 * chart redraws (e.g. legend benchmark toggles) when the raw points array,
 * selected currency, FX table, and optional extra dependency have not changed.
 *
 * @template T
 * @param {string} namespace
 * @param {string} key
 * @param {Array<any>} points
 * @param {string} selectedCurrency
 * @param {any} fxRef
 * @param {() => T} computeFn
 * @param {any} [extraRef]
 * @returns {T}
 */
export function getCachedSeriesData(
    namespace,
    key,
    points,
    selectedCurrency,
    fxRef,
    computeFn,
    extraRef = undefined
) {
    if (!Array.isArray(points)) {
        return computeFn();
    }
    let byKey = derivedSeriesCache.get(points);
    if (!byKey) {
        byKey = new Map();
        derivedSeriesCache.set(points, byKey);
    }
    const len = points.length;
    const last = len > 0 ? points[len - 1] : null;
    const lastDate = last ? last.date : '';
    const lastVal = last ? last.value : '';
    const cacheKey = `${namespace}|${key}|${selectedCurrency}`;
    const existing = byKey.get(cacheKey);
    if (
        existing &&
        existing.len === len &&
        existing.lastDate === lastDate &&
        existing.lastVal === lastVal &&
        existing.fxRef === fxRef &&
        existing.extraRef === extraRef
    ) {
        return existing.data;
    }
    const data = computeFn();
    byKey.set(cacheKey, { len, lastDate, lastVal, fxRef, extraRef, data });
    return data;
}
