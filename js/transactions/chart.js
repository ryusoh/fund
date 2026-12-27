import { transactionState } from './state.js';

import {
    stopPerformanceAnimation,
    stopContributionAnimation,
    stopFxAnimation,
    setGlowOverlayAvailable,
    beginGlowCapture,
    paintOverlayGlow,
} from './chart/animation.js';

import {
    getContributionSeriesForTransactions,
    buildContributionSeriesFromTransactions,
    buildFilteredBalanceSeries,
} from './chart/data/contribution.js';

export {
    getContributionSeriesForTransactions,
    buildContributionSeriesFromTransactions,
    buildFilteredBalanceSeries,
};

export { hasActiveTransactionFilters } from './state.js';

import {
    generateConcreteTicks,
    generateYearBasedTicks,
    computePercentTickInfo,
} from './chart/core.js';
import {
    updateCrosshairUI,
    legendState,
    setCrosshairExternalUpdate,
    attachCrosshairEvents,
    setCrosshairOverlayCanvas,
    paintCrosshairOverlay,
    clearCrosshairOverlay,
    getCrosshairOverlayPaintCount,
    getCrosshairOverlayCanvas,
    invalidatePointerRect,
    setCrosshairOverlayGlowPainter,
} from './chart/interaction.js';

// ---------------------------------------------------------------------------
// Lazy renderer loader — each renderer is only fetched on first use
// ---------------------------------------------------------------------------

const rendererCache = {};

async function loadRenderer(name) {
    if (rendererCache[name]) {
        return rendererCache[name];
    }
    const mod = await import(`./chart/renderers/${name}.js`);
    rendererCache[name] = mod;
    return mod;
}

// ---------------------------------------------------------------------------
// Crosshair overlay layer
//
// `#runningAmountOverlay` is a transparent canvas stacked over the chart canvas.
// The crosshair is painted there, so a pointer move repaints a handful of
// strokes instead of re-rendering (and re-rasterizing) the whole chart.
// ---------------------------------------------------------------------------

const CROSSHAIR_OVERLAY_ID = 'runningAmountOverlay';
let cachedOverlayCanvas = null;

function resolveCrosshairOverlay(baseCanvas) {
    if (typeof document === 'undefined' || !baseCanvas) {
        return null;
    }
    if (cachedOverlayCanvas && cachedOverlayCanvas.isConnected) {
        return cachedOverlayCanvas === baseCanvas ? null : cachedOverlayCanvas;
    }
    const parent = baseCanvas.parentElement;
    const overlay = parent
        ? parent.querySelector(`#${CROSSHAIR_OVERLAY_ID}`)
        : document.getElementById(CROSSHAIR_OVERLAY_ID);
    if (!overlay || overlay === baseCanvas) {
        cachedOverlayCanvas = null;
        return null;
    }
    cachedOverlayCanvas = overlay;
    return overlay;
}

function hasLiveCrosshairOverlay() {
    const overlay = getCrosshairOverlayCanvas();
    if (!overlay) {
        return false;
    }
    // A detached canvas still accepts drawing, which would silently swallow the
    // crosshair; treat it as absent so the caller falls back to a chart redraw.
    return overlay.isConnected !== false;
}

function syncCrosshairOverlay(baseCanvas, dpr) {
    const overlay = resolveCrosshairOverlay(baseCanvas);
    if (!overlay) {
        setCrosshairOverlayCanvas(null);
        return false;
    }
    if (overlay.width !== baseCanvas.width || overlay.height !== baseCanvas.height) {
        overlay.width = baseCanvas.width;
        overlay.height = baseCanvas.height;
    }
    const overlayCtx = setCrosshairOverlayCanvas(overlay);
    if (!overlayCtx) {
        return false;
    }
    // Resizing the canvas resets its transform; keep CSS-pixel drawing for the
    // crosshair so it uses the same coordinates as the chart layout.
    overlayCtx.setTransform(1, 0, 0, 1, 0, 0);
    overlayCtx.scale(dpr, dpr);
    return true;
}

// --- Main Chart Manager ---

export function createChartManager(options = {}) {
    const crosshairCallbacks = options.crosshairCallbacks || {};
    setCrosshairExternalUpdate(crosshairCallbacks.onUpdate || null);
    setCrosshairOverlayGlowPainter((overlayCtx, layout, timestamp) => {
        paintOverlayGlow(overlayCtx, timestamp);
    });
    updateCrosshairUI(null, null);

    let pendingFrame = null;

    const renderFrame = async (timestamp) => {
        pendingFrame = null;
        const canvas = /** @type {HTMLCanvasElement | null} */ (
            document.getElementById('runningAmountCanvas')
        );
        if (!canvas) {
            stopAnimationsAndCrosshair();
            return;
        }

        const ctx = canvas.getContext('2d');
        if (!ctx) {
            stopAnimationsAndCrosshair();
            return;
        }

        attachCrosshairEvents(canvas, chartManager);

        const dpr = window.devicePixelRatio || 1;
        const displayWidth = canvas.offsetWidth;
        const displayHeight = canvas.offsetHeight;

        if (displayWidth === 0 || displayHeight === 0) {
            stopAnimationsAndCrosshair();
            return;
        }

        const targetWidth = Math.round(displayWidth * dpr);
        const targetHeight = Math.round(displayHeight * dpr);
        if (canvas.width !== targetWidth || canvas.height !== targetHeight) {
            canvas.width = targetWidth;
            canvas.height = targetHeight;
        }

        // The glow halo animates on the overlay layer when one exists, so this
        // canvas (and its CSS filters) only has to be rasterized once per render.
        setGlowOverlayAvailable(syncCrosshairOverlay(canvas, dpr));
        beginGlowCapture();

        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.scale(dpr, dpr);
        ctx.clearRect(0, 0, displayWidth, displayHeight);

        const overlayPaintsBefore = getCrosshairOverlayPaintCount();
        await dispatchChartRender(ctx, chartManager, timestamp);
        // Every renderer paints the crosshair itself, but paths that bail out
        // early (empty data, hidden pane) still need the overlay refreshed so a
        // stale crosshair never outlives the layout it belonged to.
        if (getCrosshairOverlayPaintCount() === overlayPaintsBefore) {
            paintCrosshairOverlay();
        }
        invalidatePointerRect();
    };

    const chartManager = {
        update() {
            legendState.performanceDirty = true;
            legendState.contributionDirty = true;
            this.redraw();
        },

        redraw() {
            if (pendingFrame !== null) {
                return;
            }
            pendingFrame = requestAnimationFrame(renderFrame);
        },

        // Repaint only the overlay (glow halos + crosshair). Falls back to a full
        // chart redraw when the page has no overlay layer.
        paintGlow(timestamp) {
            if (pendingFrame !== null) {
                return;
            }
            const canvas = document.getElementById('runningAmountCanvas');
            if (!canvas) {
                stopAnimationsAndCrosshair();
                return;
            }
            // A hidden plot must not clear the active analysis pane's crosshair.
            if (canvas.offsetWidth === 0 || canvas.offsetHeight === 0) {
                return;
            }
            const overlay = resolveCrosshairOverlay(canvas);
            if (!overlay) {
                this.redraw();
                return;
            }
            const dpr = window.devicePixelRatio || 1;
            syncCrosshairOverlay(canvas, dpr);
            paintCrosshairOverlay(timestamp);
        },

        // Repaint only the crosshair layer (pointer move / drag). Returns true
        // when the paint was handled without touching the chart canvas.
        paintCrosshair() {
            if (pendingFrame !== null) {
                // A chart render is already queued for this frame; it repaints
                // the overlay with the latest crosshair state when it runs.
                return false;
            }
            if (!hasLiveCrosshairOverlay()) {
                // No overlay layer on this page: fall back to a full redraw so
                // the crosshair still paints onto the chart canvas.
                this.redraw();
                return false;
            }
            paintCrosshairOverlay();
            return true;
        },
    };

    return chartManager;
}

function stopAnimationsAndCrosshair() {
    stopPerformanceAnimation();
    stopContributionAnimation();
    stopFxAnimation();
    updateCrosshairUI(null, null);
    clearCrosshairOverlay();
}

async function renderCoreCharts(activeChart, ctx, chartManager, timestamp) {
    if (activeChart === 'performance') {
        const { drawPerformanceChart } = await loadRenderer('performance');
        await drawPerformanceChart(ctx, chartManager, timestamp);
        return true;
    } else if (activeChart === 'drawdown') {
        const { drawDrawdownChart } = await loadRenderer('drawdown');
        await drawDrawdownChart(ctx, chartManager, timestamp);
        return true;
    } else if (activeChart === 'drawdownAbs') {
        const { drawContributionChart } = await loadRenderer('contribution');
        await drawContributionChart(ctx, chartManager, timestamp, { drawdownMode: true });
        return true;
    } else if (activeChart === 'composition') {
        const { drawCompositionChart } = await loadRenderer('composition');
        drawCompositionChart(ctx, chartManager);
        return true;
    } else if (activeChart === 'compositionAbs') {
        const { drawCompositionAbsoluteChart } = await loadRenderer('composition');
        drawCompositionAbsoluteChart(ctx, chartManager);
        return true;
    } else if (activeChart === 'concentration') {
        const { drawConcentrationChart } = await loadRenderer('concentration');
        drawConcentrationChart(ctx, chartManager, timestamp);
        return true;
    } else if (activeChart === 'pe') {
        const { drawPEChart } = await loadRenderer('pe');
        drawPEChart(ctx, chartManager, timestamp);
        return true;
    } else if (activeChart === 'sectors') {
        const { drawSectorsChart } = await loadRenderer('sectors');
        drawSectorsChart(ctx, chartManager);
        return true;
    } else if (activeChart === 'sectorsAbs') {
        const { drawSectorsAbsoluteChart } = await loadRenderer('sectors');
        drawSectorsAbsoluteChart(ctx, chartManager);
        return true;
    }
    return false;
}

async function renderExtendedCharts(activeChart, ctx, chartManager, timestamp) {
    if (activeChart === 'geography') {
        const { drawGeographyChart } = await loadRenderer('geography');
        drawGeographyChart(ctx, chartManager);
        return true;
    } else if (activeChart === 'geographyAbs') {
        const { drawGeographyAbsoluteChart } = await loadRenderer('geography');
        drawGeographyAbsoluteChart(ctx, chartManager);
        return true;
    } else if (activeChart === 'marketcap') {
        const { drawMarketcapChart } = await loadRenderer('marketcap');
        drawMarketcapChart(ctx, chartManager);
        return true;
    } else if (activeChart === 'marketcapAbs') {
        const { drawMarketcapAbsoluteChart } = await loadRenderer('marketcap');
        drawMarketcapAbsoluteChart(ctx, chartManager);
        return true;
    } else if (activeChart === 'rolling') {
        const { drawRollingChart } = await loadRenderer('rolling');
        await drawRollingChart(ctx, chartManager, timestamp);
        return true;
    } else if (activeChart === 'volatility') {
        const { drawVolatilityChart } = await loadRenderer('volatility');
        await drawVolatilityChart(ctx, chartManager, timestamp);
        return true;
    } else if (activeChart === 'beta') {
        const { drawBetaChart } = await loadRenderer('beta');
        await drawBetaChart(ctx, chartManager, timestamp);
        return true;
    } else if (activeChart === 'yield') {
        const { drawYieldChart } = await loadRenderer('yield');
        await drawYieldChart(ctx, chartManager, timestamp);
        return true;
    } else if (activeChart === 'fx') {
        const { drawFxChart } = await loadRenderer('fx');
        drawFxChart(ctx, chartManager, timestamp);
        return true;
    }
    return false;
}

async function dispatchChartRender(ctx, chartManager, timestamp) {
    const activeChart = transactionState.activeChart;

    if (await renderCoreCharts(activeChart, ctx, chartManager, timestamp)) {
        return;
    }

    if (await renderExtendedCharts(activeChart, ctx, chartManager, timestamp)) {
        return;
    }

    const { drawContributionChart } = await loadRenderer('contribution');
    await drawContributionChart(ctx, chartManager, timestamp);
}

export const __chartTestables = {
    generateConcreteTicks,
    computePercentTickInfo,
    buildFilteredBalanceSeries,
    generateYearBasedTicks,
    rendererCache,
};
