import { logger } from '../../../utils/logger.js';
import { transactionState } from '../../state.js';
import { chartLayouts } from '../state.js';
import {
    stopPerformanceAnimation,
    stopContributionAnimation,
    stopFxAnimation,
} from '../animation.js';
import { updateCrosshairUI, updateLegend, drawCrosshairOverlay } from '../interaction.js';
import { drawAxes } from '../core.js';
import {
    createTimeInterpolator,
    clampTime,
    formatPercentInline,
    parseLocalDate,
} from '../helpers.js';
import {
    formatCurrencyInlineValue,
    formatCurrencyCompact,
    convertValueToCurrency,
} from '../../utils.js';
import { COLOR_PALETTES } from '../../../config.js';
import { getChartPadding } from '../config.js';

let marketcapDataCache = null;
let marketcapDataLoading = false;

// Market cap category colors - using same palette as composition/sectors/geography
// Categories are dynamically determined from data, but this is the expected order
const MARKETCAP_CATEGORIES = [
    'Mega Cap',
    'Large Cap',
    'Mid Cap',
    'Small Cap',
    'Bond',
    'Commodity',
    'Real Estate',
    'Cash/Other',
];

function loadMarketcapSnapshotData(options) {
    return import('../../dataLoader.js').then((module) =>
        module.loadMarketcapSnapshotData(options)
    );
}

function isMarketcapDataValid(data) {
    return Boolean(
        data && typeof data === 'object' && Array.isArray(data.dates) && data.dates.length > 0
    );
}

function setMarketcapEmptyState(visible) {
    const emptyState = document.getElementById('runningAmountEmpty');
    if (emptyState) {
        emptyState.style.display = visible ? 'block' : 'none';
    }
}

function showMarketcapInvalidState() {
    chartLayouts.marketcap = null;
    chartLayouts.marketcapAbs = null;
    updateCrosshairUI(null, null);
    setMarketcapEmptyState(true);
}

function clearCurrentMarketcapLayout(valueMode) {
    if (valueMode === 'absolute') {
        chartLayouts.marketcapAbs = null;
    } else {
        chartLayouts.marketcap = null;
    }
}

function clearSiblingMarketcapLayout(valueMode) {
    if (valueMode === 'absolute') {
        chartLayouts.marketcap = null;
    } else {
        chartLayouts.marketcapAbs = null;
    }
}

function showMarketcapEmptyState(valueMode) {
    clearCurrentMarketcapLayout(valueMode);
    updateCrosshairUI(null, null);
    setMarketcapEmptyState(true);
}

function resolveMarketcapDateFilters() {
    const { chartDateRange } = transactionState;
    return {
        filterFrom: chartDateRange.from ? parseLocalDate(chartDateRange.from) : null,
        filterTo: chartDateRange.to ? parseLocalDate(chartDateRange.to) : null,
    };
}

function computeMarketcapFilteredIndices(rawDates, filterFrom, filterTo) {
    // Bolt: Replaced O(N) Array .map().filter().map() with a single inline loop
    const filteredIndices = [];
    for (let i = 0; i < rawDates.length; i += 1) {
        const date = parseLocalDate(rawDates[i]);
        if (!date || Number.isNaN(date.getTime())) {
            continue;
        }
        if (filterFrom && date < filterFrom) {
            continue;
        }
        if (filterTo && date > filterTo) {
            continue;
        }
        filteredIndices.push(i);
    }
    return filteredIndices;
}

function resolveMarketcapTotalValues(data, filteredIndices, filterActive, dates, selectedCurrency) {
    const rawTotalValues = Array.isArray(data.total_values) ? data.total_values : [];
    const mappedTotalValues = filterActive
        ? filteredIndices.map((index) => Number(rawTotalValues[index] ?? 0))
        : rawTotalValues.map((value) => Number(value ?? 0));
    return mappedTotalValues.map((value, idx) => {
        const converted = convertValueToCurrency(value, dates[idx], selectedCurrency);
        return Number.isFinite(converted) ? converted : 0;
    });
}

function mapCategoryValues(values, filteredIndices, filterActive) {
    return filterActive
        ? filteredIndices.map((index) => values[index] ?? 0)
        : values.map((value) => value ?? 0);
}

function buildMarketcapChartData(
    rawSeries,
    filteredIndices,
    filterActive,
    valueMode,
    totalValuesConverted
) {
    const percentSeriesMap = {};
    const chartData = {};

    // Get categories from data (not hardcoded) to support all categories dynamically
    const dataCategories = Object.keys(rawSeries);

    for (let c = 0; c < dataCategories.length; c += 1) {
        const category = dataCategories[c];
        const values = rawSeries[category] || [];
        const mappedValues = mapCategoryValues(values, filteredIndices, filterActive);

        percentSeriesMap[category] = mappedValues;
        if (valueMode === 'absolute') {
            // Bolt: Optimize absolute value mapping by pre-allocating an array and using a for loop
            const absoluteValues = new Array(mappedValues.length);
            for (let i = 0; i < mappedValues.length; i += 1) {
                absoluteValues[i] = ((totalValuesConverted[i] ?? 0) * mappedValues[i]) / 100;
            }
            chartData[category] = absoluteValues;
        } else {
            chartData[category] = mappedValues;
        }
    }
    return { percentSeriesMap, chartData, dataCategories };
}

function compareCategories(a, b, chartData) {
    const indexA = MARKETCAP_CATEGORIES.indexOf(a);
    const indexB = MARKETCAP_CATEGORIES.indexOf(b);
    // Categories in MARKETCAP_CATEGORIES are sorted by their defined order
    if (indexA !== -1 && indexB !== -1) {
        return indexA - indexB;
    }
    // Categories not in MARKETCAP_CATEGORIES go to the end, sorted by value
    if (indexA === -1 && indexB === -1) {
        const arrA = chartData[a] || [];
        const arrB = chartData[b] || [];
        const lastA = arrA[arrA.length - 1] ?? 0;
        const lastB = arrB[arrB.length - 1] ?? 0;
        return lastB - lastA;
    }
    // If only one is in MARKETCAP_CATEGORIES, it comes first
    return indexA !== -1 ? -1 : 1;
}

function sortCategoriesInDisplayOrder(dataCategories, chartData) {
    // Sort categories in consistent order (defined order first, then any others by value)
    return [...dataCategories].sort((a, b) => compareCategories(a, b, chartData));
}

function resolveMarketcapGeometry(ctx) {
    const canvas = ctx.canvas;
    const isMobile = window.innerWidth <= 768;
    const padding = getChartPadding(isMobile);
    const plotWidth = canvas.offsetWidth - padding.left - padding.right;
    const plotHeight = canvas.offsetHeight - padding.top - padding.bottom;
    if (plotWidth <= 0 || plotHeight <= 0) {
        return null;
    }
    return { padding, plotWidth, plotHeight };
}

function resolveCategoryColor(category, baseCategoryOrder, colors) {
    const index = baseCategoryOrder.indexOf(category);
    return colors[index % colors.length];
}

function computeMarketcapDateTimes(dates, filterFrom) {
    const dateTimes = new Array(dates.length);
    let minTime = Infinity;
    let maxTime = -Infinity;
    for (let i = 0; i < dates.length; i++) {
        const time = parseLocalDate(dates[i]).getTime();
        dateTimes[i] = time;
        if (time < minTime) {
            minTime = time;
        }
        if (time > maxTime) {
            maxTime = time;
        }
    }

    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    if (Number.isFinite(filterFromTime)) {
        minTime = Math.max(minTime, filterFromTime);
    }
    return { dateTimes, minTime, maxTime };
}

function computeMaxTotalValue(totalValuesConverted) {
    let maxTotalValue = 0;
    for (let i = 0; i < totalValuesConverted.length; i++) {
        if (totalValuesConverted[i] > maxTotalValue) {
            maxTotalValue = totalValuesConverted[i];
        }
    }
    return maxTotalValue;
}

function createMarketcapScales(padding, plotWidth, plotHeight, minTime, maxTime, yMax) {
    const yMin = 0;
    const xScale = (time) =>
        padding.left +
        (maxTime === minTime
            ? plotWidth / 2
            : ((time - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (value) =>
        padding.top + plotHeight - ((value - yMin) / (yMax - yMin || 1)) * plotHeight;
    return { xScale, yScale };
}

function createMarketcapAxisFormatter(valueMode, selectedCurrency) {
    return valueMode === 'absolute'
        ? (val) => formatCurrencyCompact(val, { currency: selectedCurrency })
        : (val) => `${val}%`;
}

function drawMarketcapArea(ctx, category, values, cumulativeValues, drawCtx) {
    const { dates, baseCategoryOrder, colors, xScale, yScale } = drawCtx;
    const color = resolveCategoryColor(category, baseCategoryOrder, colors);
    ctx.beginPath();
    ctx.fillStyle = `${color}80`;
    ctx.strokeStyle = 'rgba(128, 128, 128, 0.5)';
    ctx.lineWidth = 1;

    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation
    for (let index = 0; index < dates.length; index += 1) {
        const dateStr = dates[index];
        const x = xScale(parseLocalDate(dateStr).getTime());
        const y = yScale(cumulativeValues[index] + values[index]);
        if (index === 0) {
            ctx.moveTo(x, y);
        } else {
            ctx.lineTo(x, y);
        }
    }

    for (let i = dates.length - 1; i >= 0; i -= 1) {
        const x = xScale(parseLocalDate(dates[i]).getTime());
        const y = yScale(cumulativeValues[i]);
        ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Bolt: Optimize array allocation by mutating cumulativeValues in place instead of map
    for (let i = 0; i < cumulativeValues.length; i += 1) {
        cumulativeValues[i] += values[i];
    }
}

function drawStackedMarketcapAreas(ctx, baseCategoryOrder, drawCtx) {
    const cumulativeValues = new Array(drawCtx.dates.length).fill(0);
    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation inside rendering loop
    for (let c = 0; c < baseCategoryOrder.length; c += 1) {
        const category = baseCategoryOrder[c];
        const values = drawCtx.chartData[category] || [];
        drawMarketcapArea(ctx, category, values, cumulativeValues, drawCtx);
    }
}

function buildMarketcapLegendSeries(baseCategoryOrder, percentSeriesMap, latestIndex, colors) {
    // Build legend series - show top categories by percentage
    return baseCategoryOrder
        .map((category) => ({
            category,
            percent: percentSeriesMap[category][latestIndex] ?? 0,
        }))
        .filter((c) => c.percent > 0.1)
        .sort((a, b) => b.percent - a.percent)
        .slice(0, 4)
        .map((c) => ({
            key: c.category,
            name: c.category,
            color: resolveCategoryColor(c.category, baseCategoryOrder, colors),
        }));
}

function buildMarketcapCrosshairSeries(baseCategoryOrder, seriesCtx) {
    const { chartData, dateTimes, colors, valueMode, selectedCurrency } = seriesCtx;
    // Build series for crosshair with proper formatting
    const seriesForCrosshair = baseCategoryOrder.map((category) => {
        const values = chartData[category];
        const points = dateTimes.map((time, idx) => ({
            time,
            value: values[idx],
        }));
        return {
            key: category,
            label: category,
            color: resolveCategoryColor(category, baseCategoryOrder, colors),
            getValueAtTime: createTimeInterpolator(points),
            formatValue: (value) =>
                valueMode === 'absolute'
                    ? formatCurrencyInlineValue(value, selectedCurrency)
                    : `${value.toFixed(2)}%`,
            formatDelta: (delta) =>
                valueMode === 'absolute'
                    ? formatCurrencyInlineValue(delta, selectedCurrency)
                    : formatPercentInline(delta),
            originalIndex: baseCategoryOrder.indexOf(category),
        };
    });

    // Sort series by original index for consistent ordering
    return seriesForCrosshair.sort((a, b) => {
        const indexA = baseCategoryOrder.indexOf(a.key);
        const indexB = baseCategoryOrder.indexOf(b.key);
        return indexA - indexB;
    });
}

function buildMarketcapLayout(layoutKey, layoutCtx) {
    return {
        key: layoutKey,
        minTime: layoutCtx.minTime,
        maxTime: layoutCtx.maxTime,
        valueType: layoutCtx.valueMode === 'absolute' ? 'currency' : 'percent',
        valueMode: layoutCtx.valueMode,
        currency: layoutCtx.selectedCurrency,
        stackMaxValue: layoutCtx.yMax,
        padding: layoutCtx.padding,
        chartBounds: {
            top: layoutCtx.padding.top,
            bottom: layoutCtx.padding.top + layoutCtx.plotHeight,
            left: layoutCtx.padding.left,
            right: layoutCtx.padding.left + layoutCtx.plotWidth,
        },
        xScale: layoutCtx.xScale,
        yScale: layoutCtx.yScale,
        invertX: (pixelX) => {
            if (!Number.isFinite(pixelX)) {
                return layoutCtx.minTime;
            }
            const clampedX = Math.max(
                layoutCtx.padding.left,
                Math.min(layoutCtx.padding.left + layoutCtx.plotWidth, pixelX)
            );
            if (layoutCtx.plotWidth <= 0 || layoutCtx.maxTime === layoutCtx.minTime) {
                return layoutCtx.minTime;
            }
            const ratio = (clampedX - layoutCtx.padding.left) / layoutCtx.plotWidth;
            return clampTime(
                layoutCtx.minTime + ratio * (layoutCtx.maxTime - layoutCtx.minTime),
                layoutCtx.minTime,
                layoutCtx.maxTime
            );
        },
        series: layoutCtx.sortedSeriesForCrosshair,
        percentSeriesMap: layoutCtx.percentSeriesMap,
        dates: layoutCtx.dates,
        getTotalValueAtTime: layoutCtx.getTotalValueAtTime,
    };
}

function renderMarketcapChartWithMode(ctx, chartManager, data, options = {}) {
    const valueMode = options.valueMode === 'absolute' ? 'absolute' : 'percent';

    if (!isMarketcapDataValid(data)) {
        showMarketcapInvalidState();
        return;
    }
    setMarketcapEmptyState(false);

    const rawDates = data.dates.slice();
    const rawSeries = data.series || {};
    const selectedCurrency = transactionState.selectedCurrency || 'USD';

    const { filterFrom, filterTo } = resolveMarketcapDateFilters();
    const filterActive = Boolean(filterFrom || filterTo);
    const filteredIndices = computeMarketcapFilteredIndices(rawDates, filterFrom, filterTo);
    const dates = filterActive ? filteredIndices.map((i) => rawDates[i]) : rawDates.slice();

    if (dates.length === 0) {
        showMarketcapEmptyState(valueMode);
        return;
    }

    const totalValuesConverted = resolveMarketcapTotalValues(
        data,
        filteredIndices,
        filterActive,
        dates,
        selectedCurrency
    );
    const { percentSeriesMap, chartData, dataCategories } = buildMarketcapChartData(
        rawSeries,
        filteredIndices,
        filterActive,
        valueMode,
        totalValuesConverted
    );
    const baseCategoryOrder = sortCategoriesInDisplayOrder(dataCategories, chartData);

    const geometry = resolveMarketcapGeometry(ctx);
    if (!geometry) {
        return;
    }
    const { padding, plotWidth, plotHeight } = geometry;

    const colors = COLOR_PALETTES.COMPOSITION_CHART_COLORS;
    const { dateTimes, minTime, maxTime } = computeMarketcapDateTimes(dates, filterFrom);
    const yMax =
        valueMode === 'absolute' ? Math.max(computeMaxTotalValue(totalValuesConverted), 1) : 100;
    const { xScale, yScale } = createMarketcapScales(
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        yMax
    );

    drawAxes(
        ctx,
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        0,
        yMax,
        xScale,
        yScale,
        createMarketcapAxisFormatter(valueMode, selectedCurrency),
        valueMode !== 'absolute'
    );

    drawStackedMarketcapAreas(ctx, baseCategoryOrder, {
        dates,
        chartData,
        baseCategoryOrder,
        colors,
        xScale,
        yScale,
    });

    const latestIndex = dates.length - 1;
    const legendSeries = buildMarketcapLegendSeries(
        baseCategoryOrder,
        percentSeriesMap,
        latestIndex,
        colors
    );
    const sortedSeriesForCrosshair = buildMarketcapCrosshairSeries(baseCategoryOrder, {
        chartData,
        dateTimes,
        colors,
        valueMode,
        selectedCurrency,
    });
    const totalValuePoints = dateTimes.map((time, idx) => ({
        time,
        value: Number(totalValuesConverted[idx] ?? 0),
    }));

    clearSiblingMarketcapLayout(valueMode);
    const layoutKey = valueMode === 'absolute' ? 'marketcapAbs' : 'marketcap';
    chartLayouts[layoutKey] = buildMarketcapLayout(layoutKey, {
        minTime,
        maxTime,
        valueMode,
        selectedCurrency,
        yMax,
        padding,
        plotWidth,
        plotHeight,
        xScale,
        yScale,
        sortedSeriesForCrosshair,
        percentSeriesMap,
        dates,
        getTotalValueAtTime: createTimeInterpolator(totalValuePoints),
    });

    drawCrosshairOverlay(ctx, chartLayouts[layoutKey]);
    updateLegend(legendSeries, chartManager);
}

function drawMarketcapChartLoader(ctx, chartManager, valueMode) {
    stopPerformanceAnimation();
    stopContributionAnimation();
    stopFxAnimation();
    const emptyState = document.getElementById('runningAmountEmpty');

    if (!marketcapDataCache && marketcapDataLoading) {
        if (emptyState) {
            emptyState.style.display = 'block';
        }
        return;
    }

    if (marketcapDataCache) {
        renderMarketcapChartWithMode(ctx, chartManager, marketcapDataCache, { valueMode });
        return;
    }

    marketcapDataLoading = true;
    loadMarketcapSnapshotData({
        realtime: false,
        onRealtimeUpdate: () => chartManager.update(),
    })
        .then((data) => {
            if (!data) {
                throw new Error('Failed to load market cap data');
            }
            marketcapDataCache = data;
            renderMarketcapChartWithMode(ctx, chartManager, data, { valueMode });
        })
        .catch((error) => {
            logger.warn('Market cap chart rendering failed:', error);
            updateCrosshairUI(null, null);
            if (emptyState) {
                emptyState.style.display = 'block';
            }
        })
        .finally(() => {
            marketcapDataLoading = false;
        });
}

export function drawMarketcapChart(ctx, chartManager) {
    drawMarketcapChartLoader(ctx, chartManager, 'percent');
}

export function drawMarketcapAbsoluteChart(ctx, chartManager) {
    drawMarketcapChartLoader(ctx, chartManager, 'absolute');
}
