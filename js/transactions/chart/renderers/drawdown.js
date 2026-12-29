import { transactionState, getShowChartLabels } from '../../state.js';
import { publishedPoints } from '../../sessionReturns.js';
import { chartLayouts } from '../state.js';
import { mountainFill, CHART_LINE_WIDTHS } from '../../../config.js';
import { BENCHMARK_GRADIENTS, PERFORMANCE_SERIES_CURRENCY, getChartPadding } from '../config.js';
import { convertBetweenCurrencies } from '../../utils.js';
import { drawAxes, drawMountainFill, drawEndValue } from '../core.js';
import {
    getChartColors,
    createTimeInterpolator,
    clampTime,
    parseLocalDate,
    getCachedSeriesData,
} from '../helpers.js';
import { updateCrosshairUI, updateLegend, drawCrosshairOverlay } from '../interaction.js';
import {
    stopContributionAnimation,
    stopFxAnimation,
    stopPerformanceAnimation,
    isAnimationEnabled,
    advancePerformanceAnimation,
    drawSeriesGlow,
    schedulePerformanceAnimation,
} from '../animation.js';

export function buildDrawdownSeries(series) {
    if (!Array.isArray(series) || series.length === 0) {
        return [];
    }

    // Sort by date/transactionId to ensure correct order
    const sortedSeries = [...series].sort((a, b) => {
        const timeA = parseLocalDate(a.date || a.tradeDate).getTime();
        const timeB = parseLocalDate(b.date || b.tradeDate).getTime();
        if (timeA !== timeB) {
            return timeA - timeB;
        }
        return (a.transactionId ?? 0) - (b.transactionId ?? 0);
    });

    const drawdownSeries = [];
    let highWaterMark = -Infinity;

    for (const point of sortedSeries) {
        const value = Number(point.value ?? point.amount); // Handle both value and amount keys
        if (!Number.isFinite(value)) {
            continue;
        }

        if (value > highWaterMark) {
            highWaterMark = value;
        }

        const date = point.date || point.tradeDate;
        // Avoid division by zero or negative high water marks (logic assumes value >= 0 generally)
        // If highWaterMark is <= 0 (e.g. only losses or shorts?), logic assumes long-only portfolio for standard HWM.
        // Standard drawdown formula: (Value - Peak) / Peak
        const safePeak = highWaterMark > 0 ? highWaterMark : 1;
        const drawdown = ((value - highWaterMark) / safePeak) * 100;

        drawdownSeries.push({
            date: parseLocalDate(date),
            value: drawdown,
            rawValue: value,
            peak: highWaterMark,
        });
    }

    return drawdownSeries;
}

function clearDrawdownChart() {
    stopPerformanceAnimation();
    chartLayouts.drawdown = null;
    updateCrosshairUI(null, null);
}

function resolveDrawdownGeometry(canvas) {
    const isMobile = window.innerWidth <= 768;
    const padding = getChartPadding(isMobile);
    return {
        isMobile,
        padding,
        plotWidth: canvas.offsetWidth - padding.left - padding.right,
        plotHeight: canvas.offsetHeight - padding.top - padding.bottom,
    };
}

function resolveDrawdownDateFilters() {
    const { chartDateRange } = transactionState;
    return {
        filterFrom: chartDateRange.from ? parseLocalDate(chartDateRange.from) : null,
        filterTo: chartDateRange.to ? parseLocalDate(chartDateRange.to) : null,
    };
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

function ensureDrawdownVisibilityDefaults(orderedKeys) {
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        if (transactionState.chartVisibility[key] === undefined) {
            transactionState.chartVisibility[key] = key === '^LZ' || key === '^GSPC';
        }
    }
}

function convertAndBuildDrawdownSeries(key, points, selectedCurrency) {
    const sourceCurrency = PERFORMANCE_SERIES_CURRENCY[key] || 'USD';
    const convertedPoints = new Array(points.length);
    for (let j = 0; j < points.length; j++) {
        const point = points[j];
        convertedPoints[j] = {
            date: point.date,
            value: convertBetweenCurrencies(
                Number(point.value),
                sourceCurrency,
                point.date,
                selectedCurrency
            ),
        };
    }
    return buildDrawdownSeries(convertedPoints);
}

function buildVisibleDrawdownSeries(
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
        const points = publishedPoints(performanceSeries[key]);
        const data = getCachedSeriesData('drawdown', key, points, selectedCurrency, fxRef, () =>
            convertAndBuildDrawdownSeries(key, points, selectedCurrency)
        );
        visibleSeries.push({
            key,
            name: key,
            data,
        });
    }
    return visibleSeries;
}

function filterDrawdownSeriesByDateRange(seriesToDraw, filterFrom, filterTo) {
    const filteredSeries = [];
    const allPoints = [];
    for (let i = 0; i < seriesToDraw.length; i++) {
        const s = seriesToDraw[i];
        const validData = [];
        for (let j = 0; j < s.data.length; j++) {
            const d = s.data[j];
            const pointDate = d.date;
            if ((!filterFrom || pointDate >= filterFrom) && (!filterTo || pointDate <= filterTo)) {
                validData.push(d);
                allPoints.push(d);
            }
        }
        if (validData.length > 0) {
            filteredSeries.push({ ...s, data: validData });
        }
    }
    return { filteredSeries, allPoints };
}

// Bolt: Use explicit O(N) loop instead of chained .map() and Math.max(...spread) to eliminate GC overhead and avoid call stack limits
function computeDrawdownTimeExtents(allPoints, filterFrom) {
    let minTime = Infinity;
    let maxTime = -Infinity;
    let dataMin = Infinity;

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
    }

    // Ensure minTime aligns with filter start for correct x-axis labels
    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    if (Number.isFinite(filterFromTime)) {
        minTime = Math.max(minTime, filterFromTime);
    }
    return { minTime, maxTime, dataMin };
}

function resolveDrawdownYRange(dataMin) {
    // Y-axis: 0 at top, most negative at bottom; yMax is fixed at 0
    const yMax = 0;
    let yMin = dataMin;

    // Add padding to bottom
    const range = Math.abs(yMax - yMin);
    const paddingVal = Math.max(range * 0.05, 1);
    yMin -= paddingVal;
    return { yMin, yMax };
}

function createDrawdownScales(padding, plotWidth, plotHeight, minTime, maxTime, yMin, yMax) {
    const xScale = (t) =>
        padding.left +
        (maxTime === minTime ? plotWidth / 2 : ((t - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (v) => padding.top + plotHeight - ((v - yMin) / (yMax - yMin)) * plotHeight;
    return { xScale, yScale };
}

function buildDrawdownColorMap(colors) {
    return {
        // Benchmark colors for percentage mode
        '^LZ': BENCHMARK_GRADIENTS['^LZ']?.[1] || colors.portfolio,
        '^GSPC': BENCHMARK_GRADIENTS['^GSPC']?.[1] || '#4caf50',
        '^IXIC': BENCHMARK_GRADIENTS['^IXIC']?.[1] || '#ff9800',
        '^DJI': BENCHMARK_GRADIENTS['^DJI']?.[1] || '#2196f3',
        '^SSEC': BENCHMARK_GRADIENTS['^SSEC']?.[1] || '#e91e63',
        '^HSI': BENCHMARK_GRADIENTS['^HSI']?.[1] || '#9c27b0',
        '^N225': BENCHMARK_GRADIENTS['^N225']?.[1] || '#00bcd4',
    };
}

function drawDrawdownSeriesLine(series, xScale, yScale, glowIndex, drawCtx) {
    const { ctx, padding, plotWidth, chartBounds, zeroLineY, lineThickness, colors, colorMap } =
        drawCtx;
    const resolvedColor = colorMap[series.key] || colors.contribution;
    const gradientStops = BENCHMARK_GRADIENTS[series.key];

    if (gradientStops) {
        const gradient = ctx.createLinearGradient(padding.left, 0, padding.left + plotWidth, 0);
        gradient.addColorStop(0, gradientStops[0]);
        gradient.addColorStop(1, gradientStops[1]);
        ctx.strokeStyle = gradient;
    } else {
        ctx.strokeStyle = resolvedColor;
    }

    const coords = new Array(series.data.length);
    for (let i = 0; i < series.data.length; i++) {
        const point = series.data[i];
        const time = parseLocalDate(point.date).getTime();
        coords[i] = {
            x: xScale(time),
            y: yScale(point.value),
            time,
            value: point.value,
        };
    }

    // "Underwater" fill: fill area between line and 0
    if (mountainFill.enabled) {
        drawMountainFill(ctx, coords, zeroLineY, {
            color: resolvedColor,
            colorStops: gradientStops || [resolvedColor, resolvedColor],
            opacityTop: 0.05,
            opacityBottom: 0.35,
            bounds: chartBounds,
        });
    }

    ctx.beginPath();
    for (let idx = 0; idx < coords.length; idx++) {
        const coord = coords[idx];
        if (idx === 0) {
            ctx.moveTo(coord.x, coord.y);
        } else {
            ctx.lineTo(coord.x, coord.y);
        }
    }
    ctx.lineWidth = lineThickness;
    ctx.stroke();

    const renderedPoints = new Array(coords.length);
    for (let j = 0; j < coords.length; j++) {
        renderedPoints[j] = { time: coords[j].time, value: coords[j].value };
    }

    let glowed = false;
    if (drawCtx.performanceAnimationEnabled) {
        drawSeriesGlow(
            ctx,
            { coords, color: resolvedColor, lineWidth: lineThickness },
            {
                basePhase: drawCtx.animationPhase,
                seriesIndex: glowIndex,
                isMobile: drawCtx.isMobile,
                chartKey: 'performance',
            }
        );
        glowed = true;
    }

    return {
        rendered: {
            key: series.key,
            name: series.name,
            color: resolvedColor,
            points: renderedPoints,
        },
        glowed,
    };
}

function scheduleDrawdownAnimation(chartManager, performanceAnimationEnabled, glowIndex) {
    if (performanceAnimationEnabled && glowIndex > 0) {
        schedulePerformanceAnimation(chartManager);
    } else if (!performanceAnimationEnabled) {
        stopPerformanceAnimation();
    }
}

function drawDrawdownEndLabels(ctx, seriesToDraw, colorMap, colors, labelCtx) {
    const showChartLabels = getShowChartLabels();
    if (!showChartLabels) {
        return;
    }
    const { xScale, yScale, isMobile, padding, plotWidth, plotHeight } = labelCtx;
    const labelBounds = [];
    for (let i = 0; i < seriesToDraw.length; i++) {
        const series = seriesToDraw[i];
        const lastData = series.data[series.data.length - 1];
        if (!lastData) {
            continue;
        }
        const x = xScale(parseLocalDate(lastData.date).getTime());
        const y = yScale(lastData.value);
        const resolvedColor = colorMap[series.key] || colors.contribution;

        const formatter = (v) => `${v.toFixed(2)}%`;

        const bounds = drawEndValue(
            ctx,
            x,
            y,
            lastData.value,
            resolvedColor,
            isMobile,
            padding,
            plotWidth,
            plotHeight,
            formatter,
            true,
            labelBounds
        );
        if (bounds) {
            labelBounds.push(bounds);
        }
    }
}

function buildDrawdownLayout(layoutCtx) {
    const { minTime, maxTime, padding, chartBounds, xScale, yScale, plotWidth, renderedSeries } =
        layoutCtx;
    const valueFormatter = (value) => `${value.toFixed(2)}%`;

    const layoutSeries = new Array(renderedSeries.length);
    for (let i = 0; i < renderedSeries.length; i++) {
        const s = renderedSeries[i];
        layoutSeries[i] = {
            key: s.key,
            name: s.name,
            color: s.color,
            getValueAtTime: createTimeInterpolator(s.points || []),
            formatValue: valueFormatter,
            formatDelta: (d) => `${d > 0 ? '+' : ''}${d.toFixed(2)}%`,
        };
    }

    return {
        key: 'drawdown',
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
        series: layoutSeries,
    };
}

function updateDrawdownLegend(orderedKeys, colorMap, colors, chartManager) {
    const legendEntries = new Array(orderedKeys.length);
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        legendEntries[i] = {
            key,
            name: key,
            color: colorMap[key] || colors.contribution,
        };
    }
    updateLegend(legendEntries, chartManager);
}

export async function drawDrawdownChart(ctx, chartManager, timestamp) {
    const selectedCurrency = transactionState.selectedCurrency || 'USD';
    // Percentage Drawdown Chart (Benchmarks)
    // Absolute drawdown is now handled by drawContributionChart with drawdownMode=true

    stopContributionAnimation();
    stopFxAnimation();

    const { isMobile, padding, plotWidth, plotHeight } = resolveDrawdownGeometry(ctx.canvas);
    const { filterFrom, filterTo } = resolveDrawdownDateFilters();

    // ========== PERCENTAGE MODE ==========
    // Use performanceSeries (benchmark data) and calculate percentage drawdown
    const performanceSeries =
        transactionState.performanceSeries && typeof transactionState.performanceSeries === 'object'
            ? transactionState.performanceSeries
            : {};

    if (Object.keys(performanceSeries).length === 0) {
        clearDrawdownChart();
        return;
    }

    const orderedKeys = getOrderedPerformanceKeys(performanceSeries);
    ensureDrawdownVisibilityDefaults(orderedKeys);

    const { chartVisibility } = transactionState;
    const visibility = chartVisibility || {};
    let seriesToDraw = buildVisibleDrawdownSeries(
        performanceSeries,
        orderedKeys,
        visibility,
        selectedCurrency,
        transactionState.fxRatesByCurrency
    );

    if (seriesToDraw.length === 0) {
        clearDrawdownChart();
        return;
    }

    // Filter by date range
    const { filteredSeries, allPoints } = filterDrawdownSeriesByDateRange(
        seriesToDraw,
        filterFrom,
        filterTo
    );
    seriesToDraw = filteredSeries;

    if (seriesToDraw.length === 0) {
        stopPerformanceAnimation();
        return;
    }

    // ========== COMMON RENDERING LOGIC ==========

    const { minTime, maxTime, dataMin } = computeDrawdownTimeExtents(allPoints, filterFrom);
    const { yMin, yMax } = resolveDrawdownYRange(dataMin);
    const { xScale, yScale } = createDrawdownScales(
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        yMin,
        yMax
    );

    // Format Y-axis labels
    const yLabelFormatter = (v) => `${v.toFixed(0)}%`;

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
        yLabelFormatter,
        true // isPerformanceChart style for percentage mode
    );

    const performanceAnimationEnabled = isAnimationEnabled('performance');
    const animationPhase = advancePerformanceAnimation(timestamp);

    const rootStyles = window.getComputedStyle(document.documentElement);
    const colors = getChartColors(rootStyles);
    const colorMap = buildDrawdownColorMap(colors);

    const lineThickness = CHART_LINE_WIDTHS.performance ?? 2;
    const renderedSeries = [];
    let glowIndex = 0;

    const chartBounds = {
        top: padding.top,
        bottom: padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };

    const zeroLineY = yScale(0);

    const drawCtx = {
        ctx,
        padding,
        plotWidth,
        chartBounds,
        zeroLineY,
        lineThickness,
        performanceAnimationEnabled,
        animationPhase,
        isMobile,
        colors,
        colorMap,
    };

    for (let sIdx = 0; sIdx < seriesToDraw.length; sIdx++) {
        const result = drawDrawdownSeriesLine(
            seriesToDraw[sIdx],
            xScale,
            yScale,
            glowIndex,
            drawCtx
        );
        renderedSeries.push(result.rendered);
        if (result.glowed) {
            glowIndex++;
        }
    }

    if (renderedSeries.length === 0) {
        stopPerformanceAnimation();
        return;
    }

    scheduleDrawdownAnimation(chartManager, performanceAnimationEnabled, glowIndex);

    drawDrawdownEndLabels(ctx, seriesToDraw, colorMap, colors, {
        xScale,
        yScale,
        isMobile,
        padding,
        plotWidth,
        plotHeight,
    });

    // Store layout for crosshair
    chartLayouts.drawdown = buildDrawdownLayout({
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        renderedSeries,
    });

    drawCrosshairOverlay(ctx, chartLayouts.drawdown);

    updateDrawdownLegend(orderedKeys, colorMap, colors, chartManager);
}
