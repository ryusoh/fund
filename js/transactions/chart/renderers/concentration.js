import { transactionState } from '../../state.js';
import { chartLayouts } from '../state.js';
import { loadCompositionSnapshotData } from '../../dataLoader.js';
import { mountainFill, CHART_LINE_WIDTHS } from '../../../config.js';
import { BENCHMARK_GRADIENTS } from '../config.js';
import { logger } from '@utils/logger.js';
import {
    stopPerformanceAnimation,
    stopContributionAnimation,
    stopFxAnimation,
    stopPeAnimation,
    isAnimationEnabled,
    advanceConcentrationAnimation,
    scheduleConcentrationAnimation,
    drawSeriesGlow,
} from '../animation.js';
import { updateCrosshairUI, updateLegend, drawCrosshairOverlay } from '../interaction.js';
import { drawAxes, drawMountainFill, drawEndValue } from '../core.js';
import { getChartColors, createTimeInterpolator, clampTime, parseLocalDate } from '../helpers.js';

// Share a data cache with the composition renderer.
// Each renderer may be loaded independently, so we maintain our own cache reference.
let concentrationDataCache = null;
let concentrationDataLoading = false;

/**
 * ETF internal HHI values loaded from data/etf_hhi.json.
 * Populated asynchronously when the module loads.
 */
let ETF_INTERNAL_HHI = {};

/**
 * Load ETF HHI data from JSON file.
 * This data is calculated from sector/country/marketcap allocations.
 */
async function loadETFHHIData() {
    if (Object.keys(ETF_INTERNAL_HHI).length > 0) {
        return ETF_INTERNAL_HHI; // Already loaded
    }

    try {
        const response = await fetch('../data/etf_hhi.json');
        if (!response.ok) {
            logger.warn('ETF HHI data not found, using fallback values');
            // Fallback to minimal set with conservative estimates
            ETF_INTERNAL_HHI = {
                VT: 4019, // Calculated from country allocation
                VOO: 6488, // Calculated from market cap distribution
                QQQ: 7398, // Calculated from market cap distribution
                SPY: 1733, // Calculated from sector allocation
                VTI: 4050, // Calculated from market cap distribution
            };
            return ETF_INTERNAL_HHI;
        }

        const data = await response.json();
        // Filter to just the numeric HHI values (exclude metadata keys)
        ETF_INTERNAL_HHI = Object.fromEntries(
            Object.entries(data).filter(
                ([key, value]) => !key.startsWith('_') && typeof value === 'number'
            )
        );

        return ETF_INTERNAL_HHI;
    } catch (error) {
        logger.warn('Failed to load ETF HHI data:', error);
        // Fallback to minimal set
        ETF_INTERNAL_HHI = {
            VT: 4019,
            VOO: 6488,
            QQQ: 7398,
            SPY: 1733,
            VTI: 4050,
        };
        return ETF_INTERNAL_HHI;
    }
}

/**
 * Calculate adjusted HHI contribution for a holding.
 * For ETFs, we adjust by their internal diversification.
 * For individual stocks, HHI contribution = weight².
 * For ETFs, HHI contribution = weight² × (ETF_HHI / 10000).
 */
function calculateAdjustedHhiContribution(ticker, normalizedWeight) {
    const etfHhi = ETF_INTERNAL_HHI[ticker];
    if (etfHhi) {
        // ETF: adjust by internal HHI
        return normalizedWeight * normalizedWeight * (etfHhi / 10000);
    }
    // Individual stock: full weight squared
    return normalizedWeight * normalizedWeight;
}

export function _getValidDate(dateStr, filterFrom, filterTo) {
    const date = new Date(dateStr);
    if (Number.isNaN(date.getTime())) {
        return null;
    }
    if (filterFrom && date < filterFrom) {
        return null;
    }
    if (filterTo && date > filterTo) {
        return null;
    }
    return date;
}

export function _gatherActiveWeights(index, tickers, compositionSeries) {
    let totalWeight = 0;
    const activeWeights = [];
    const activeTickers = [];

    for (let j = 0; j < tickers.length; j += 1) {
        const ticker = tickers[j];
        const values = compositionSeries[ticker];
        const pct = Number(Array.isArray(values) ? (values[index] ?? 0) : 0);
        if (Number.isFinite(pct) && pct > 0) {
            activeWeights.push(pct);
            activeTickers.push(ticker);
            totalWeight += pct;
        }
    }

    return { totalWeight, activeWeights, activeTickers };
}

export function _computeConcentrationMetrics(activeWeights, activeTickers, totalWeight) {
    let hhi = 0;
    for (let j = 0; j < activeWeights.length; j += 1) {
        const w = activeWeights[j];
        const ticker = activeTickers[j];
        const normalized = w / totalWeight;
        hhi += calculateAdjustedHhiContribution(ticker, normalized);
    }

    const effectiveHoldings = hhi > 0 ? 1 / hhi : 0;
    return { hhi, effectiveHoldings };
}

/**
 * Build a concentration (HHI) time-series from composition data.
 *
 * @param {string[]} dates - Array of date strings from composition data.
 * @param {Object} compositionSeries - Map of ticker → array of percentage values.
 * @param {Date|null} filterFrom - Optional start date filter.
 * @param {Date|null} filterTo - Optional end date filter.
 * @returns {{ date: Date, hhi: number, effectiveHoldings: number }[]}
 */
export function buildConcentrationSeries(dates, compositionSeries, filterFrom, filterTo) {
    if (!Array.isArray(dates) || dates.length === 0) {
        return [];
    }
    if (!compositionSeries || typeof compositionSeries !== 'object') {
        return [];
    }

    const tickers = Object.keys(compositionSeries);
    if (tickers.length === 0) {
        return [];
    }

    const result = [];

    for (let i = 0; i < dates.length; i += 1) {
        const date = _getValidDate(dates[i], filterFrom, filterTo);
        if (!date) {
            continue;
        }

        const { totalWeight, activeWeights, activeTickers } = _gatherActiveWeights(
            i,
            tickers,
            compositionSeries
        );

        if (totalWeight <= 0 || activeWeights.length === 0) {
            continue;
        }

        const { hhi, effectiveHoldings } = _computeConcentrationMetrics(
            activeWeights,
            activeTickers,
            totalWeight
        );

        result.push({
            date,
            hhi,
            effectiveHoldings,
        });
    }

    return result;
}

function setConcentrationEmptyStateVisible(emptyState, visible) {
    if (emptyState) {
        emptyState.style.display = visible ? 'block' : 'none';
    }
}

function showConcentrationEmptyState(emptyState) {
    chartLayouts.concentration = null;
    updateCrosshairUI(null, null);
    setConcentrationEmptyStateVisible(emptyState, true);
}

function ensureConcentrationData(chartManager, emptyState) {
    if (!concentrationDataCache && concentrationDataLoading) {
        setConcentrationEmptyStateVisible(emptyState, true);
        return null;
    }

    if (concentrationDataCache) {
        return concentrationDataCache;
    }

    concentrationDataLoading = true;
    loadCompositionSnapshotData({ realtime: false })
        .then((data) => {
            if (!data) {
                throw new Error('Failed to load composition data');
            }
            concentrationDataCache = data;
            chartManager.redraw();
        })
        .catch((error) => {
            logger.warn('Concentration chart rendering failed:', error);
            chartLayouts.concentration = null;
            updateCrosshairUI(null, null);
            setConcentrationEmptyStateVisible(emptyState, true);
        })
        .finally(() => {
            concentrationDataLoading = false;
        });
    setConcentrationEmptyStateVisible(emptyState, true);
    return null;
}

function isConcentrationSnapshotValid(data) {
    return Boolean(
        data && typeof data === 'object' && Array.isArray(data.dates) && data.dates.length > 0
    );
}

function resolveConcentrationGeometry(ctx) {
    const canvas = ctx.canvas;
    const isMobile = window.innerWidth <= 768;
    const padding = isMobile
        ? { top: 15, right: 20, bottom: 35, left: 50 }
        : { top: 20, right: 30, bottom: 48, left: 70 };
    const plotWidth = canvas.offsetWidth - padding.left - padding.right;
    const plotHeight = canvas.offsetHeight - padding.top - padding.bottom;

    if (plotWidth <= 0 || plotHeight <= 0) {
        chartLayouts.concentration = null;
        updateCrosshairUI(null, null);
        return null;
    }
    return { isMobile, padding, plotWidth, plotHeight };
}

function computeConcentrationExtents(series, filterFrom) {
    let minTime = Infinity;
    let maxTime = -Infinity;
    let dataMax = -Infinity;
    for (let i = 0; i < series.length; i++) {
        const time = series[i].date.getTime();
        if (time < minTime) {
            minTime = time;
        }
        if (time > maxTime) {
            maxTime = time;
        }

        const eh = series[i].effectiveHoldings;
        if (eh > dataMax) {
            dataMax = eh;
        }
    }

    const filterFromTime = filterFrom ? filterFrom.getTime() : null;
    if (Number.isFinite(filterFromTime)) {
        minTime = Math.max(minTime, filterFromTime);
    }
    return { minTime, maxTime, dataMax };
}

function createConcentrationScales(padding, plotWidth, plotHeight, minTime, maxTime, yMax) {
    // Y range: start from 0 (most concentrated), extend to max effective holdings
    const yMin = 0;
    const xScale = (t) =>
        padding.left +
        (maxTime === minTime ? plotWidth / 2 : ((t - minTime) / (maxTime - minTime)) * plotWidth);
    const yScale = (v) => padding.top + plotHeight - ((v - yMin) / (yMax - yMin || 1)) * plotHeight;
    return { xScale, yScale, yMin };
}

function resolveConcentrationLineStyle(colors) {
    const contributionGradientStops = BENCHMARK_GRADIENTS['^LZ'] || [
        colors.portfolio,
        colors.portfolio,
    ];
    const lineColor = contributionGradientStops[1] || colors.portfolio || '#ffef2f';
    const lineThickness = CHART_LINE_WIDTHS.contribution ?? 2;
    return { contributionGradientStops, lineColor, lineThickness };
}

function drawConcentrationMountainFill(
    ctx,
    coords,
    yMin,
    yScale,
    lineColor,
    contributionGradientStops,
    chartBounds
) {
    if (!mountainFill.enabled) {
        return;
    }
    drawMountainFill(ctx, coords, yScale(yMin), {
        color: lineColor,
        colorStops: contributionGradientStops,
        opacityTop: 0.3,
        opacityBottom: 0.05,
        bounds: chartBounds,
    });
}

function strokeConcentrationLine(
    ctx,
    coords,
    contributionGradientStops,
    lineColor,
    padding,
    plotWidth,
    lineThickness
) {
    // Draw line path with gradient
    if (contributionGradientStops.length === 2) {
        const gradient = ctx.createLinearGradient(padding.left, 0, padding.left + plotWidth, 0);
        gradient.addColorStop(0, contributionGradientStops[0]);
        gradient.addColorStop(1, contributionGradientStops[1]);
        ctx.strokeStyle = gradient;
    } else {
        ctx.strokeStyle = lineColor;
    }
    ctx.beginPath();
    ctx.lineWidth = lineThickness;
    // Use standard for loop instead of .forEach to avoid closure allocation inside rendering loop
    for (let index = 0; index < coords.length; index += 1) {
        const coord = coords[index];
        if (index === 0) {
            ctx.moveTo(coord.x, coord.y);
        } else {
            ctx.lineTo(coord.x, coord.y);
        }
    }
    ctx.stroke();
}

function drawConcentrationEndLabel(
    ctx,
    series,
    lineColor,
    isMobile,
    padding,
    plotWidth,
    plotHeight,
    xScale,
    yScale
) {
    const lastPoint = series[series.length - 1];
    const showLabels = transactionState.showChartLabels !== false;
    if (!showLabels || !lastPoint) {
        return;
    }
    drawEndValue(
        ctx,
        xScale(lastPoint.date.getTime()),
        yScale(lastPoint.effectiveHoldings),
        lastPoint.effectiveHoldings,
        lineColor,
        isMobile,
        padding,
        plotWidth,
        plotHeight,
        (v) => v.toFixed(1),
        true,
        null
    );
}

function drawConcentrationGlow(
    ctx,
    chartManager,
    timestamp,
    coords,
    lineColor,
    lineThickness,
    isMobile
) {
    if (!isAnimationEnabled('concentration')) {
        return;
    }
    drawSeriesGlow(
        ctx,
        { coords, color: lineColor, lineWidth: lineThickness },
        {
            basePhase: advanceConcentrationAnimation(timestamp),
            seriesIndex: 0,
            isMobile,
            chartKey: 'concentration',
        }
    );
    scheduleConcentrationAnimation(chartManager);
}

function buildConcentrationLayout(
    series,
    minTime,
    maxTime,
    padding,
    chartBounds,
    xScale,
    yScale,
    plotWidth,
    lineColor
) {
    const ehPoints = series.map((p) => ({ time: p.date.getTime(), value: p.effectiveHoldings }));
    const hhiPoints = series.map((p) => ({ time: p.date.getTime(), value: p.hhi }));

    return {
        key: 'concentration',
        minTime,
        maxTime,
        valueType: 'number',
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
        series: [
            {
                key: 'effectiveHoldings',
                name: 'Eff. Holdings',
                label: 'Eff. Holdings',
                color: lineColor,
                getValueAtTime: createTimeInterpolator(ehPoints),
                formatValue: (v) => `${v.toFixed(1)} holdings`,
                formatDelta: (d) => `${d > 0 ? '+' : ''}${d.toFixed(1)}`,
            },
            {
                key: 'hhi',
                name: 'HHI',
                label: 'HHI',
                color: '#aaa',
                getValueAtTime: createTimeInterpolator(hhiPoints),
                formatValue: (v) => `HHI ${v.toFixed(3)}`,
                formatDelta: (d) => `${d > 0 ? '+' : ''}${d.toFixed(3)}`,
            },
        ],
    };
}

function updateConcentrationLegend(series, lineColor, chartManager) {
    const lastPoint = series[series.length - 1];
    const latestEh = lastPoint ? lastPoint.effectiveHoldings : 0;
    const latestHhi = lastPoint ? lastPoint.hhi : 0;
    updateLegend(
        [
            {
                key: 'concentration',
                name: `Eff. Holdings: ${latestEh.toFixed(1)}  ·  HHI: ${latestHhi.toFixed(3)}`,
                color: lineColor,
            },
        ],
        chartManager
    );
}

/**
 * Draw the concentration chart – a single line showing HHI over time.
 */
export async function drawConcentrationChart(ctx, chartManager, timestamp) {
    // Ensure ETF HHI data is loaded
    await loadETFHHIData();

    stopPerformanceAnimation();
    stopContributionAnimation();
    stopFxAnimation();
    stopPeAnimation();

    const emptyState = document.getElementById('runningAmountEmpty');

    // --- Data loading (use expanded composition for look-through) ---
    const data = await ensureConcentrationData(chartManager, emptyState);
    if (!data) {
        return;
    }

    if (!isConcentrationSnapshotValid(data)) {
        showConcentrationEmptyState(emptyState);
        return;
    }
    setConcentrationEmptyStateVisible(emptyState, false);

    // --- Build HHI series ---
    const { chartDateRange } = transactionState;
    const filterFrom = chartDateRange.from ? parseLocalDate(chartDateRange.from) : null;
    const filterTo = chartDateRange.to ? parseLocalDate(chartDateRange.to) : null;

    const series = buildConcentrationSeries(
        data.dates,
        data.composition || data.series || {},
        filterFrom,
        filterTo
    );

    if (series.length === 0) {
        showConcentrationEmptyState(emptyState);
        return;
    }

    // --- Canvas setup ---
    const geometry = resolveConcentrationGeometry(ctx);
    if (!geometry) {
        return;
    }
    const { isMobile, padding, plotWidth, plotHeight } = geometry;

    // --- Scales ---
    const { minTime, maxTime, dataMax } = computeConcentrationExtents(series, filterFrom);
    const yMax = dataMax + Math.max(dataMax * 0.1, 0.5);
    const { xScale, yScale, yMin } = createConcentrationScales(
        padding,
        plotWidth,
        plotHeight,
        minTime,
        maxTime,
        yMax
    );

    // --- Draw axes ---
    const chartBounds = {
        top: padding.top,
        bottom: padding.top + plotHeight,
        left: padding.left,
        right: padding.left + plotWidth,
    };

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
        (v) => (Number.isInteger(v) ? `${v}` : v.toFixed(1)),
        false
    );

    // --- Draw line ---
    const rootStyles = window.getComputedStyle(document.documentElement);
    const colors = getChartColors(rootStyles);
    const { contributionGradientStops, lineColor, lineThickness } =
        resolveConcentrationLineStyle(colors);

    const coords = series.map((point) => ({
        x: xScale(point.date.getTime()),
        y: yScale(point.effectiveHoldings),
        time: point.date.getTime(),
        value: point.effectiveHoldings,
    }));

    drawConcentrationMountainFill(
        ctx,
        coords,
        yMin,
        yScale,
        lineColor,
        contributionGradientStops,
        chartBounds
    );
    strokeConcentrationLine(
        ctx,
        coords,
        contributionGradientStops,
        lineColor,
        padding,
        plotWidth,
        lineThickness
    );

    // End value label
    drawConcentrationEndLabel(
        ctx,
        series,
        lineColor,
        isMobile,
        padding,
        plotWidth,
        plotHeight,
        xScale,
        yScale
    );

    // --- Glow animation at endpoint ---
    drawConcentrationGlow(ctx, chartManager, timestamp, coords, lineColor, lineThickness, isMobile);

    // --- Layout for crosshair ---
    chartLayouts.concentration = buildConcentrationLayout(
        series,
        minTime,
        maxTime,
        padding,
        chartBounds,
        xScale,
        yScale,
        plotWidth,
        lineColor
    );

    drawCrosshairOverlay(ctx, chartLayouts.concentration);

    // --- Legend ---
    updateConcentrationLegend(series, lineColor, chartManager);
}
