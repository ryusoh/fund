import { transactionState, getShowChartLabels } from '../../state.js';
import {
    stopPerformanceAnimation,
    stopContributionAnimation,
    stopFxAnimation,
    isAnimationEnabled,
    advancePerformanceAnimation,
    schedulePerformanceAnimation,
} from '../animation.js';
import {
    updateCrosshairUI,
    drawCrosshairOverlay,
    updateLegend,
    legendState,
} from '../interaction.js';
import { PERFORMANCE_SERIES_CURRENCY, BENCHMARK_GRADIENTS, getChartPadding } from '../config.js';
import { CHART_LINE_WIDTHS, mountainFill } from '../../../config.js';
import { convertBetweenCurrencies } from '../../utils.js';
import { drawAxes, drawMountainFill, drawEndValue } from '../core.js';
import {
    getChartColors,
    getSmoothingConfig,
    createTimeInterpolator,
    formatPercentInline,
    clampTime,
    parseLocalDate,
    getCachedSeriesData,
} from '../helpers.js';
import { smoothFinancialData } from '../../../utils/smoothing.js';
import { chartLayouts } from '../state.js';
// drawSeriesGlow (not glowAnimator) is the exported glow entry point in ../animation.js.

import { drawSeriesGlow } from '../animation.js';

function clearPerformanceChart() {
    stopPerformanceAnimation();
    chartLayouts.performance = null;
    updateCrosshairUI(null, null);
}

function getOrderedPerformanceKeys(performanceSeries) {
    return Object.keys(performanceSeries).sort((a, b) => {
        if (a === '^LZ') {
            return -1;
        }
        if (b === '^LZ') {
            return 1;
        }
        return a.localeCompare(b);
    });
}

function ensurePerformanceVisibilityDefaults(orderedKeys) {
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        if (transactionState.chartVisibility[key] === undefined) {
            transactionState.chartVisibility[key] = key === '^LZ' || key === '^GSPC';
        }
    }
}

function buildVisiblePerformanceSeries(
    performanceSeries,
    orderedKeys,
    visibility,
    selectedCurrency,
    fxRef
) {
    const visibleSeries = [];
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        if (visibility[key] === false) {
            continue;
        }
        const points = Array.isArray(performanceSeries[key]) ? performanceSeries[key] : [];
        const sourceCurrency = PERFORMANCE_SERIES_CURRENCY[key] || 'USD';
        const data = getCachedSeriesData('performance', key, points, selectedCurrency, fxRef, () =>
            points.map((point) => ({
                date: point.date,
                time: parseLocalDate(point.date).getTime(),
                value: convertBetweenCurrencies(
                    Number(point.value),
                    sourceCurrency,
                    point.date,
                    selectedCurrency
                ),
            }))
        );
        visibleSeries.push({
            key,
            name: points[points.length - 1]?.provisional ? key + ' (price est.)' : key,
            data,
        });
    }
    return visibleSeries;
}

function preparePerformancePlot(canvas) {
    const emptyState = document.getElementById('runningAmountEmpty');
    if (emptyState) {
        emptyState.style.display = 'none';
    }

    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const padding = getChartPadding(isMobile);
    const plotWidth = canvas.offsetWidth - padding.left - padding.right;
    const plotHeight = canvas.offsetHeight - padding.top - padding.bottom;
    return { isMobile, padding, plotWidth, plotHeight };
}

function normalizeSeriesToPercentChange(seriesToDraw, filterFrom, filterTo) {
    if (filterFrom || filterTo) {
        const filterFromTime = filterFrom ? filterFrom.getTime() : null;
        const filterToTime = filterTo ? filterTo.getTime() : null;
        // Bolt: Replaced O(N) Array .map().filter().map() with a single inline loop
        return seriesToDraw.map((series) =>
            normalizeSeriesData(series, filterFromTime, filterToTime)
        );
    }
    return seriesToDraw;
}

function normalizeSeriesData(series, filterFromTime, filterToTime) {
    const normalizedData = [];
    let startValue = 0;
    let hasStartValue = false;

    for (let j = 0; j < series.data.length; j++) {
        const d = series.data[j];
        const pointTime = Number.isFinite(d.time) ? d.time : parseLocalDate(d.date).getTime();

        if (
            (filterFromTime === null || pointTime >= filterFromTime) &&
            (filterToTime === null || pointTime <= filterToTime)
        ) {
            if (!hasStartValue) {
                startValue = d.value;
                hasStartValue = true;
            }
            normalizedData.push({
                date: d.date,
                time: pointTime,
                value: Number.isFinite(startValue) && startValue !== 0 ? d.value / startValue : 1,
            });
        }
    }

    return {
        ...series,
        data: normalizedData,
    };
}

function buildPercentSeries(normalizedSeriesToDraw) {
    const percentSeriesToDraw = [];
    const allPoints = [];
    for (let i = 0; i < normalizedSeriesToDraw.length; i++) {
        const series = normalizedSeriesToDraw[i];
        if (!Array.isArray(series.data) || series.data.length === 0) {
            percentSeriesToDraw.push({ ...series, data: [] });
            continue;
        }

        const baseValue = series.data[0].value;
        const safeBase = Number.isFinite(baseValue) && baseValue !== 0 ? baseValue : 1;
        const validData = [];
        for (let j = 0; j < series.data.length; j++) {
            const point = series.data[j];
            const newPoint = {
                ...point,
                value: (point.value / safeBase - 1) * 100,
            };
            validData.push(newPoint);
            allPoints.push(newPoint);
        }
        percentSeriesToDraw.push({ ...series, data: validData });
    }
    return { percentSeriesToDraw, allPoints };
}

function computePerformanceTimeExtents(allPoints, filterFrom) {
    // Bolt: Replaced O(N) Array.map() + spread operator with a single inline loop for min/max
    // Impact: Eliminates large intermediate array allocations and prevents Maximum Call Stack size exceeded errors on large datasets, reducing GC pressure during chart renders.
    let minTime = Infinity;
    let maxTime = -Infinity;
    let dataMin = Infinity;
    let dataMax = -Infinity;

    for (let i = 0; i < allPoints.length; i++) {
        const time = Number.isFinite(allPoints[i].time)
            ? allPoints[i].time
            : parseLocalDate(allPoints[i].date).getTime();
        const val = allPoints[i].value;
        if (time < minTime) {
            minTime = time;
        }
        if (time > maxTime) {
            maxTime = time;
        }
        if (val < dataMin) {
            dataMin = val;
        }
        if (val > dataMax) {
            dataMax = val;
        }
    }

    // Ensure minTime aligns with filter start for correct x-axis labels
    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    if (Number.isFinite(filterFromTime)) {
        minTime = Math.max(minTime, filterFromTime);
    }
    return { minTime, maxTime, dataMin, dataMax };
}

function computePerformanceYRange(dataMin, dataMax) {
    const valueRange = dataMax - dataMin;
    const yPadding = Math.max(valueRange * 0.05, 5);
    return { yMin: dataMin - yPadding, yMax: dataMax + yPadding };
}

function createPerformanceScales(padding, plotWidth, plotHeight, minTime, maxTime, yMin, yMax) {
    const xScale = (t) =>
        padding.left +
        (maxTime === minTime ? plotWidth / 2 : ((t - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (v) =>
        padding.top +
        plotHeight -
        (yMax === yMin ? plotHeight / 2 : ((v - yMin) / (yMax - yMin)) * plotHeight);
    return { xScale, yScale };
}

function buildPerformanceColorMap() {
    return {
        '^LZ': BENCHMARK_GRADIENTS['^LZ'][1],
        '^GSPC': BENCHMARK_GRADIENTS['^GSPC'][1],
        '^IXIC': BENCHMARK_GRADIENTS['^IXIC'][1],
        '^DJI': BENCHMARK_GRADIENTS['^DJI'][1],
        '^SSEC': BENCHMARK_GRADIENTS['^SSEC'][1],
        '^HSI': BENCHMARK_GRADIENTS['^HSI'][1],
        '^N225': BENCHMARK_GRADIENTS['^N225'][1],
    };
}

function sortSeriesForDrawing(percentSeriesToDraw) {
    return percentSeriesToDraw.slice().sort((a, b) => {
        const aIsPortfolio = a.key === '^LZ';
        const bIsPortfolio = b.key === '^LZ';
        if (aIsPortfolio && !bIsPortfolio) {
            return 1;
        }
        if (!aIsPortfolio && bIsPortfolio) {
            return -1;
        }
        return 0;
    });
}

function drawPerformanceSeriesLine(
    ctx,
    series,
    {
        xScale,
        yScale,
        padding,
        plotWidth,
        lineThickness,
        chartBounds,
        performanceBaselineY,
        colorMap,
        colors,
        performanceAnimationEnabled,
        animationPhase,
        glowIndex,
        isMobile,
    }
) {
    const isVisible = transactionState.chartVisibility[series.key] !== false;
    if (!isVisible || !Array.isArray(series.data) || series.data.length === 0) {
        return null;
    }

    // Apply smoothing to the series data
    const rawPoints = series.data;
    const smoothingConfig = getSmoothingConfig('performance');
    // Optimize array allocation and eliminate chained .map() for GC reduction
    const mapRawPoints = new Array(rawPoints.length);
    for (let j = 0; j < rawPoints.length; j++) {
        const raw = rawPoints[j];
        mapRawPoints[j] = {
            x: Number.isFinite(raw.time) ? raw.time : parseLocalDate(raw.date).getTime(),
            y: raw.value,
        };
    }
    const smoothedPoints = smoothingConfig
        ? smoothFinancialData(mapRawPoints, smoothingConfig, true)
        : mapRawPoints;

    const gradientStops = BENCHMARK_GRADIENTS[series.key];
    const resolvedColor = gradientStops
        ? gradientStops[1]
        : colorMap[series.key] || colors.contribution;

    if (gradientStops) {
        const gradient = ctx.createLinearGradient(padding.left, 0, padding.left + plotWidth, 0);
        gradient.addColorStop(0, gradientStops[0]);
        gradient.addColorStop(1, gradientStops[1]);
        ctx.strokeStyle = gradient;
    } else {
        ctx.strokeStyle = resolvedColor;
    }

    const coords = new Array(smoothedPoints.length);
    for (let j = 0; j < smoothedPoints.length; j++) {
        const time = smoothedPoints[j].x;
        const value = smoothedPoints[j].y;
        coords[j] = {
            x: xScale(time),
            y: yScale(value),
            time,
            value,
        };
    }

    if (mountainFill.enabled) {
        // Note: mountainFill.enabled check assumes mountainFill object is imported
        drawMountainFill(ctx, coords, performanceBaselineY, {
            color: resolvedColor,
            colorStops: gradientStops || [resolvedColor, resolvedColor],
            opacityTop: 0.35,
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
    ctx.lineWidth = lineThickness;
    ctx.stroke();

    const lastCoord = coords[coords.length - 1] || { x: 0, y: 0, value: 0 };

    const rendered = {
        key: series.key,
        name: series.name,
        color: resolvedColor,
        x: lastCoord.x,
        y: lastCoord.y,
        value: lastCoord.value,
        coords,
        points: coords.map((coord) => ({ time: coord.time, value: coord.value })),
    };

    let glowed = false;
    if (performanceAnimationEnabled) {
        drawSeriesGlow(
            ctx,
            { coords, color: resolvedColor, lineWidth: lineThickness },
            {
                basePhase: animationPhase,
                seriesIndex: glowIndex,
                isMobile,
                chartKey: 'performance',
            }
        );
        glowed = true;
    }
    return { rendered, glowed };
}

function schedulePerformanceAnimationIfNeeded(
    performanceAnimationEnabled,
    glowIndex,
    chartManager
) {
    if (performanceAnimationEnabled && glowIndex > 0) {
        schedulePerformanceAnimation(chartManager);
    } else if (!performanceAnimationEnabled) {
        stopPerformanceAnimation();
    }
}

function drawPerformanceEndLabels(ctx, renderedSeries, isMobile, padding, plotWidth, plotHeight) {
    const formatValue = (value) => `${value.toFixed(1)}%`;
    const labelBounds = [];
    for (let i = 0; i < renderedSeries.length; i++) {
        const series = renderedSeries[i];
        const { x, y, color, value } = series;

        const bounds = drawEndValue(
            ctx,
            x,
            y,
            value,
            color,
            isMobile,
            padding,
            plotWidth,
            plotHeight,
            formatValue,
            true,
            labelBounds
        );
        if (bounds) {
            labelBounds.push(bounds);
        }
    }
}

function buildPerformanceLayout({
    minTime,
    maxTime,
    padding,
    chartBounds,
    xScale,
    yScale,
    plotWidth,
    renderedSeries,
}) {
    return {
        key: 'performance',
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
        series: renderedSeries.map((series) => ({
            key: series.key,
            label: series.name,
            color: series.color,
            getValueAtTime: createTimeInterpolator(series.points || []),
            formatValue: (value) => `${value >= 0 ? '+' : ''}${value.toFixed(2)}%`,
            formatDelta: (delta, percent) =>
                formatPercentInline(percent !== null && percent !== undefined ? percent : delta),
        })),
    };
}

function updatePerformanceLegendIfDirty(orderedKeys, colorMap, colors, chartManager) {
    if (!legendState.performanceDirty) {
        return;
    }
    const legendSeries = orderedKeys.map((key) => ({
        key,
        name: key,
        color: colorMap[key] || colors.contribution,
    }));
    updateLegend(legendSeries, chartManager);
    legendState.performanceDirty = false;
}

export async function drawPerformanceChart(ctx, chartManager, timestamp) {
    const performanceSeries =
        transactionState.performanceSeries && typeof transactionState.performanceSeries === 'object'
            ? transactionState.performanceSeries
            : {};
    const selectedCurrency = transactionState.selectedCurrency || 'USD';

    const { chartVisibility } = transactionState;
    stopContributionAnimation();
    stopFxAnimation();
    if (Object.keys(performanceSeries).length === 0) {
        clearPerformanceChart();
        return;
    }

    const orderedKeys = getOrderedPerformanceKeys(performanceSeries);
    ensurePerformanceVisibilityDefaults(orderedKeys);

    const visibility = chartVisibility || {};
    const seriesToDraw = buildVisiblePerformanceSeries(
        performanceSeries,
        orderedKeys,
        visibility,
        selectedCurrency,
        transactionState.fxRatesByCurrency
    );

    if (seriesToDraw.length === 0 && orderedKeys.length > 0) {
        // Draw axes and legend only
    } else if (seriesToDraw.length === 0) {
        clearPerformanceChart();
        return;
    }

    const canvas = ctx.canvas;
    const { isMobile, padding, plotWidth, plotHeight } = preparePerformancePlot(canvas);

    const { chartDateRange } = transactionState;
    const filterFrom = chartDateRange.from ? parseLocalDate(chartDateRange.from) : null;
    const filterTo = chartDateRange.to ? parseLocalDate(chartDateRange.to) : null;

    const normalizedSeriesToDraw = normalizeSeriesToPercentChange(
        seriesToDraw,
        filterFrom,
        filterTo
    );

    const { percentSeriesToDraw, allPoints } = buildPercentSeries(normalizedSeriesToDraw);
    if (allPoints.length === 0) {
        stopPerformanceAnimation();
        return;
    }

    const { minTime, maxTime, dataMin, dataMax } = computePerformanceTimeExtents(
        allPoints,
        filterFrom
    );
    const { yMin, yMax } = computePerformanceYRange(dataMin, dataMax);

    const { xScale, yScale } = createPerformanceScales(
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
        true
    );

    const performanceAnimationEnabled = isAnimationEnabled('performance');
    const animationPhase = advancePerformanceAnimation(timestamp);

    const rootStyles =
        typeof window !== 'undefined' ? window.getComputedStyle(document.documentElement) : null;
    const colors = getChartColors(rootStyles);
    const colorMap = buildPerformanceColorMap();

    const seriesForDrawing = sortSeriesForDrawing(percentSeriesToDraw);

    const lineThickness = CHART_LINE_WIDTHS.performance ?? 2;
    const renderedSeries = [];
    let glowIndex = 0;

    const chartBounds = {
        top: padding.top,
        bottom: padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };

    const performanceBaselineY = yScale(0);

    for (let i = 0; i < seriesForDrawing.length; i++) {
        const result = drawPerformanceSeriesLine(ctx, seriesForDrawing[i], {
            xScale,
            yScale,
            padding,
            plotWidth,
            lineThickness,
            chartBounds,
            performanceBaselineY,
            colorMap,
            colors,
            performanceAnimationEnabled,
            animationPhase,
            glowIndex,
            isMobile,
        });
        if (!result) {
            continue;
        }
        renderedSeries.push(result.rendered);
        if (result.glowed) {
            glowIndex += 1;
        }
    }

    if (renderedSeries.length === 0) {
        stopPerformanceAnimation();
        return;
    }

    schedulePerformanceAnimationIfNeeded(performanceAnimationEnabled, glowIndex, chartManager);

    // getShowChartLabels is imported from state.js, matching chart.js.
    const showChartLabels = getShowChartLabels();
    if (showChartLabels) {
        drawPerformanceEndLabels(ctx, renderedSeries, isMobile, padding, plotWidth, plotHeight);
    }

    chartLayouts.performance = buildPerformanceLayout({
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        renderedSeries,
    });

    drawCrosshairOverlay(ctx, chartLayouts.performance);

    updatePerformanceLegendIfDirty(orderedKeys, colorMap, colors, chartManager);
}
