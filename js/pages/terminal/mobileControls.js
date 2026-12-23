import {
    getShowChartLabels,
    setActiveChart,
    setChartDateRange,
    setShowChartLabels,
    transactionState,
    whenTransactionDataReady,
} from '@js/transactions/state.js';
import {
    clearCrosshairOverlay,
    crosshairState,
    updateCrosshairUI,
} from '@js/transactions/chart/interaction.js';
import { adjustMobilePanels } from '@js/transactions/layout.js';
import { updateContextYearFromRange } from '@js/transactions/terminal/dateUtils.js';
import { showOnlyTerminalPane } from '@js/transactions/paneVisibility.js';
import { ensureChartData } from '@js/transactions/chart/dataRequirements.js';
import { INITIAL_CHART_DATE_RANGE } from '../../config.js';

// Full set of 19 available charts for mobile swipe navigation (js/transactions/chart.js).
// Per-ticker valuation charts are appended after these by setValuationCharts().
const ALL_CHARTS = [
    { key: 'contribution', label: 'Balance' },
    { key: 'performance', label: 'Performance' },
    { key: 'drawdown', label: 'Drawdown' },
    { key: 'drawdownAbs', label: 'Drawdown ($)' },
    { key: 'composition', label: 'Composition' },
    { key: 'compositionAbs', label: 'Composition ($)' },
    { key: 'pe', label: 'P/E Ratio' },
    { key: 'fx', label: 'FX Rate' },
    { key: 'yield', label: 'Yield' },
    { key: 'rolling', label: 'Rolling Returns' },
    { key: 'sectors', label: 'Sectors' },
    { key: 'sectorsAbs', label: 'Sectors ($)' },
    { key: 'geography', label: 'Geography' },
    { key: 'geographyAbs', label: 'Geography ($)' },
    { key: 'marketcap', label: 'Market Cap' },
    { key: 'marketcapAbs', label: 'Market Cap ($)' },
    { key: 'concentration', label: 'Concentration' },
    { key: 'volatility', label: 'Volatility' },
    { key: 'beta', label: 'Beta' },
];

const LONG_PRESS_DELAY_MS = 500;
const LONG_PRESS_MOVE_SLOP_PX = 10;

async function openValuationView(symbol, horizonMode) {
    const { openTickerValuation } = await import('@js/transactions/terminal/handlers/analysis.js');
    return openTickerValuation(symbol, horizonMode ? { horizonMode } : {});
}

/**
 * @param {{ chartManager?: any; openValuation?: (symbol: string, horizonMode?: 'full') => Promise<any> }} [options]
 */
export function initMobileControls({ chartManager, openValuation } = {}) {
    const container = document.querySelector('.transaction-container');
    const section = document.getElementById('runningAmountSection');
    const analysisSection = document.getElementById('analysisSection');
    if (!container || !section || !chartManager) {
        return null;
    }

    function prefersReducedMotion() {
        return Boolean(
            typeof window !== 'undefined' &&
            typeof window.matchMedia === 'function' &&
            window.matchMedia('(prefers-reduced-motion: reduce)').matches
        );
    }

    /**
     * @param {string} kind
     * @returns {HTMLElement | null}
     */
    function getSwipeSurface(kind) {
        if (kind === 'analysis' || kind === 'valuation') {
            return /** @type {HTMLElement | null} */ (
                analysisSection?.querySelector('.analysis-stage') || analysisSection
            );
        }
        return /** @type {HTMLElement | null} */ (
            section.querySelector('.chart-container') || section
        );
    }

    let transitionCleanupTimer = null;
    let transitionRafId = null;

    function cancelSurfaceAnimation() {
        if (transitionCleanupTimer !== null) {
            clearTimeout(transitionCleanupTimer);
            transitionCleanupTimer = null;
        }
        if (transitionRafId !== null && typeof cancelAnimationFrame === 'function') {
            cancelAnimationFrame(transitionRafId);
            transitionRafId = null;
        }
    }

    function clearSurfaceStyles(el) {
        if (!el || !el.style) {
            return;
        }
        el.style.transition = '';
        el.style.transform = '';
        el.style.opacity = '';
        el.style.willChange = '';
    }

    function snapBackSurface(el) {
        if (!el || !el.style || prefersReducedMotion()) {
            clearSurfaceStyles(el);
            return;
        }
        cancelSurfaceAnimation();
        el.style.transition =
            'transform 220ms cubic-bezier(0.22, 1, 0.36, 1), opacity 200ms ease-out';
        el.style.transform = 'translate3d(0, 0, 0)';
        el.style.opacity = '1';
        transitionCleanupTimer = setTimeout(() => {
            clearSurfaceStyles(el);
            transitionCleanupTimer = null;
        }, 240);
    }

    function animateIncomingSurface(el, direction) {
        if (
            !el ||
            !el.style ||
            prefersReducedMotion() ||
            typeof requestAnimationFrame !== 'function'
        ) {
            clearSurfaceStyles(el);
            return;
        }
        cancelSurfaceAnimation();
        const offset = direction === 0 ? 0 : direction * 34;
        el.style.transition = 'none';
        el.style.willChange = 'transform, opacity';
        el.style.transform = `translate3d(${offset}px, 0, 0)`;
        el.style.opacity = '0';

        transitionRafId = requestAnimationFrame(() => {
            transitionRafId = null;
            el.style.transition =
                'transform 260ms cubic-bezier(0.22, 1, 0.36, 1), opacity 220ms ease-out';
            el.style.transform = 'translate3d(0, 0, 0)';
            el.style.opacity = '1';
            transitionCleanupTimer = setTimeout(() => {
                clearSurfaceStyles(el);
                transitionCleanupTimer = null;
            }, 280);
        });
    }

    // Plot charts stay at their fixed indices; valuation views are appended as
    // a tail so swiping past the last chart continues into per-ticker charts.
    const charts = ALL_CHARTS.slice();
    const renderValuation = typeof openValuation === 'function' ? openValuation : openValuationView;
    let currentChartIndex = 0;

    function setValuationCharts(entries) {
        const list = Array.isArray(entries) ? entries : [];
        charts.length = ALL_CHARTS.length;
        list.forEach((entry) => {
            const symbol = String(entry?.symbol || entry || '')
                .trim()
                .toUpperCase();
            if (!symbol) {
                return;
            }
            charts.push({
                kind: 'valuation',
                key: `valuation:${symbol}`,
                symbol,
                label: `${symbol} Valuation`,
            });
        });
        if (currentChartIndex >= charts.length) {
            currentChartIndex = 0;
        }
        return charts.length;
    }

    // Each swipe paints only if it is still the latest one: the performance
    // family awaits a lazy fetch, and a fast second swipe must not be
    // overwritten by the request it interrupted.
    let switchSequence = 0;

    function switchToChart(index, direction = 0) {
        const prevChart = charts[currentChartIndex];
        currentChartIndex = (index + charts.length) % charts.length;
        const chart = charts[currentChartIndex];
        const sequence = ++switchSequence;
        clearSurfaceStyles(getSwipeSurface(prevChart?.kind === 'valuation' ? 'analysis' : 'plot'));
        whenTransactionDataReady().then(async () => {
            if (sequence !== switchSequence) {
                return;
            }
            if (chart.kind === 'valuation') {
                // The plot canvas is not the active surface: stop its glow loop
                // and let the valuation pane (DOM + its own canvas) take over.
                setActiveChart(null);
                const range = transactionState.chartDateRange;
                if (!range?.from && !range?.to) {
                    await renderValuation(chart.symbol, 'full');
                } else {
                    await renderValuation(chart.symbol);
                }
                if (sequence !== switchSequence) {
                    return;
                }
                adjustMobilePanels();
                animateIncomingSurface(getSwipeSurface('analysis'), direction);
                return;
            }
            setActiveChart(chart.key);
            showOnlyTerminalPane('plot');
            await ensureChartData(chart.key);
            if (sequence !== switchSequence) {
                return;
            }
            chartManager.update();
            adjustMobilePanels();
            animateIncomingSurface(getSwipeSurface('plot'), direction);
        });
    }

    function syncVisiblePlotChart() {
        const activeIndex = charts.findIndex(
            (chart) => chart.kind !== 'valuation' && chart.key === transactionState.activeChart
        );
        if (activeIndex >= 0 && activeIndex !== currentChartIndex) {
            currentChartIndex = activeIndex;
            // Cancel a pending render from the stale internal position.
            switchSequence += 1;
        }
    }

    function nextChart() {
        switchToChart(currentChartIndex + 1, 1);
    }

    function prevChart() {
        switchToChart(currentChartIndex - 1, -1);
    }

    // Touch and pointer swipe detection across chart section
    let touchStartX = 0;
    let touchStartY = 0;
    let touchStartTime = 0;
    let pinchStartDistance = null;
    let pinchHandled = false;
    let suppressSwipe = false;
    let isDraggingSwipe = false;
    let longPressTimer = null;
    let longPressTriggered = false;

    function cancelLongPress() {
        if (longPressTimer !== null) {
            clearTimeout(longPressTimer);
            longPressTimer = null;
        }
    }

    function clearActiveCrosshair() {
        crosshairState.active = false;
        crosshairState.dragging = false;
        crosshairState.hoverTime = null;
        crosshairState.hoverY = null;
        crosshairState.rangeStart = null;
        crosshairState.rangeEnd = null;
        crosshairState.pointerId = null;
        clearCrosshairOverlay();
        updateCrosshairUI(null, null);
    }

    function toggleChartLabels(source) {
        const nextVisible = !getShowChartLabels();
        setShowChartLabels(nextVisible);
        if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
            navigator.vibrate(10);
        }
        if (source === 'plot') {
            clearActiveCrosshair();
            if (typeof chartManager.redraw === 'function') {
                chartManager.redraw();
            } else if (typeof chartManager.update === 'function') {
                chartManager.update();
            }
        }
        if (typeof document !== 'undefined' && typeof CustomEvent === 'function') {
            document.dispatchEvent(
                new CustomEvent('chartLabelsChanged', { detail: { visible: nextVisible } })
            );
        }
    }

    function startLongPress(source) {
        cancelLongPress();
        longPressTriggered = false;
        longPressTimer = setTimeout(() => {
            longPressTimer = null;
            longPressTriggered = true;
            isDraggingSwipe = false;
            toggleChartLabels(source);
        }, LONG_PRESS_DELAY_MS);
    }

    function getPinchDistance(touches) {
        if (!touches || touches.length < 2) {
            return null;
        }
        return Math.hypot(
            touches[0].clientX - touches[1].clientX,
            touches[0].clientY - touches[1].clientY
        );
    }

    function getYtdDateRange() {
        return { from: `${new Date().getFullYear()}-01-01`, to: null };
    }

    function isSameDateRange(a, b) {
        return (a?.from || null) === (b?.from || null) && (a?.to || null) === (b?.to || null);
    }

    function resolvePinchTimelineRange(direction) {
        const current = transactionState.chartDateRange;
        const ytd = getYtdDateRange();
        const isAllTime = !current?.from && !current?.to;
        const isDefault = isSameDateRange(current, INITIAL_CHART_DATE_RANGE);
        const isYtd = isSameDateRange(current, ytd);

        if (direction === 'in') {
            if (isYtd) {
                return null;
            }
            if (isDefault) {
                return ytd;
            }
            return isAllTime ? INITIAL_CHART_DATE_RANGE : ytd;
        }

        if (isAllTime) {
            return null;
        }
        if (isYtd && !isDefault) {
            return INITIAL_CHART_DATE_RANGE;
        }
        return { from: null, to: null };
    }

    function setTimelineRange(range) {
        setChartDateRange(range);
        updateContextYearFromRange(range);
        whenTransactionDataReady().then(() => {
            chartManager.update();
            adjustMobilePanels();
        });
    }

    // Which pane the gesture started on. The plot pane owns stepped timeline
    // zoom; the valuation canvas handles its own stepped 2-year/full horizon.
    let gestureSource = 'plot';

    function handleTouchStart(e) {
        const pinchDistance = getPinchDistance(e.touches);
        if (pinchDistance !== null) {
            cancelLongPress();
            suppressSwipe = true;
            isDraggingSwipe = false;
            if (gestureSource !== 'plot') {
                pinchStartDistance = null;
                return;
            }
            pinchStartDistance = pinchDistance > 0 ? pinchDistance : null;
            pinchHandled = false;
            return;
        }
        if (suppressSwipe) {
            return;
        }

        const touch = (e.touches && e.touches[0]) || (e.changedTouches && e.changedTouches[0]) || e;
        touchStartX = touch.clientX;
        touchStartY = touch.clientY;
        touchStartTime = Date.now();
        isDraggingSwipe = false;
        startLongPress(gestureSource);
    }

    function handleSingleTouchMove(e) {
        if (suppressSwipe || longPressTriggered) {
            return;
        }
        const touch = (e.touches && e.touches[0]) || null;
        if (!touch) {
            return;
        }
        const deltaX = touch.clientX - touchStartX;
        const deltaY = touch.clientY - touchStartY;
        if (Math.hypot(deltaX, deltaY) > LONG_PRESS_MOVE_SLOP_PX) {
            cancelLongPress();
        }
        if (prefersReducedMotion()) {
            return;
        }
        if (!isDraggingSwipe) {
            if (Math.abs(deltaX) > 10 && Math.abs(deltaX) > Math.abs(deltaY) * 1.2) {
                isDraggingSwipe = true;
                cancelSurfaceAnimation();
            } else {
                return;
            }
        }
        const surface = getSwipeSurface(gestureSource);
        if (surface && surface.style) {
            surface.style.transition = 'none';
            surface.style.willChange = 'transform, opacity';
            surface.style.transform = `translate3d(${(deltaX * 0.35).toFixed(1)}px, 0, 0)`;
            surface.style.opacity = String(
                Math.max(0.7, 1 - Math.min(0.3, Math.abs(deltaX) / 320))
            );
        }
    }

    function handleTouchMove(e) {
        if (e.defaultPrevented && gestureSource !== 'plot') {
            cancelLongPress();
            suppressSwipe = true;
            isDraggingSwipe = false;
            return;
        }
        if (pinchStartDistance === null) {
            handleSingleTouchMove(e);
            return;
        }
        cancelLongPress();
        const pinchDistance = getPinchDistance(e.touches);
        if (pinchDistance === null) {
            return;
        }
        e.preventDefault();
        if (pinchHandled || pinchDistance === 0) {
            return;
        }

        const scale = pinchDistance / pinchStartDistance;
        if (scale >= 1.2) {
            pinchHandled = true;
            const nextRange = resolvePinchTimelineRange('in');
            if (nextRange) {
                setTimelineRange(nextRange);
            }
        } else if (scale <= 0.8) {
            pinchHandled = true;
            const nextRange = resolvePinchTimelineRange('out');
            if (nextRange) {
                setTimelineRange(nextRange);
            }
        }
    }

    function handleTouchEnd(e) {
        cancelLongPress();
        const remainingTouches = e.touches || [];
        if (e.defaultPrevented && gestureSource !== 'plot') {
            longPressTriggered = false;
            isDraggingSwipe = false;
            pinchStartDistance = null;
            if (remainingTouches.length === 0) {
                suppressSwipe = false;
                pinchHandled = false;
            }
            return;
        }
        if (longPressTriggered) {
            longPressTriggered = false;
            return;
        }
        if (suppressSwipe) {
            if (remainingTouches.length < 2) {
                pinchStartDistance = null;
            }
            if (remainingTouches.length === 0) {
                suppressSwipe = false;
                pinchHandled = false;
            }
            return;
        }

        const touch = (e.changedTouches && e.changedTouches[0]) || (e.touches && e.touches[0]) || e;
        const deltaX = touch.clientX - touchStartX;
        const deltaY = touch.clientY - touchStartY;
        const elapsed = Date.now() - touchStartTime;

        const isHorizontal = Math.abs(deltaX) > Math.abs(deltaY) * 1.2;
        const isSwipe = Math.abs(deltaX) >= 40 && (elapsed < 600 || Math.abs(deltaX) >= 80);

        if (isHorizontal && isSwipe) {
            isDraggingSwipe = false;
            if (deltaX < 0) {
                nextChart();
            } else {
                prevChart();
            }
        } else if (isDraggingSwipe) {
            isDraggingSwipe = false;
            snapBackSurface(getSwipeSurface(gestureSource));
        }
    }

    function handleTouchCancel() {
        cancelLongPress();
        longPressTriggered = false;
        pinchStartDistance = null;
        pinchHandled = false;
        suppressSwipe = false;
        if (isDraggingSwipe) {
            isDraggingSwipe = false;
            snapBackSurface(getSwipeSurface(gestureSource));
        }
    }

    function bindGestures(target, source) {
        if (!target) {
            return;
        }
        target.addEventListener(
            'touchstart',
            (event) => {
                gestureSource = source;
                if (source === 'plot') {
                    syncVisiblePlotChart();
                }
                handleTouchStart(event);
            },
            { passive: true }
        );
        target.addEventListener('touchmove', handleTouchMove, { passive: false });
        target.addEventListener('touchend', handleTouchEnd, { passive: true });
        target.addEventListener('touchcancel', handleTouchCancel, { passive: true });
    }

    bindGestures(section, 'plot');
    bindGestures(analysisSection, 'analysis');

    return {
        nextChart,
        prevChart,
        switchToChart,
        setValuationCharts,
        getCurrentChart: () => charts[currentChartIndex],
        getChartCount: () => charts.length,
    };
}
