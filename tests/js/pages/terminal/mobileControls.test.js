/* global jest */

const mockTransactionState = {
    activeChart: 'contribution',
    chartDateRange: { from: '2024-01-01', to: null },
    chartDateRangeIsPreset: true,
    showChartLabels: true,
};

const mockCrosshairState = {
    active: false,
    dragging: false,
    hoverTime: null,
    hoverY: null,
    rangeStart: null,
    rangeEnd: null,
    pointerId: null,
};

jest.mock('../../../../js/transactions/state.js', () => ({
    transactionState: mockTransactionState,
    setActiveChart: jest.fn((chart) => {
        mockTransactionState.activeChart = chart;
    }),
    setChartDateRange: jest.fn((range, { preset }) => {
        mockTransactionState.chartDateRange = range;
        mockTransactionState.chartDateRangeIsPreset = preset;
    }),
    getShowChartLabels: jest.fn(() => mockTransactionState.showChartLabels !== false),
    setShowChartLabels: jest.fn((enabled) => {
        mockTransactionState.showChartLabels = enabled !== false;
    }),
    whenTransactionDataReady: jest.fn(() => Promise.resolve()),
    whenPerformanceDataReady: jest.fn(() => Promise.resolve()),
}));

jest.mock('../../../../js/transactions/chart/interaction.js', () => ({
    crosshairState: mockCrosshairState,
    clearCrosshairOverlay: jest.fn(),
    updateCrosshairUI: jest.fn(),
}));

jest.mock('../../../../js/transactions/dataLoader.js', () => ({
    ensurePerformanceSeries: jest.fn(async () => ({})),
}));

jest.mock('../../../../js/transactions/layout.js', () => ({
    adjustMobilePanels: jest.fn(),
}));

jest.mock('../../../../js/transactions/terminal/dateUtils.js', () => ({
    updateContextYearFromRange: jest.fn(),
}));

jest.mock('../../../../js/transactions/terminal/handlers/analysis.js', () => ({
    openTickerValuation: jest.fn(async (symbol) => ({ symbol })),
}));

// Chart activation awaits the lazy data gate, so a switch settles a few
// microtasks later than the touch handler returns.
async function flushMicrotasks() {
    for (let i = 0; i < 6; i += 1) {
        await Promise.resolve();
    }
}

function swipe(section, { fromX, toX, fromY = 100, toY = 100 }) {
    const touchStart = /** @type {any} */ (new Event('touchstart', { bubbles: true }));
    touchStart.touches = [{ clientX: fromX, clientY: fromY }];
    section.dispatchEvent(touchStart);

    const touchEnd = /** @type {any} */ (new Event('touchend', { bubbles: true }));
    touchEnd.changedTouches = [{ clientX: toX, clientY: toY }];
    section.dispatchEvent(touchEnd);
}

function setupDom() {
    document.body.innerHTML = `
        <div class="transaction-container">
            <section id="runningAmountSection" class="is-hidden"></section>
            <section id="analysisSection" class="is-hidden"></section>
        </div>
    `;
}

describe('mobileControls', () => {
    let initMobileControls;
    let setActiveChart;
    let adjustMobilePanels;

    beforeEach(() => {
        jest.resetModules();
        jest.clearAllMocks();
        mockTransactionState.activeChart = 'contribution';
        mockTransactionState.chartDateRange = { from: '2024-01-01', to: null };
        mockTransactionState.chartDateRangeIsPreset = true;
        mockTransactionState.showChartLabels = true;
        mockCrosshairState.active = false;
        mockCrosshairState.dragging = false;
        mockCrosshairState.hoverTime = null;
        mockCrosshairState.hoverY = null;
        mockCrosshairState.rangeStart = null;
        mockCrosshairState.rangeEnd = null;
        mockCrosshairState.pointerId = null;
        setupDom();
        initMobileControls =
            require('../../../../js/pages/terminal/mobileControls.js').initMobileControls;
        setActiveChart = require('../../../../js/transactions/state.js').setActiveChart;
        adjustMobilePanels = require('../../../../js/transactions/layout.js').adjustMobilePanels;
    });

    test('returns null when the required DOM is missing', () => {
        document.body.innerHTML = '';
        expect(initMobileControls({ chartManager: { update: jest.fn() } })).toBeNull();
    });

    test('initializes mobile swipe controller on chart section', () => {
        const controller = initMobileControls({ chartManager: { update: jest.fn() } });
        expect(controller).not.toBeNull();
        expect(typeof controller.nextChart).toBe('function');
        expect(typeof controller.prevChart).toBe('function');
        expect(controller.getCurrentChart().key).toBe('contribution');
    });

    test('swiping left on the chart section switches to next chart and swiping right to previous chart (cycles through 19 charts)', async () => {
        const chartManager = { update: jest.fn() };
        initMobileControls({ chartManager });

        const section = document.getElementById('runningAmountSection');

        // Swipe left (deltaX = -60px) -> switches from Balance (0) to Performance (1)
        swipe(section, { fromX: 150, toX: 90, toY: 102 });
        await flushMicrotasks();

        expect(setActiveChart).toHaveBeenCalledWith('performance');
        expect(chartManager.update).toHaveBeenCalledTimes(1);
        expect(adjustMobilePanels).toHaveBeenCalled();

        // Swipe right (deltaX = +60px) -> switches back to Balance (0)
        swipe(section, { fromX: 90, toX: 160, toY: 98 });
        await flushMicrotasks();

        expect(setActiveChart).toHaveBeenCalledWith('contribution');

        // Swipe right again -> wraps to last chart (Beta)
        swipe(section, { fromX: 90, toX: 160, toY: 98 });
        await flushMicrotasks();

        expect(setActiveChart).toHaveBeenCalledWith('beta');
    });

    test('an externally opened Balance chart synchronizes the next swipe from its visible position', async () => {
        const chartManager = { update: jest.fn() };
        const controller = initMobileControls({ chartManager });
        const section = document.getElementById('runningAmountSection');

        controller.switchToChart(17); // Volatility internally.
        await flushMicrotasks();
        setActiveChart('contribution'); // External UI opens Balance directly.

        swipe(section, { fromX: 150, toX: 90 });
        await flushMicrotasks();

        expect(controller.getCurrentChart().key).toBe('performance');
        expect(setActiveChart).toHaveBeenLastCalledWith('performance');
    });

    test('vertical swipe or small gestures do not switch charts', async () => {
        const chartManager = { update: jest.fn() };
        initMobileControls({ chartManager });

        const section = document.getElementById('runningAmountSection');

        // Vertical scroll (deltaY = 80, deltaX = 10)
        swipe(section, { fromX: 100, toX: 110, fromY: 100, toY: 180 });
        await flushMicrotasks();

        expect(setActiveChart).not.toHaveBeenCalled();
    });

    describe('per-ticker valuation tail', () => {
        test('appends valuation charts after the plot charts and is idempotent', () => {
            const controller = initMobileControls({ chartManager: { update: jest.fn() } });

            expect(controller.getChartCount()).toBe(19);
            controller.setValuationCharts([{ symbol: 'GOOG' }, { symbol: 'vt' }]);

            expect(controller.getChartCount()).toBe(21);
            expect(controller.getCurrentChart().key).toBe('contribution');

            // Re-registering replaces the tail instead of duplicating it.
            controller.setValuationCharts([{ symbol: 'GOOG' }]);
            expect(controller.getChartCount()).toBe(20);
        });

        test('swiping past the last plot chart lets the lazy ticker handler read the shared range', async () => {
            const chartManager = { update: jest.fn() };
            const controller = initMobileControls({ chartManager });
            controller.setValuationCharts([{ symbol: 'GOOG' }]);

            controller.switchToChart(19);
            await flushMicrotasks();

            const {
                openTickerValuation,
            } = require('../../../../js/transactions/terminal/handlers/analysis.js');
            expect(openTickerValuation).toHaveBeenCalledWith('GOOG');
            expect(setActiveChart).toHaveBeenLastCalledWith(null);
            expect(chartManager.update).not.toHaveBeenCalled();
        });

        test('a swipe on the valuation pane advances the carousel', async () => {
            const chartManager = { update: jest.fn() };
            const controller = initMobileControls({
                chartManager,
                openValuation: jest.fn().mockResolvedValue({ symbol: 'GOOG' }),
            });
            controller.setValuationCharts([{ symbol: 'GOOG' }]);

            controller.switchToChart(19);
            await flushMicrotasks();
            expect(controller.getCurrentChart().key).toBe('valuation:GOOG');

            const analysis = document.getElementById('analysisSection');
            swipe(analysis, { fromX: 90, toX: 160 }); // right -> previous chart (Beta)
            await flushMicrotasks();

            expect(controller.getCurrentChart().key).toBe('beta');
            expect(setActiveChart).toHaveBeenLastCalledWith('beta');
            expect(chartManager.update).toHaveBeenCalledTimes(1);
        });

        test.each([
            ['all-time/full', { from: null, to: null }],
            ['default', { from: '2024-01-01', to: null }],
            ['YTD', { from: `${new Date().getFullYear()}-01-01`, to: null }],
            ['custom', { from: '2025-02-03', to: '2025-11-19' }],
        ])('%s survives a round trip from a plot chart through valuation', async (_name, range) => {
            const chartManager = { update: jest.fn() };
            const openValuation = jest.fn().mockResolvedValue({ symbol: 'GOOG' });
            const controller = initMobileControls({ chartManager, openValuation });
            controller.setValuationCharts([{ symbol: 'GOOG' }]);
            mockTransactionState.chartDateRange = range;
            const plot = document.getElementById('runningAmountSection');
            const analysis = document.getElementById('analysisSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');

            controller.switchToChart(18);
            await flushMicrotasks();
            swipe(plot, { fromX: 160, toX: 90 });
            await flushMicrotasks();

            expect(controller.getCurrentChart().key).toBe('valuation:GOOG');
            expect(openValuation).toHaveBeenCalledWith('GOOG');
            expect(mockTransactionState.chartDateRange).toEqual(range);

            swipe(analysis, { fromX: 90, toX: 160 });
            await flushMicrotasks();

            expect(controller.getCurrentChart().key).toBe('beta');
            expect(mockTransactionState.chartDateRange).toEqual(range);
            expect(setChartDateRange).not.toHaveBeenCalled();
        });

        test('valuation pinch suppresses carousel navigation and resets after touchend', async () => {
            const controller = initMobileControls({
                chartManager: { update: jest.fn() },
                openValuation: jest.fn().mockResolvedValue({ symbol: 'GOOG' }),
            });
            controller.setValuationCharts([{ symbol: 'GOOG' }]);
            controller.switchToChart(19);
            await flushMicrotasks();
            const analysis = document.getElementById('analysisSection');
            const dispatch = (type, touches, changedTouches = touches) => {
                const event = /** @type {any} */ (
                    new Event(type, { bubbles: true, cancelable: true })
                );
                event.touches = touches;
                event.changedTouches = changedTouches;
                analysis.dispatchEvent(event);
            };

            dispatch('touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatch('touchmove', [
                { clientX: 50, clientY: 100 },
                { clientX: 250, clientY: 100 },
            ]);
            dispatch('touchend', [], [{ clientX: 200, clientY: 100 }]);
            await flushMicrotasks();
            expect(controller.getCurrentChart().key).toBe('valuation:GOOG');

            swipe(analysis, { fromX: 90, toX: 160 });
            await flushMicrotasks();
            expect(controller.getCurrentChart().key).toBe('beta');
        });

        test('valuation touch events consumed by the canvas never become carousel swipes', async () => {
            const controller = initMobileControls({
                chartManager: { update: jest.fn() },
                openValuation: jest.fn().mockResolvedValue({ symbol: 'GOOG' }),
            });
            controller.setValuationCharts([{ symbol: 'GOOG' }]);
            controller.switchToChart(19);
            await flushMicrotasks();
            const analysis = document.getElementById('analysisSection');
            const canvas = document.createElement('canvas');
            canvas.id = 'decisionChartCanvas';
            analysis.appendChild(canvas);
            canvas.addEventListener('touchmove', (event) => event.preventDefault(), {
                passive: false,
            });
            canvas.addEventListener('touchend', (event) => event.preventDefault(), {
                passive: false,
            });
            const dispatch = (type, touches, changedTouches = touches) => {
                const event = /** @type {any} */ (
                    new Event(type, { bubbles: true, cancelable: true })
                );
                event.touches = touches;
                event.changedTouches = changedTouches;
                canvas.dispatchEvent(event);
            };

            dispatch('touchstart', [{ clientX: 200, clientY: 100 }]);
            dispatch('touchmove', [{ clientX: 100, clientY: 102 }]);
            dispatch('touchend', [], [{ clientX: 100, clientY: 102 }]);
            await flushMicrotasks();

            expect(controller.getCurrentChart().key).toBe('valuation:GOOG');
            expect(setActiveChart).not.toHaveBeenCalledWith('beta');
        });
    });

    describe('lazy chart data', () => {
        function deferPerformanceData() {
            const resolvers = [];
            const stateModule = require('../../../../js/transactions/state.js');
            /** @type {any} */ (stateModule.whenPerformanceDataReady).mockImplementation(
                () =>
                    new Promise((resolve) => {
                        resolvers.push(resolve);
                    })
            );
            return () => resolvers.forEach((resolve) => resolve());
        }

        test('loads the performance series and waits for it before painting a performance-family chart', async () => {
            const resolveData = deferPerformanceData();
            const ensurePerformanceSeries =
                require('../../../../js/transactions/dataLoader.js').ensurePerformanceSeries;
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');

            swipe(section, { fromX: 150, toX: 90 }); // -> performance
            await flushMicrotasks();

            expect(ensurePerformanceSeries).toHaveBeenCalledTimes(1);
            expect(setActiveChart).toHaveBeenCalledWith('performance');
            expect(chartManager.update).not.toHaveBeenCalled();

            resolveData();
            await flushMicrotasks();

            expect(chartManager.update).toHaveBeenCalledTimes(1);
            expect(adjustMobilePanels).toHaveBeenCalled();
        });

        test('does not load the performance series for a chart that renders from boot data', async () => {
            const ensurePerformanceSeries =
                require('../../../../js/transactions/dataLoader.js').ensurePerformanceSeries;
            const chartManager = { update: jest.fn() };
            const controller = initMobileControls({ chartManager });

            controller.switchToChart(3); // drawdown abs — contribution data, no lazy series
            await flushMicrotasks();

            expect(ensurePerformanceSeries).not.toHaveBeenCalled();
            expect(chartManager.update).toHaveBeenCalledTimes(1);
        });

        test('a swipe overtaken while its data loaded never repaints', async () => {
            const resolveData = deferPerformanceData();
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');

            swipe(section, { fromX: 150, toX: 90 }); // -> performance (awaits data)
            await flushMicrotasks();
            expect(chartManager.update).not.toHaveBeenCalled();

            swipe(section, { fromX: 150, toX: 90 }); // -> drawdown (awaits the same data)
            await flushMicrotasks();

            resolveData();
            await flushMicrotasks();

            // Only the latest swipe paints.
            expect(setActiveChart).toHaveBeenLastCalledWith('drawdown');
            expect(chartManager.update).toHaveBeenCalledTimes(1);
        });
    });

    describe('pinch timeline controls', () => {
        function dispatchTouch(section, type, touches, changedTouches = touches) {
            const event = /** @type {any} */ (new Event(type, { bubbles: true, cancelable: true }));
            event.touches = touches;
            event.changedTouches = changedTouches;
            section.dispatchEvent(event);
            return event;
        }

        async function flushChartUpdate() {
            await flushMicrotasks();
        }

        test('pinching fingers together shows the all-time timeline', async () => {
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');
            const {
                updateContextYearFromRange,
            } = require('../../../../js/transactions/terminal/dateUtils.js');

            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            const moveEvent = dispatchTouch(section, 'touchmove', [
                { clientX: 120, clientY: 100 },
                { clientX: 180, clientY: 100 },
            ]);
            await flushChartUpdate();

            expect(moveEvent.defaultPrevented).toBe(true);
            expect(setChartDateRange).toHaveBeenCalledWith(
                { from: null, to: null },
                { preset: true }
            );
            expect(updateContextYearFromRange).toHaveBeenCalledWith({ from: null, to: null });
            expect(chartManager.update).toHaveBeenCalledTimes(1);
            expect(adjustMobilePanels).toHaveBeenCalled();
        });

        test('spreading fingers from default switches to YTD once per gesture', async () => {
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');
            const ytdRange = { from: `${new Date().getFullYear()}-01-01`, to: null };

            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 80, clientY: 100 },
                { clientX: 220, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 60, clientY: 100 },
                { clientX: 240, clientY: 100 },
            ]);
            await flushChartUpdate();

            expect(setChartDateRange).toHaveBeenCalledTimes(1);
            expect(setChartDateRange).toHaveBeenCalledWith(ytdRange, { preset: true });
            expect(chartManager.update).toHaveBeenCalledTimes(1);
        });

        test('pinching fingers from YTD switches back to default timeline', async () => {
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');
            mockTransactionState.chartDateRange = {
                from: `${new Date().getFullYear()}-01-01`,
                to: null,
            };

            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 120, clientY: 100 },
                { clientX: 180, clientY: 100 },
            ]);
            await flushChartUpdate();

            expect(setChartDateRange).toHaveBeenCalledTimes(1);
            expect(setChartDateRange).toHaveBeenCalledWith(
                { from: '2024-01-01', to: null },
                { preset: true }
            );
            expect(chartManager.update).toHaveBeenCalledTimes(1);
        });

        test('spreading from all-time restores default timeline', async () => {
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');
            mockTransactionState.chartDateRange = { from: null, to: null };

            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 80, clientY: 100 },
                { clientX: 220, clientY: 100 },
            ]);
            await flushChartUpdate();

            expect(setChartDateRange).toHaveBeenCalledTimes(1);
            expect(setChartDateRange).toHaveBeenCalledWith(
                { from: '2024-01-01', to: null },
                { preset: true }
            );
            expect(chartManager.update).toHaveBeenCalledTimes(1);
        });

        test('pinching at all-time and spreading at YTD are no-ops', async () => {
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');

            mockTransactionState.chartDateRange = { from: null, to: null };
            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 120, clientY: 100 },
                { clientX: 180, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchend', []);

            mockTransactionState.chartDateRange = {
                from: `${new Date().getFullYear()}-01-01`,
                to: null,
            };
            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 80, clientY: 100 },
                { clientX: 220, clientY: 100 },
            ]);
            await flushChartUpdate();

            expect(setChartDateRange).not.toHaveBeenCalled();
            expect(chartManager.update).not.toHaveBeenCalled();
        });

        test.each([
            { from: '2025-01-01', to: '2025-12-31' },
            { from: `${new Date().getFullYear()}-01-01`, to: null },
        ])('typed range %j spreads to YTD and pinches to all-time', async (range) => {
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');
            const ytdRange = { from: `${new Date().getFullYear()}-01-01`, to: null };

            mockTransactionState.chartDateRange = range;
            mockTransactionState.chartDateRangeIsPreset = false;
            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 80, clientY: 100 },
                { clientX: 220, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchend', []);

            mockTransactionState.chartDateRange = range;
            mockTransactionState.chartDateRangeIsPreset = false;
            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 120, clientY: 100 },
                { clientX: 180, clientY: 100 },
            ]);
            await flushChartUpdate();

            expect(setChartDateRange).toHaveBeenNthCalledWith(1, ytdRange, { preset: true });
            expect(setChartDateRange).toHaveBeenNthCalledWith(
                2,
                { from: null, to: null },
                { preset: true }
            );
            expect(chartManager.update).toHaveBeenCalledTimes(2);
        });

        test('small and completed pinch gestures do not switch charts', async () => {
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');

            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchmove', [
                { clientX: 98, clientY: 100 },
                { clientX: 193, clientY: 100 },
            ]);
            dispatchTouch(
                section,
                'touchend',
                [],
                [
                    { clientX: 20, clientY: 100 },
                    { clientX: 80, clientY: 100 },
                ]
            );
            await flushChartUpdate();

            expect(setChartDateRange).not.toHaveBeenCalled();
            expect(setActiveChart).not.toHaveBeenCalled();
            expect(chartManager.update).not.toHaveBeenCalled();

            dispatchTouch(section, 'touchstart', [{ clientX: 150, clientY: 100 }]);
            dispatchTouch(section, 'touchend', [], [{ clientX: 90, clientY: 100 }]);
            await flushChartUpdate();

            expect(setActiveChart).toHaveBeenCalledWith('performance');
        });

        test('cancelling a pinch resets gesture tracking', async () => {
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });
            const section = document.getElementById('runningAmountSection');
            const { setChartDateRange } = require('../../../../js/transactions/state.js');

            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            dispatchTouch(section, 'touchcancel', []);
            dispatchTouch(section, 'touchstart', [{ clientX: 150, clientY: 100 }]);
            dispatchTouch(section, 'touchend', [], [{ clientX: 90, clientY: 100 }]);
            await flushChartUpdate();

            expect(setChartDateRange).not.toHaveBeenCalled();
            expect(setActiveChart).toHaveBeenCalledWith('performance');
        });
    });

    describe('smooth swipe transitions', () => {
        test('tracks horizontal drag on inner chart-container and snaps back if below threshold', () => {
            jest.useFakeTimers();
            const section = document.getElementById('runningAmountSection');
            const chartContainer = document.createElement('div');
            chartContainer.className = 'chart-container';
            section.appendChild(chartContainer);

            initMobileControls({ chartManager: { update: jest.fn() } });

            const start = Object.assign(new Event('touchstart', { bubbles: true }), {
                touches: [{ clientX: 200, clientY: 100 }],
            });
            section.dispatchEvent(start);

            const move = Object.assign(new Event('touchmove', { bubbles: true }), {
                touches: [{ clientX: 175, clientY: 100 }],
            });
            section.dispatchEvent(move);

            expect(chartContainer.style.transform).toContain('translate3d(');
            expect(Number(chartContainer.style.opacity)).toBeLessThan(1);
            expect(section.style.transform).toBe('');

            const end = Object.assign(new Event('touchend', { bubbles: true }), {
                changedTouches: [{ clientX: 175, clientY: 100 }],
            });
            section.dispatchEvent(end);

            expect(chartContainer.style.transform).toBe('translate3d(0, 0, 0)');
            expect(chartContainer.style.opacity).toBe('1');

            jest.runAllTimers();
            expect(chartContainer.style.transform).toBe('');
            expect(chartContainer.style.transition).toBe('');
            jest.useRealTimers();
        });

        test('animates incoming chart-container directionally on committed swipe', async () => {
            jest.useFakeTimers();
            const origRaf = global.requestAnimationFrame;
            global.requestAnimationFrame = (cb) => {
                cb(0);
                return 1;
            };
            const section = document.getElementById('runningAmountSection');
            const chartContainer = document.createElement('div');
            chartContainer.className = 'chart-container';
            section.appendChild(chartContainer);

            const controller = initMobileControls({ chartManager: { update: jest.fn() } });
            controller.nextChart();
            await flushMicrotasks();

            expect(chartContainer.style.transition).toContain('transform 260ms');
            expect(chartContainer.style.transform).toBe('translate3d(0, 0, 0)');
            expect(chartContainer.style.opacity).toBe('1');

            jest.runAllTimers();
            expect(chartContainer.style.transform).toBe('');
            expect(chartContainer.style.opacity).toBe('');

            global.requestAnimationFrame = origRaf;
            jest.useRealTimers();
        });
    });

    describe('long-press chart label toggle', () => {
        function dispatchTouch(target, type, touches, changedTouches = touches) {
            const event = /** @type {any} */ (new Event(type, { bubbles: true, cancelable: true }));
            event.touches = touches;
            event.changedTouches = changedTouches;
            target.dispatchEvent(event);
            return event;
        }

        afterEach(() => {
            jest.useRealTimers();
        });

        test('long-press on plot chart toggles labels, clears crosshair, redraws, and suppresses swipe', () => {
            jest.useFakeTimers();
            const section = document.getElementById('runningAmountSection');
            const chartManager = { update: jest.fn(), redraw: jest.fn() };
            const { setShowChartLabels } = require('../../../../js/transactions/state.js');
            const {
                clearCrosshairOverlay,
                updateCrosshairUI,
            } = require('../../../../js/transactions/chart/interaction.js');
            const labelEvents = [];
            const onLabelsChanged = (event) => labelEvents.push(event.detail);
            document.addEventListener('chartLabelsChanged', onLabelsChanged);

            const origVibrate = navigator.vibrate;
            navigator.vibrate = jest.fn();

            mockCrosshairState.active = true;
            mockCrosshairState.dragging = true;
            mockCrosshairState.hoverTime = 123;
            mockCrosshairState.hoverY = 45;
            mockCrosshairState.rangeStart = 100;
            mockCrosshairState.rangeEnd = 200;
            mockCrosshairState.pointerId = 1;

            initMobileControls({ chartManager });

            dispatchTouch(section, 'touchstart', [{ clientX: 120, clientY: 120 }]);
            jest.advanceTimersByTime(499);
            expect(setShowChartLabels).not.toHaveBeenCalled();

            jest.advanceTimersByTime(1);
            expect(setShowChartLabels).toHaveBeenCalledWith(false);
            expect(mockTransactionState.showChartLabels).toBe(false);
            expect(navigator.vibrate).toHaveBeenCalledWith(10);
            expect(mockCrosshairState.active).toBe(false);
            expect(mockCrosshairState.dragging).toBe(false);
            expect(mockCrosshairState.rangeStart).toBeNull();
            expect(mockCrosshairState.rangeEnd).toBeNull();
            expect(clearCrosshairOverlay).toHaveBeenCalledTimes(1);
            expect(updateCrosshairUI).toHaveBeenCalledWith(null, null);
            expect(chartManager.redraw).toHaveBeenCalledTimes(1);
            expect(chartManager.update).not.toHaveBeenCalled();
            expect(labelEvents).toEqual([{ visible: false }]);

            // Lifting after a slight drift must not switch charts
            dispatchTouch(section, 'touchmove', [{ clientX: 180, clientY: 120 }]);
            dispatchTouch(section, 'touchend', [], [{ clientX: 180, clientY: 120 }]);
            expect(setActiveChart).not.toHaveBeenCalled();

            // Second long-press restores labels
            dispatchTouch(section, 'touchstart', [{ clientX: 120, clientY: 120 }]);
            jest.advanceTimersByTime(500);
            expect(setShowChartLabels).toHaveBeenLastCalledWith(true);
            expect(labelEvents).toEqual([{ visible: false }, { visible: true }]);

            navigator.vibrate = origVibrate;
            document.removeEventListener('chartLabelsChanged', onLabelsChanged);
        });

        test('long-press falls back to chartManager.update when redraw is absent', () => {
            jest.useFakeTimers();
            const section = document.getElementById('runningAmountSection');
            const chartManager = { update: jest.fn() };
            initMobileControls({ chartManager });

            dispatchTouch(section, 'touchstart', [{ clientX: 120, clientY: 120 }]);
            jest.advanceTimersByTime(500);

            expect(chartManager.update).toHaveBeenCalledTimes(1);
        });

        test('long-press on valuation pane toggles labels and notifies listeners without plot redraw', () => {
            jest.useFakeTimers();
            const analysis = document.getElementById('analysisSection');
            const chartManager = { update: jest.fn(), redraw: jest.fn() };
            const labelEvents = [];
            const onLabelsChanged = (event) => labelEvents.push(event.detail);
            document.addEventListener('chartLabelsChanged', onLabelsChanged);

            initMobileControls({ chartManager });

            dispatchTouch(analysis, 'touchstart', [{ clientX: 100, clientY: 100 }]);
            jest.advanceTimersByTime(500);

            expect(mockTransactionState.showChartLabels).toBe(false);
            expect(labelEvents).toEqual([{ visible: false }]);
            expect(chartManager.redraw).not.toHaveBeenCalled();
            expect(chartManager.update).not.toHaveBeenCalled();

            document.removeEventListener('chartLabelsChanged', onLabelsChanged);
        });

        test('cancels long-press on movement, short tap, touchcancel, or pinch', () => {
            jest.useFakeTimers();
            const section = document.getElementById('runningAmountSection');
            const chartManager = { update: jest.fn(), redraw: jest.fn() };
            const { setShowChartLabels } = require('../../../../js/transactions/state.js');
            initMobileControls({ chartManager });

            // Move past slop cancels
            dispatchTouch(section, 'touchstart', [{ clientX: 100, clientY: 100 }]);
            dispatchTouch(section, 'touchmove', [{ clientX: 112, clientY: 100 }]);
            jest.advanceTimersByTime(600);
            expect(setShowChartLabels).not.toHaveBeenCalled();

            // Short tap cancels
            dispatchTouch(section, 'touchstart', [{ clientX: 100, clientY: 100 }]);
            jest.advanceTimersByTime(250);
            dispatchTouch(section, 'touchend', [], [{ clientX: 100, clientY: 100 }]);
            jest.advanceTimersByTime(400);
            expect(setShowChartLabels).not.toHaveBeenCalled();

            // touchcancel cancels
            dispatchTouch(section, 'touchstart', [{ clientX: 100, clientY: 100 }]);
            dispatchTouch(section, 'touchcancel', []);
            jest.advanceTimersByTime(600);
            expect(setShowChartLabels).not.toHaveBeenCalled();

            // Two-finger pinch cancels
            dispatchTouch(section, 'touchstart', [{ clientX: 100, clientY: 100 }]);
            dispatchTouch(section, 'touchstart', [
                { clientX: 100, clientY: 100 },
                { clientX: 200, clientY: 100 },
            ]);
            jest.advanceTimersByTime(600);
            expect(setShowChartLabels).not.toHaveBeenCalled();
        });
    });
});
