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
import { PERFORMANCE_SERIES_CURRENCY, BENCHMARK_GRADIENTS } from '../config.js';
import { CHART_LINE_WIDTHS, mountainFill } from '../../../config.js';
import { convertBetweenCurrencies } from '../../utils.js';
import { drawAxes, drawMountainFill, drawEndValue } from '../core.js';
import { getChartColors, createTimeInterpolator, clampTime, parseLocalDate } from '../helpers.js';
import { chartLayouts } from '../state.js';
import { drawSeriesGlow } from '../animation.js';

const MARKET_REF = '^GSPC';
const ALLOWED_BENCHMARKS = ['^GSPC', '^IXIC', '^DJI'];
const BETA_WINDOW_SIZE = 126;

function clearBetaChart(updateCrosshair) {
    stopPerformanceAnimation();
    chartLayouts.beta = null;
    if (updateCrosshair) {
        updateCrosshairUI(null, null);
    }
}

function getOrderedSeriesKeys(performanceSeries) {
    // Limit to DJI, GSPC, IXIC + Portfolio
    return Object.keys(performanceSeries)
        .filter((k) => k === '^LZ' || ALLOWED_BENCHMARKS.includes(k))
        .sort((a, b) => {
            if (a === '^LZ') {
                return -1;
            }
            if (b === '^LZ') {
                return 1;
            }
            return a.localeCompare(b);
        });
}

function ensureChartVisibilityDefaults(orderedKeys) {
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        if (transactionState.chartVisibility[key] === undefined) {
            transactionState.chartVisibility[key] = key === '^LZ' || key === '^GSPC';
        }
    }
}

function enforceSingleBenchmarkRule() {
    const visibleBenchmarks = ALLOWED_BENCHMARKS.filter(
        (b) => transactionState.chartVisibility[b] === true
    );
    if (visibleBenchmarks.length > 1) {
        const toHide = visibleBenchmarks.slice(1);
        for (let i = 0; i < toHide.length; i++) {
            transactionState.chartVisibility[toHide[i]] = false;
        }
    }
}

function computeDailyReturns(performanceSeries, orderedKeys, selectedCurrency) {
    const returnsMap = {};
    for (let i = 0; i < orderedKeys.length; i++) {
        const key = orderedKeys[i];
        const points = performanceSeries[key] || [];
        const sourceCurrency = PERFORMANCE_SERIES_CURRENCY[key] || 'USD';
        const returns = [];
        for (let j = 1; j < points.length; j++) {
            const startVal = convertBetweenCurrencies(
                Number(points[j - 1].value),
                sourceCurrency,
                points[j - 1].date,
                selectedCurrency
            );
            const endVal = convertBetweenCurrencies(
                Number(points[j].value),
                sourceCurrency,
                points[j].date,
                selectedCurrency
            );
            if (startVal !== 0) {
                returns.push({
                    date: points[j].date,
                    time: parseLocalDate(points[j].date).getTime(),
                    val: endVal / startVal - 1,
                });
            }
        }
        returnsMap[key] = returns;
    }
    return returnsMap;
}

function computeAssetBetaData(key, marketReturns, assetReturnMap, windowSize) {
    const betaData = [];

    // Master timeline from market returns
    for (let i = windowSize - 1; i < marketReturns.length; i++) {
        if (key === MARKET_REF) {
            betaData.push({ date: marketReturns[i].date, value: 1.0 });
            continue;
        }

        // Bolt: Optimize O(N * W) slice/array allocations by iterating indices directly over marketReturns array
        const startIdx = i - windowSize + 1;
        let n = 0;
        let mSum = 0;
        let aSum = 0;

        // First pass to compute sum and valid counts directly
        for (let j = startIdx; j <= i; j++) {
            const mR = marketReturns[j];
            const aVal = assetReturnMap.get(mR.date);
            if (aVal !== undefined) {
                n++;
                mSum += mR.val;
                aSum += aVal;
            }
        }

        if (n < windowSize * 0.8) {
            continue;
        }

        const mMean = mSum / n;
        const aMean = aSum / n;

        let cov = 0;
        let mVar = 0;

        // Second pass to compute variance and covariance
        for (let j = startIdx; j <= i; j++) {
            const mR = marketReturns[j];
            const aVal = assetReturnMap.get(mR.date);
            if (aVal !== undefined) {
                const mDiff = mR.val - mMean;
                cov += (aVal - aMean) * mDiff;
                mVar += mDiff * mDiff;
            }
        }

        const beta = mVar < 1e-12 ? 0 : cov / mVar;
        betaData.push({
            date: marketReturns[i].date,
            value: beta,
        });
    }
    return betaData;
}

function computeAllBetaSeries(returnsMap, orderedKeys, windowSize) {
    const marketReturns = returnsMap[MARKET_REF];
    const allPossibleSeries = [];
    for (let k = 0; k < orderedKeys.length; k++) {
        const key = orderedKeys[k];
        const assetReturns = returnsMap[key];
        if (!assetReturns) {
            continue;
        }

        const assetReturnMap = new Map();
        for (let i = 0; i < assetReturns.length; i++) {
            const r = assetReturns[i];
            assetReturnMap.set(r.date, r.val);
        }

        const betaData = computeAssetBetaData(key, marketReturns, assetReturnMap, windowSize);
        if (betaData.length > 0) {
            allPossibleSeries.push({
                key,
                name: key,
                data: betaData,
            });
        }
    }
    return allPossibleSeries;
}

function filterSeriesByDateRange(seriesToDraw, filterFrom, filterTo) {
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

// Bolt: Use explicit O(N) loop instead of chained .map() and Math.max(...spread) to eliminate GC overhead and avoid call stack limits
function computePointExtents(allPoints) {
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
    return { minTime, maxTime, dataMin, dataMax };
}

function drawBetaReferenceLine(ctx, padding, plotWidth, plotHeight, yScale) {
    // Draw reference line at Beta = 1.0
    const y1 = yScale(1.0);
    if (y1 < padding.top || y1 > padding.top + plotHeight) {
        return;
    }
    ctx.save();
    ctx.setLineDash([5, 5]);
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.15)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padding.left, y1);
    ctx.lineTo(padding.left + plotWidth, y1);
    ctx.stroke();
    ctx.restore();
}

function buildSeriesDrawOrder(filteredSeries) {
    return filteredSeries.slice().sort((a, b) => {
        if (a.key === '^LZ') {
            return 1;
        }
        if (b.key === '^LZ') {
            return -1;
        }
        return 0;
    });
}

function resolveSeriesColor(series, colors, colorMap) {
    const gradientStops = BENCHMARK_GRADIENTS[series.key];
    return {
        gradientStops,
        resolvedColor: gradientStops
            ? gradientStops[1]
            : colorMap[series.key] || colors.contribution,
    };
}

function strokeSeriesPath(
    ctx,
    coords,
    resolvedColor,
    gradientStops,
    padding,
    plotWidth,
    lineThickness
) {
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
}

function drawSingleBetaSeries(ctx, series, drawCtx) {
    if (series.data.length === 0) {
        return null;
    }

    // Use raw points for Beta to ensure statistical accuracy (no smoothing)
    const points = series.data.map((p) => ({ date: parseLocalDate(p.date), value: p.value }));
    const { gradientStops, resolvedColor } = resolveSeriesColor(
        series,
        drawCtx.colors,
        drawCtx.colorMap
    );

    const coords = points.map((p) => ({
        x: drawCtx.xScale(p.date.getTime()),
        y: drawCtx.yScale(p.value),
        time: p.date.getTime(),
        value: p.value,
    }));

    if (mountainFill.enabled) {
        drawMountainFill(ctx, coords, drawCtx.yScale(drawCtx.yMin), {
            color: resolvedColor,
            colorStops: gradientStops || [resolvedColor, resolvedColor],
            opacityTop: 0.2,
            opacityBottom: 0,
            bounds: drawCtx.chartBounds,
        });
    }

    strokeSeriesPath(
        ctx,
        coords,
        resolvedColor,
        gradientStops,
        drawCtx.padding,
        drawCtx.plotWidth,
        drawCtx.lineThickness
    );

    let glowed = false;
    if (isAnimationEnabled('performance')) {
        drawSeriesGlow(
            ctx,
            { coords, color: resolvedColor, lineWidth: drawCtx.lineThickness },
            {
                basePhase: drawCtx.animationPhase,
                seriesIndex: drawCtx.glowIndex,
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
            x: coords[coords.length - 1].x,
            y: coords[coords.length - 1].y,
            value: points[points.length - 1].value,
            coords,
            points: coords.map((c) => ({ time: c.time, value: c.value })),
        },
        glowed,
    };
}

function drawBetaEndValueLabels(ctx, renderedSeries, isMobile, padding, plotWidth, plotHeight) {
    for (let i = 0; i < renderedSeries.length; i++) {
        const s = renderedSeries[i];
        drawEndValue(
            ctx,
            s.x,
            s.y,
            s.value,
            s.color,
            isMobile,
            padding,
            plotWidth,
            plotHeight,
            (v) => v.toFixed(2),
            true,
            []
        );
    }
}

function resolveChartMetrics(canvas) {
    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const padding = isMobile
        ? { top: 15, right: 20, bottom: 35, left: 50 }
        : { top: 20, right: 30, bottom: 48, left: 70 };
    return {
        isMobile,
        padding,
        plotWidth: canvas.offsetWidth - padding.left - padding.right,
        plotHeight: canvas.offsetHeight - padding.top - padding.bottom,
    };
}

function resolveDateFilters() {
    const { chartDateRange } = transactionState;
    return {
        filterFrom: chartDateRange.from ? parseLocalDate(chartDateRange.from) : null,
        filterTo: chartDateRange.to ? parseLocalDate(chartDateRange.to) : null,
    };
}

function computeYBounds(dataMin, dataMax) {
    const valueRange = dataMax - dataMin;
    const yPadding = Math.max(valueRange * 0.1, 0.2);
    return {
        yMin: Math.max(0, dataMin - yPadding),
        yMax: dataMax + yPadding,
    };
}

function createScales(padding, plotWidth, plotHeight, minTime, maxTime, yMin, yMax) {
    const xScale = (t) =>
        padding.left +
        (maxTime === minTime ? plotWidth / 2 : ((t - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (v) =>
        padding.top +
        plotHeight -
        (yMax === yMin ? plotHeight / 2 : ((v - yMin) / (yMax - yMin)) * plotHeight);
    return { xScale, yScale };
}

function buildBetaColorMap() {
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

function buildBetaChartLayout(
    renderedSeries,
    minTime,
    maxTime,
    padding,
    chartBounds,
    xScale,
    yScale,
    plotWidth
) {
    return {
        key: 'beta',
        minTime,
        maxTime,
        valueType: 'number',
        padding,
        chartBounds,
        xScale,
        yScale,
        invertX: (pixelX) => {
            const clampedX = Math.max(padding.left, Math.min(padding.left + plotWidth, pixelX));
            const ratio = (clampedX - padding.left) / plotWidth;
            return clampTime(minTime + ratio * (maxTime - minTime), minTime, maxTime);
        },
        series: renderedSeries.map((s) => ({
            key: s.key,
            label: `${s.name}`,
            color: s.color,
            getValueAtTime: createTimeInterpolator(s.points),
            formatValue: (v) => v.toFixed(3),
        })),
    };
}

function updateBetaLegend(allPossibleSeries, colorMap, colors, chartManager) {
    if (!legendState.performanceDirty) {
        return;
    }
    const legendSeries = allPossibleSeries.map((s) => ({
        key: s.key,
        name: s.name,
        color: colorMap[s.key] || colors.contribution,
    }));
    updateLegend(legendSeries, chartManager);
    legendState.performanceDirty = false;
}

function scheduleBetaAnimation(chartManager, glowCount) {
    if (isAnimationEnabled('performance') && glowCount > 0) {
        schedulePerformanceAnimation(chartManager);
    } else {
        stopPerformanceAnimation();
    }
}

export async function drawBetaChart(ctx, chartManager, timestamp) {
    const performanceSeries =
        transactionState.performanceSeries && typeof transactionState.performanceSeries === 'object'
            ? transactionState.performanceSeries
            : {};
    const selectedCurrency = transactionState.selectedCurrency || 'USD';

    const { chartVisibility } = transactionState;
    stopContributionAnimation();
    stopFxAnimation();

    if (Object.keys(performanceSeries).length === 0) {
        clearBetaChart(true);
        return;
    }

    if (!performanceSeries[MARKET_REF]) {
        clearBetaChart(false);
        return;
    }

    const orderedKeys = getOrderedSeriesKeys(performanceSeries);
    ensureChartVisibilityDefaults(orderedKeys);
    enforceSingleBenchmarkRule();

    const returnsMap = computeDailyReturns(performanceSeries, orderedKeys, selectedCurrency);
    const marketReturns = returnsMap[MARKET_REF];
    if (!marketReturns || marketReturns.length < 20) {
        chartLayouts.beta = null;
        return;
    }

    const allPossibleSeries = computeAllBetaSeries(returnsMap, orderedKeys, BETA_WINDOW_SIZE);

    const visibility = chartVisibility || {};
    const seriesToDraw = allPossibleSeries.filter((s) => visibility[s.key] !== false);

    if (seriesToDraw.length === 0) {
        clearBetaChart(true);
        return;
    }

    const { isMobile, padding, plotWidth, plotHeight } = resolveChartMetrics(ctx.canvas);
    const { filterFrom, filterTo } = resolveDateFilters();

    const { filteredSeries, allPoints } = filterSeriesByDateRange(
        seriesToDraw,
        filterFrom,
        filterTo
    );
    if (allPoints.length === 0) {
        stopPerformanceAnimation();
        return;
    }

    const extents = computePointExtents(allPoints);
    const { maxTime, dataMin, dataMax } = extents;
    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    // A filtered view starts at the range's lower bound when it falls after the
    // first rolling-beta point.
    const minTime = Number.isFinite(filterFromTime)
        ? Math.max(extents.minTime, filterFromTime)
        : extents.minTime;
    const { yMin, yMax } = computeYBounds(dataMin, dataMax);
    const { xScale, yScale } = createScales(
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
        (v) => v.toFixed(1),
        true
    );

    drawBetaReferenceLine(ctx, padding, plotWidth, plotHeight, yScale);

    const animationPhase = advancePerformanceAnimation(timestamp);
    const rootStyles =
        typeof window !== 'undefined' ? window.getComputedStyle(document.documentElement) : null;
    const colors = getChartColors(rootStyles);
    const colorMap = buildBetaColorMap();

    const lineThickness = CHART_LINE_WIDTHS.performance ?? 2;
    const renderedSeries = [];

    const chartBounds = {
        top: padding.top,
        bottom: padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };

    const seriesForDrawing = buildSeriesDrawOrder(filteredSeries);
    const drawCtx = {
        xScale,
        yScale,
        yMin,
        colors,
        colorMap,
        chartBounds,
        padding,
        plotWidth,
        lineThickness,
        animationPhase,
        isMobile,
        glowIndex: 0,
    };

    for (let i = 0; i < seriesForDrawing.length; i++) {
        const result = drawSingleBetaSeries(ctx, seriesForDrawing[i], drawCtx);
        if (result) {
            renderedSeries.push(result.rendered);
            if (result.glowed) {
                drawCtx.glowIndex += 1;
            }
        }
    }

    scheduleBetaAnimation(chartManager, drawCtx.glowIndex);

    if (getShowChartLabels()) {
        drawBetaEndValueLabels(ctx, renderedSeries, isMobile, padding, plotWidth, plotHeight);
    }

    chartLayouts.beta = buildBetaChartLayout(
        renderedSeries,
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth
    );

    drawCrosshairOverlay(ctx, chartLayouts.beta);

    updateBetaLegend(allPossibleSeries, colorMap, colors, chartManager);
}
