import { logger } from '../../../utils/logger.js';
import { transactionState } from '../../state.js';
import { chartLayouts } from '../state.js';
import { loadSectorsSnapshotData } from '../../dataLoader.js';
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
let sectorsDataCache = null;
let sectorsDataLoading = false;

function setSectorsEmptyStateVisible(visible) {
    const emptyState = document.getElementById('runningAmountEmpty');
    if (emptyState) {
        emptyState.style.display = visible ? 'block' : 'none';
    }
    return emptyState;
}

function clearSectorsAllLayouts() {
    chartLayouts.sectors = null;
    chartLayouts.sectorsAbs = null;
    updateCrosshairUI(null, null);
}

function clearCurrentSectorsLayout(valueMode) {
    if (valueMode === 'absolute') {
        chartLayouts.sectorsAbs = null;
    } else {
        chartLayouts.sectors = null;
    }
    updateCrosshairUI(null, null);
    setSectorsEmptyStateVisible(true);
}

function filterSectorsDateIndices(rawDates, filterFrom, filterTo) {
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

function buildSectorsTotalValues(data, filteredIndices, filterActive, dates, selectedCurrency) {
    const rawTotalValues = Array.isArray(data.total_values) ? data.total_values : [];
    const mappedTotalValues = filterActive
        ? filteredIndices.map((index) => Number(rawTotalValues[index] ?? 0))
        : rawTotalValues.map((value) => Number(value ?? 0));
    const totalValuesUsd = mappedTotalValues;
    return totalValuesUsd.map((value, idx) => {
        const converted = convertValueToCurrency(value, dates[idx], selectedCurrency);
        return Number.isFinite(converted) ? converted : 0;
    });
}

function buildSectorsSeriesData(
    rawSeries,
    filteredIndices,
    filterActive,
    totalValuesConverted,
    valueMode
) {
    const percentSeriesMap = {};
    const chartData = {};
    for (const sector in rawSeries) {
        if (!Object.prototype.hasOwnProperty.call(rawSeries, sector)) {
            continue;
        }
        const values = rawSeries[sector];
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
        percentSeriesMap[sector] = mappedValues;
        if (valueMode === 'absolute') {
            chartData[sector] = mappedValues.map(
                (val, idx) => ((totalValuesConverted[idx] ?? 0) * val) / 100
            );
        } else {
            chartData[sector] = mappedValues;
        }
    }
    return { percentSeriesMap, chartData };
}

function sortSectorsByLatestValue(chartData) {
    return Object.keys(chartData).sort((a, b) => {
        const arrA = chartData[a] || [];
        const arrB = chartData[b] || [];
        const lastA = arrA[arrA.length - 1] ?? 0;
        const lastB = arrB[arrB.length - 1] ?? 0;
        return lastB - lastA;
    });
}

function prepareSectorsPlot(canvas) {
    const canvasWidth = canvas.offsetWidth;
    const canvasHeight = canvas.offsetHeight;
    const isMobile = window.innerWidth <= 768;
    const padding = getChartPadding(isMobile);
    const plotWidth = canvasWidth - padding.left - padding.right;
    const plotHeight = canvasHeight - padding.top - padding.bottom;
    return { isMobile, padding, plotWidth, plotHeight };
}

function computeSectorsDateTimes(dates, filterFrom) {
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

function computeSectorsYMax(valueMode, totalValuesConverted) {
    if (valueMode !== 'absolute') {
        return 100;
    }
    let maxTotalValue = 0;
    for (let i = 0; i < totalValuesConverted.length; i++) {
        if (totalValuesConverted[i] > maxTotalValue) {
            maxTotalValue = totalValuesConverted[i];
        }
    }
    return Math.max(maxTotalValue, 1);
}

function createSectorsScales(padding, plotWidth, plotHeight, minTime, maxTime, yMin, yMax) {
    const xScale = (time) =>
        padding.left +
        (maxTime === minTime
            ? plotWidth / 2
            : ((time - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (value) =>
        padding.top + plotHeight - ((value - yMin) / (yMax - yMin || 1)) * plotHeight;
    return { xScale, yScale };
}

function getSectorsAxisFormatter(valueMode, selectedCurrency) {
    return valueMode === 'absolute'
        ? (val) => formatCurrencyCompact(val, { currency: selectedCurrency })
        : (val) => `${val}%`;
}

function drawSectorsStackedAreas(
    ctx,
    baseSectorOrder,
    chartData,
    resolveSectorColor,
    dates,
    xScale,
    yScale
) {
    const cumulativeValues = new Array(dates.length).fill(0);
    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation inside rendering loop
    for (let sIdx = 0; sIdx < baseSectorOrder.length; sIdx += 1) {
        const sector = baseSectorOrder[sIdx];
        const values = chartData[sector] || [];
        const color = resolveSectorColor(sector);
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
}

function buildSectorsLegendSeries(
    baseSectorOrder,
    percentSeriesMap,
    latestIndex,
    resolveSectorColor
) {
    return baseSectorOrder
        .map((sector) => ({
            sector,
            percent: percentSeriesMap[sector][latestIndex] ?? 0,
        }))
        .filter((s) => s.percent > 0.1)
        .sort((a, b) => b.percent - a.percent)
        .slice(0, 4)
        .map((s) => ({
            key: s.sector,
            name: s.sector,
            color: resolveSectorColor(s.sector),
        }));
}

function buildSectorsCrosshairSeries(
    baseSectorOrder,
    chartData,
    dateTimes,
    resolveSectorColor,
    valueMode,
    selectedCurrency
) {
    return baseSectorOrder.map((sector) => {
        const values = chartData[sector];
        const points = dateTimes.map((time, idx) => ({
            time,
            value: values[idx],
        }));
        return {
            key: sector,
            label: sector,
            color: resolveSectorColor(sector),
            getValueAtTime: createTimeInterpolator(points),
            formatValue: (value) =>
                valueMode === 'absolute'
                    ? formatCurrencyInlineValue(value, selectedCurrency)
                    : `${value.toFixed(2)}%`,
            formatDelta: (delta) =>
                valueMode === 'absolute'
                    ? formatCurrencyInlineValue(delta, selectedCurrency)
                    : formatPercentInline(delta),
        };
    });
}

function buildSectorsLayout({
    layoutKey,
    valueMode,
    selectedCurrency,
    yMax,
    minTime,
    maxTime,
    padding,
    plotWidth,
    plotHeight,
    xScale,
    yScale,
    seriesForCrosshair,
    percentSeriesMap,
    dates,
    totalValuesConverted,
    dateTimes,
}) {
    const totalValuePoints = dateTimes.map((time, idx) => ({
        time,
        value: Number(totalValuesConverted[idx] ?? 0),
    }));
    return {
        key: layoutKey,
        minTime,
        maxTime,
        valueType: valueMode === 'absolute' ? 'currency' : 'percent',
        valueMode,
        currency: selectedCurrency,
        stackMaxValue: yMax,
        padding,
        chartBounds: {
            top: padding.top,
            bottom: padding.top + plotHeight,
            left: padding.left,
            right: padding.left + plotWidth,
        },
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
        series: seriesForCrosshair,
        percentSeriesMap,
        dates,
        getTotalValueAtTime: createTimeInterpolator(totalValuePoints),
    };
}

function renderSectorsChartWithMode(ctx, chartManager, data, options = {}) {
    const valueMode = options.valueMode === 'absolute' ? 'absolute' : 'percent';
    if (
        !data ||
        typeof data !== 'object' ||
        !Array.isArray(data.dates) ||
        data.dates.length === 0
    ) {
        clearSectorsAllLayouts();
        setSectorsEmptyStateVisible(true);
        return;
    }
    setSectorsEmptyStateVisible(false);
    const rawDates = data.dates.slice();
    const rawSeries = data.series || {};
    const selectedCurrency = transactionState.selectedCurrency || 'USD';
    const { chartDateRange } = transactionState;
    const filterFrom = chartDateRange.from ? parseLocalDate(chartDateRange.from) : null;
    const filterTo = chartDateRange.to ? parseLocalDate(chartDateRange.to) : null;
    const filteredIndices = filterSectorsDateIndices(rawDates, filterFrom, filterTo);
    const dates =
        filterFrom || filterTo ? filteredIndices.map((i) => rawDates[i]) : rawDates.slice();
    if (dates.length === 0) {
        clearCurrentSectorsLayout(valueMode);
        return;
    }
    const filterActive = Boolean(filterFrom || filterTo);
    const totalValuesConverted = buildSectorsTotalValues(
        data,
        filteredIndices,
        filterActive,
        dates,
        selectedCurrency
    );
    const { percentSeriesMap, chartData } = buildSectorsSeriesData(
        rawSeries,
        filteredIndices,
        filterActive,
        totalValuesConverted,
        valueMode
    );
    const baseSectorOrder = sortSectorsByLatestValue(chartData);
    const { padding, plotWidth, plotHeight } = prepareSectorsPlot(ctx.canvas);
    if (plotWidth <= 0 || plotHeight <= 0) {
        return;
    }
    const colors = COLOR_PALETTES.COMPOSITION_CHART_COLORS;
    const resolveSectorColor = (sector) => {
        const index = baseSectorOrder.indexOf(sector);
        return colors[index % colors.length];
    };
    const { dateTimes, minTime, maxTime } = computeSectorsDateTimes(dates, filterFrom);
    const yMin = 0;
    const yMax = computeSectorsYMax(valueMode, totalValuesConverted);
    const { xScale, yScale } = createSectorsScales(
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        yMin,
        yMax
    );
    const axisFormatter = getSectorsAxisFormatter(valueMode, selectedCurrency);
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
        axisFormatter,
        valueMode !== 'absolute'
    );
    drawSectorsStackedAreas(
        ctx,
        baseSectorOrder,
        chartData,
        resolveSectorColor,
        dates,
        xScale,
        yScale
    );
    const latestIndex = dates.length - 1;
    const legendSeries = buildSectorsLegendSeries(
        baseSectorOrder,
        percentSeriesMap,
        latestIndex,
        resolveSectorColor
    );
    const seriesForCrosshair = buildSectorsCrosshairSeries(
        baseSectorOrder,
        chartData,
        dateTimes,
        resolveSectorColor,
        valueMode,
        selectedCurrency
    );
    const layoutKey = valueMode === 'absolute' ? 'sectorsAbs' : 'sectors';
    chartLayouts[layoutKey] = buildSectorsLayout({
        layoutKey,
        valueMode,
        selectedCurrency,
        yMax,
        minTime,
        maxTime,
        padding,
        plotWidth,
        plotHeight,
        xScale,
        yScale,
        seriesForCrosshair,
        percentSeriesMap,
        dates,
        totalValuesConverted,
        dateTimes,
    });
    drawCrosshairOverlay(ctx, chartLayouts[layoutKey]);
    updateLegend(legendSeries, chartManager);
}
function drawSectorsChartLoader(ctx, chartManager, valueMode) {
    stopPerformanceAnimation();
    stopContributionAnimation();
    stopFxAnimation();
    const emptyState = document.getElementById('runningAmountEmpty');
    if (!sectorsDataCache && sectorsDataLoading) {
        if (emptyState) {
            emptyState.style.display = 'block';
        }
        return;
    }
    if (sectorsDataCache) {
        renderSectorsChartWithMode(ctx, chartManager, sectorsDataCache, { valueMode });
        return;
    }
    sectorsDataLoading = true;
    loadSectorsSnapshotData({
        realtime: false,
        onRealtimeUpdate: () => chartManager.update(),
    })
        .then((data) => {
            if (!data) {
                throw new Error('Failed to load sectors data');
            }
            sectorsDataCache = data;
            renderSectorsChartWithMode(ctx, chartManager, data, { valueMode });
        })
        .catch((error) => {
            logger.warn('Sectors chart rendering failed:', error);
            updateCrosshairUI(null, null);
            if (emptyState) {
                emptyState.style.display = 'block';
            }
        })
        .finally(() => {
            sectorsDataLoading = false;
        });
}
export function drawSectorsChart(ctx, chartManager) {
    drawSectorsChartLoader(ctx, chartManager, 'percent');
}
export function drawSectorsAbsoluteChart(ctx, chartManager) {
    drawSectorsChartLoader(ctx, chartManager, 'absolute');
}
