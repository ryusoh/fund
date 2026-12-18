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
import { drawSeriesGlow } from '../animation.js';

function clearVolatilityChart() {
    stopPerformanceAnimation();
    chartLayouts.volatility = null;
    updateCrosshairUI(null, null);
}

function getOrderedVolatilityKeys(performanceSeries) {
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

function ensureVolatilityVisibilityDefaults(orderedKeys) {
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        if (transactionState.chartVisibility[key] === undefined) {
            transactionState.chartVisibility[key] = key === '^LZ' || key === '^GSPC';
        }
    }
}

function computeVolatilitySeriesForKey(key, performanceSeries, selectedCurrency) {
    const points = Array.isArray(performanceSeries[key]) ? performanceSeries[key] : [];
    const sourceCurrency = PERFORMANCE_SERIES_CURRENCY[key] || 'USD';

    // 1. Convert cumulative values once per point and calculate daily returns
    const dailyReturns = [];
    let prevVal =
        points.length > 0
            ? convertBetweenCurrencies(
                  Number(points[0].value),
                  sourceCurrency,
                  points[0].date,
                  selectedCurrency
              )
            : 0;
    for (let i = 1; i < points.length; i++) {
        const endVal = convertBetweenCurrencies(
            Number(points[i].value),
            sourceCurrency,
            points[i].date,
            selectedCurrency
        );

        if (prevVal !== 0) {
            const ret = endVal / prevVal - 1;
            dailyReturns.push({
                date: points[i].date,
                value: ret,
            });
        }
        prevVal = endVal;
    }

    // 2. Calculate rolling standard deviation of daily returns (90-day window)
    const volatilityData = [];
    const windowSize = 90;

    // Bolt: Optimize O(N * W) slice allocations by iterating indices directly over dailyReturns array
    for (let i = windowSize - 1; i < dailyReturns.length; i++) {
        let sum = 0;
        const startIdx = i - windowSize + 1;

        for (let j = startIdx; j <= i; j++) {
            sum += dailyReturns[j].value;
        }
        const mean = sum / windowSize;

        let varianceSum = 0;
        for (let j = startIdx; j <= i; j++) {
            const diff = dailyReturns[j].value - mean;
            varianceSum += diff * diff;
        }
        const variance = varianceSum / (windowSize - 1);

        const dailyStdDev = Math.sqrt(variance);

        // Annualize (multiply by sqrt(252))
        const annualizedVolatility = dailyStdDev * Math.sqrt(252) * 100; // in percentage

        volatilityData.push({
            date: dailyReturns[i].date,
            value: annualizedVolatility,
        });
    }

    return volatilityData;
}

function buildVisibleVolatilitySeries(
    performanceSeries,
    orderedKeys,
    visibility,
    selectedCurrency,
    fxRef
) {
    // Transform cumulative TWRR into 90-day annualized rolling volatility for visible series only,
    // caching per (points, selectedCurrency, fxRef) across legend toggles.
    const visibleSeries = [];
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        if (visibility[key] === false) {
            continue;
        }
        const points = Array.isArray(performanceSeries[key]) ? performanceSeries[key] : [];
        const data = getCachedSeriesData('volatility', key, points, selectedCurrency, fxRef, () =>
            computeVolatilitySeriesForKey(key, performanceSeries, selectedCurrency)
        );
        visibleSeries.push({
            key,
            name: key,
            data,
        });
    }
    return visibleSeries;
}

function prepareVolatilityPlot(canvas) {
    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const padding = getChartPadding(isMobile);
    const plotWidth = canvas.offsetWidth - padding.left - padding.right;
    const plotHeight = canvas.offsetHeight - padding.top - padding.bottom;
    return { isMobile, padding, plotWidth, plotHeight };
}

function filterVolatilitySeries(seriesToDraw, filterFrom, filterTo) {
    const filteredSeries = [];
    const allPoints = [];
    for (let i = 0; i < seriesToDraw.length; i++) {
        const s = seriesToDraw[i];
        const validData = [];
        for (let j = 0; j < s.data.length; j++) {
            const d = s.data[j];
            const dt = parseLocalDate(d.date);
            if ((!filterFrom || dt >= filterFrom) && (!filterTo || dt <= filterTo)) {
                validData.push(d);
                allPoints.push(d);
            }
        }
        filteredSeries.push({ ...s, data: validData });
    }
    return { filteredSeries, allPoints };
}

function computeVolatilityTimeExtents(allPoints, filterFrom) {
    // Bolt: Use explicit O(N) loop instead of chained .map() and Math.max(...spread) to eliminate GC overhead and avoid call stack limits
    let minTime = Infinity;
    let maxTime = -Infinity;
    let dataMin = Infinity;
    let dataMax = -Infinity;

    for (let i = 0; i < allPoints.length; i++) {
        const time = parseLocalDate(allPoints[i].date).getTime();
        const value = allPoints[i].value;
        if (time < minTime) {
            minTime = time;
        }
        if (time > maxTime) {
            maxTime = time;
        }
        if (value < dataMin) {
            dataMin = value;
        }
        if (value > dataMax) {
            dataMax = value;
        }
    }

    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    if (Number.isFinite(filterFromTime)) {
        minTime = Math.max(minTime, filterFromTime);
    }
    return { minTime, maxTime, dataMin, dataMax };
}

function computeVolatilityYRange(dataMin, dataMax) {
    const valueRange = dataMax - dataMin;
    const yPaddingTop = Math.max(valueRange * 0.1, 5);
    // Add small buffer to bottom so 0 is not on the axis
    const yMin = -0.5;
    const yMax = dataMax + yPaddingTop;
    return { yMin, yMax };
}

function createVolatilityScales(padding, plotWidth, plotHeight, minTime, maxTime, yMin, yMax) {
    const xScale = (t) =>
        padding.left +
        (maxTime === minTime ? plotWidth / 2 : ((t - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (v) =>
        padding.top +
        plotHeight -
        (yMax === yMin ? plotHeight / 2 : ((v - yMin) / (yMax - yMin)) * plotHeight);
    return { xScale, yScale };
}

function buildVolatilityColorMap() {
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

function sortVolatilitySeriesForDrawing(filteredSeries) {
    return filteredSeries.slice().sort((a, b) => {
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

function buildVolatilitySmoothedPoints(rawPoints) {
    const smoothingConfig = getSmoothingConfig('performance');
    // Optimize array allocation and eliminate chained .map() for GC reduction
    const mapRawPoints = new Array(rawPoints.length);
    for (let j = 0; j < rawPoints.length; j++) {
        mapRawPoints[j] = {
            x: parseLocalDate(rawPoints[j].date).getTime(),
            y: rawPoints[j].value,
        };
    }
    const smoothedPoints = smoothingConfig
        ? smoothFinancialData(mapRawPoints, smoothingConfig, true)
        : rawPoints.map((p) => ({ x: parseLocalDate(p.date).getTime(), y: p.value }));

    const points = new Array(smoothedPoints.length);
    for (let j = 0; j < smoothedPoints.length; j++) {
        points[j] = { date: parseLocalDate(smoothedPoints[j].x), value: smoothedPoints[j].y };
    }
    return points;
}

function drawVolatilitySeriesLine(
    ctx,
    series,
    {
        xScale,
        yScale,
        padding,
        plotWidth,
        lineThickness,
        chartBounds,
        yMin,
        colorMap,
        colors,
        animationEnabled,
        animationPhase,
        glowIndex,
        isMobile,
    }
) {
    if (series.data.length === 0) {
        return null;
    }

    const points = buildVolatilitySmoothedPoints(series.data);

    const gradientStops = BENCHMARK_GRADIENTS[series.key];
    const resolvedColor = gradientStops
        ? gradientStops[1]
        : colorMap[series.key] || colors.contribution;

    const coords = points.map((p) => ({
        x: xScale(p.date.getTime()),
        y: yScale(p.value),
        time: p.date.getTime(),
        value: p.value,
    }));

    if (mountainFill.enabled) {
        drawMountainFill(ctx, coords, yScale(yMin), {
            color: resolvedColor,
            colorStops: gradientStops || [resolvedColor, resolvedColor],
            opacityTop: 0.35,
            opacityBottom: 0,
            bounds: chartBounds,
        });
    }

    ctx.beginPath();
    for (let idx = 0; idx < coords.length; idx++) {
        const c = coords[idx];
        if (idx === 0) {
            ctx.moveTo(c.x, c.y);
        } else {
            ctx.lineTo(c.x, c.y);
        }
    }
    ctx.strokeStyle = resolvedColor;
    if (gradientStops) {
        const grad = ctx.createLinearGradient(padding.left, 0, padding.left + plotWidth, 0);
        grad.addColorStop(0, gradientStops[0]);
        grad.addColorStop(1, gradientStops[1]);
        ctx.strokeStyle = grad;
    }
    ctx.lineWidth = lineThickness;
    ctx.stroke();

    const rendered = {
        key: series.key,
        name: series.name,
        color: resolvedColor,
        x: coords[coords.length - 1].x,
        y: coords[coords.length - 1].y,
        value: points[points.length - 1].value,
        coords,
        points: coords.map((c) => ({ time: c.time, value: c.value })),
    };

    let glowed = false;
    if (animationEnabled) {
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

function scheduleVolatilityAnimationIfNeeded(animationEnabled, glowIndex, chartManager) {
    if (animationEnabled && glowIndex > 0) {
        schedulePerformanceAnimation(chartManager);
    } else {
        stopPerformanceAnimation();
    }
}

function drawVolatilityEndLabels(ctx, renderedSeries, isMobile, padding, plotWidth, plotHeight) {
    const labelBounds = [];
    for (let i = 0; i < renderedSeries.length; i++) {
        const s = renderedSeries[i];
        const bounds = drawEndValue(
            ctx,
            s.x,
            s.y,
            s.value,
            s.color,
            isMobile,
            padding,
            plotWidth,
            plotHeight,
            (v) => `${v.toFixed(1)}%`,
            true,
            labelBounds
        );
        if (bounds) {
            labelBounds.push(bounds);
        }
    }
}

function buildVolatilityLayout({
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
        key: 'volatility',
        minTime,
        maxTime,
        valueType: 'percent',
        padding,
        chartBounds,
        xScale,
        yScale,
        invertX: (pixelX) => {
            const clampedX = Math.max(padding.left, Math.min(padding.left + plotWidth, pixelX));
            if (plotWidth <= 0 || maxTime === minTime) {
                return minTime;
            }
            const ratio = (clampedX - padding.left) / plotWidth;
            return clampTime(minTime + ratio * (maxTime - minTime), minTime, maxTime);
        },
        series: renderedSeries.map((s) => ({
            key: s.key,
            label: s.name,
            color: s.color,
            getValueAtTime: createTimeInterpolator(s.points),
            formatValue: (v) => `${v.toFixed(2)}%`,
            formatDelta: (delta, percent) => formatPercentInline(percent ?? delta),
        })),
    };
}

function updateVolatilityLegendIfDirty(orderedKeys, colorMap, colors, chartManager) {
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

export async function drawVolatilityChart(ctx, chartManager, timestamp) {
    const performanceSeries =
        transactionState.performanceSeries && typeof transactionState.performanceSeries === 'object'
            ? transactionState.performanceSeries
            : {};
    const selectedCurrency = transactionState.selectedCurrency || 'USD';

    const { chartVisibility } = transactionState;
    stopContributionAnimation();
    stopFxAnimation();
    if (Object.keys(performanceSeries).length === 0) {
        clearVolatilityChart();
        return;
    }

    const orderedKeys = getOrderedVolatilityKeys(performanceSeries);
    ensureVolatilityVisibilityDefaults(orderedKeys);

    const visibility = chartVisibility || {};
    const seriesToDraw = buildVisibleVolatilitySeries(
        performanceSeries,
        orderedKeys,
        visibility,
        selectedCurrency,
        transactionState.fxRatesByCurrency
    );

    if (seriesToDraw.length === 0) {
        clearVolatilityChart();
        return;
    }

    const canvas = ctx.canvas;
    const { isMobile, padding, plotWidth, plotHeight } = prepareVolatilityPlot(canvas);

    const { chartDateRange } = transactionState;
    const filterFrom = chartDateRange.from ? parseLocalDate(chartDateRange.from) : null;
    const filterTo = chartDateRange.to ? parseLocalDate(chartDateRange.to) : null;

    const { filteredSeries, allPoints } = filterVolatilitySeries(
        seriesToDraw,
        filterFrom,
        filterTo
    );
    if (allPoints.length === 0) {
        stopPerformanceAnimation();
        return;
    }

    const { minTime, maxTime, dataMin, dataMax } = computeVolatilityTimeExtents(
        allPoints,
        filterFrom
    );
    const { yMin, yMax } = computeVolatilityYRange(dataMin, dataMax);

    const { xScale, yScale } = createVolatilityScales(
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

    const animationPhase = advancePerformanceAnimation(timestamp);
    const rootStyles =
        typeof window !== 'undefined' ? window.getComputedStyle(document.documentElement) : null;
    const colors = getChartColors(rootStyles);
    const colorMap = buildVolatilityColorMap();

    const lineThickness = CHART_LINE_WIDTHS.performance ?? 2;
    const renderedSeries = [];
    let glowIndex = 0;

    const chartBounds = {
        top: padding.top,
        bottom: padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };

    const seriesForDrawing = sortVolatilitySeriesForDrawing(filteredSeries);

    const animationEnabled = isAnimationEnabled('performance');
    for (let i = 0; i < seriesForDrawing.length; i++) {
        const result = drawVolatilitySeriesLine(ctx, seriesForDrawing[i], {
            xScale,
            yScale,
            padding,
            plotWidth,
            lineThickness,
            chartBounds,
            yMin,
            colorMap,
            colors,
            animationEnabled,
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

    scheduleVolatilityAnimationIfNeeded(animationEnabled, glowIndex, chartManager);

    const showChartLabels = getShowChartLabels();
    if (showChartLabels) {
        drawVolatilityEndLabels(ctx, renderedSeries, isMobile, padding, plotWidth, plotHeight);
    }

    chartLayouts.volatility = buildVolatilityLayout({
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        renderedSeries,
    });

    drawCrosshairOverlay(ctx, chartLayouts.volatility);

    updateVolatilityLegendIfDirty(orderedKeys, colorMap, colors, chartManager);
}
