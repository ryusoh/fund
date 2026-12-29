import { logger } from '../../../utils/logger.js';
import { fetchRealTimeData } from '../../realtimeData.js';
import { transactionState, getShowChartLabels } from '../../state.js';
import { chartLayouts } from '../state.js';
import { CHART_LINE_WIDTHS, mountainFill } from '../../../config.js';
import { BENCHMARK_GRADIENTS, getChartPadding } from '../config.js';
import {
    stopPerformanceAnimation,
    stopContributionAnimation,
    stopFxAnimation,
    stopPeAnimation,
    stopConcentrationAnimation,
    stopYieldAnimation,
    isAnimationEnabled,
    advanceYieldAnimation,
    scheduleYieldAnimation,
    drawSeriesGlow,
} from '../animation.js';
import { updateLegend, drawCrosshairOverlay } from '../interaction.js';
import { drawAxes, drawEndValue, generateConcreteTicks, drawMountainFill } from '../core.js';
import { getChartColors, createTimeInterpolator, parseLocalDate } from '../helpers.js';
import {
    formatCurrencyCompact,
    formatCurrencyInline,
    convertValueToCurrency,
} from '../../utils.js';

// Data cache
let yieldDataCache = null;
let yieldDataPromise = null;
let yieldDataLoading = false; // still used locally by drawYieldChart if we don't refactor it
let yieldRealtimeMerged = false;

export function mergeRealtimeIntoYieldData(yieldData, realtime) {
    if (!Array.isArray(yieldData) || yieldData.length === 0) {
        return false;
    }
    if (!realtime || !realtime.date || !(realtime.balance > 0)) {
        return false;
    }
    const lastItem = yieldData[yieldData.length - 1];
    if (!lastItem || lastItem.date > realtime.date) {
        return false;
    }
    let baseline = null;
    for (let i = yieldData.length - 1; i >= 0; i--) {
        if (yieldData[i] && yieldData[i].date < realtime.date) {
            baseline = yieldData[i];
            break;
        }
    }
    if (!baseline || !(baseline.market_value > 0) || !(baseline.forward_yield >= 0)) {
        return false;
    }
    const impliedForwardIncome = (baseline.forward_yield / 100) * baseline.market_value;
    const forwardYield = Number(((impliedForwardIncome / realtime.balance) * 100).toFixed(4));
    const isSameDate = lastItem.date === realtime.date;
    const nextEntry = {
        ...baseline,
        date: realtime.date,
        forward_yield: forwardYield,
        market_value: Number(realtime.balance.toFixed(2)),
        daily_dividend: isSameDate ? lastItem.daily_dividend || 0 : 0,
        daily_dividends_by_ticker: isSameDate ? lastItem.daily_dividends_by_ticker || {} : {},
    };
    if (isSameDate) {
        yieldData[yieldData.length - 1] = nextEntry;
    } else {
        yieldData.push(nextEntry);
    }
    return true;
}

/**
 * Get synchronously cached yield data
 */
export function getCachedYieldData() {
    return yieldDataCache;
}

/**
 * Load yield data from the backend JSON with caching.
 */
export async function loadYieldData() {
    if (yieldDataCache) {
        return yieldDataCache;
    }
    if (yieldDataPromise) {
        return yieldDataPromise;
    }
    yieldDataPromise = (async () => {
        try {
            const response = await fetch('../data/yield_data.json');
            if (!response.ok) {
                yieldDataPromise = null;
                return null;
            }
            yieldDataCache = await response.json();
            return yieldDataCache;
        } catch (error) {
            logger.warn('Yield chart rendering failed:', error);
            yieldDataPromise = null;
            return null;
        }
    })();
    return yieldDataPromise;
}

async function ensureYieldDataLoaded(chartManager) {
    if (!yieldDataCache && !yieldDataLoading) {
        yieldDataLoading = true;
        yieldDataCache = await loadYieldData();
        yieldDataLoading = false;
        chartManager.update();
        if (yieldDataCache && !yieldRealtimeMerged) {
            yieldRealtimeMerged = true;
            fetchRealTimeData()
                .then((realtime) => {
                    if (realtime && mergeRealtimeIntoYieldData(yieldDataCache, realtime)) {
                        chartManager.update();
                    }
                })
                .catch(() => {});
        }
        return false;
    }
    return Boolean(yieldDataCache);
}

function filterYieldDataByDateRange(filterFrom, filterTo) {
    // Bolt: Replaced Array .filter() and .map() with a single inline loop
    const filteredData = [];
    for (let i = 0; i < yieldDataCache.length; i++) {
        const d = yieldDataCache[i];
        const date = parseLocalDate(d.date);
        if ((!filterFrom || date >= filterFrom) && (!filterTo || date <= filterTo)) {
            filteredData.push(d);
        }
    }
    return filteredData;
}

function computeYieldTimesAndExtents(filteredData, filterFrom) {
    const times = new Array(filteredData.length);
    for (let i = 0; i < filteredData.length; i++) {
        times[i] = parseLocalDate(filteredData[i].date).getTime();
    }
    let minTime = times[0];
    const maxTime = times[times.length - 1];

    // Ensure minTime aligns with filter start for correct x-axis labels
    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    if (Number.isFinite(filterFromTime)) {
        minTime = Math.max(minTime, filterFromTime);
    }
    return { times, minTime, maxTime };
}

function computeYieldRanges(filteredData, selectedCurrency) {
    // Y-Axis 1: Indicated Yield (%), Y-Axis 2: Gross Income (365d)
    // Bolt: Use explicit O(N) loop instead of chained .map() and Math.max(...spread) to eliminate GC overhead and avoid call stack limits
    const yields = [];
    const incomes = [];
    let rawMaxY = 1;
    let rawMaxIncome = 100;

    for (let i = 0; i < filteredData.length; i += 1) {
        const d = filteredData[i];

        const yieldVal = d.forward_yield;
        yields.push(yieldVal);
        if (yieldVal > rawMaxY) {
            rawMaxY = yieldVal;
        }

        const incomeVal = convertValueToCurrency(d.ttm_income, d.date, selectedCurrency);
        incomes.push(incomeVal);
        if (incomeVal > rawMaxIncome) {
            rawMaxIncome = incomeVal;
        }
    }

    return {
        yields,
        incomes,
        minY: 0,
        maxY: rawMaxY * 1.1,
        minIncome: 0,
        maxIncome: rawMaxIncome * 1.1,
    };
}

function createYieldScales(margin, chartWidth, chartHeight, minTime, maxTime, ranges) {
    const { minY, maxY, minIncome, maxIncome } = ranges;
    const xScale = (t) => margin.left + ((t - minTime) / (maxTime - minTime || 1)) * chartWidth;
    const yScale = (y) => margin.top + chartHeight - ((y - minY) / (maxY - minY)) * chartHeight;
    const y2Scale = (i) =>
        margin.top + chartHeight - ((i - minIncome) / (maxIncome - minIncome)) * chartHeight;
    return { xScale, yScale, y2Scale };
}

function drawYieldSecondaryAxis(
    ctx,
    yieldTicks,
    ranges,
    y2Scale,
    margin,
    chartWidth,
    chartHeight,
    selectedCurrency,
    isMobile,
    monoFont
) {
    const { minY, maxY, minIncome, maxIncome } = ranges;
    ctx.save();
    ctx.fillStyle = '#8b949e';
    ctx.font = isMobile ? `9px ${monoFont}` : `11px ${monoFont}`;
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';

    // Map yield tick positions to income values for aligned labels
    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation inside rendering loop
    for (let i = 0; i < yieldTicks.length; i++) {
        const yieldTick = yieldTicks[i];
        // Convert yield tick to a position (0-1 ratio)
        const ratio = (yieldTick - minY) / (maxY - minY);
        // Map that ratio to income scale
        const incomeValue = minIncome + ratio * (maxIncome - minIncome);

        // Always draw the tick at the mapped position, even if slightly outside
        // This ensures alignment with left axis grid lines
        const y = y2Scale(incomeValue);

        // Only skip if the y position is completely outside the chart area
        // Use generous padding to ensure edge ticks (top/bottom) are always visible
        const chartTop = margin.top;
        const chartBottom = margin.top + chartHeight;
        const labelPadding = 20;

        if (y >= chartTop - labelPadding && y <= chartBottom + labelPadding) {
            ctx.fillText(
                formatCurrencyCompact(Math.round(incomeValue), { currency: selectedCurrency }),
                margin.left + chartWidth - 6,
                y
            );
        }
    }
    ctx.restore();
}

function drawIncomeBars(
    ctx,
    filteredData,
    xScale,
    y2Scale,
    incomes,
    margin,
    chartWidth,
    chartHeight,
    barColor
) {
    ctx.save();
    const barWidth = Math.max(2, (chartWidth / filteredData.length) * 0.8);
    // Use portfolio color for Income bars
    ctx.fillStyle = barColor; // Semi-transparent

    ctx.beginPath();
    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation inside rendering loop
    for (let i = 0; i < filteredData.length; i++) {
        const d = filteredData[i];
        const t = parseLocalDate(d.date).getTime();
        const x = xScale(t) - barWidth / 2;
        const y = y2Scale(incomes[i]);
        const h = Math.max(0, margin.top + chartHeight - y);
        if (h > 0) {
            ctx.rect(x, y, barWidth, h);
        }
    }
    ctx.fill();
    ctx.restore();
}

function buildYieldCoords(filteredData, xScale, yScale) {
    const yieldCoords = new Array(filteredData.length);
    for (let i = 0; i < filteredData.length; i++) {
        const d = filteredData[i];
        const t = parseLocalDate(d.date).getTime();
        yieldCoords[i] = {
            x: xScale(t),
            y: yScale(d.forward_yield),
            time: t,
            value: d.forward_yield,
        };
    }
    return yieldCoords;
}

function drawYieldLine(
    ctx,
    yieldCoords,
    gradientStops,
    yieldColor,
    margin,
    chartWidth,
    chartBounds,
    yScale,
    minY
) {
    if (mountainFill.enabled) {
        drawMountainFill(ctx, yieldCoords, yScale(minY), {
            color: yieldColor,
            colorStops: gradientStops,
            opacityTop: 0.35,
            opacityBottom: 0,
            bounds: chartBounds,
        });
    }

    ctx.beginPath();

    const grad = ctx.createLinearGradient(margin.left, 0, margin.left + chartWidth, 0);
    grad.addColorStop(0, gradientStops[0]);
    grad.addColorStop(1, gradientStops[1]);
    ctx.strokeStyle = grad;

    ctx.lineWidth = CHART_LINE_WIDTHS.yield || 1;
    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation inside rendering loop
    for (let i = 0; i < yieldCoords.length; i++) {
        const c = yieldCoords[i];
        if (i === 0) {
            ctx.moveTo(c.x, c.y);
        } else {
            ctx.lineTo(c.x, c.y);
        }
    }
    ctx.stroke();
}

function buildYieldInteractionSeries(
    yieldCoords,
    incomePoints,
    yScale,
    y2Scale,
    gradientStops,
    colors
) {
    const yieldSeries = {
        key: 'Yield',
        name: 'Yield',
        label: 'Indicated Yield',
        color: gradientStops[1],
        points: yieldCoords,
        yScale,
        getValueAtTime: createTimeInterpolator(yieldCoords),
        formatValue: (v) => `${v.toFixed(2)}%`,
    };

    const incomeSeries = {
        key: 'Income',
        name: 'Income',
        label: 'Gross Income (365d)',
        color: colors.portfolio || '#7a7a7a',
        points: incomePoints,
        yScale: y2Scale,
        getValueAtTime: createTimeInterpolator(incomePoints),
        formatValue: (v) => formatCurrencyInline(v),
    };

    return { yieldSeries, incomeSeries, series: [yieldSeries, incomeSeries] };
}

function buildIncomePoints(filteredData, incomes) {
    const incomePoints = new Array(filteredData.length);
    for (let i = 0; i < filteredData.length; i++) {
        const d = filteredData[i];
        incomePoints[i] = {
            time: parseLocalDate(d.date).getTime(),
            value: incomes[i],
        };
    }
    return incomePoints;
}

function buildYieldLayout(
    margin,
    chartWidth,
    chartHeight,
    minTime,
    maxTime,
    minY,
    maxY,
    xScale,
    yScale,
    series
) {
    return {
        key: 'yield',
        margin,
        chartBounds: {
            top: margin.top,
            bottom: margin.top + chartHeight,
            left: margin.left,
            right: margin.left + chartWidth,
        },
        chartWidth,
        chartHeight,
        minTime,
        maxTime,
        minY,
        maxY,
        xScale,
        yScale, // Main y-axis is yield
        invertX: (x) => minTime + ((x - margin.left) / chartWidth) * (maxTime - minTime),
        series,
    };
}

function ensureYieldVisibilityDefaults() {
    if (transactionState.chartVisibility['Yield'] === undefined) {
        transactionState.chartVisibility['Yield'] = true;
    }
    if (transactionState.chartVisibility['Income'] === undefined) {
        transactionState.chartVisibility['Income'] = true;
    }
}

function drawYieldEndValueLabels(
    ctx,
    yieldSeries,
    incomeSeries,
    lastYield,
    lastIncome,
    isMobile,
    margin,
    chartWidth,
    chartHeight,
    yScale,
    y2Scale
) {
    const yieldBounds = drawEndValue(
        ctx,
        margin.left + chartWidth + 5,
        yScale(lastYield),
        lastYield,
        yieldSeries.color,
        isMobile,
        margin,
        chartWidth,
        chartHeight,
        yieldSeries.formatValue,
        true
    );

    drawEndValue(
        ctx,
        margin.left + chartWidth + 5,
        y2Scale(lastIncome),
        lastIncome,
        incomeSeries.color,
        isMobile,
        margin,
        chartWidth,
        chartHeight,
        incomeSeries.formatValue,
        true,
        yieldBounds
    );
}

function drawYieldGlow(ctx, yieldSeries, animationPhase, isMobile) {
    const lastCoord = yieldSeries.points[yieldSeries.points.length - 1];
    const coords = [lastCoord];

    drawSeriesGlow(
        ctx,
        { coords, color: yieldSeries.color, lineWidth: CHART_LINE_WIDTHS.yield || 1 },
        {
            basePhase: animationPhase,
            seriesIndex: 0,
            isMobile,
            chartKey: 'yield',
        }
    );
}

/**
 * Main draw function for the yield chart.
 */
export async function drawYieldChart(ctx, chartManager, timestamp) {
    const { canvas } = ctx;
    const width = canvas.offsetWidth;
    const height = canvas.offsetHeight;
    const { chartDateRange } = transactionState;

    // Load data if not cached
    const dataReady = await ensureYieldDataLoaded(chartManager);
    if (!dataReady) {
        return;
    }

    // Filter data by date range
    const filterFrom = chartDateRange.from ? parseLocalDate(chartDateRange.from) : null;
    const filterTo = chartDateRange.to ? parseLocalDate(chartDateRange.to) : null;
    const filteredData = filterYieldDataByDateRange(filterFrom, filterTo);

    if (filteredData.length === 0) {
        stopYieldAnimation();
        return;
    }

    const isMobile = window.innerWidth <= 768;
    const margin = getChartPadding(isMobile);
    const chartWidth = width - margin.left - margin.right;
    const chartHeight = height - margin.top - margin.bottom;

    const { minTime, maxTime } = computeYieldTimesAndExtents(filteredData, filterFrom);
    const selectedCurrency = transactionState.selectedCurrency || 'USD';
    const ranges = computeYieldRanges(filteredData, selectedCurrency);
    const { minY, maxY, incomes } = ranges;
    const { xScale, yScale, y2Scale } = createYieldScales(
        margin,
        chartWidth,
        chartHeight,
        minTime,
        maxTime,
        ranges
    );

    // Stop other animations
    stopPerformanceAnimation();
    stopContributionAnimation();
    stopFxAnimation();
    stopPeAnimation();
    stopConcentrationAnimation();

    // Clear canvas
    ctx.clearRect(0, 0, width, height);

    // Generate ticks for the left y-axis (yield) to use for both axes alignment
    const yieldTicks = generateConcreteTicks(minY, maxY, false, selectedCurrency);

    // Explicitly set text style for axes before calling drawAxes
    ctx.fillStyle = '#8b949e';

    // Draw axes
    drawAxes(
        ctx,
        margin,
        chartWidth,
        chartHeight,
        minTime,
        maxTime,
        minY,
        maxY,
        xScale,
        yScale,
        (v) => `${v.toFixed(1)}%`,
        false, // isPerformanceChart
        {}, // axisOptions
        selectedCurrency, // currency
        false // forcePercent
    );

    const rootStyles = window.getComputedStyle(document.documentElement);
    const colors = getChartColors(rootStyles);
    const monoFont =
        'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace';

    // 1. Draw Secondary Y-Axis (Right) for Gross Income (365d)
    // Use the same vertical positions as the left axis for alignment
    drawYieldSecondaryAxis(
        ctx,
        yieldTicks,
        ranges,
        y2Scale,
        margin,
        chartWidth,
        chartHeight,
        selectedCurrency,
        isMobile,
        monoFont
    );

    // 2. Draw Gross Income (365d) Bars (Background)
    drawIncomeBars(
        ctx,
        filteredData,
        xScale,
        y2Scale,
        incomes,
        margin,
        chartWidth,
        chartHeight,
        (colors.portfolio || '#7a7a7a') + '44'
    );

    // 3. Draw Indicated Yield Line
    const yieldColor = colors.contribution || '#b3b3b3';
    const gradientStops = BENCHMARK_GRADIENTS['^LZ'] || [yieldColor, yieldColor];

    const yieldCoords = buildYieldCoords(filteredData, xScale, yScale);

    const chartBounds = {
        top: margin.top,
        bottom: margin.top + chartHeight,
        left: margin.left,
        right: margin.left + chartWidth,
    };

    drawYieldLine(
        ctx,
        yieldCoords,
        gradientStops,
        yieldColor,
        margin,
        chartWidth,
        chartBounds,
        yScale,
        minY
    );

    const incomePoints = buildIncomePoints(filteredData, incomes);

    // Series for interaction and legend
    const { yieldSeries, incomeSeries, series } = buildYieldInteractionSeries(
        yieldCoords,
        incomePoints,
        yScale,
        y2Scale,
        gradientStops,
        colors
    );

    // Initialize chart layout for interaction system
    chartLayouts.yield = buildYieldLayout(
        margin,
        chartWidth,
        chartHeight,
        minTime,
        maxTime,
        minY,
        maxY,
        xScale,
        yScale,
        series
    );

    // Ensure visibility state exists
    ensureYieldVisibilityDefaults();

    // Draw current value annotation
    const lastYield = yieldSeries.points[yieldSeries.points.length - 1].value;
    const lastIncome = incomeSeries.points[incomeSeries.points.length - 1].value;

    const showChartLabels = getShowChartLabels();
    if (showChartLabels) {
        drawYieldEndValueLabels(
            ctx,
            yieldSeries,
            incomeSeries,
            lastYield,
            lastIncome,
            isMobile,
            margin,
            chartWidth,
            chartHeight,
            yScale,
            y2Scale
        );
    }

    const yieldAnimationEnabled = isAnimationEnabled('yield');
    const animationPhase = advanceYieldAnimation(timestamp);

    // Add glowing effect to the line
    if (yieldAnimationEnabled) {
        drawYieldGlow(ctx, yieldSeries, animationPhase, isMobile);
        scheduleYieldAnimation(chartManager);
    }

    // Update UI components
    updateLegend(series, chartManager);
    drawCrosshairOverlay(ctx, chartLayouts.yield);
}
