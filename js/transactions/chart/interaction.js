import { transactionState } from '../state.js';
import { chartLayouts } from './state.js';
import { CHART_LINE_WIDTHS, CROSSHAIR_SETTINGS } from '../../config.js';

import {
    getMonoFontFamily,
    formatPercentInline,
    formatCrosshairDateLabel,
    clampTime,
    createTimeInterpolator,
} from './helpers.js';
import { formatCurrencyInline, convertValueToCurrency } from '../utils.js';
import { logger } from '../../utils/logger.js';

export function isPointerInsideChart(x, y, layout) {
    return (
        x >= layout.chartBounds.left &&
        x <= layout.chartBounds.right &&
        y >= layout.chartBounds.top &&
        y <= layout.chartBounds.bottom
    );
}

export function hasValidRangeSelection(start, end) {
    return Number.isFinite(start) && Number.isFinite(end) && Math.abs(end - start) >= 1;
}

export function isRangeSelectionDisabled(layoutKey) {
    return (
        layoutKey === 'composition' ||
        layoutKey === 'compositionAbs' ||
        layoutKey === 'sectors' ||
        layoutKey === 'sectorsAbs' ||
        layoutKey === 'geography' ||
        layoutKey === 'geographyAbs' ||
        layoutKey === 'marketcap' ||
        layoutKey === 'marketcapAbs' ||
        layoutKey === 'beta' ||
        layoutKey === 'yield'
    );
}

export const crosshairState = {
    active: false,
    hoverTime: null,
    hoverY: null,
    dragging: false,
    rangeStart: null,
    rangeEnd: null,
    pointerId: null,
};

export function isVolumeBarKey(key) {
    return key === 'buyVolume' || key === 'sellVolume';
}

let crosshairElementsCache = null;
let crosshairExternalUpdate = null;

export function setCrosshairExternalUpdate(fn) {
    crosshairExternalUpdate = fn;
}

// --- Crosshair overlay layer ---------------------------------------------
//
// The crosshair used to be painted onto the chart canvas at the end of every
// renderer, which forced a full chart re-render (and full-canvas repaint) for
// each pointer move. When the page provides a dedicated overlay canvas, the
// crosshair is painted there instead: pointer moves repaint a few strokes and
// leave the chart bitmap untouched, so hovering no longer redraws the chart.

let crosshairOverlayCanvas = null;
let crosshairOverlayCtx = null;
let crosshairOverlayPaintCount = 0;
// Paints the animated glow halos on the overlay before the crosshair, so every
// overlay frame (hover repaint or glow pulse) is composed in one place.
let crosshairOverlayGlowPainter = null;

export function setCrosshairOverlayGlowPainter(painter) {
    crosshairOverlayGlowPainter = typeof painter === 'function' ? painter : null;
}

export function setCrosshairOverlayCanvas(canvas) {
    if (!canvas || typeof canvas.getContext !== 'function') {
        crosshairOverlayCanvas = null;
        crosshairOverlayCtx = null;
        return null;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) {
        crosshairOverlayCanvas = null;
        crosshairOverlayCtx = null;
        return null;
    }
    crosshairOverlayCanvas = canvas;
    crosshairOverlayCtx = ctx;
    return ctx;
}

export function getCrosshairOverlayCanvas() {
    return crosshairOverlayCanvas;
}

export function getCrosshairOverlayPaintCount() {
    return crosshairOverlayPaintCount;
}

export function clearCrosshairOverlay() {
    if (!crosshairOverlayCtx || !crosshairOverlayCanvas) {
        return;
    }
    crosshairOverlayCtx.save();
    crosshairOverlayCtx.setTransform(1, 0, 0, 1, 0, 0);
    crosshairOverlayCtx.clearRect(
        0,
        0,
        crosshairOverlayCanvas.width,
        crosshairOverlayCanvas.height
    );
    crosshairOverlayCtx.restore();
}

/**
 * Repaint the crosshair layer for the active chart using the current
 * `crosshairState`. No-op when the page has no overlay canvas (the chart
 * renderers then paint the crosshair onto the chart canvas as before).
 */
export function paintCrosshairOverlay(frameTimestamp) {
    if (!crosshairOverlayCtx) {
        return;
    }
    drawCrosshairOverlay(crosshairOverlayCtx, getActiveLayout(), frameTimestamp);
}

function getCrosshairElements() {
    if (crosshairElementsCache) {
        return crosshairElementsCache;
    }
    if (typeof document === 'undefined') {
        crosshairElementsCache = {
            info: null,
            date: null,
            values: null,
            range: null,
        };
        return crosshairElementsCache;
    }
    crosshairElementsCache = {
        info: document.getElementById('chartCrosshairInfo'),
        date: document.getElementById('chartCrosshairDate'),
        values: document.getElementById('chartCrosshairValues'),
        range: document.getElementById('chartRangeSummary'),
    };
    return crosshairElementsCache;
}

export function updateCrosshairUI(snapshot, rangeSummary) {
    const elements = getCrosshairElements();
    const { info, range } = elements;

    if (info) {
        info.hidden = true;
    }
    if (range) {
        range.hidden = true;
    }

    if (typeof crosshairExternalUpdate === 'function') {
        crosshairExternalUpdate(snapshot, rangeSummary);
    }
}

/**
 * Given a cursor Y position on a composition (stacked-area) chart, determine
 * which holding's band the cursor is inside by inverting the Y coordinate
 * and walking the stacked series in order.
 *
 * @param {object} layout    – the composition chart layout
 * @param {number} time      – the crosshair hover timestamp
 * @param {number} hoverY    – the cursor Y pixel coordinate
 * @param {Array}  holdings  – enhanced holdings array (sorted by value desc)
 * @returns {object} the matched holding, or holdings[0] as fallback
 */
export function findHoveredHolding(layout, time, hoverY, holdings) {
    if (!holdings || holdings.length === 0) {
        return null;
    }
    if (
        !layout ||
        !Array.isArray(layout.series) ||
        !layout.chartBounds ||
        !Number.isFinite(hoverY)
    ) {
        return holdings[0];
    }

    const { top, bottom } = layout.chartBounds;
    const plotHeight = bottom - top;
    if (plotHeight <= 0) {
        return holdings[0];
    }

    // Invert yScale: y = top + plotHeight - (value / stackMax) * plotHeight
    // => value = ((bottom - y) / plotHeight) * stackMax
    const stackMax = layout.stackMaxValue || 100;
    const invertedValue = ((bottom - hoverY) / plotHeight) * stackMax;

    // Build a set of holding keys for quick lookup
    // Bolt: Use index-based loop instead of .forEach() to prevent closure allocation and reduce GC overhead during high-frequency hover events
    const holdingsByKey = new Map();
    for (let i = 0; i < holdings.length; i++) {
        holdingsByKey.set(holdings[i].key, holdings[i]);
    }

    // Walk through layout.series in stacking order, accumulating values,
    // to find which band the cursor falls in.
    let cumulativeValue = 0;
    for (const series of layout.series) {
        const value = typeof series.getValueAtTime === 'function' ? series.getValueAtTime(time) : 0;
        if (!Number.isFinite(value) || value <= 0) {
            continue;
        }
        const bandBottom = cumulativeValue;
        cumulativeValue += value;
        const bandTop = cumulativeValue;

        // Check if the inverted cursor value falls within this band
        if (invertedValue >= bandBottom && invertedValue <= bandTop) {
            const matched = holdingsByKey.get(series.key);
            if (matched) {
                return matched;
            }
        }
    }

    // Fallback: return the largest holding
    return holdings[0];
}

function drawCrosshairRangeBackground(ctx, layout, startX, endX) {
    ctx.save();
    ctx.fillStyle = 'rgba(120, 145, 255, 0.12)';
    ctx.fillRect(
        Math.min(startX, endX),
        layout.chartBounds.top,
        Math.abs(endX - startX),
        layout.chartBounds.bottom - layout.chartBounds.top
    );
    ctx.restore();
}

export function drawCrosshairLine(ctx, layout, x) {
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.28)';
    ctx.setLineDash([4, 4]);
    ctx.lineWidth = CHART_LINE_WIDTHS.crosshairMarker ?? 1;
    ctx.beginPath();
    ctx.moveTo(x, layout.chartBounds.top);
    ctx.lineTo(x, layout.chartBounds.bottom);
    ctx.stroke();
    ctx.restore();
}

export function drawCrosshairPoint(ctx, x, y, color, radius = 4) {
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
        return;
    }
    ctx.beginPath();
    ctx.fillStyle = color || '#ffffff';
    ctx.strokeStyle = 'rgba(0, 0, 0, 0.45)';
    ctx.lineWidth = 1.5;
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
}

function enhanceCompositionHoldings(
    layout,
    nonZeroHoldings,
    isAbsoluteMode,
    totalValueBase,
    crosshairDate,
    selectedCurrency,
    time
) {
    const allEnhancedHoldings = new Array(nonZeroHoldings.length);
    for (let i = 0; i < nonZeroHoldings.length; i++) {
        const holding = nonZeroHoldings[i];
        const absoluteValue = isAbsoluteMode
            ? holding.value
            : convertValueToCurrency(
                  (totalValueBase * holding.value) / 100,
                  crosshairDate,
                  selectedCurrency
              );

        let percentValue = 0;
        if (!isAbsoluteMode) {
            percentValue = holding.value;
        } else if (
            layout.percentSeriesMap &&
            layout.percentSeriesMap[holding.key] &&
            Array.isArray(layout.dates) &&
            layout.dates.length > 0
        ) {
            layout.percentInterpolators = layout.percentInterpolators || {};
            let interpolator = layout.percentInterpolators[holding.key];
            if (!interpolator) {
                const dates = layout.dates || [];
                const timePoints = new Array(dates.length);
                const holdingSeries = layout.percentSeriesMap[holding.key];
                for (let j = 0; j < dates.length; j++) {
                    timePoints[j] = {
                        time: new Date(dates[j]).getTime(),
                        value: holdingSeries[j],
                    };
                }
                interpolator = createTimeInterpolator(timePoints);
                layout.percentInterpolators[holding.key] = interpolator;
            }
            percentValue = interpolator(time) ?? 0;
        } else {
            percentValue = totalValueBase > 0 ? (holding.value / totalValueBase) * 100 : 0;
        }

        const currencyText = formatCurrencyInline(absoluteValue);
        const percentText = `${percentValue.toFixed(2)}%`;

        allEnhancedHoldings[i] = {
            ...holding,
            percent: percentValue,
            absoluteValue,
            formatted: isAbsoluteMode ? `${currencyText} (${percentText})` : holding.formatted,
            formattedPercent: percentText,
            formattedValue: currencyText,
        };
    }
    return allEnhancedHoldings;
}

function processCompositionDots(ctx, layout, time, x, visibleKeys) {
    let stackValue = 0;
    for (let i = 0; i < layout.series.length; i++) {
        const series = layout.series[i];
        const value = series.getValueAtTime ? series.getValueAtTime(time) : 0;
        if (!Number.isFinite(value)) {
            continue;
        }

        stackValue += value;

        if (!visibleKeys.has(series.key)) {
            continue;
        }
        if (Math.abs(value) < 0.1) {
            continue;
        }

        const y = layout.yScale(stackValue);
        if (Number.isFinite(y)) {
            ctx.beginPath();
            ctx.fillStyle = series.color || '#ffffff';
            ctx.strokeStyle = 'rgba(0, 0, 0, 0.45)';
            ctx.lineWidth = 1.5;
            ctx.arc(x, y, 4, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
        }
    }
}

function getCompositionValuesAtTime(layout, time, isAbsoluteMode) {
    const valuesAtTime = [];
    for (let i = 0; i < layout.series.length; i++) {
        const series = layout.series[i];
        if (typeof series.getValueAtTime !== 'function') {
            continue;
        }
        const value = series.getValueAtTime(time);
        if (value === null || value === undefined) {
            continue;
        }

        valuesAtTime.push({
            key: series.key,
            label: series.label || series.key,
            color: series.color || '#ffffff',
            value,
            percent: isAbsoluteMode ? 0 : value,
            formatted: series.formatValue
                ? series.formatValue(value, time)
                : layout.valueType === 'percent' || layout.valueType === 'fx'
                  ? formatPercentInline(value)
                  : formatCurrencyInline(value),
        });
    }
    return valuesAtTime;
}

function processCompositionCrosshair(ctx, layout, time, x, hasHover, seriesSnapshot) {
    const crosshairDate = new Date(time);
    const selectedCurrency = layout.currency || transactionState.selectedCurrency || 'USD';
    const isAbsoluteMode = layout.valueMode === 'absolute';

    const valuesAtTime = getCompositionValuesAtTime(layout, time, isAbsoluteMode);

    const nonZeroHoldings = valuesAtTime.filter((item) => item.value > 0.01);
    nonZeroHoldings.sort((a, b) => b.value - a.value);

    const totalValueRaw =
        typeof layout.getTotalValueAtTime === 'function' ? layout.getTotalValueAtTime(time) : null;
    const totalValueBase = Number.isFinite(totalValueRaw) ? totalValueRaw : 0;

    const allEnhancedHoldings = enhanceCompositionHoldings(
        layout,
        nonZeroHoldings,
        isAbsoluteMode,
        totalValueBase,
        crosshairDate,
        selectedCurrency,
        time
    );

    const limit = Math.min(allEnhancedHoldings.length, 7);
    const visibleKeys = new Set();
    for (let i = 0; i < limit; i++) {
        const enhanced = allEnhancedHoldings[i];
        seriesSnapshot.push(enhanced);
        visibleKeys.add(enhanced.key);
    }

    if (hasHover && typeof layout.yScale === 'function') {
        processCompositionDots(ctx, layout, time, x, visibleKeys);
    }

    if (hasHover && allEnhancedHoldings.length > 0) {
        const hoveredHolding = findHoveredHolding(
            layout,
            time,
            crosshairState.hoverY,
            allEnhancedHoldings
        );
        drawCompositionHoverPanel(ctx, layout, x, crosshairState.hoverY, time, hoveredHolding);
    }
}

function processStandardCrosshairPoint(ctx, series, layout, value, x) {
    const yScale = typeof series.yScale === 'function' ? series.yScale : layout.yScale;
    const y = yScale(value);
    drawCrosshairPoint(ctx, x, y, series.color);
}

function processStandardCrosshair(ctx, layout, time, x, hasHover, seriesSnapshot) {
    for (let i = 0; i < layout.series.length; i++) {
        const series = layout.series[i];
        if (typeof series.getValueAtTime !== 'function') {
            continue;
        }
        const value = series.getValueAtTime(time);
        if (value === null || value === undefined) {
            continue;
        }

        const isBuySellBar = series.key === 'buyVolume' || series.key === 'sellVolume';

        seriesSnapshot.push({
            key: series.key,
            label: series.label || series.key,
            color: series.color || '#ffffff',
            value,
            formatted: series.formatValue
                ? series.formatValue(value, time)
                : layout.valueType === 'percent' || layout.valueType === 'fx'
                  ? formatPercentInline(value)
                  : formatCurrencyInline(value),
            isBuySellBar,
        });

        if (
            hasHover &&
            !isBuySellBar &&
            (typeof series.yScale === 'function' || typeof layout.yScale === 'function')
        ) {
            processStandardCrosshairPoint(ctx, series, layout, value, x);
        }
    }
}

function isCompositionLayoutType(key) {
    return (
        key === 'composition' ||
        key === 'compositionAbs' ||
        key === 'sectors' ||
        key === 'sectorsAbs' ||
        key === 'geography' ||
        key === 'geographyAbs' ||
        key === 'marketcap' ||
        key === 'marketcapAbs'
    );
}

function handleCrosshairRange(ctx, layout) {
    const startTime = clampTime(
        Math.min(crosshairState.rangeStart, crosshairState.rangeEnd),
        layout.minTime,
        layout.maxTime
    );
    const endTime = clampTime(
        Math.max(crosshairState.rangeStart, crosshairState.rangeEnd),
        layout.minTime,
        layout.maxTime
    );
    drawCrosshairRangeBackground(ctx, layout, layout.xScale(startTime), layout.xScale(endTime));

    return buildRangeSummary(layout, crosshairState.rangeStart, crosshairState.rangeEnd);
}

function validateAndGetCrosshairReference(layout) {
    if (!layout || (!crosshairState.active && !Number.isFinite(crosshairState.rangeStart))) {
        return null;
    }

    const hasHover = crosshairState.active && Number.isFinite(crosshairState.hoverTime);
    const hasRange =
        Number.isFinite(crosshairState.rangeStart) && Number.isFinite(crosshairState.rangeEnd);

    if (!hasHover && !hasRange) {
        return null;
    }

    const referenceTime = hasHover
        ? crosshairState.hoverTime
        : (crosshairState.rangeEnd ?? crosshairState.rangeStart);

    if (!Number.isFinite(referenceTime)) {
        return null;
    }

    const time = clampTime(referenceTime, layout.minTime, layout.maxTime);
    const x = layout.xScale(time);
    if (!Number.isFinite(x) || x < layout.chartBounds.left || x > layout.chartBounds.right) {
        return null;
    }

    return { hasHover, hasRange, time, x };
}

export function drawCrosshairOverlay(ctx, layout, frameTimestamp) {
    const overlayActive =
        Boolean(crosshairOverlayCtx) && crosshairOverlayCanvas?.isConnected !== false;
    const target = overlayActive ? crosshairOverlayCtx : ctx;
    if (!target) {
        return;
    }
    if (overlayActive) {
        crosshairOverlayPaintCount += 1;
        clearCrosshairOverlay();
        if (crosshairOverlayGlowPainter) {
            crosshairOverlayGlowPainter(target, layout, frameTimestamp);
        }
    }

    const refs = validateAndGetCrosshairReference(layout);
    if (!refs) {
        updateCrosshairUI(null, null);
        return;
    }
    const { hasHover, hasRange, time, x } = refs;

    let rangeSummary = null;
    if (hasRange) {
        rangeSummary = handleCrosshairRange(target, layout);
    }

    drawCrosshairLine(target, layout, x);

    const seriesSnapshot = [];
    if (isCompositionLayoutType(layout.key)) {
        processCompositionCrosshair(target, layout, time, x, hasHover, seriesSnapshot);
    } else {
        processStandardCrosshair(target, layout, time, x, hasHover, seriesSnapshot);
    }

    sortCrosshairSnapshot(seriesSnapshot);

    updateCrosshairUI(
        {
            time,
            dateLabel: formatCrosshairDateLabel(time),
            series: seriesSnapshot,
            chartKey: layout.key,
        },
        rangeSummary
    );
}

function calculateRangePercent(startValue, endValue, layoutValueType) {
    if (layoutValueType === 'percent') {
        const startFactor = 1 + startValue / 100;
        const endFactor = 1 + endValue / 100;
        if (
            Number.isFinite(startFactor) &&
            Number.isFinite(endFactor) &&
            Math.abs(startFactor) > 1e-9
        ) {
            return (endFactor / startFactor - 1) * 100;
        }
        return null;
    }
    if (Number.isFinite(startValue) && Math.abs(startValue) > 1e-9) {
        return ((endValue - startValue) / Math.abs(startValue)) * 100;
    }
    return null;
}

function formatRangeDelta(series, delta, percent, start, end, layoutValueType) {
    if (series.formatDelta) {
        return series.formatDelta(delta, percent, start, end);
    }
    if (layoutValueType === 'percent' || layoutValueType === 'fx') {
        return formatPercentInline(delta);
    }
    return formatCurrencyInline(delta);
}

function isSeriesValidForRange(series) {
    if (!series) {
        return false;
    }
    if (series.includeInRangeSummary === false) {
        return false;
    }
    if (series.key === 'appreciation') {
        return false;
    }
    if (typeof series.getValueAtTime !== 'function') {
        return false;
    }
    return true;
}

function buildRangeSummaryEntry(series, start, end, layoutValueType) {
    if (!isSeriesValidForRange(series)) {
        return null;
    }
    const startValue = series.getValueAtTime(start);
    const endValue = series.getValueAtTime(end);
    if (startValue == null || endValue == null) {
        return null;
    }
    const delta = endValue - startValue;
    const percent = calculateRangePercent(startValue, endValue, layoutValueType);
    const formattedDelta = formatRangeDelta(series, delta, percent, start, end, layoutValueType);
    if (formattedDelta == null) {
        return null;
    }
    let formattedPercent = null;
    if (layoutValueType !== 'percent' && percent !== null && Number.isFinite(percent)) {
        formattedPercent = formatPercentInline(percent);
    }
    return {
        key: series.key,
        label: series.label || series.key,
        color: series.color || '#ffffff',
        delta,
        percent,
        deltaFormatted: formattedDelta,
        percentFormatted: formattedPercent,
    };
}

function isValidLayoutForSummary(layout) {
    if (!layout) {
        return false;
    }
    if (!Array.isArray(layout.series)) {
        return false;
    }
    if (layout.series.length === 0) {
        return false;
    }
    return true;
}

function isValidTimeRange(rawStart, rawEnd) {
    if (!Number.isFinite(rawStart)) {
        return false;
    }
    if (!Number.isFinite(rawEnd)) {
        return false;
    }
    if (rawStart === rawEnd) {
        return false;
    }
    return true;
}

export function buildRangeSummary(layout, rawStart, rawEnd) {
    if (!isValidLayoutForSummary(layout) || !isValidTimeRange(rawStart, rawEnd)) {
        return null;
    }

    const start = clampTime(Math.min(rawStart, rawEnd), layout.minTime, layout.maxTime);
    const end = clampTime(Math.max(rawStart, rawEnd), layout.minTime, layout.maxTime);
    if (start === end) {
        return null;
    }

    const entries = [];

    // Bolt: Use index-based loop instead of .forEach() to prevent closure allocation and reduce GC overhead during high-frequency hover events
    for (let i = 0; i < layout.series.length; i++) {
        const series = layout.series[i];
        const entry = buildRangeSummaryEntry(series, start, end, layout.valueType);
        if (entry) {
            entries.push(entry);
        }
    }

    if (entries.length === 0) {
        return null;
    }

    const durationMs = end - start;
    const durationDays = durationMs / (1000 * 60 * 60 * 24);

    return {
        start,
        end,
        durationMs,
        durationDays,
        entries,
    };
}

function getHoverPanelBaseConfig() {
    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const fontFamily = getMonoFontFamily();
    const lineFontSize = isMobile ? 10 : 11;
    return { isMobile, fontFamily, lineFontSize, dotRadius: 4, dotGap: 6 };
}

function getHoverPanelPaddingX(isMobile, paddingConfig) {
    if (isMobile) {
        return paddingConfig.mobile?.x ?? 10;
    }
    return paddingConfig.desktop?.x ?? 12;
}

function getHoverPanelPaddingY(isMobile, paddingConfig) {
    if (isMobile) {
        return paddingConfig.mobile?.y ?? 8;
    }
    return paddingConfig.desktop?.y ?? 10;
}

function getHoverPanelPaddingConfig(isMobile) {
    const paddingConfig = CROSSHAIR_SETTINGS.compositionHoverPadding || {};
    const paddingX = getHoverPanelPaddingX(isMobile, paddingConfig);
    const paddingY = getHoverPanelPaddingY(isMobile, paddingConfig);
    return { paddingX, paddingY };
}

function getHoverPanelGapConfig(isMobile) {
    /** @type {{ mobile?: number, desktop?: number }} */
    const lineGapConfig = CROSSHAIR_SETTINGS.compositionHoverLineGap || {};
    const lineGap = isMobile ? (lineGapConfig.mobile ?? 4) : (lineGapConfig.desktop ?? 6);
    return { lineGap };
}

function getHoverPanelConfig() {
    const base = getHoverPanelBaseConfig();
    const pad = getHoverPanelPaddingConfig(base.isMobile);
    const gap = getHoverPanelGapConfig(base.isMobile);
    return {
        fontFamily: base.fontFamily,
        lineFontSize: base.lineFontSize,
        dotRadius: base.dotRadius,
        dotGap: base.dotGap,
        paddingX: pad.paddingX,
        paddingY: pad.paddingY,
        lineGap: gap.lineGap,
        markerOffset: base.dotRadius * 2 + base.dotGap,
    };
}

function getHoldingLabel(holding) {
    return holding.label || holding.key || '';
}

function getHoldingPercentText(holding) {
    if (holding.formattedPercent) {
        return holding.formattedPercent;
    }
    if (holding.percent != null && typeof holding.percent.toFixed === 'function') {
        return `${holding.percent.toFixed(2)}%`;
    }
    return '0%';
}

function getHoldingAbsoluteText(holding) {
    if (holding.formattedValue && holding.formattedValue.trim()) {
        return holding.formattedValue;
    }
    const rawValue = Number.isFinite(holding.absoluteValue) ? holding.absoluteValue : null;
    return formatCurrencyInline(rawValue);
}

function getHoldingText(holding) {
    const label = getHoldingLabel(holding);
    const percentText = getHoldingPercentText(holding);
    const absoluteText = getHoldingAbsoluteText(holding);
    return `${label} ${absoluteText} (${percentText})`;
}

function calculateHoverPanelDimensions(ctx, config, dateLabel, detailLine) {
    const { fontFamily, lineFontSize, paddingX, paddingY, lineGap, markerOffset } = config;
    ctx.font = `${lineFontSize}px ${fontFamily}`;

    const dateWidth = ctx.measureText(dateLabel).width;
    const detailWidth = markerOffset + ctx.measureText(detailLine).width;
    const contentWidth = Math.max(dateWidth, detailWidth);

    return {
        boxWidth: paddingX * 2 + contentWidth,
        boxHeight: paddingY * 2 + lineFontSize * 2 + lineGap,
    };
}

function calculateHoverPanelPosition(bounds, crosshairX, crosshairY, boxWidth, boxHeight) {
    const preferRight = crosshairX < bounds.left + (bounds.right - bounds.left) / 2;
    let boxX = preferRight ? crosshairX + 12 : crosshairX - boxWidth - 12;
    boxX = Math.max(bounds.left + 4, Math.min(boxX, bounds.right - boxWidth - 4));

    let boxY = crosshairY - boxHeight / 2;
    const minY = bounds.top + 6;
    const maxY = bounds.bottom - boxHeight - 6;
    boxY = Math.max(minY, Math.min(boxY, maxY));

    return { boxX, boxY };
}

function drawHoverPanelBackground(ctx, boxX, boxY, boxWidth, boxHeight) {
    ctx.fillStyle = CROSSHAIR_SETTINGS.compositionHoverBackground || 'rgba(6, 9, 22, 0.8)';
    ctx.strokeStyle = CROSSHAIR_SETTINGS.compositionHoverBorder || 'rgba(255,255,255,0.08)';
    ctx.lineWidth = 1;

    const cornerRadius = CROSSHAIR_SETTINGS.compositionHoverCornerRadius ?? 6;

    if (typeof ctx.roundRect === 'function') {
        ctx.beginPath();
        ctx.roundRect(boxX, boxY, boxWidth, boxHeight, cornerRadius);
        ctx.fill();
        ctx.stroke();
    } else {
        ctx.fillRect(boxX, boxY, boxWidth, boxHeight);
        ctx.strokeRect(boxX, boxY, boxWidth, boxHeight);
    }
}

function drawHoverPanelContent(ctx, config, boxX, boxY, dateLabel, detailLine, holdingColor) {
    const { fontFamily, lineFontSize, paddingX, paddingY, lineGap, dotRadius, dotGap } = config;

    ctx.font = `${lineFontSize}px ${fontFamily}`;
    ctx.fillStyle = 'rgba(248, 250, 252, 0.78)';
    const headerY = boxY + paddingY + lineFontSize / 2;
    ctx.fillText(dateLabel, boxX + paddingX, headerY);

    ctx.font = `${lineFontSize}px ${fontFamily}`;
    ctx.fillStyle = 'rgba(241, 245, 249, 0.78)';
    const lineY = headerY + lineFontSize / 2 + lineGap + lineFontSize / 2;
    const dotX = boxX + paddingX + dotRadius;

    ctx.beginPath();
    ctx.fillStyle = holdingColor || '#ffffff';
    ctx.strokeStyle = 'rgba(0, 0, 0, 0.45)';
    ctx.lineWidth = 1.5;
    ctx.arc(dotX, lineY, dotRadius, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = 'rgba(241, 245, 249, 0.78)';
    const textX = dotX + dotRadius + dotGap;
    ctx.fillText(detailLine, textX, lineY);
}

export function drawCompositionHoverPanel(ctx, layout, crosshairX, crosshairY, time, holding) {
    if (!holding) {
        return;
    }
    const dateLabel = formatCrosshairDateLabel(time);
    const bounds = layout.chartBounds;
    if (!bounds || !dateLabel) {
        return;
    }

    const config = getHoverPanelConfig();

    ctx.save();
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';

    const detailLine = getHoldingText(holding);
    const { boxWidth, boxHeight } = calculateHoverPanelDimensions(
        ctx,
        config,
        dateLabel,
        detailLine
    );
    const { boxX, boxY } = calculateHoverPanelPosition(
        bounds,
        crosshairX,
        crosshairY,
        boxWidth,
        boxHeight
    );

    drawHoverPanelBackground(ctx, boxX, boxY, boxWidth, boxHeight);
    drawHoverPanelContent(ctx, config, boxX, boxY, dateLabel, detailLine, holding.color);

    ctx.restore();
}

export const legendState = {
    performanceDirty: true,
    contributionDirty: true,
};

let lastLegendSignature = null;

function buildLegendSignature(series) {
    const visibility = transactionState.chartVisibility || {};
    const parts = new Array(series.length);
    for (let i = 0; i < series.length; i++) {
        const s = series[i];
        parts[i] = `${s.key}|${s.name}|${s.color}|${visibility[s.key] === false ? 0 : 1}`;
    }
    return `${transactionState.activeChart || ''}#${parts.join('#')}`;
}

export function updateLegend(series, chartManager) {
    const legendContainer = document.querySelector('.chart-legend');
    if (!legendContainer) {
        return;
    }

    // Bolt: Skip the DOM rebuild when nothing the legend renders has changed.
    // Hover-driven redraws call this every frame; the signature covers the
    // series content, the active chart, and visibility toggles.
    const signature = buildLegendSignature(series);
    if (signature === lastLegendSignature && legendContainer.childElementCount > 0) {
        return;
    }
    lastLegendSignature = signature;

    if (typeof legendContainer.replaceChildren === 'function') {
        legendContainer.replaceChildren();
    } else {
        legendContainer.textContent = ''; // Clear existing legend
    }

    // Bolt: Use index-based loop instead of .forEach() to prevent closure allocation and reduce GC overhead
    for (let i = 0; i < series.length; i++) {
        const s = series[i];
        const item = document.createElement('div');
        item.className = 'legend-item';
        item.dataset.series = s.key;

        const swatch = document.createElement('span');
        swatch.className = 'legend-swatch';
        swatch.style.background = 'none';
        swatch.style.backgroundColor = s.color;
        swatch.style.border = '';

        const label = document.createElement('span');
        label.textContent = s.name;

        item.appendChild(swatch);
        item.appendChild(label);

        // Skip click events for stacked charts (composition, sectors, geography, marketcap)
        if (
            transactionState.activeChart !== 'composition' &&
            transactionState.activeChart !== 'compositionAbs' &&
            transactionState.activeChart !== 'sectors' &&
            transactionState.activeChart !== 'sectorsAbs' &&
            transactionState.activeChart !== 'geography' &&
            transactionState.activeChart !== 'geographyAbs' &&
            transactionState.activeChart !== 'marketcap' &&
            transactionState.activeChart !== 'marketcapAbs'
        ) {
            item.addEventListener('click', () => {
                if (
                    transactionState.activeChart === 'performance' ||
                    transactionState.activeChart === 'drawdown' ||
                    transactionState.activeChart === 'rolling' ||
                    transactionState.activeChart === 'volatility' ||
                    transactionState.activeChart === 'beta'
                ) {
                    // Special handling for performance chart
                    if (s.key === '^LZ') {
                        return; // Portfolio line ('^LZ') is not toggleable
                    }

                    const benchmarks = ['^GSPC', '^IXIC', '^DJI', '^SSEC', '^HSI', '^N225'];
                    if (benchmarks.includes(s.key)) {
                        const isDisabled = item.classList.toggle('legend-disabled');
                        const isVisible = !isDisabled;

                        // Hide other benchmarks for a "radio button" style interaction
                        // Bolt: Use index-based loop instead of .forEach()
                        for (let j = 0; j < benchmarks.length; j++) {
                            const benchmark = benchmarks[j];
                            if (benchmark !== s.key) {
                                transactionState.chartVisibility[benchmark] = false;
                                const otherItem = legendContainer.querySelector(
                                    `[data-series="${benchmark}"]`
                                );
                                if (otherItem) {
                                    otherItem.classList.add('legend-disabled');
                                }
                            }
                        }

                        transactionState.chartVisibility[s.key] = isVisible;
                        legendState.performanceDirty = true; // Mark legend as needing update
                    }
                } else {
                    // Normal behavior for other charts (like Contribution)
                    const isDisabled = item.classList.toggle('legend-disabled');
                    // We need setChartVisibility here, or access transactionState directly
                    transactionState.chartVisibility[s.key] = !isDisabled;
                    legendState.contributionDirty = true; // Set flag to redraw legend
                }

                // Redraw the chart to apply visibility changes
                if (typeof chartManager.redraw === 'function') {
                    chartManager.redraw();
                }
            });
        } // End of conditional for non-composition charts

        if (transactionState.chartVisibility[s.key] === false) {
            item.classList.add('legend-disabled');
        }

        legendContainer.appendChild(item);
    }
}

// --- Crosshair Event Handling ---

let pointerCanvas = null;
let pointerEventsAttached = false;
let containerPointerBound = false;
let viewportListenersBound = false;
let crosshairChartManager = null;

const VALID_CHART_KEYS = new Set([
    'performance',
    'composition',
    'compositionAbs',
    'sectors',
    'sectorsAbs',
    'geography',
    'geographyAbs',
    'marketcap',
    'marketcapAbs',
    'concentration',
    'pe',
    'contribution',
    'fx',
    'drawdown',
    'drawdownAbs',
    'rolling',
    'volatility',
    'beta',
    'yield',
]);

function getActiveChartKey() {
    const active = transactionState.activeChart || 'contribution';
    return VALID_CHART_KEYS.has(active) ? active : 'contribution';
}

function getActiveLayout() {
    const key = getActiveChartKey();
    return chartLayouts[key];
}

let redrawRafId = null;

function requestChartRedraw() {
    if (crosshairChartManager && typeof crosshairChartManager.redraw === 'function') {
        if (!redrawRafId) {
            redrawRafId = requestAnimationFrame(() => {
                if (crosshairChartManager && typeof crosshairChartManager.redraw === 'function') {
                    crosshairChartManager.redraw();
                }
                redrawRafId = null;
            });
        }
    }
}

/**
 * Repaint the crosshair layer for the current pointer position.
 *
 * When the chart manager owns an overlay canvas this paints immediately (the
 * crosshair cost is a handful of strokes, so it needs no next-frame deferral
 * and the cursor tracks the pointer within the same frame). Without an overlay
 * it falls back to queueing a full chart redraw.
 */
function requestCrosshairRepaint() {
    if (typeof crosshairChartManager?.paintCrosshair === 'function') {
        crosshairChartManager.paintCrosshair();
        return;
    }
    requestChartRedraw();
}

// Pointer coordinates come from the canvas rect, cached between pointer events
// (refreshed on pointermove/down, resize and scroll) so hover-frame repaints do
// not force a style flush.
let cachedPointerRect = null;

export function invalidatePointerRect() {
    cachedPointerRect = null;
}

function getPointerRect() {
    if (!cachedPointerRect && pointerCanvas) {
        cachedPointerRect = pointerCanvas.getBoundingClientRect();
    }
    return cachedPointerRect;
}

function resolvePointerPosition(event) {
    const rect = getPointerRect();
    if (!rect) {
        return null;
    }
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function handleContainerLeave() {
    if (crosshairState.dragging) {
        return;
    }
    crosshairState.active = false;
    crosshairState.hoverTime = null;
    crosshairState.hoverY = null;
    crosshairState.rangeStart = null;
    crosshairState.rangeEnd = null;
    requestCrosshairRepaint();
}

function handlePointerMove(event) {
    if (!pointerCanvas) {
        return;
    }
    if (event.pointerType === 'touch') {
        event.preventDefault();
    }

    const layout = getActiveLayout();
    // Terminal output or other DOM above the canvas can shift its position
    // without triggering a chart redraw or window scroll event.
    invalidatePointerRect();
    const position = resolvePointerPosition(event);
    if (!layout || !position) {
        crosshairState.active = false;
        crosshairState.hoverTime = null;
        crosshairState.hoverY = null;
        requestCrosshairRepaint();
        return;
    }

    const { x, y } = position;
    const insideX = x >= layout.chartBounds.left && x <= layout.chartBounds.right;
    const insideY = y >= layout.chartBounds.top && y <= layout.chartBounds.bottom;

    if (!insideX || !insideY) {
        if (!crosshairState.dragging) {
            crosshairState.active = false;
            crosshairState.hoverTime = null;
        }
        requestCrosshairRepaint();
        return;
    }

    const time = layout.invertX ? layout.invertX(x) : null;
    if (!Number.isFinite(time)) {
        return;
    }

    crosshairState.active = true;
    crosshairState.hoverTime = time;
    crosshairState.hoverY = Math.max(
        layout.chartBounds.top,
        Math.min(y, layout.chartBounds.bottom)
    );

    // Skip range functionality for composition/sector/beta/yield/marketcap charts
    if (isRangeSelectionDisabled(layout.key)) {
        crosshairState.dragging = false;
        crosshairState.rangeStart = null;
        crosshairState.rangeEnd = null;
    } else if (crosshairState.dragging) {
        crosshairState.rangeEnd = time;
    }

    requestCrosshairRepaint();
}

function handlePointerLeave() {
    if (crosshairState.dragging) {
        return;
    }
    crosshairState.active = false;
    crosshairState.hoverTime = null;
    crosshairState.hoverY = null;
    requestCrosshairRepaint();
}

function handlePointerDown(event) {
    const layout = getActiveLayout();
    if (!layout) {
        return;
    }
    if (event.pointerType === 'touch') {
        event.preventDefault();
    }
    if (pointerCanvas && pointerCanvas.setPointerCapture) {
        pointerCanvas.setPointerCapture(event.pointerId);
    }
    invalidatePointerRect();
    const position = resolvePointerPosition(event);
    if (!position) {
        return;
    }
    const { x, y } = position;
    if (!isPointerInsideChart(x, y, layout)) {
        return;
    }
    const time = layout.invertX ? layout.invertX(x) : null;
    if (!Number.isFinite(time)) {
        return;
    }

    // Skip range functionality for composition/sector/beta/yield/marketcap charts
    if (isRangeSelectionDisabled(layout.key)) {
        crosshairState.pointerId = event.pointerId;
        crosshairState.active = true;
        crosshairState.hoverTime = time;
        crosshairState.hoverY = Math.max(
            layout.chartBounds.top,
            Math.min(y, layout.chartBounds.bottom)
        );
        crosshairState.rangeStart = null;
        crosshairState.rangeEnd = null;
        requestCrosshairRepaint();
        return;
    }

    crosshairState.pointerId = event.pointerId;
    crosshairState.active = true;
    crosshairState.dragging = true;
    crosshairState.hoverTime = time;
    crosshairState.hoverY = Math.max(
        layout.chartBounds.top,
        Math.min(y, layout.chartBounds.bottom)
    );
    crosshairState.rangeStart = time;
    crosshairState.rangeEnd = time;
    requestCrosshairRepaint();
}

function handlePointerUp(event) {
    if (pointerCanvas && pointerCanvas.releasePointerCapture) {
        try {
            pointerCanvas.releasePointerCapture(event.pointerId);
        } catch (error) {
            logger.warn('Chart interaction handling failed:', error);
            // Ignore release errors
        }
    }
    const layout = getActiveLayout();
    const position = resolvePointerPosition(event);
    if (layout && position) {
        const { x, y } = position;
        const time = layout.invertX ? layout.invertX(x) : null;
        if (Number.isFinite(time)) {
            crosshairState.hoverTime = time;
        }
        crosshairState.hoverY = Math.max(
            layout.chartBounds.top,
            Math.min(y, layout.chartBounds.bottom)
        );
    }

    // Skip range functionality for composition/sector/beta/yield/marketcap charts
    if (layout && isRangeSelectionDisabled(layout.key)) {
        crosshairState.dragging = false;
        crosshairState.rangeStart = null;
        crosshairState.rangeEnd = null;
    } else {
        crosshairState.dragging = false;
        const hasRangeSelection = hasValidRangeSelection(
            crosshairState.rangeStart,
            crosshairState.rangeEnd
        );
        if (!hasRangeSelection) {
            crosshairState.rangeStart = null;
            crosshairState.rangeEnd = null;
        }
    }

    crosshairState.pointerId = null;
    requestCrosshairRepaint();
}

function handleDoubleClick() {
    crosshairState.rangeStart = null;
    crosshairState.rangeEnd = null;
    crosshairState.hoverTime = null;
    crosshairState.hoverY = null;
    crosshairState.active = false;
    crosshairState.dragging = false;
    updateCrosshairUI(null, null);
    requestCrosshairRepaint();
}

export function attachCrosshairEvents(canvas, chartManager) {
    if (!canvas) {
        return;
    }
    pointerCanvas = canvas;
    crosshairChartManager = chartManager;
    if (pointerEventsAttached) {
        return;
    }
    invalidatePointerRect();
    canvas.addEventListener('pointerenter', invalidatePointerRect, { passive: true });
    canvas.addEventListener('pointermove', handlePointerMove, { passive: false });
    canvas.addEventListener('pointerleave', handlePointerLeave);
    canvas.addEventListener('pointerdown', handlePointerDown, { passive: false });
    canvas.addEventListener('pointerup', handlePointerUp);
    canvas.addEventListener('pointercancel', handlePointerUp);
    canvas.addEventListener('dblclick', handleDoubleClick);
    const container = canvas.closest('.chart-container');
    if (container && !containerPointerBound) {
        container.addEventListener('pointerleave', handleContainerLeave);
        containerPointerBound = true;
    }
    if (!viewportListenersBound && typeof window !== 'undefined') {
        viewportListenersBound = true;
        window.addEventListener('resize', invalidatePointerRect, { passive: true });
        window.addEventListener('scroll', invalidatePointerRect, { passive: true, capture: true });
    }
    const card = canvas.closest('.chart-card');
    if (card) {
        card.addEventListener(
            'wheel',
            (event) => {
                event.preventDefault();
            },
            { passive: false }
        );
    }
    pointerEventsAttached = true;
}

export function sortCrosshairSnapshot(seriesSnapshot) {
    const fixedOrder = {
        contribution: 1,
        balance: 2,
        appreciation: 3,
        buyVolume: 4,
        sellVolume: 5,
    };

    seriesSnapshot.sort((a, b) => {
        if (a.key in fixedOrder && b.key in fixedOrder) {
            return fixedOrder[a.key] - fixedOrder[b.key];
        }
        if (a.key in fixedOrder) {
            return -1;
        }
        if (b.key in fixedOrder) {
            return 1;
        }

        // Buy/Sell bars always at the bottom
        if (a.isBuySellBar && !b.isBuySellBar) {
            return 1;
        }
        if (!a.isBuySellBar && b.isBuySellBar) {
            return -1;
        }
        // Then by value descending
        return Math.abs(b.value) - Math.abs(a.value);
    });
}
