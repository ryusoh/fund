import { logger } from '../../../utils/logger.js';
import {
    transactionState,
    getCompositionFilterTickers,
    getCompositionAssetClassFilter,
} from '../../state.js';
import { chartLayouts } from '../state.js';
import { loadCompositionSnapshotData } from '../../dataLoader.js';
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
import { COLOR_PALETTES, getHoldingAssetClass } from '../../../config.js';
import { getChartPadding } from '../config.js';
let compositionDataCache = null;
let compositionDataLoading = false;

// Bolt: Cache the painted static layer (axes + stacked areas) so hover-driven
// redraws blit the cached bitmap and repaint only the crosshair overlay, instead
// of re-parsing every date and re-rasterizing every stacked band per frame.
let compositionStaticLayerCache = null;

function resolveCanvasDpr(ctx) {
    if (ctx && typeof ctx.getTransform === 'function') {
        const scale = ctx.getTransform().a;
        if (Number.isFinite(scale) && scale > 0) {
            return scale;
        }
    }
    return (typeof window !== 'undefined' && window.devicePixelRatio) || 1;
}

function createStaticLayer(width, height, dpr, targetCanvas) {
    if (typeof document === 'undefined' || typeof document.createElement !== 'function') {
        return null;
    }

    if (targetCanvas && !targetCanvas._compositionStaticLayer) {
        targetCanvas._compositionStaticLayer = document.createElement('canvas');
    }

    const layerCanvas = targetCanvas
        ? targetCanvas._compositionStaticLayer
        : document.createElement('canvas');
    const layerCtx =
        typeof layerCanvas.getContext === 'function' ? layerCanvas.getContext('2d') : null;

    if (!layerCtx) {
        return null;
    }

    layerCanvas.width = Math.max(1, Math.round(width * dpr));
    layerCanvas.height = Math.max(1, Math.round(height * dpr));

    // Resetting width/height resets transform, apply scale again
    layerCtx.scale(dpr, dpr);

    return { canvas: layerCanvas, ctx: layerCtx };
}
function aggregateCompositionSeries(tickers, chartData, seriesLength) {
    if (!Array.isArray(tickers) || tickers.length === 0 || !Number.isFinite(seriesLength)) {
        return null;
    }
    // Bolt: Use new Array(length).fill(0) instead of Array.from to reduce GC overhead
    const aggregated = new Array(seriesLength).fill(0);
    for (let tIdx = 0; tIdx < tickers.length; tIdx += 1) {
        const ticker = tickers[tIdx];
        const values = chartData[ticker] || [];
        for (let i = 0; i < seriesLength; i += 1) {
            const value = Number(values[i] ?? 0);
            if (Number.isFinite(value)) {
                aggregated[i] += value;
            }
        }
    }
    return aggregated;
}
function buildCompositionDisplayOrder(
    baseOrder,
    chartData,
    filterTickers,
    seriesLength,
    referenceData = null
) {
    if (!Array.isArray(baseOrder) || baseOrder.length === 0) {
        return { order: [], filteredOthers: null };
    }
    const filterSet = new Set();
    if (Array.isArray(filterTickers)) {
        for (let i = 0; i < filterTickers.length; i += 1) {
            const ticker = filterTickers[i];
            if (ticker) {
                filterSet.add(ticker.toUpperCase());
            }
        }
    }
    if (filterSet.size === 0) {
        return { order: [...baseOrder], filteredOthers: null };
    }
    const selectedOrder = baseOrder.filter((ticker) => filterSet.has(ticker.toUpperCase()));
    if (selectedOrder.length === 0) {
        return { order: [...baseOrder], filteredOthers: null };
    }
    const remainder = baseOrder.filter((ticker) => !filterSet.has(ticker.toUpperCase()));
    const includeFilteredOthers = remainder.length > 0 && !filterSet.has('OTHERS');
    const filteredOthers = includeFilteredOthers
        ? aggregateCompositionSeries(remainder, chartData, seriesLength)
        : null;
    const filteredReference =
        includeFilteredOthers && referenceData
            ? aggregateCompositionSeries(remainder, referenceData, seriesLength)
            : null;
    const order = filteredOthers ? [...selectedOrder, 'Others'] : selectedOrder;
    return { order, filteredOthers, filteredReference };
}

function isCompositionDataValid(data) {
    return Boolean(
        data && typeof data === 'object' && Array.isArray(data.dates) && data.dates.length > 0
    );
}

function setRunningAmountEmptyState(visible) {
    const emptyState = document.getElementById('runningAmountEmpty');
    if (emptyState) {
        emptyState.style.display = visible ? 'block' : 'none';
    }
}

function clearCurrentCompositionLayout(valueMode) {
    if (valueMode === 'absolute') {
        chartLayouts.compositionAbs = null;
    } else {
        chartLayouts.composition = null;
    }
}

function clearCompositionLayout(valueMode) {
    if (valueMode === 'absolute') {
        chartLayouts.composition = null;
    } else {
        chartLayouts.compositionAbs = null;
    }
}

function resolveChartMetrics(canvas) {
    const canvasWidth = canvas.offsetWidth;
    const canvasHeight = canvas.offsetHeight;
    const isMobile = window.innerWidth <= 768;
    const padding = getChartPadding(isMobile);
    return {
        canvasWidth,
        canvasHeight,
        isMobile,
        padding,
        plotWidth: canvasWidth - padding.left - padding.right,
        plotHeight: canvasHeight - padding.top - padding.bottom,
    };
}

function buildDataFingerprint(data, valueMode, selectedCurrency) {
    const dates = Array.isArray(data?.dates) ? data.dates : [];
    const lastIdx = dates.length - 1;
    const lastDate = lastIdx >= 0 ? dates[lastIdx] : '';
    const totalValues = Array.isArray(data?.total_values) ? data.total_values : [];
    const lastTotal = lastIdx >= 0 ? (totalValues[lastIdx] ?? '') : '';
    let fxStamp = '';
    if (valueMode === 'absolute' && selectedCurrency !== 'USD') {
        const fxEntry = transactionState.fxRatesByCurrency?.[selectedCurrency];
        if (fxEntry?.sorted?.length && fxEntry?.map) {
            const lastFxDate = fxEntry.sorted[fxEntry.sorted.length - 1].date;
            fxStamp = `${lastFxDate}:${fxEntry.map.get(lastFxDate) ?? ''}`;
        }
    }
    return `${dates.length}:${lastDate}:${lastTotal}:${fxStamp}`;
}

function buildStaticCacheKey(
    valueMode,
    selectedCurrency,
    chartDateRange,
    assetClassFilter,
    explicitTickerFilters,
    canvasWidth,
    canvasHeight,
    dpr,
    dataFingerprint
) {
    return [
        valueMode,
        selectedCurrency,
        chartDateRange.from || '',
        chartDateRange.to || '',
        assetClassFilter || '',
        explicitTickerFilters.join(','),
        canvasWidth,
        canvasHeight,
        dpr,
        dataFingerprint,
    ].join('|');
}

function blitCachedCompositionLayer(
    ctx,
    cachedLayer,
    layoutKey,
    valueMode,
    canvasWidth,
    canvasHeight,
    chartManager
) {
    clearCompositionLayout(valueMode);
    chartLayouts[layoutKey] = cachedLayer.layout;
    ctx.drawImage(cachedLayer.canvas, 0, 0, canvasWidth, canvasHeight);
    drawCrosshairOverlay(ctx, cachedLayer.layout);
    updateLegend(cachedLayer.legendSeries, chartManager);
}

function showCompositionInvalidState() {
    chartLayouts.composition = null;
    chartLayouts.compositionAbs = null;
    updateCrosshairUI(null, null);
    setRunningAmountEmptyState(true);
}

function showCompositionEmptyState(valueMode) {
    clearCurrentCompositionLayout(valueMode);
    updateCrosshairUI(null, null);
    setRunningAmountEmptyState(true);
}

function resolveCompositionGeometry(ctx, valueMode) {
    const metrics = resolveChartMetrics(ctx.canvas);
    if (metrics.plotWidth <= 0 || metrics.plotHeight <= 0) {
        clearCurrentCompositionLayout(valueMode);
        updateCrosshairUI(null, null);
        return null;
    }
    return metrics;
}

function findMatchingCompositionLayer(staticCacheKey, data) {
    const cachedLayer = compositionStaticLayerCache;
    return cachedLayer && cachedLayer.key === staticCacheKey && cachedLayer.data === data
        ? cachedLayer
        : null;
}

function resolveDateRangeFilters(chartDateRange) {
    return {
        filterFrom: chartDateRange.from ? parseLocalDate(chartDateRange.from) : null,
        filterTo: chartDateRange.to ? parseLocalDate(chartDateRange.to) : null,
    };
}

function resolveActiveTickerOrder(
    filteredOrder,
    baseTickerOrder,
    valueMode,
    filteredOthers,
    filteredReference
) {
    return {
        percentOthersSeries: valueMode === 'absolute' ? filteredReference : filteredOthers,
        activeTickerOrder: filteredOrder.length > 0 ? filteredOrder : baseTickerOrder,
        usingFilteredOthers: Boolean(filteredOthers),
    };
}

function computeFilteredIndices(rawDates, filterFrom, filterTo) {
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

function resolveTotalValues(data, filteredIndices, dates, selectedCurrency) {
    const rawTotalValues = Array.isArray(data.total_values) ? data.total_values : [];
    const mappedTotalValues =
        filteredIndices.length > 0
            ? filteredIndices.map((index) => Number(rawTotalValues[index] ?? 0))
            : rawTotalValues.map((value) => Number(value ?? 0));
    const totalValuesUsd =
        mappedTotalValues.length === dates.length
            ? mappedTotalValues
            : dates.map((_, idx) => Number(mappedTotalValues[idx] ?? 0));
    return totalValuesUsd.map((value, idx) => {
        const converted = convertValueToCurrency(value, dates[idx], selectedCurrency);
        return Number.isFinite(converted) ? converted : 0;
    });
}

function mapPercentValues(values, filteredIndices, filterActive) {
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

function buildCompositionChartData(
    rawSeries,
    filteredIndices,
    filterActive,
    dates,
    valueMode,
    totalValuesConverted
) {
    const percentSeriesMap = {};
    const chartData = {};
    for (const ticker in rawSeries) {
        if (!Object.prototype.hasOwnProperty.call(rawSeries, ticker)) {
            continue;
        }
        const values = rawSeries[ticker];
        const mappedValues = mapPercentValues(values, filteredIndices, filterActive);
        const percentValues =
            mappedValues.length === dates.length
                ? mappedValues
                : dates.map((_, idx) => Number(mappedValues[idx] ?? 0));
        percentSeriesMap[ticker] = percentValues;
        if (valueMode === 'absolute') {
            chartData[ticker] = percentValues.map(
                (val, idx) => ((totalValuesConverted[idx] ?? 0) * val) / 100
            );
        } else {
            chartData[ticker] = percentValues;
        }
    }
    return { percentSeriesMap, chartData };
}

function sortTickersByLatestValue(chartData) {
    return Object.keys(chartData).sort((a, b) => {
        const arrA = chartData[a] || [];
        const arrB = chartData[b] || [];
        const lastA = arrA[arrA.length - 1] ?? 0;
        const lastB = arrB[arrB.length - 1] ?? 0;
        return lastB - lastA;
    });
}

function deriveTickerFilters(explicitTickerFilters, assetClassFilter, baseTickerOrder) {
    if (assetClassFilter !== 'etf' && assetClassFilter !== 'stock') {
        return explicitTickerFilters;
    }
    const shouldMatchEtf = assetClassFilter === 'etf';
    const classMatchedTickers = baseTickerOrder.filter((ticker) => {
        if (typeof ticker === 'string' && ticker.toUpperCase() === 'OTHERS') {
            return false;
        }
        const ac = getHoldingAssetClass(ticker);
        return shouldMatchEtf ? ac === 'etf' : ac !== 'etf';
    });
    if (explicitTickerFilters.length) {
        // OR: explicit tickers + asset-class-matched tickers
        return [...new Set([...explicitTickerFilters, ...classMatchedTickers])];
    }
    return classMatchedTickers;
}

// Local resolveTickerColor logic to match original chart.js exactly
function resolveTickerColor(ticker, baseTickerOrder) {
    const colors = COLOR_PALETTES.COMPOSITION_CHART_COLORS;
    let colorIndex = baseTickerOrder.indexOf(ticker);
    if (colorIndex === -1 && ticker === 'Others') {
        colorIndex = baseTickerOrder.indexOf('Others');
    }
    if (colorIndex === -1) {
        colorIndex = baseTickerOrder.length;
    }
    return colors[colorIndex % colors.length];
}

function computeDateTimes(dates, filterFrom) {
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
    // Ensure minTime aligns with filter start for correct x-axis labels
    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    if (Number.isFinite(filterFromTime)) {
        minTime = Math.max(minTime, filterFromTime);
    }
    return { dateTimes, minTime, maxTime };
}

function computeMaxTotalValue(totalValuesConverted) {
    let maxTotalValue = 0;
    for (let i = 0; i < totalValuesConverted.length; i++) {
        if (Number.isFinite(totalValuesConverted[i]) && totalValuesConverted[i] > maxTotalValue) {
            maxTotalValue = totalValuesConverted[i];
        }
    }
    return maxTotalValue;
}

function createCompositionScales(padding, plotWidth, plotHeight, minTime, maxTime, yMax) {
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

function createAxisFormatter(valueMode, selectedCurrency) {
    return valueMode === 'absolute'
        ? (val) => formatCurrencyCompact(val, { currency: selectedCurrency })
        : (val) => `${val}%`;
}

function resolveStackValues(ticker, chartData, usingFilteredOthers, filteredOthers) {
    return ticker === 'Others' && usingFilteredOthers ? filteredOthers : chartData[ticker] || [];
}

function drawStackedArea(layerCtx, ticker, values, tickerIndex, cumulativeValues, drawCtx) {
    const color =
        resolveTickerColor(ticker, drawCtx.baseTickerOrder) ||
        drawCtx.colors[tickerIndex % drawCtx.colors.length];
    layerCtx.beginPath();
    layerCtx.fillStyle = `${color}80`;
    layerCtx.strokeStyle = 'rgba(128, 128, 128, 0.5)';
    layerCtx.lineWidth = 1;
    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation
    for (let index = 0; index < drawCtx.dates.length; index += 1) {
        const x = drawCtx.xScale(drawCtx.dateTimes[index]);
        const y = drawCtx.yScale(cumulativeValues[index] + values[index]);
        if (index === 0) {
            layerCtx.moveTo(x, y);
        } else {
            layerCtx.lineTo(x, y);
        }
    }
    for (let i = drawCtx.dates.length - 1; i >= 0; i -= 1) {
        const x = drawCtx.xScale(drawCtx.dateTimes[i]);
        const y = drawCtx.yScale(cumulativeValues[i]);
        layerCtx.lineTo(x, y);
    }
    layerCtx.closePath();
    layerCtx.fill();
    layerCtx.stroke();
    // Bolt: Optimize array allocation by mutating cumulativeValues in place instead of map
    for (let i = 0; i < cumulativeValues.length; i += 1) {
        cumulativeValues[i] += values[i];
    }
}

function drawStackedCompositionAreas(layerCtx, activeTickerOrder, drawCtx) {
    const cumulativeValues = new Array(drawCtx.dates.length).fill(0);
    // Bolt: Use standard for loop instead of .forEach to avoid closure allocation inside rendering loop
    for (let tickerIndex = 0; tickerIndex < activeTickerOrder.length; tickerIndex += 1) {
        const ticker = activeTickerOrder[tickerIndex];
        const values = resolveStackValues(
            ticker,
            drawCtx.chartData,
            drawCtx.usingFilteredOthers,
            drawCtx.filteredOthers
        );
        if (!Array.isArray(values) || values.length !== drawCtx.dates.length) {
            continue;
        }
        drawStackedArea(layerCtx, ticker, values, tickerIndex, cumulativeValues, drawCtx);
    }
}

function percentSeriesForTicker(ticker, holdingCtx) {
    if (ticker === 'Others' && holdingCtx.percentOthersSeries) {
        return holdingCtx.percentOthersSeries;
    }
    return holdingCtx.percentSeriesMap[ticker] || [];
}

function buildHoldingInfo(ticker, latestIndex, holdingCtx) {
    const percentSeries = percentSeriesForTicker(ticker, holdingCtx);
    const percent = percentSeries[latestIndex] ?? 0;
    const absoluteSeries =
        ticker === 'Others' && holdingCtx.usingFilteredOthers
            ? holdingCtx.filteredOthers
            : holdingCtx.chartData[ticker] || [];
    const latestTotal = holdingCtx.totalValuesConverted[latestIndex] ?? 0;
    const absoluteValue =
        holdingCtx.valueMode === 'absolute'
            ? (absoluteSeries[latestIndex] ?? 0)
            : (latestTotal * percent) / 100;
    return {
        ticker,
        percent,
        absolute: absoluteValue,
    };
}

function buildLatestHoldings(activeTickerOrder, holdingCtx) {
    const latestIndex = holdingCtx.dates.length - 1;
    const othersPercentSeries = percentSeriesForTicker('Others', holdingCtx);
    const othersPercentage =
        othersPercentSeries.length > 0 ? (othersPercentSeries[latestIndex] ?? 0) : 0;
    const shouldIncludeOthers = othersPercentage > 50 || holdingCtx.usingFilteredOthers;
    const visibleTickers = activeTickerOrder.filter(
        (ticker) => shouldIncludeOthers || ticker !== 'Others'
    );
    const latestHoldings = visibleTickers
        .map((ticker) => buildHoldingInfo(ticker, latestIndex, holdingCtx))
        .filter((holding) => holding.percent > 0.1)
        .sort((a, b) => b.percent - a.percent)
        .slice(0, 6);
    if (latestHoldings.length > 0) {
        return latestHoldings;
    }
    return visibleTickers
        .map((ticker) => buildHoldingInfo(ticker, latestIndex, holdingCtx))
        .sort((a, b) => b.percent - a.percent)
        .slice(0, 6);
}

function buildCrosshairSeries(activeTickerOrder, seriesCtx) {
    const seriesForCrosshair = [];
    for (let i = 0; i < activeTickerOrder.length; i += 1) {
        const ticker = activeTickerOrder[i];
        const values = resolveStackValues(
            ticker,
            seriesCtx.chartData,
            seriesCtx.usingFilteredOthers,
            seriesCtx.filteredOthers
        );
        if (!Array.isArray(values) || values.length !== seriesCtx.dates.length) {
            continue;
        }
        const points = new Array(seriesCtx.dateTimes.length);
        for (let j = 0; j < seriesCtx.dateTimes.length; j += 1) {
            points[j] = { time: seriesCtx.dateTimes[j], value: values[j] };
        }
        seriesForCrosshair.push({
            key: ticker,
            label: ticker === 'BRKB' ? 'BRK-B' : ticker,
            color: resolveTickerColor(ticker, seriesCtx.baseTickerOrder),
            getValueAtTime: createTimeInterpolator(points),
            formatValue: (value) =>
                seriesCtx.valueMode === 'absolute'
                    ? formatCurrencyInlineValue(value, seriesCtx.selectedCurrency)
                    : `${value.toFixed(2)}%`,
            formatDelta: (delta) =>
                seriesCtx.valueMode === 'absolute'
                    ? formatCurrencyInlineValue(delta, seriesCtx.selectedCurrency)
                    : formatPercentInline(delta),
            originalIndex: i,
        });
    }
    return seriesForCrosshair.sort((a, b) => {
        const indexA = activeTickerOrder.indexOf(a.key);
        const indexB = activeTickerOrder.indexOf(b.key);
        return indexA - indexB;
    });
}

function buildCompositionLayout(layoutKey, layoutCtx) {
    return {
        key: layoutKey,
        minTime: layoutCtx.minTime,
        maxTime: layoutCtx.maxTime,
        valueType: layoutCtx.valueMode === 'absolute' ? 'currency' : 'percent',
        valueMode: layoutCtx.valueMode,
        currency: layoutCtx.selectedCurrency,
        stackMaxValue: layoutCtx.yMax,
        padding: layoutCtx.padding,
        chartBounds: layoutCtx.chartBounds,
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
        dates: layoutCtx.dates,
        percentSeriesMap: layoutCtx.percentSeriesMap,
        percentOthersSeries: layoutCtx.percentOthersSeries,
        getTotalValueAtTime: layoutCtx.getTotalValueAtTime,
    };
}

function renderCompositionChartWithMode(ctx, chartManager, data, options = {}) {
    // 1. Validate Data
    const valueMode = options.valueMode === 'absolute' ? 'absolute' : 'percent';
    if (!isCompositionDataValid(data)) {
        showCompositionInvalidState();
        return;
    }
    setRunningAmountEmptyState(false);

    // 2. Setup Canvas Geometry and Static-Layer Cache Key
    const layoutKey = valueMode === 'absolute' ? 'compositionAbs' : 'composition';
    const selectedCurrency = transactionState.selectedCurrency || 'USD';
    const { chartDateRange } = transactionState;
    const explicitTickerFilters = getCompositionFilterTickers();
    const assetClassFilter = getCompositionAssetClassFilter();
    const { canvasWidth, canvasHeight, padding, plotWidth, plotHeight } =
        resolveCompositionGeometry(ctx, valueMode) ?? {};
    if (padding === undefined) {
        return;
    }
    const dpr = resolveCanvasDpr(ctx);
    const staticCacheKey = buildStaticCacheKey(
        valueMode,
        selectedCurrency,
        chartDateRange,
        assetClassFilter,
        explicitTickerFilters,
        canvasWidth,
        canvasHeight,
        dpr,
        buildDataFingerprint(data, valueMode, selectedCurrency)
    );
    const cachedLayer = findMatchingCompositionLayer(staticCacheKey, data);
    if (cachedLayer) {
        blitCachedCompositionLayer(
            ctx,
            cachedLayer,
            layoutKey,
            valueMode,
            canvasWidth,
            canvasHeight,
            chartManager
        );
        return;
    }

    // 3. Prepare Basic Data (Indices, Dates)
    const rawDates = data.dates.slice();
    const rawSeries = data.composition || data.series || {};
    const { filterFrom, filterTo } = resolveDateRangeFilters(chartDateRange);
    const filteredIndices = computeFilteredIndices(rawDates, filterFrom, filterTo);
    const dates =
        filterFrom || filterTo ? filteredIndices.map((i) => rawDates[i]) : rawDates.slice();
    if (dates.length === 0) {
        showCompositionEmptyState(valueMode);
        return;
    }

    // 3. Prepare Values (Total Values, Conversion, Percent Mapping)
    const totalValuesConverted = resolveTotalValues(data, filteredIndices, dates, selectedCurrency);
    const { percentSeriesMap, chartData } = buildCompositionChartData(
        rawSeries,
        filteredIndices,
        Boolean(filterFrom || filterTo),
        dates,
        valueMode,
        totalValuesConverted
    );

    // 4. Determine Active Tickers and Sort Order
    const baseTickerOrder = sortTickersByLatestValue(chartData);
    const derivedTickerFilters = deriveTickerFilters(
        explicitTickerFilters,
        assetClassFilter,
        baseTickerOrder
    );
    const {
        order: filteredOrder,
        filteredOthers,
        filteredReference,
    } = buildCompositionDisplayOrder(
        baseTickerOrder,
        chartData,
        derivedTickerFilters,
        dates.length,
        valueMode === 'absolute' ? percentSeriesMap : null
    );
    const { percentOthersSeries, activeTickerOrder, usingFilteredOthers } =
        resolveActiveTickerOrder(
            filteredOrder,
            baseTickerOrder,
            valueMode,
            filteredOthers,
            filteredReference
        );
    // 5. Setup Scales
    const colors = COLOR_PALETTES.COMPOSITION_CHART_COLORS;
    const { dateTimes, minTime, maxTime } = computeDateTimes(dates, filterFrom);
    const yMax =
        valueMode === 'absolute' ? Math.max(computeMaxTotalValue(totalValuesConverted), 1) : 100;
    const { xScale, yScale } = createCompositionScales(
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        yMax
    );

    // 6. Draw Axes
    const chartBounds = {
        top: padding.top,
        bottom: padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };
    const staticLayer = createStaticLayer(canvasWidth, canvasHeight, dpr, ctx.canvas);
    const layerCtx = staticLayer ? staticLayer.ctx : ctx;
    drawAxes(
        layerCtx,
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        0,
        yMax,
        xScale,
        yScale,
        createAxisFormatter(valueMode, selectedCurrency),
        valueMode !== 'absolute'
    );

    // 7. Render Stacked Areas
    drawStackedCompositionAreas(layerCtx, activeTickerOrder, {
        dates,
        chartData,
        usingFilteredOthers,
        filteredOthers,
        baseTickerOrder,
        colors,
        dateTimes,
        xScale,
        yScale,
    });
    if (staticLayer) {
        ctx.drawImage(staticLayer.canvas, 0, 0, canvasWidth, canvasHeight);
    }

    // 8. Prepare Legend and Crosshair Data
    const holdingCtx = {
        percentSeriesMap,
        percentOthersSeries,
        chartData,
        usingFilteredOthers,
        filteredOthers,
        totalValuesConverted,
        valueMode,
        dates,
    };
    const holdingsForLegend = buildLatestHoldings(activeTickerOrder, holdingCtx);
    const legendSeries = holdingsForLegend.map((holding) => ({
        key: holding.ticker,
        name: holding.ticker === 'BRKB' ? 'BRK-B' : holding.ticker,
        color: resolveTickerColor(holding.ticker, baseTickerOrder),
    }));
    const seriesCtx = {
        chartData,
        usingFilteredOthers,
        filteredOthers,
        dates,
        dateTimes,
        baseTickerOrder,
        valueMode,
        selectedCurrency,
    };
    const sortedSeriesForCrosshair = buildCrosshairSeries(activeTickerOrder, seriesCtx);
    const totalValuePoints = dateTimes.map((time, idx) => ({
        time,
        value: Number(totalValuesConverted[idx] ?? 0),
    }));
    clearCompositionLayout(valueMode);
    chartLayouts[layoutKey] = buildCompositionLayout(layoutKey, {
        minTime,
        maxTime,
        valueMode,
        selectedCurrency,
        yMax,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        sortedSeriesForCrosshair,
        dates,
        percentSeriesMap,
        percentOthersSeries,
        getTotalValueAtTime: createTimeInterpolator(totalValuePoints),
    });
    if (staticLayer) {
        compositionStaticLayerCache = {
            key: staticCacheKey,
            data,
            canvas: staticLayer.canvas,
            layout: chartLayouts[layoutKey],
            legendSeries,
        };
    }
    drawCrosshairOverlay(ctx, chartLayouts[layoutKey]);
    updateLegend(legendSeries, chartManager);
}
function drawCompositionChartLoader(ctx, chartManager, valueMode) {
    stopPerformanceAnimation();
    stopContributionAnimation();
    stopFxAnimation();
    const emptyState = document.getElementById('runningAmountEmpty');
    if (!compositionDataCache && compositionDataLoading) {
        if (emptyState) {
            emptyState.style.display = 'block';
        }
        return;
    }
    if (compositionDataCache) {
        renderCompositionChartWithMode(ctx, chartManager, compositionDataCache, { valueMode });
        return;
    }
    compositionDataLoading = true;
    loadCompositionSnapshotData({
        realtime: false,
        onRealtimeUpdate: () => {
            compositionStaticLayerCache = null;
            chartManager.update();
        },
    })
        .then((data) => {
            if (!data) {
                throw new Error('Failed to load composition data');
            }
            compositionDataCache = data;
            renderCompositionChartWithMode(ctx, chartManager, data, { valueMode });
        })
        .catch((error) => {
            logger.warn('Composition chart rendering failed:', error);
            if (valueMode === 'absolute') {
                chartLayouts.compositionAbs = null;
            } else {
                chartLayouts.composition = null;
            }
            updateCrosshairUI(null, null);
            if (emptyState) {
                emptyState.style.display = 'block';
            }
        })
        .finally(() => {
            compositionDataLoading = false;
        });
}
function drawCompositionChart(ctx, chartManager) {
    drawCompositionChartLoader(ctx, chartManager, 'percent');
}
function drawCompositionAbsoluteChart(ctx, chartManager) {
    drawCompositionChartLoader(ctx, chartManager, 'absolute');
}
export {
    drawCompositionChart,
    drawCompositionAbsoluteChart,
    aggregateCompositionSeries,
    buildCompositionDisplayOrder,
};
