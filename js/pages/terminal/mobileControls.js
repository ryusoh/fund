import {
    setActiveChart,
    setChartDateRange,
    whenTransactionDataReady,
} from '@js/transactions/state.js';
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

async function openValuationView(symbol) {
    const { openTickerValuation } = await import('@js/transactions/terminal/handlers/analysis.js');
    return openTickerValuation(symbol, { horizonMode: '2y' });
}

export function initMobileControls({ chartManager, openValuation } = {}) {
    const container = document.querySelector('.transaction-container');
    const section = document.getElementById('runningAmountSection');
    if (!container || !section || !chartManager) {
        return null;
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

    function switchToChart(index) {
        currentChartIndex = (index + charts.length) % charts.length;
        const chart = charts[currentChartIndex];
        const sequence = ++switchSequence;
        whenTransactionDataReady().then(async () => {
            if (sequence !== switchSequence) {
                return;
            }
            if (chart.kind === 'valuation') {
                // The plot canvas is not the active surface: stop its glow loop
                // and let the valuation pane (DOM + its own canvas) take over.
                setActiveChart(null);
                await renderValuation(chart.symbol);
                if (sequence !== switchSequence) {
                    return;
                }
                adjustMobilePanels();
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
        });
    }

    function nextChart() {
        switchToChart(currentChartIndex + 1);
    }

    function prevChart() {
        switchToChart(currentChartIndex - 1);
    }

    // Touch and pointer swipe detection across chart section
    let touchStartX = 0;
    let touchStartY = 0;
    let touchStartTime = 0;
    let pinchStartDistance = null;
    let pinchHandled = false;
    let suppressSwipe = false;

    function getPinchDistance(touches) {
        if (!touches || touches.length < 2) {
            return null;
        }
        return Math.hypot(
            touches[0].clientX - touches[1].clientX,
            touches[0].clientY - touches[1].clientY
        );
    }

    function setTimelineRange(range) {
        setChartDateRange(range);
        updateContextYearFromRange(range);
        whenTransactionDataReady().then(() => {
            chartManager.update();
            adjustMobilePanels();
        });
    }

    // Which pane the gesture started on: pinch resizes the plot timeline, so it
    // is ignored on the valuation pane (a two-finger gesture there has no target).
    let gestureSource = 'plot';

    function handleTouchStart(e) {
        const pinchDistance = getPinchDistance(e.touches);
        if (pinchDistance !== null) {
            if (gestureSource !== 'plot') {
                return;
            }
            pinchStartDistance = pinchDistance > 0 ? pinchDistance : null;
            pinchHandled = false;
            suppressSwipe = true;
            return;
        }
        if (suppressSwipe) {
            return;
        }

        const touch = (e.touches && e.touches[0]) || (e.changedTouches && e.changedTouches[0]) || e;
        touchStartX = touch.clientX;
        touchStartY = touch.clientY;
        touchStartTime = Date.now();
    }

    function handleTouchMove(e) {
        if (pinchStartDistance === null) {
            return;
        }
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
            setTimelineRange(INITIAL_CHART_DATE_RANGE);
        } else if (scale <= 0.8) {
            pinchHandled = true;
            setTimelineRange({ from: null, to: null });
        }
    }

    function handleTouchEnd(e) {
        const remainingTouches = e.touches || [];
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
            if (deltaX < 0) {
                nextChart();
            } else {
                prevChart();
            }
        }
    }

    function handleTouchCancel() {
        pinchStartDistance = null;
        pinchHandled = false;
        suppressSwipe = false;
    }

    function bindGestures(target, source) {
        if (!target) {
            return;
        }
        target.addEventListener(
            'touchstart',
            (event) => {
                gestureSource = source;
                handleTouchStart(event);
            },
            { passive: true }
        );
        target.addEventListener('touchmove', handleTouchMove, { passive: false });
        target.addEventListener('touchend', handleTouchEnd, { passive: true });
        target.addEventListener('touchcancel', handleTouchCancel, { passive: true });
    }

    bindGestures(section, 'plot');
    bindGestures(document.getElementById('analysisSection'), 'analysis');

    return {
        nextChart,
        prevChart,
        switchToChart,
        setValuationCharts,
        getCurrentChart: () => charts[currentChartIndex],
        getChartCount: () => charts.length,
    };
}
