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

function clearRollingChart() {
    stopPerformanceAnimation();
    chartLayouts.rolling = null;
    updateCrosshairUI(null, null);
}

function getOrderedRollingKeys(performanceSeries) {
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

function ensureRollingVisibilityDefaults(orderedKeys) {
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        if (transactionState.chartVisibility[key] === undefined) {
            transactionState.chartVisibility[key] = key === '^LZ' || key === '^GSPC';
        }
    }
}

function computeRollingSeriesForKey(key, performanceSeries, selectedCurrency) {
    const rawPoints = Array.isArray(performanceSeries[key]) ? performanceSeries[key] : [];
    const sourceCurrency = PERFORMANCE_SERIES_CURRENCY[key] || 'USD';

    // Pre-parse dates to avoid repeated Date object creation
    // Bolt: Replaced chained .map().filter() with a single inline loop
    const points = [];
    for (let i = 0; i < rawPoints.length; i++) {
        const p = rawPoints[i];
        const parsedDate = parseLocalDate(p.date);
        if (parsedDate !== null) {
            points.push({
                ...p,
                parsedDate,
            });
        }
    }

    const rollingData = [];

    // Use a sliding window approach to find the start point (closest to 1 year ago)
    let j = 0;

    for (let i = 0; i < points.length; i++) {
        const currentPoint = points[i];
        const currentDate = currentPoint.parsedDate;
        const oneYearAgo = new Date(currentDate);
        oneYearAgo.setFullYear(oneYearAgo.getFullYear() - 1);

        // Advance the start pointer 'j' to find the closest point <= oneYearAgo
        // Since points are chronological, 'j' will never need to go backwards
        while (j < i && points[j + 1].parsedDate <= oneYearAgo) {
            j++;
        }

        const startPoint = points[j] && points[j].parsedDate <= oneYearAgo ? points[j] : null;

        if (startPoint && startPoint.value !== 0) {
            const startVal = convertBetweenCurrencies(
                Number(startPoint.value),
                sourceCurrency,
                startPoint.date,
                selectedCurrency
            );
            const endVal = convertBetweenCurrencies(
                Number(currentPoint.value),
                sourceCurrency,
                currentPoint.date,
                selectedCurrency
            );
            const rollingReturn = (endVal / startVal - 1) * 100;
            rollingData.push({
                date: currentPoint.date,
                value: rollingReturn,
            });
        }
    }

    return rollingData;
}

function buildVisibleRollingSeries(
    performanceSeries,
    orderedKeys,
    visibility,
    selectedCurrency,
    fxRef
) {
    const visibleSeries = [];
    for (let sIdx = 0; sIdx < orderedKeys.length; sIdx++) {
        const key = orderedKeys[sIdx];
        if (visibility[key] === false) {
            continue;
        }
        const rawPoints = Array.isArray(performanceSeries[key]) ? performanceSeries[key] : [];
        const data = getCachedSeriesData('rolling', key, rawPoints, selectedCurrency, fxRef, () =>
            computeRollingSeriesForKey(key, performanceSeries, selectedCurrency)
        );
        visibleSeries.push({
            key,
            name: key,
            data,
        });
    }
    return visibleSeries;
}

function prepareRollingPlot(canvas) {
    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const padding = getChartPadding(isMobile);
    const plotWidth = canvas.offsetWidth - padding.left - padding.right;
    const plotHeight = canvas.offsetHeight - padding.top - padding.bottom;
    return { isMobile, padding, plotWidth, plotHeight };
}

function filterRollingSeries(seriesToDraw, filterFrom, filterTo) {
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

function computeRollingTimeExtents(allPoints, filterFrom) {
    // Bolt: Replaced O(N) Array.map() + spread operator with a single inline loop for min/max
    let minTime = Infinity;
    let maxTime = -Infinity;
    let dataMin = Infinity;
    let dataMax = -Infinity;

    for (let i = 0; i < allPoints.length; i++) {
        const point = allPoints[i];
        const time = parseLocalDate(point.date).getTime();
        const value = point.value;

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

function computeRollingYRange(dataMin, dataMax) {
    const valueRange = dataMax - dataMin;
    const yPadding = Math.max(valueRange * 0.1, 5);
    return { yMin: dataMin - yPadding, yMax: dataMax + yPadding };
}

function createRollingScales(padding, plotWidth, plotHeight, minTime, maxTime, yMin, yMax) {
    const xScale = (t) =>
        padding.left +
        (maxTime === minTime ? plotWidth / 2 : ((t - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (v) =>
        padding.top +
        plotHeight -
        (yMax === yMin ? plotHeight / 2 : ((v - yMin) / (yMax - yMin)) * plotHeight);
    return { xScale, yScale };
}

function buildRollingColorMap() {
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

function sortRollingSeriesForDrawing(filteredSeries) {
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

function buildRollingSmoothedPoints(rawPoints) {
    const smoothingConfig = getSmoothingConfig('performance');

    // Bolt: Optimize array allocation
    const mapRawPoints = new Array(rawPoints.length);
    for (let i = 0; i < rawPoints.length; i++) {
        const p = rawPoints[i];
        mapRawPoints[i] = { x: parseLocalDate(p.date).getTime(), y: p.value };
    }

    let points;
    if (smoothingConfig) {
        const smoothed = smoothFinancialData(mapRawPoints, smoothingConfig, true);
        points = new Array(smoothed.length);
        for (let i = 0; i < smoothed.length; i++) {
            points[i] = { date: parseLocalDate(smoothed[i].x), value: smoothed[i].y };
        }
    } else {
        points = new Array(rawPoints.length);
        for (let i = 0; i < rawPoints.length; i++) {
            const p = rawPoints[i];
            points[i] = { date: parseLocalDate(p.date), value: p.value };
        }
    }
    return points;
}

function drawRollingSeriesLine(
    ctx,
    series,
    {
        xScale,
        yScale,
        padding,
        plotWidth,
        lineThickness,
        chartBounds,
        baselineY,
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

    const points = buildRollingSmoothedPoints(series.data);

    const gradientStops = BENCHMARK_GRADIENTS[series.key];
    const resolvedColor = gradientStops
        ? gradientStops[1]
        : colorMap[series.key] || colors.contribution;

    const coords = new Array(points.length);
    for (let i = 0; i < points.length; i++) {
        const p = points[i];
        coords[i] = {
            x: xScale(p.date.getTime()),
            y: yScale(p.value),
            time: p.date.getTime(),
            value: p.value,
        };
    }

    if (mountainFill.enabled) {
        drawMountainFill(ctx, coords, baselineY, {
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

    const renderedPoints = new Array(coords.length);
    for (let j = 0; j < coords.length; j++) {
        renderedPoints[j] = { time: coords[j].time, value: coords[j].value };
    }

    const rendered = {
        key: series.key,
        name: series.name,
        color: resolvedColor,
        x: coords[coords.length - 1].x,
        y: coords[coords.length - 1].y,
        value: points[points.length - 1].value,
        coords,
        points: renderedPoints,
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

function scheduleRollingAnimationIfNeeded(animationEnabled, glowIndex, chartManager) {
    if (animationEnabled && glowIndex > 0) {
        schedulePerformanceAnimation(chartManager);
    } else {
        stopPerformanceAnimation();
    }
}

function drawRollingEndLabels(ctx, renderedSeries, isMobile, padding, plotWidth, plotHeight) {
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

function buildRollingLayout({
    minTime,
    maxTime,
    padding,
    chartBounds,
    xScale,
    yScale,
    plotWidth,
    renderedSeries,
}) {
    const layoutSeries = new Array(renderedSeries.length);
    for (let i = 0; i < renderedSeries.length; i++) {
        const s = renderedSeries[i];
        layoutSeries[i] = {
            key: s.key,
            label: s.name,
            color: s.color,
            getValueAtTime: createTimeInterpolator(s.points),
            formatValue: (v) => `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`,
            formatDelta: (delta, percent) => formatPercentInline(percent ?? delta),
        };
    }
    return {
        key: 'rolling',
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
        series: layoutSeries,
    };
}

function updateRollingLegendIfDirty(orderedKeys, colorMap, colors, chartManager) {
    if (!legendState.performanceDirty) {
        return;
    }
    const legendSeries = new Array(orderedKeys.length);
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        legendSeries[i] = {
            key,
            name: key,
            color: colorMap[key] || colors.contribution,
        };
    }
    updateLegend(legendSeries, chartManager);
    legendState.performanceDirty = false;
}

export async function drawRollingChart(ctx, chartManager, timestamp) {
    const performanceSeries =
        transactionState.performanceSeries && typeof transactionState.performanceSeries === 'object'
            ? transactionState.performanceSeries
            : {};
    const selectedCurrency = transactionState.selectedCurrency || 'USD';

    const { chartVisibility } = transactionState;
    stopContributionAnimation();
    stopFxAnimation();
    if (Object.keys(performanceSeries).length === 0) {
        clearRollingChart();
        return;
    }

    const orderedKeys = getOrderedRollingKeys(performanceSeries);
    ensureRollingVisibilityDefaults(orderedKeys);

    const visibility = chartVisibility || {};
    // Transform cumulative TWRR into rolling 1Y returns for visible series only,
    // caching per (points, selectedCurrency, fxRef) across legend toggles.
    const seriesToDraw = buildVisibleRollingSeries(
        performanceSeries,
        orderedKeys,
        visibility,
        selectedCurrency,
        transactionState.fxRatesByCurrency
    );

    if (seriesToDraw.length === 0) {
        clearRollingChart();
        return;
    }

    const canvas = ctx.canvas;
    const { isMobile, padding, plotWidth, plotHeight } = prepareRollingPlot(canvas);

    const { chartDateRange } = transactionState;
    const filterFrom = chartDateRange.from ? parseLocalDate(chartDateRange.from) : null;
    const filterTo = chartDateRange.to ? parseLocalDate(chartDateRange.to) : null;

    const { filteredSeries, allPoints } = filterRollingSeries(seriesToDraw, filterFrom, filterTo);
    if (allPoints.length === 0) {
        stopPerformanceAnimation();
        return;
    }

    const { minTime, maxTime, dataMin, dataMax } = computeRollingTimeExtents(allPoints, filterFrom);
    const { yMin, yMax } = computeRollingYRange(dataMin, dataMax);

    const { xScale, yScale } = createRollingScales(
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
    const colorMap = buildRollingColorMap();

    const lineThickness = CHART_LINE_WIDTHS.performance ?? 2;
    const renderedSeries = [];
    let glowIndex = 0;

    const chartBounds = {
        top: padding.top,
        bottom: padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };

    const baselineY = yScale(0);
    const seriesForDrawing = sortRollingSeriesForDrawing(filteredSeries);

    const animationEnabled = isAnimationEnabled('performance');
    for (let sIdx = 0; sIdx < seriesForDrawing.length; sIdx++) {
        const result = drawRollingSeriesLine(ctx, seriesForDrawing[sIdx], {
            xScale,
            yScale,
            padding,
            plotWidth,
            lineThickness,
            chartBounds,
            baselineY,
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

    scheduleRollingAnimationIfNeeded(animationEnabled, glowIndex, chartManager);

    const showChartLabels = getShowChartLabels();
    if (showChartLabels) {
        drawRollingEndLabels(ctx, renderedSeries, isMobile, padding, plotWidth, plotHeight);
    }

    chartLayouts.rolling = buildRollingLayout({
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        renderedSeries,
    });

    drawCrosshairOverlay(ctx, chartLayouts.rolling);

    updateRollingLegendIfDirty(orderedKeys, colorMap, colors, chartManager);
}
