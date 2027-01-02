import { calculatePortfolioPE } from '../../../../../js/transactions/realtimeData.js';
import { buildPESeries } from '../../../../../js/transactions/chart/renderers/pe.js';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';

describe('loadPEData', () => {
    beforeEach(() => {
        jest.resetModules();
        mockGlobalFetch();
    });

    it('merges realtime data into pe_ratio correctly', async () => {
        const mockPEData = {
            dates: ['2023-01-01', '2023-01-02'],
            portfolio_pe: [15, 16],
            ticker_pe: { AAPL: [20, 21] },
            ticker_weights: { AAPL: [0.5, 0.5] },
        };

        const mockRealtimeData = {
            date: '2023-01-03',
            pe: 17,
            forwardPe: 18,
            tickerPEs: { AAPL: 22, MSFT: 30 },
            tickerWeights: { AAPL: 0.6, MSFT: 0.4 },
        };

        jest.doMock('../../../../../js/transactions/realtimeData.js', () => ({
            calculatePortfolioPE,
            fetchRealTimeData: jest.fn().mockResolvedValue(mockRealtimeData),
        }));

        mockGlobalFetch().mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(mockPEData),
        });

        // We need to re-import loadPEData because we mocked a dependency
        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');
        const data = await peModule.loadPEData();

        expect(data.dates).toEqual(['2023-01-01', '2023-01-02', '2023-01-03']);
        expect(data.portfolio_pe).toEqual([15, 16, 17]);

        expect(data.ticker_pe.AAPL).toEqual([20, 21, 22]);
        // MSFT was added on the third day, should be padded with null
        expect(data.ticker_pe.MSFT).toEqual([null, null, 30]);

        expect(data.ticker_weights.AAPL).toEqual([0.5, 0.5, 0.6]);
        expect(data.ticker_weights.MSFT).toEqual([null, null, 0.4]);

        expect(data.forward_pe.portfolio_forward_pe).toBe(18);
        expect(data.forward_pe.target_date).toBe('2024-01-03');
    });

    it('preserves existing target_date when merging realtime data', async () => {
        const mockPEData = {
            dates: ['2023-01-01', '2023-01-02'],
            portfolio_pe: [15, 16],
            forward_pe: {
                portfolio_forward_pe: 17,
                target_date: '2024-12-31',
            },
        };

        const mockRealtimeData = {
            date: '2023-01-03',
            pe: 17,
            forwardPe: 18,
            tickerPEs: {},
            tickerWeights: {},
        };

        jest.doMock('../../../../../js/transactions/realtimeData.js', () => ({
            calculatePortfolioPE,
            fetchRealTimeData: jest.fn().mockResolvedValue(mockRealtimeData),
        }));

        mockGlobalFetch().mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(mockPEData),
        });

        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');
        const data = await peModule.loadPEData();

        expect(data.forward_pe.portfolio_forward_pe).toBe(18);
        expect(data.forward_pe.target_date).toBe('2024-12-31');
    });

    it.each([1e-308, Number.MAX_VALUE])(
        'keeps the last closed chart point if the live harmonic mean is invalid for %s',
        async (multiple) => {
            jest.doMock('../../../../../js/transactions/realtimeData.js', () => ({
                calculatePortfolioPE,
                fetchRealTimeData: jest.fn().mockResolvedValue({
                    date: '2026-01-05',
                    pe: null,
                    forwardPe: 16,
                    holdings: { AAA: { shares: '2' } },
                    prices: { AAA: 1 },
                    tickerPEs: { AAA: multiple },
                }),
            }));
            mockGlobalFetch(async () => ({
                ok: true,
                json: async () => ({ dates: ['2026-01-02'], portfolio_pe: [15] }),
            }));
            const { loadPEData } =
                await import('../../../../../js/transactions/chart/renderers/pe.js');
            const data = await loadPEData();
            expect(data.dates).toEqual(['2026-01-02']);
            expect(data.portfolio_pe).toEqual([15]);
        }
    );

    it('scales realtime PEs to the historical EPS basis using ticker_prices', async () => {
        const mockPEData = {
            dates: ['2023-01-01', '2023-01-02'],
            portfolio_pe: [15, 16],
            ticker_pe: { AAPL: [20, 21] },
            ticker_weights: { AAPL: [0.5, 0.5] },
            ticker_prices: { AAPL: 100.0 },
        };

        const mockRealtimeData = {
            date: '2023-01-03',
            pe: 25, // would be used without scaling
            forwardPe: 18,
            tickerPEs: { AAPL: 25 },
            tickerWeights: { AAPL: 11000 },
            holdings: { AAPL: { shares: '100' } },
            prices: { AAPL: 110.0 },
        };

        jest.doMock('../../../../../js/transactions/realtimeData.js', () => ({
            calculatePortfolioPE,
            fetchRealTimeData: jest.fn().mockResolvedValue(mockRealtimeData),
        }));

        mockGlobalFetch().mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(mockPEData),
        });

        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');
        const data = await peModule.loadPEData();

        // Scaled PE = 21 * (110 / 100) = 23.1
        expect(data.ticker_pe.AAPL).toEqual([20, 21, 23.1]);
        // Portfolio PE = (100 * 110) / (100 * 110 / 23.1) = 23.1
        expect(data.portfolio_pe).toEqual([15, 16, 23.1]);
    });

    it('scales trailing and forward ^GSPC benchmark P/E from live benchmark quotes', async () => {
        const mockPEData = {
            dates: ['2026-12-17', '2026-12-18'],
            portfolio_pe: [17, 17.27],
            ticker_pe: {},
            ticker_weights: {},
            benchmark_pe: { '^GSPC': [21.12, 21.82] },
            forward_pe: {
                portfolio_forward_pe: 14.11,
                target_date: '2027-12-19',
                benchmark_forward_pe: { '^GSPC': 16.98 },
            },
        };

        jest.doMock('../../../../../js/transactions/realtimeData.js', () => ({
            calculatePortfolioPE,
            fetchRealTimeData: jest.fn().mockResolvedValue({
                date: '2026-12-21',
                pe: 17.5,
                forwardPe: 14.3,
                tickerPEs: {},
                tickerWeights: {},
            }),
            fetchRealtimeBenchmarks: jest.fn().mockResolvedValue({
                '^GSPC': { price: 6060, prevClose: 6000, date: '2026-12-21' },
            }),
        }));

        mockGlobalFetch().mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(mockPEData),
        });

        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');
        const data = await peModule.loadPEData();

        expect(data.dates).toEqual(['2026-12-17', '2026-12-18', '2026-12-21']);
        // 21.82 * (6060 / 6000) = 22.0382 -> 22.04
        expect(data.benchmark_pe['^GSPC']).toEqual([21.12, 21.82, 22.04]);
        // 16.98 * (6060 / 6000) = 17.1498 -> 17.15
        expect(data.forward_pe.benchmark_forward_pe['^GSPC']).toBe(17.15);
    });

    it('retries historical fetch after network/HTTP failures and tolerates rejected quotes', async () => {
        jest.doMock('../../../../../js/transactions/realtimeData.js', () => ({
            calculatePortfolioPE,
            fetchRealTimeData: jest.fn().mockRejectedValue(new Error('rt unavailable')),
            fetchRealtimeBenchmarks: jest.fn().mockRejectedValue(new Error('bmk unavailable')),
        }));
        const fetchMock = mockGlobalFetch();
        jest.spyOn(console, 'warn').mockImplementation(() => {});

        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');

        fetchMock.mockRejectedValueOnce(new Error('network down'));
        expect(await peModule.loadPEData()).toBeNull();

        fetchMock.mockResolvedValueOnce({ ok: false });
        expect(await peModule.loadPEData()).toBeNull();

        const peData = {
            dates: ['2023-01-01'],
            portfolio_pe: [15],
            ticker_pe: {},
            ticker_weights: {},
        };
        fetchMock.mockResolvedValueOnce({
            ok: true,
            json: () => Promise.resolve(peData),
        });
        const recovered = await peModule.loadPEData();
        expect(recovered.dates).toEqual(['2023-01-01']);
        expect(recovered.portfolio_pe).toEqual([15]);
    });

    it('returns cached data even when realtime merging throws internally', async () => {
        jest.doMock('../../../../../js/transactions/realtimeData.js', () => ({
            calculatePortfolioPE,
            fetchRealTimeData: jest.fn().mockResolvedValue({
                date: '2023-01-02',
                pe: 18,
                tickerPEs: {},
                tickerWeights: {},
            }),
            fetchRealtimeBenchmarks: jest.fn().mockResolvedValue(null),
        }));
        const peData = {
            dates: ['2023-01-01'],
            portfolio_pe: undefined,
            ticker_pe: {},
            ticker_weights: {},
        };
        mockGlobalFetch().mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(peData),
        });

        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');
        const result = await peModule.loadPEData();

        expect(result).toBe(peData);
    });
});

describe('drawPEChart progressive loading', () => {
    let mockTransactionState;
    let mockChartLayouts;
    let realtimeImpl;
    let benchmarkImpl;

    function createMockCtx() {
        const noop = jest.fn();
        return {
            canvas: { offsetWidth: 800, offsetHeight: 400 },
            beginPath: noop,
            moveTo: noop,
            lineTo: noop,
            stroke: noop,
            fill: noop,
            closePath: noop,
            save: noop,
            restore: noop,
            setLineDash: noop,
            createLinearGradient: jest.fn(() => ({ addColorStop: noop })),
            strokeStyle: '',
            fillStyle: '',
            lineWidth: 1,
            globalAlpha: 1,
        };
    }

    beforeEach(() => {
        jest.resetModules();

        mockTransactionState = {
            chartDateRange: { from: null, to: null },
            chartVisibility: {},
            showChartLabels: false,
        };
        mockChartLayouts = {};
        realtimeImpl = jest.fn(() => new Promise(() => {}));
        benchmarkImpl = jest.fn(() => new Promise(() => {}));

        jest.doMock('../../../../../js/transactions/realtimeData.js', () => ({
            calculatePortfolioPE,
            fetchRealTimeData: () => realtimeImpl(),
            fetchRealtimeBenchmarks: () => benchmarkImpl(),
        }));
        jest.doMock('../../../../../js/transactions/state.js', () => ({
            transactionState: mockTransactionState,
            getShowChartLabels: jest.fn(() => true),
        }));
        jest.doMock('../../../../../js/transactions/chart/state.js', () => ({
            chartLayouts: mockChartLayouts,
        }));
        jest.doMock('../../../../../js/utils/logger.js', () => ({
            logger: { warn: jest.fn() },
        }));
        jest.doMock('../../../../../js/transactions/chart/animation.js', () => ({
            stopPerformanceAnimation: jest.fn(),
            stopContributionAnimation: jest.fn(),
            stopFxAnimation: jest.fn(),
            stopPeAnimation: jest.fn(),
            stopConcentrationAnimation: jest.fn(),
            isAnimationEnabled: jest.fn(() => false),
            advancePeAnimation: jest.fn(() => 0),
            schedulePeAnimation: jest.fn(),
            drawSeriesGlow: jest.fn(),
        }));
        jest.doMock('../../../../../js/transactions/chart/interaction.js', () => ({
            updateCrosshairUI: jest.fn(),
            updateLegend: jest.fn(),
            drawCrosshairOverlay: jest.fn(),
        }));
        jest.doMock('../../../../../js/transactions/chart/core.js', () => ({
            drawAxes: jest.fn(),
            drawMountainFill: jest.fn(),
            drawEndValue: jest.fn(() => null),
        }));
        jest.doMock('../../../../../js/config.js', () => ({
            mountainFill: { enabled: false },
            CHART_LINE_WIDTHS: { contribution: 2 },
        }));

        jest.spyOn(document, 'getElementById').mockReturnValue(null);
        jest.spyOn(window, 'getComputedStyle').mockReturnValue(
            /** @type {CSSStyleDeclaration} */ (
                /** @type {unknown} */ ({ getPropertyValue: () => '#fff' })
            )
        );
    });

    it('paints historical PE data while realtime quotes are still pending', async () => {
        const peData = {
            dates: ['2023-01-01', '2023-01-02'],
            portfolio_pe: [15, 16],
            ticker_pe: {},
            ticker_weights: {},
        };
        mockGlobalFetch().mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(peData),
        });

        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');
        const ctx = createMockCtx();
        const chartManager = { redraw: jest.fn() };

        peModule.drawPEChart(ctx, chartManager, 0);
        await new Promise((r) => setTimeout(r, 0));
        peModule.drawPEChart(ctx, chartManager, 0);

        expect(chartManager.redraw).toHaveBeenCalledTimes(1);
        expect(mockChartLayouts.pe).toBeDefined();
        expect(mockChartLayouts.pe.rawSeries).toHaveLength(2);
        expect(realtimeImpl).toHaveBeenCalledTimes(1);
    });

    it('merges realtime quotes in the background and redraws once they arrive', async () => {
        const peData = {
            dates: ['2023-01-01', '2023-01-02'],
            portfolio_pe: [15, 16],
            ticker_pe: {},
            ticker_weights: {},
        };
        mockGlobalFetch().mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(peData),
        });
        /** @type {(value: unknown) => void} */
        let resolveRealtime = () => {};
        realtimeImpl = jest.fn(
            () =>
                new Promise((resolve) => {
                    resolveRealtime = resolve;
                })
        );
        benchmarkImpl = jest.fn().mockResolvedValue(null);

        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');
        const ctx = createMockCtx();
        const chartManager = { redraw: jest.fn() };

        peModule.drawPEChart(ctx, chartManager, 0);
        await new Promise((r) => setTimeout(r, 0));
        peModule.drawPEChart(ctx, chartManager, 0);
        expect(mockChartLayouts.pe.rawSeries).toHaveLength(2);
        chartManager.redraw.mockClear();

        resolveRealtime({
            date: '2023-01-03',
            pe: 17,
            forwardPe: null,
            tickerPEs: {},
            tickerWeights: {},
        });
        await new Promise((r) => setTimeout(r, 0));
        peModule.drawPEChart(ctx, chartManager, 0);

        expect(chartManager.redraw).toHaveBeenCalledTimes(1);
        expect(mockChartLayouts.pe.rawSeries).toHaveLength(3);
        expect(mockChartLayouts.pe.rawSeries[2].pe).toBe(17);
    });
});

describe('buildPESeries', () => {
    it('returns an empty array if dates is empty', () => {
        expect(buildPESeries([], [10], {}, {}, null, null)).toEqual([]);
    });

    it('returns an empty array if portfolioPE is empty', () => {
        expect(buildPESeries(['2023-01-01'], [], {}, {}, null, null)).toEqual([]);
    });

    it('filters data outside the date range', () => {
        const dates = ['2023-01-01', '2023-01-02', '2023-01-03'];
        const pe = [15, 16, 17];
        const filterFrom = new Date(2023, 0, 2);
        const result = buildPESeries(dates, pe, null, null, filterFrom, null);
        expect(result).toHaveLength(2);
        expect(result[0].pe).toBe(16);
        expect(result[1].pe).toBe(17);
    });

    it('skips invalid PE values', () => {
        const dates = ['2023-01-01', '2023-01-02', '2023-01-03'];
        const pe = [15, NaN, 17];
        const result = buildPESeries(dates, pe, null, null, null, null);
        expect(result).toHaveLength(2);
        expect(result[0].pe).toBe(15);
        expect(result[1].pe).toBe(17);
    });

    it('builds series with ticker PEs and weights', () => {
        const dates = ['2023-01-01'];
        const pe = [15];
        const tickerPE = { AAPL: [20], MSFT: [30] };
        const tickerWeights = { AAPL: [0.6], MSFT: [0.4] };
        const result = buildPESeries(dates, pe, tickerPE, tickerWeights, null, null);
        expect(result).toHaveLength(1);
        expect(result[0].pe).toBe(15);
        expect(result[0].tickerPEs).toEqual({ AAPL: 20, MSFT: 30 });
        expect(result[0].tickerWeights).toEqual({ AAPL: 0.6, MSFT: 0.4 });
    });
});

describe('drawPEChart GSPC benchmark visibility', () => {
    let mockTransactionState;
    let mockChartLayouts;

    function createMockCtx() {
        const noop = jest.fn();
        return {
            canvas: { offsetWidth: 800, offsetHeight: 400 },
            beginPath: noop,
            moveTo: noop,
            lineTo: noop,
            stroke: noop,
            fill: noop,
            closePath: noop,
            save: noop,
            restore: noop,
            setLineDash: noop,
            createLinearGradient: jest.fn(() => ({ addColorStop: noop })),
            strokeStyle: '',
            fillStyle: '',
            lineWidth: 1,
            globalAlpha: 1,
        };
    }

    beforeEach(() => {
        jest.resetModules();

        mockTransactionState = {
            chartDateRange: { from: null, to: null },
            chartVisibility: { '^GSPC': false, '^IXIC': true },
            showChartLabels: false,
        };
        mockChartLayouts = {};

        jest.doMock('../../../../../js/transactions/state.js', () => ({
            transactionState: mockTransactionState,
            getShowChartLabels: jest.fn(() => mockTransactionState.showChartLabels !== false),
        }));
        jest.doMock('../../../../../js/transactions/chart/state.js', () => ({
            chartLayouts: mockChartLayouts,
        }));
        jest.doMock('../../../../../js/utils/logger.js', () => ({
            logger: { warn: jest.fn() },
        }));
        jest.doMock('../../../../../js/transactions/chart/animation.js', () => ({
            stopPerformanceAnimation: jest.fn(),
            stopContributionAnimation: jest.fn(),
            stopFxAnimation: jest.fn(),
            stopPeAnimation: jest.fn(),
            stopConcentrationAnimation: jest.fn(),
            isAnimationEnabled: jest.fn(() => false),
            advancePeAnimation: jest.fn(() => 0),
            schedulePeAnimation: jest.fn(),
            drawSeriesGlow: jest.fn(),
        }));
        jest.doMock('../../../../../js/transactions/chart/interaction.js', () => ({
            updateCrosshairUI: jest.fn(),
            updateLegend: jest.fn(),
            drawCrosshairOverlay: jest.fn(),
        }));
        jest.doMock('../../../../../js/transactions/chart/core.js', () => ({
            drawAxes: jest.fn(),
            drawMountainFill: jest.fn(),
            drawEndValue: jest.fn(() => null),
        }));
        jest.doMock('../../../../../js/config.js', () => ({
            mountainFill: { enabled: false },
            CHART_LINE_WIDTHS: { contribution: 2 },
        }));

        // Mock document/window for DOM access
        if (typeof document !== 'undefined') {
            jest.spyOn(document, 'getElementById').mockReturnValue(null);
            jest.spyOn(window, 'getComputedStyle').mockReturnValue(
                /** @type {CSSStyleDeclaration} */ (
                    /** @type {unknown} */ ({
                        getPropertyValue: () => '#fff',
                    })
                )
            );
        }
    });

    it('handles empty series correctly', async () => {
        const { updateCrosshairUI } =
            await import('../../../../../js/transactions/chart/interaction.js');
        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');

        const peData = {
            dates: ['2023-01-01'],
            portfolio_pe: [15],
            ticker_pe: {},
            ticker_weights: {},
        };

        jest.spyOn(global, 'fetch').mockImplementation(() =>
            Promise.resolve(
                /** @type {Response} */ ({
                    ok: true,
                    json: () => Promise.resolve(peData),
                })
            )
        );

        // Filter out all data
        mockTransactionState.chartDateRange = { from: '2024-01-01', to: '2024-01-02' };

        const emptyStateEl = { style: {} };
        if (typeof document !== 'undefined') {
            jest.spyOn(document, 'getElementById').mockReturnValue(
                /** @type {HTMLElement} */ (/** @type {unknown} */ (emptyStateEl))
            );
        }

        const ctx = createMockCtx();
        const chartManager = { redraw: jest.fn() };

        peModule.drawPEChart(ctx, chartManager, 0);
        await new Promise((r) => setTimeout(r, 0));
        peModule.drawPEChart(ctx, chartManager, 0);

        expect(mockChartLayouts.pe).toBeNull();
        expect(updateCrosshairUI).toHaveBeenCalledWith(null, null);
        expect(emptyStateEl.style.display).toBe('block');
    });

    it('handles zero area canvas correctly', async () => {
        const { updateCrosshairUI } =
            await import('../../../../../js/transactions/chart/interaction.js');
        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');

        const peData = {
            dates: ['2023-01-01'],
            portfolio_pe: [15],
            ticker_pe: {},
            ticker_weights: {},
        };

        jest.spyOn(global, 'fetch').mockImplementation(() =>
            Promise.resolve(
                /** @type {Response} */ ({
                    ok: true,
                    json: () => Promise.resolve(peData),
                })
            )
        );

        mockTransactionState.chartDateRange = { from: null, to: null };

        const ctx = createMockCtx();
        ctx.canvas.offsetWidth = 0;
        ctx.canvas.offsetHeight = 0;

        const chartManager = { redraw: jest.fn() };

        peModule.drawPEChart(ctx, chartManager, 0);
        await new Promise((r) => setTimeout(r, 0));
        peModule.drawPEChart(ctx, chartManager, 0);

        expect(mockChartLayouts.pe).toBeNull();
        expect(updateCrosshairUI).toHaveBeenCalledWith(null, null);
    });

    it('shows GSPC benchmark even when chartVisibility has it disabled', async () => {
        // Simulate: user selected ^IXIC in performance chart, so ^GSPC visibility is false
        mockTransactionState.chartVisibility = { '^GSPC': false, '^IXIC': true };

        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');

        // Inject cached PE data with benchmark
        const peData = {
            dates: ['2023-01-01', '2023-01-02', '2023-01-03'],
            portfolio_pe: [15, 16, 17],
            ticker_pe: {},
            ticker_weights: {},
            benchmark_pe: {
                '^GSPC': [20, 21, 22],
            },
        };

        // We need to set peDataCache. Since it's a module-level variable,
        // we trigger it via loadPEData mock. Instead, call drawPEChart after
        // priming the cache by calling loadPEData first.
        // Mock fetch to return our data and call drawPEChart twice.
        jest.spyOn(global, 'fetch').mockImplementation(() =>
            Promise.resolve(
                /** @type {Response} */ ({
                    ok: true,
                    json: () => Promise.resolve(peData),
                })
            )
        );

        const ctx = createMockCtx();
        const chartManager = { redraw: jest.fn() };

        // First call triggers the fetch
        peModule.drawPEChart(ctx, chartManager, 0);
        // Wait for the fetch to resolve
        await new Promise((r) => setTimeout(r, 0));

        // redraw was called after fetch resolved, now call drawPEChart again with cached data
        peModule.drawPEChart(ctx, chartManager, 0);

        // chartLayouts.pe should have been set with the benchmark series
        expect(mockChartLayouts.pe).not.toBeNull();
        expect(mockChartLayouts.pe.series.length).toBe(2); // portfolio + ^GSPC
        const gspcSeries = mockChartLayouts.pe.series.find((s) => s.key === '^GSPC');
        expect(gspcSeries).toBeDefined();
    });

    it('does not dim GSPC legend when chartVisibility has it disabled', async () => {
        // Simulate: user selected ^IXIC in performance chart, so ^GSPC visibility is false
        mockTransactionState.chartVisibility = { '^GSPC': false, '^IXIC': true };

        const { updateLegend } =
            await import('../../../../../js/transactions/chart/interaction.js');
        const peModule = await import('../../../../../js/transactions/chart/renderers/pe.js');

        const peData = {
            dates: ['2023-01-01', '2023-01-02', '2023-01-03'],
            portfolio_pe: [15, 16, 17],
            ticker_pe: {},
            ticker_weights: {},
            benchmark_pe: {
                '^GSPC': [20, 21, 22],
            },
        };

        jest.spyOn(global, 'fetch').mockImplementation(() =>
            Promise.resolve(
                /** @type {Response} */ ({
                    ok: true,
                    json: () => Promise.resolve(peData),
                })
            )
        );

        const ctx = createMockCtx();
        const chartManager = { redraw: jest.fn() };

        peModule.drawPEChart(ctx, chartManager, 0);
        await new Promise((r) => setTimeout(r, 0));
        peModule.drawPEChart(ctx, chartManager, 0);

        // updateLegend should have been called
        expect(updateLegend).toHaveBeenCalled();

        // At the moment updateLegend was called, chartVisibility['^GSPC'] should have been true
        // so the legend dot is not dimmed. Verify by checking the spy was called while
        // visibility was temporarily overridden.
        const callArgs = jest.mocked(updateLegend).mock.calls;
        const lastCall = callArgs[callArgs.length - 1];
        const legendItems = lastCall[0];

        // Verify GSPC is included in legend items
        const gspcLegend = legendItems.find((item) => item.key === '^GSPC');
        expect(gspcLegend).toBeDefined();

        // Verify chartVisibility['^GSPC'] was true when updateLegend was invoked
        // We capture the value at call time via a custom mock
        // Since the mock already ran, we verify the state was restored after
        expect(mockTransactionState.chartVisibility['^GSPC']).toBe(false); // restored to original

        let capturedGSPCVisibility;
        jest.mocked(updateLegend).mockImplementation(() => {
            // Capture the visibility state at the moment of the call
            capturedGSPCVisibility = mockTransactionState.chartVisibility['^GSPC'];
        });

        // Run drawPEChart again to capture visibility during updateLegend call
        peModule.drawPEChart(ctx, chartManager, 0);
        expect(capturedGSPCVisibility).toBe(true);

        // And after the call, it should be restored back to false
        expect(mockTransactionState.chartVisibility['^GSPC']).toBe(false);
    });
});

describe('getPESnapshotText', () => {
    let mockState;

    beforeEach(() => {
        jest.resetModules();
        mockState = {
            transactionState: { chartDateRange: {} },
            chartLayouts: {},
        };
        jest.mock('../../../../../js/transactions/state.js', () => ({
            transactionState: mockState.transactionState,
            getShowChartLabels: jest.fn(() => mockState.transactionState.showChartLabels !== false),
        }));
        jest.mock('../../../../../js/transactions/chart/state.js', () => ({
            chartLayouts: mockState.chartLayouts,
        }));
    });

    it('returns "No PE data in range" if no points are visible in range', async () => {
        mockState.transactionState.chartDateRange = { from: '2024-01-01', to: '2024-01-02' };
        mockState.chartLayouts.pe = {
            rawSeries: [
                { date: new Date(2023, 0, 1), pe: 15 },
                { date: new Date(2023, 0, 2), pe: 20 },
                { date: new Date(2023, 0, 3), pe: 10 },
            ],
        };
        const { getPESnapshotText } =
            await import('../../../../../js/transactions/chart/renderers/pe.js');
        expect(getPESnapshotText()).toBe('No PE data in range');
    });

    it('returns loading state if series is empty', async () => {
        const { getPESnapshotText } =
            await import('../../../../../js/transactions/chart/renderers/pe.js');
        expect(getPESnapshotText()).toBe('Loading PE data...');
    });

    it('returns formatted stats', async () => {
        mockState.chartLayouts.pe = {
            rawSeries: [
                { date: new Date(2023, 0, 1), pe: 15 },
                { date: new Date(2023, 0, 2), pe: 20 },
                { date: new Date(2023, 0, 3), pe: 10 },
            ],
        };
        const { getPESnapshotText } =
            await import('../../../../../js/transactions/chart/renderers/pe.js');
        expect(getPESnapshotText()).toBe(
            'Current: 10.00x | Range: 10.00x - 20.00x | Harmonic Mean (1 / Σ(w/PE))'
        );
    });

    it('filters data based on date range', async () => {
        mockState.transactionState.chartDateRange = { from: '2023-01-02', to: '2023-01-02' };
        mockState.chartLayouts.pe = {
            rawSeries: [
                { date: new Date(2023, 0, 1), pe: 15 },
                { date: new Date(2023, 0, 2), pe: 20 },
                { date: new Date(2023, 0, 3), pe: 10 },
            ],
        };
        const { getPESnapshotText } =
            await import('../../../../../js/transactions/chart/renderers/pe.js');
        expect(getPESnapshotText()).toBe(
            'Current: 20.00x | Range: 20.00x - 20.00x | Harmonic Mean (1 / Σ(w/PE))'
        );
    });

    it('handles forward PE formatting', async () => {
        mockState.chartLayouts.pe = {
            rawSeries: [{ date: new Date(2023, 0, 1), pe: 15 }],
            forwardPE: {
                portfolio_forward_pe: 18,
                benchmark_forward_pe: { '^GSPC': 22 },
            },
        };
        const { getPESnapshotText } =
            await import('../../../../../js/transactions/chart/renderers/pe.js');
        expect(getPESnapshotText()).toBe(
            'Current: 15.00x | Range: 15.00x - 15.00x | Harmonic Mean (1 / Σ(w/PE)) | Forward: 18.00x (S&P 500: 22.00x)'
        );
    });
});

describe('_calcPortfolioForwardPEValue & helpers', () => {
    let __test_only__;

    beforeEach(async () => {
        jest.resetModules();
        const mod = await import('../../../../../js/transactions/chart/renderers/pe.js');
        __test_only__ = mod.__test_only__;
    });

    it('_canCalculatePortfolioForwardPE works correctly', () => {
        expect(
            __test_only__._canCalculatePortfolioForwardPE(
                { msci_pe_ratio: { ratio: 1 } },
                { tickerPEs: { VT: 10 }, tickerWeights: {} }
            )
        ).toBe(true);

        expect(
            __test_only__._canCalculatePortfolioForwardPE(
                { msci_pe_ratio: { ratio: 0 } },
                { tickerPEs: { VT: 10 }, tickerWeights: {} }
            )
        ).toBe(false);
    });

    it('_getTickerForwardPE works correctly', () => {
        expect(__test_only__._getTickerForwardPE('VT', 15, {}, { tickerPEs: {} })).toBe(15);

        expect(__test_only__._getTickerForwardPE('AAPL', 15, { AAPL: 20 }, { tickerPEs: {} })).toBe(
            20
        );

        expect(__test_only__._getTickerForwardPE('MSFT', 15, {}, { tickerPEs: { MSFT: 25 } })).toBe(
            25
        );
    });

    it.each([1e-308, Number.MAX_VALUE])(
        'uses the published forward multiple if the recomputed multiple is invalid for %s',
        (multiple) => {
            const forward = { portfolio_forward_pe: 18, msci_pe_ratio: { ratio: 1 } };
            const point = { tickerPEs: { VT: multiple }, tickerWeights: { VT: 2 } };
            expect(__test_only__._calcPortfolioForwardPEValue(forward, point)).toBe(18);
        }
    );

    it('_calcPortfolioForwardPEValue works correctly', () => {
        const forwardPE = {
            portfolio_forward_pe: 18,
            msci_pe_ratio: { ratio: 2 },
            ticker_forward_pe: { AAPL: 20 },
        };
        const lastPt = {
            tickerPEs: { VT: 30, AAPL: 25, MSFT: 10 },
            tickerWeights: { AAPL: 0.5, MSFT: 0.5 },
        };

        const result = __test_only__._calcPortfolioForwardPEValue(forwardPE, lastPt);

        expect(result).toBeCloseTo(13.33333);

        const badPt = { tickerPEs: { VT: 30 }, tickerWeights: { NO_PE: 1 } };
        expect(__test_only__._calcPortfolioForwardPEValue(forwardPE, badPt)).toBe(18);

        // invalid weight handling
        const invalidWeightPt = { tickerPEs: { VT: 30, AAPL: 25 }, tickerWeights: { AAPL: -1 } };
        expect(__test_only__._calcPortfolioForwardPEValue(forwardPE, invalidWeightPt)).toBe(18);
    });
});
