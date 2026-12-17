import { logger } from '../../../utils/logger.js';
import { transactionState } from '../../state.js';
import { chartLayouts } from '../state.js';
import { loadGeographySnapshotData } from '../../dataLoader.js';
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
let geographyDataCache = null;
let geographyDataLoading = false;

function isGeographyDataValid(data) {
    return Boolean(
        data && typeof data === 'object' && Array.isArray(data.dates) && data.dates.length > 0
    );
}

function setGeographyEmptyState(visible) {
    const emptyState = document.getElementById('runningAmountEmpty');
    if (emptyState) {
        emptyState.style.display = visible ? 'block' : 'none';
    }
}

function showGeographyInvalidState() {
    chartLayouts.geography = null;
    chartLayouts.geographyAbs = null;
    updateCrosshairUI(null, null);
    setGeographyEmptyState(true);
}

function clearCurrentGeographyLayout(valueMode) {
    if (valueMode === 'absolute') {
        chartLayouts.geographyAbs = null;
    } else {
        chartLayouts.geography = null;
    }
}

function clearSiblingGeographyLayout(valueMode) {
    if (valueMode === 'absolute') {
        chartLayouts.geography = null;
    } else {
        chartLayouts.geographyAbs = null;
    }
}

function showGeographyEmptyState(valueMode) {
    clearCurrentGeographyLayout(valueMode);
    updateCrosshairUI(null, null);
    setGeographyEmptyState(true);
}

function resolveGeographyDateFilters() {
    const { chartDateRange } = transactionState;
    return {
        filterFrom: chartDateRange.from ? parseLocalDate(chartDateRange.from) : null,
        filterTo: chartDateRange.to ? parseLocalDate(chartDateRange.to) : null,
    };
}

function computeGeographyFilteredIndices(rawDates, filterFrom, filterTo) {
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

function resolveGeographyTotalValues(data, filteredIndices, filterActive, dates, selectedCurrency) {
    const rawTotalValues = Array.isArray(data.total_values) ? data.total_values : [];
    const mappedTotalValues = filterActive
        ? filteredIndices.map((index) => Number(rawTotalValues[index] ?? 0))
        : rawTotalValues.map((value) => Number(value ?? 0));
    return mappedTotalValues.map((value, idx) => {
        const converted = convertValueToCurrency(value, dates[idx], selectedCurrency);
        return Number.isFinite(converted) ? converted : 0;
    });
}

function mapGeographyValues(values, filteredIndices, filterActive) {
    let mappedValues;
    if (filterActive) {
        mappedValues = new Array(filteredIndices.length);
        for (let i = 0; i < filteredIndices.length; i += 1) {
            mappedValues[i] = values[filteredIndices[i]] ?? 0;
        }
    } else {
        mappedValues = new Array(values.length);
        for (let i = 0; i < values.length; i += 1) {
            mappedValues[i] = values[i] ?? 0;
        }
    }
    return mappedValues;
}

function buildGeographyChartData(
    rawSeries,
    filteredIndices,
    filterActive,
    dates,
    valueMode,
    totalValuesConverted
) {
    const percentSeriesMap = {};
    const chartData = {};
    for (const country in rawSeries) {
        if (!Object.prototype.hasOwnProperty.call(rawSeries, country)) {
            continue;
        }
        const values = rawSeries[country];
        const mappedValues = mapGeographyValues(values, filteredIndices, filterActive);
        percentSeriesMap[country] = mappedValues;
        if (valueMode === 'absolute') {
            chartData[country] = mappedValues.map(
                (val, idx) => ((totalValuesConverted[idx] ?? 0) * val) / 100
            );
        } else {
            chartData[country] = mappedValues;
        }
    }
    return { percentSeriesMap, chartData };
}

function sortCountriesByLatestValue(chartData) {
    return Object.keys(chartData).sort((a, b) => {
        const arrA = chartData[a] || [];
        const arrB = chartData[b] || [];
        const lastA = arrA[arrA.length - 1] ?? 0;
        const lastB = arrB[arrB.length - 1] ?? 0;
        return lastB - lastA;
    });
}

function resolveGeographyGeometry(ctx) {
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

function resolveCountryColor(country, baseCountryOrder, colors) {
    const index = baseCountryOrder.indexOf(country);
    return colors[index % colors.length];
}

function computeGeographyDateTimes(dates, filterFrom) {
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

function createGeographyScales(padding, plotWidth, plotHeight, minTime, maxTime, yMax) {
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

function createGeographyAxisFormatter(valueMode, selectedCurrency) {
    return valueMode === 'absolute'
        ? (val) => formatCurrencyCompact(val, { currency: selectedCurrency })
        : (val) => `${val}%`;
}

function drawGeographyArea(ctx, country, values, cumulativeValues, drawCtx) {
    const { dates, baseCountryOrder, colors, xScale, yScale } = drawCtx;
    const color = resolveCountryColor(country, baseCountryOrder, colors);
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

function drawStackedGeographyAreas(ctx, baseCountryOrder, drawCtx) {
    const cumulativeValues = new Array(drawCtx.dates.length).fill(0);
    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation inside rendering loop
    for (let cIdx = 0; cIdx < baseCountryOrder.length; cIdx += 1) {
        const country = baseCountryOrder[cIdx];
        const values = drawCtx.chartData[country] || [];
        drawGeographyArea(ctx, country, values, cumulativeValues, drawCtx);
    }
}

function buildGeographyLegendSeries(baseCountryOrder, percentSeriesMap, latestIndex, colors) {
    // Build legend series - show top countries by percentage
    return baseCountryOrder
        .map((country) => ({
            country,
            percent: percentSeriesMap[country][latestIndex] ?? 0,
        }))
        .filter((c) => c.percent > 0.1)
        .sort((a, b) => b.percent - a.percent)
        .slice(0, 4)
        .map((c) => ({
            key: c.country,
            name: c.country,
            color: resolveCountryColor(c.country, baseCountryOrder, colors),
        }));
}

function buildGeographyCrosshairSeries(baseCountryOrder, seriesCtx) {
    const { chartData, dateTimes, colors, valueMode, selectedCurrency } = seriesCtx;
    // Build series for crosshair with proper formatting
    const seriesForCrosshair = baseCountryOrder.map((country) => {
        const values = chartData[country];
        const points = dateTimes.map((time, idx) => ({
            time,
            value: values[idx],
        }));
        return {
            key: country,
            label: country,
            color: resolveCountryColor(country, baseCountryOrder, colors),
            getValueAtTime: createTimeInterpolator(points),
            formatValue: (value) =>
                valueMode === 'absolute'
                    ? formatCurrencyInlineValue(value, selectedCurrency)
                    : `${value.toFixed(2)}%`,
            formatDelta: (delta) =>
                valueMode === 'absolute'
                    ? formatCurrencyInlineValue(delta, selectedCurrency)
                    : formatPercentInline(delta),
            originalIndex: baseCountryOrder.indexOf(country),
        };
    });
    // Sort series by original index for consistent ordering
    return seriesForCrosshair.sort((a, b) => {
        const indexA = baseCountryOrder.indexOf(a.key);
        const indexB = baseCountryOrder.indexOf(b.key);
        return indexA - indexB;
    });
}

function buildGeographyLayout(layoutKey, layoutCtx) {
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

function renderGeographyChartWithMode(ctx, chartManager, data, options = {}) {
    const valueMode = options.valueMode === 'absolute' ? 'absolute' : 'percent';
    if (!isGeographyDataValid(data)) {
        showGeographyInvalidState();
        return;
    }
    setGeographyEmptyState(false);

    const rawDates = data.dates.slice();
    const rawSeries = data.series || {};
    const selectedCurrency = transactionState.selectedCurrency || 'USD';
    const { filterFrom, filterTo } = resolveGeographyDateFilters();
    const filterActive = Boolean(filterFrom || filterTo);
    const filteredIndices = computeGeographyFilteredIndices(rawDates, filterFrom, filterTo);
    const dates = filterActive ? filteredIndices.map((i) => rawDates[i]) : rawDates.slice();
    if (dates.length === 0) {
        showGeographyEmptyState(valueMode);
        return;
    }

    const totalValuesConverted = resolveGeographyTotalValues(
        data,
        filteredIndices,
        filterActive,
        dates,
        selectedCurrency
    );
    const { percentSeriesMap, chartData } = buildGeographyChartData(
        rawSeries,
        filteredIndices,
        filterActive,
        dates,
        valueMode,
        totalValuesConverted
    );
    const baseCountryOrder = sortCountriesByLatestValue(chartData);

    const geometry = resolveGeographyGeometry(ctx);
    if (!geometry) {
        return;
    }
    const { padding, plotWidth, plotHeight } = geometry;

    const colors = COLOR_PALETTES.COMPOSITION_CHART_COLORS;
    const { dateTimes, minTime, maxTime } = computeGeographyDateTimes(dates, filterFrom);
    const yMax =
        valueMode === 'absolute' ? Math.max(computeMaxTotalValue(totalValuesConverted), 1) : 100;
    const { xScale, yScale } = createGeographyScales(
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
        createGeographyAxisFormatter(valueMode, selectedCurrency),
        valueMode !== 'absolute'
    );

    drawStackedGeographyAreas(ctx, baseCountryOrder, {
        dates,
        chartData,
        baseCountryOrder,
        colors,
        xScale,
        yScale,
    });

    const latestIndex = dates.length - 1;
    const legendSeries = buildGeographyLegendSeries(
        baseCountryOrder,
        percentSeriesMap,
        latestIndex,
        colors
    );
    const sortedSeriesForCrosshair = buildGeographyCrosshairSeries(baseCountryOrder, {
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

    clearSiblingGeographyLayout(valueMode);
    const layoutKey = valueMode === 'absolute' ? 'geographyAbs' : 'geography';
    chartLayouts[layoutKey] = buildGeographyLayout(layoutKey, {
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
function drawGeographyChartLoader(ctx, chartManager, valueMode) {
    stopPerformanceAnimation();
    stopContributionAnimation();
    stopFxAnimation();
    const emptyState = document.getElementById('runningAmountEmpty');
    if (!geographyDataCache && geographyDataLoading) {
        if (emptyState) {
            emptyState.style.display = 'block';
        }
        return;
    }
    if (geographyDataCache) {
        renderGeographyChartWithMode(ctx, chartManager, geographyDataCache, { valueMode });
        return;
    }
    geographyDataLoading = true;
    loadGeographySnapshotData({
        realtime: false,
        onRealtimeUpdate: () => chartManager.update(),
    })
        .then((data) => {
            if (!data) {
                throw new Error('Failed to load geography data');
            }
            geographyDataCache = data;
            renderGeographyChartWithMode(ctx, chartManager, data, { valueMode });
        })
        .catch((error) => {
            logger.warn('Geography chart rendering failed:', error);
            updateCrosshairUI(null, null);
            if (emptyState) {
                emptyState.style.display = 'block';
            }
        })
        .finally(() => {
            geographyDataLoading = false;
        });
}
export function drawGeographyChart(ctx, chartManager) {
    drawGeographyChartLoader(ctx, chartManager, 'percent');
}
export function drawGeographyAbsoluteChart(ctx, chartManager) {
    drawGeographyChartLoader(ctx, chartManager, 'absolute');
}
