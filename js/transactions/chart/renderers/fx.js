import { transactionState, getShowChartLabels } from '../../state.js';
import {
    stopPerformanceAnimation,
    stopContributionAnimation,
    stopFxAnimation,
    scheduleFxAnimation,
    advanceFxAnimation,
    isAnimationEnabled,
    drawSeriesGlow,
} from '../animation.js';
import { updateCrosshairUI, drawCrosshairOverlay, updateLegend } from '../interaction.js';
import { FX_CURRENCY_ORDER, FX_LINE_COLORS, FX_GRADIENTS } from '../config.js';
import { CHART_LINE_WIDTHS, mountainFill } from '../../../config.js';
import { convertBetweenCurrencies } from '../../utils.js';
import { drawAxes, drawMountainFill, drawEndValue, computePercentTickInfo } from '../core.js';
import {
    getSmoothingConfig,
    createTimeInterpolator,
    formatPercentInline,
    formatFxValue,
    clampTime,
    lightenColor,
    darkenColor,
    parseLocalDate,
} from '../helpers.js';
import { smoothFinancialData } from '../../../utils/smoothing.js';
import { chartLayouts } from '../state.js';

function buildFxSeriesPoints(normalizedBase, currency, dateSource) {
    const points = [];
    for (let i = 0; i < dateSource.length; i++) {
        const { date } = dateSource[i];
        const value = convertBetweenCurrencies(1, normalizedBase, date, currency);
        if (Number.isFinite(value)) {
            const parsedDate = parseLocalDate(date);
            if (parsedDate && !Number.isNaN(parsedDate.getTime())) {
                points.push({ date: parsedDate, value });
            }
        }
    }
    return points;
}

export function buildFxChartSeries(baseCurrency) {
    const fxRates = transactionState.fxRatesByCurrency || {};
    const normalizedBase = typeof baseCurrency === 'string' ? baseCurrency.toUpperCase() : 'USD';
    const baseEntry = fxRates[normalizedBase];
    const seriesList = [];

    for (let j = 0; j < FX_CURRENCY_ORDER.length; j++) {
        const currency = FX_CURRENCY_ORDER[j];
        if (currency === normalizedBase) {
            continue;
        }

        const targetEntry = fxRates[currency];
        if (!targetEntry && currency !== 'USD') {
            continue;
        }
        const dateSource =
            (currency === 'USD'
                ? baseEntry?.sorted
                : targetEntry?.sorted || baseEntry?.sorted || []) || [];
        if (dateSource.length === 0) {
            continue;
        }
        const points = buildFxSeriesPoints(normalizedBase, currency, dateSource);
        if (!points.length) {
            continue;
        }
        const key = `FX_${normalizedBase}_${currency}`;
        if (transactionState.chartVisibility[key] === undefined) {
            transactionState.chartVisibility[key] = true;
        }
        const color = FX_LINE_COLORS[currency] || '#FF8E53';
        seriesList.push({
            key,
            base: normalizedBase,
            quote: currency,
            label: `${currency}`,
            color,
            data: points,
        });
    }

    return seriesList;
}

function clearFxChart(emptyState, showEmptyState) {
    if (showEmptyState && emptyState) {
        emptyState.style.display = 'block';
    }
    chartLayouts.fx = null;
    updateCrosshairUI(null, null);
    stopFxAnimation();
}

function resolveFxFilterFrom(filterFrom) {
    if (filterFrom) {
        return filterFrom;
    }
    // If no explicit filter (like 'all'), clamp to the exact first date of the portfolio.
    // This ensures the 0% baseline and the x-axis start match the other portfolio charts.
    let earliestTime = null;
    if (transactionState.portfolioSeries && transactionState.portfolioSeries.length > 0) {
        const firstDate =
            transactionState.portfolioSeries[0].date ||
            transactionState.portfolioSeries[0].tradeDate;
        const parsed = parseLocalDate(firstDate);
        if (parsed && !Number.isNaN(parsed.getTime())) {
            earliestTime = parsed.getTime();
        }
    }
    if (earliestTime !== null) {
        return new Date(earliestTime);
    }
    // Safe fallback if portfolio data is inexplicably absent
    return new Date(Date.UTC(new Date().getFullYear(), 0, 1));
}

function normalizeFxSeriesPercent(filtered) {
    // Normalize to percent change since first point
    const baseValue = filtered[0].value;
    const safeBase = Number.isFinite(baseValue) && baseValue !== 0 ? baseValue : 1;
    const percentData = new Array(filtered.length);
    for (let j = 0; j < filtered.length; j++) {
        const point = filtered[j];
        percentData[j] = {
            ...point,
            percent: ((point.value - safeBase) / safeBase) * 100,
            rawValue: point.value,
        };
    }
    return percentData;
}

function filterAndNormalizeFxSeries(seriesData, filterFrom, filterTo) {
    const filteredSeries = [];
    for (let i = 0; i < seriesData.length; i++) {
        const series = seriesData[i];
        const filtered = [];
        for (let j = 0; j < series.data.length; j++) {
            const point = series.data[j];
            const date = point.date;
            if ((!filterFrom || date >= filterFrom) && (!filterTo || date <= filterTo)) {
                filtered.push(point);
            }
        }

        if (filtered.length > 0) {
            filteredSeries.push({ ...series, data: normalizeFxSeriesPercent(filtered) });
        }
    }
    return filteredSeries;
}

function computeFxTimeExtents(filteredSeries) {
    let minTime = Infinity;
    let maxTime = -Infinity;
    let dataMin = Infinity;
    let dataMax = -Infinity;

    for (let i = 0; i < filteredSeries.length; i++) {
        const series = filteredSeries[i];
        for (let j = 0; j < series.data.length; j++) {
            const point = series.data[j];
            const time = point.date.getTime();
            if (Number.isFinite(time)) {
                minTime = Math.min(minTime, time);
                maxTime = Math.max(maxTime, time);
            }
            if (Number.isFinite(point.percent)) {
                dataMin = Math.min(dataMin, point.percent);
                dataMax = Math.max(dataMax, point.percent);
            }
        }
    }
    return { minTime, maxTime, dataMin, dataMax };
}

function resolveFxYRange(dataMin, dataMax) {
    const paddingValue = Math.max((dataMax - dataMin) * 0.05, 0.05);
    let yMin = dataMin - paddingValue;
    let yMax = dataMax + paddingValue;

    const percentTickInfo = computePercentTickInfo(yMin, yMax);
    const displayRange = yMax - yMin;
    if (
        Number.isFinite(displayRange) &&
        displayRange > 0 &&
        percentTickInfo.tickSpacing > 0 &&
        displayRange >= percentTickInfo.tickSpacing * 0.4
    ) {
        yMin = percentTickInfo.startTick;
        yMax = percentTickInfo.endTick;
    }
    return { yMin, yMax };
}

function createFxScales(padding, plotWidth, plotHeight, minTime, maxTime, yMin, yMax) {
    const xScale = (t) =>
        padding.left +
        (maxTime === minTime ? plotWidth / 2 : ((t - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (v) =>
        padding.top +
        plotHeight -
        (yMax === yMin ? plotHeight / 2 : ((v - yMin) / (yMax - yMin)) * plotHeight);
    return { xScale, yScale };
}

function buildFxLineCoords(smoothed, rawPoints, xScale, yScale) {
    const coords = new Array(smoothed.length);
    const seriesPoints = new Array(smoothed.length);
    const rawSeriesPoints = new Array(smoothed.length);
    for (let i = 0; i < smoothed.length; i++) {
        const point = smoothed[i];
        const source = rawPoints[i] || rawPoints[rawPoints.length - 1];

        const rawVal = source?.raw ?? source?.y ?? point.y;

        coords[i] = {
            x: xScale(point.x),
            y: yScale(point.y),
            time: point.x,
            value: point.y,
            rawValue: rawVal,
        };

        seriesPoints[i] = { time: point.x, value: point.y };
        rawSeriesPoints[i] = { time: point.x, value: rawVal };
    }
    return { coords, seriesPoints, rawSeriesPoints };
}

function drawFxSeriesLine(ctx, series, drawCtx) {
    const visibility = transactionState.chartVisibility[series.key];
    if (visibility === false) {
        return { status: 'skipped' };
    }

    const {
        xScale,
        yScale,
        padding,
        plotWidth,
        plotHeight,
        chartBounds,
        isMobile,
        showChartLabels,
        fxAnimationEnabled,
        animationPhase,
    } = drawCtx;

    const smoothingConfig = getSmoothingConfig('performance');

    // Bolt: Eliminate chained Array map allocations in render loops
    // Impact: Eliminates O(N) intermediate array allocations per animation frame, reducing GC pauses.
    const nData = series.data.length;
    const rawPoints = new Array(nData);
    for (let i = 0; i < nData; i++) {
        const point = series.data[i];
        rawPoints[i] = {
            x: point.date.getTime(),
            y: point.percent,
            raw: point.rawValue,
        };
    }

    const smoothed = smoothingConfig
        ? smoothFinancialData(rawPoints, smoothingConfig, true)
        : rawPoints;

    const nSmoothed = smoothed.length;
    if (nSmoothed === 0) {
        return { status: 'aborted' };
    }

    const { coords, seriesPoints, rawSeriesPoints } = buildFxLineCoords(
        smoothed,
        rawPoints,
        xScale,
        yScale
    );

    const baseColor = series.color;
    const gradientStops = FX_GRADIENTS[series.quote] || FX_GRADIENTS[series.label] || null;
    const darkColor = gradientStops ? gradientStops[0] : darkenColor(baseColor, 0.15);
    const lightColor = gradientStops ? gradientStops[1] : lightenColor(baseColor, 0.2);
    const strokeGradient = ctx.createLinearGradient(padding.left, 0, padding.left + plotWidth, 0);
    strokeGradient.addColorStop(0, darkColor);
    strokeGradient.addColorStop(1, lightColor);

    if (mountainFill.enabled) {
        drawMountainFill(ctx, coords, yScale(0), {
            color: baseColor,
            colorStops: [darkColor, lightColor],
            opacityTop: 0.3,
            opacityBottom: 0,
            bounds: chartBounds,
        });
    }

    ctx.beginPath();
    for (let j = 0; j < coords.length; j++) {
        const coord = coords[j];
        if (j === 0) {
            ctx.moveTo(coord.x, coord.y);
        } else {
            ctx.lineTo(coord.x, coord.y);
        }
    }
    ctx.lineWidth = CHART_LINE_WIDTHS.fx ?? 2;
    ctx.strokeStyle = strokeGradient;
    ctx.stroke();

    if (showChartLabels) {
        const lastCoord = coords[coords.length - 1];
        const bounds = drawEndValue(
            ctx,
            lastCoord.x,
            lastCoord.y,
            lastCoord.value,
            lightColor,
            isMobile,
            padding,
            plotWidth,
            plotHeight,
            formatPercentInline,
            true,
            drawCtx.labelBounds
        );
        if (bounds) {
            drawCtx.labelBounds.push(bounds);
        }
    }

    let glowed = false;
    if (fxAnimationEnabled) {
        drawSeriesGlow(
            ctx,
            { coords, color: lightColor, lineWidth: 2 },
            {
                basePhase: animationPhase,
                seriesIndex: drawCtx.glowIndex,
                isMobile,
                chartKey: 'fx',
            }
        );
        glowed = true;
    }

    return {
        status: 'rendered',
        rendered: {
            key: series.key,
            label: series.label,
            color: lightColor,
            points: seriesPoints,
            rawPoints: rawSeriesPoints,
        },
        glowed,
    };
}

function buildFxCrosshairSeries(renderedSeries) {
    const result = new Array(renderedSeries.length);
    for (let i = 0; i < renderedSeries.length; i++) {
        const series = renderedSeries[i];
        const rawInterpolator = createTimeInterpolator(series.rawPoints || []);
        result[i] = {
            key: series.key,
            label: series.label,
            color: series.color,
            getValueAtTime: createTimeInterpolator(series.points || []),
            getRawValueAtTime: rawInterpolator,
            formatValue: (value, time) => {
                const raw = rawInterpolator(time);
                const percentText = formatPercentInline(value);
                if (!Number.isFinite(raw)) {
                    return percentText;
                }
                return `${formatFxValue(raw)} (${percentText})`;
            },
            formatDelta: (delta, percentChange, startTime, endTime) => {
                const startRaw = rawInterpolator(startTime);
                const endRaw = rawInterpolator(endTime);
                const rawDelta =
                    Number.isFinite(startRaw) && Number.isFinite(endRaw) ? endRaw - startRaw : null;
                const percentText = Number.isFinite(percentChange)
                    ? formatPercentInline(percentChange)
                    : formatPercentInline(delta);
                if (Number.isFinite(rawDelta) && Math.abs(rawDelta) > 1e-6) {
                    const rawText = `${rawDelta >= 0 ? '+' : '−'}${formatFxValue(
                        Math.abs(rawDelta)
                    )}`;
                    return `${rawText} (${percentText})`;
                }
                return percentText;
            },
        };
    }
    return result;
}

function buildFxCrosshairLayout(layoutCtx) {
    const { minTime, maxTime, padding, chartBounds, xScale, yScale, plotWidth, renderedSeries } =
        layoutCtx;
    return {
        key: 'fx',
        minTime,
        maxTime,
        valueType: 'percent',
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
        series: buildFxCrosshairSeries(renderedSeries),
    };
}

function scheduleFxAnim(chartManager, fxAnimationEnabled, glowIndex) {
    if (fxAnimationEnabled && glowIndex > 0) {
        scheduleFxAnimation(chartManager);
    } else {
        stopFxAnimation();
    }
}

function updateFxLegend(renderedSeries, chartManager) {
    const legendEntries = new Array(renderedSeries.length);
    for (let i = 0; i < renderedSeries.length; i++) {
        const series = renderedSeries[i];
        legendEntries[i] = {
            key: series.key,
            name: series.label,
            color: series.color,
        };
    }
    updateLegend(legendEntries, chartManager);
}

function hasValidFxTimeRange(minTime, maxTime) {
    return Number.isFinite(minTime) && Number.isFinite(maxTime) && minTime !== maxTime;
}

function hasValidFxDataRange(dataMin, dataMax) {
    return Number.isFinite(dataMin) && Number.isFinite(dataMax);
}

function applyFxFilterFromTime(minTime, filterFrom) {
    // Ensure minTime aligns with filter start for correct x-axis labels
    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    if (Number.isFinite(filterFromTime)) {
        return Math.max(minTime, filterFromTime);
    }
    return minTime;
}

export function drawFxChart(ctx, chartManager, timestamp) {
    stopPerformanceAnimation();
    stopContributionAnimation();
    const fxAnimationEnabled = isAnimationEnabled('fx');
    const animationPhase = fxAnimationEnabled ? advanceFxAnimation(timestamp) : 0;
    const emptyState = document.getElementById('runningAmountEmpty');
    const baseCurrency = (transactionState.selectedCurrency || 'USD').toUpperCase();
    const seriesData = buildFxChartSeries(baseCurrency);

    if (!seriesData.length) {
        clearFxChart(emptyState, true);
        return;
    }
    if (emptyState) {
        emptyState.style.display = 'none';
    }

    const { chartDateRange } = transactionState;
    const filterFrom = resolveFxFilterFrom(
        chartDateRange.from ? parseLocalDate(chartDateRange.from) : null
    );
    const filterTo = chartDateRange.to ? parseLocalDate(chartDateRange.to) : null;

    const filteredSeries = filterAndNormalizeFxSeries(seriesData, filterFrom, filterTo);

    if (!filteredSeries.length) {
        clearFxChart(emptyState, true);
        return;
    }

    const isMobile = window.innerWidth <= 768;
    const padding = isMobile
        ? { top: 15, right: 20, bottom: 35, left: 60 }
        : { top: 20, right: 30, bottom: 48, left: 80 };
    const plotWidth = ctx.canvas.offsetWidth - padding.left - padding.right;
    const plotHeight = ctx.canvas.offsetHeight - padding.top - padding.bottom;
    const chartBounds = {
        top: padding.top,
        bottom: padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };

    const extents = computeFxTimeExtents(filteredSeries);

    if (!hasValidFxTimeRange(extents.minTime, extents.maxTime)) {
        clearFxChart(emptyState, false);
        return;
    }
    const minTime = applyFxFilterFromTime(extents.minTime, filterFrom);
    const { maxTime, dataMin, dataMax } = extents;

    if (!hasValidFxDataRange(dataMin, dataMax)) {
        clearFxChart(emptyState, false);
        return;
    }

    const { yMin, yMax } = resolveFxYRange(dataMin, dataMax);
    const { xScale, yScale } = createFxScales(
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        yMin,
        yMax
    );

    drawAxes(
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
        (v) => `${v.toFixed(0)}%`,
        false,
        { drawXAxis: true, drawYAxis: true },
        transactionState.selectedCurrency || 'USD',
        true
    );

    const showChartLabels = getShowChartLabels();
    const renderedSeries = [];
    const drawCtx = {
        ctx,
        xScale,
        yScale,
        padding,
        plotWidth,
        plotHeight,
        chartBounds,
        isMobile,
        showChartLabels,
        fxAnimationEnabled,
        animationPhase,
        labelBounds: [],
        glowIndex: 0,
    };
    for (let i = 0; i < filteredSeries.length; i++) {
        const result = drawFxSeriesLine(ctx, filteredSeries[i], drawCtx);
        if (result.status === 'aborted') {
            return;
        }
        if (result.status !== 'rendered') {
            continue;
        }
        renderedSeries.push(result.rendered);
        if (result.glowed) {
            drawCtx.glowIndex += 1;
        }
    }

    if (!renderedSeries.length) {
        clearFxChart(emptyState, false);
        return;
    }

    chartLayouts.fx = buildFxCrosshairLayout({
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        renderedSeries,
    });

    scheduleFxAnim(chartManager, fxAnimationEnabled, drawCtx.glowIndex);

    drawCrosshairOverlay(ctx, chartLayouts.fx);

    updateFxLegend(renderedSeries, chartManager);
}
