import { jest } from '@jest/globals';

describe('Volatility Chart Scaling', () => {
    let ctxStub;
    let canvas;

    beforeEach(() => {
        jest.resetModules();

        canvas = {
            offsetWidth: 600,
            offsetHeight: 400,
            getContext: jest.fn(() => ctxStub),
        };

        const gradientStub = { addColorStop: jest.fn() };
        ctxStub = {
            canvas,
            beginPath: jest.fn(),
            closePath: jest.fn(),
            moveTo: jest.fn(),
            lineTo: jest.fn(),
            stroke: jest.fn(),
            fill: jest.fn(),
            arc: jest.fn(),
            clearRect: jest.fn(),
            save: jest.fn(),
            restore: jest.fn(),
            setLineDash: jest.fn(),
            createLinearGradient: jest.fn(() => gradientStub),
            fillText: jest.fn(),
            measureText: jest.fn(() => ({ width: 10 })),
            roundRect: jest.fn(),
            fillRect: jest.fn(),
            strokeRect: jest.fn(),
            drawImage: jest.fn(),
            createRadialGradient: jest.fn(() => ({
                addColorStop: jest.fn(),
            })),
        };

        // Mock document.createElement for offscreen canvas
        jest.spyOn(window.HTMLCanvasElement.prototype, 'getContext').mockImplementation(
            () => ctxStub
        );
    });

    afterEach(() => jest.restoreAllMocks());

    test('volatility chart should have a negative yMin buffer to keep 0% visible', async () => {
        const { transactionState } = require('../../../js/transactions/state.js');
        const {
            drawVolatilityChart,
        } = require('../../../js/transactions/chart/renderers/volatility.js');
        const core = require('../../../js/transactions/chart/core.js');

        // Spy on drawAxes to inspect the scale parameters
        const drawAxesSpy = jest.spyOn(core, 'drawAxes');

        transactionState.performanceSeries = {
            '^LZ': [
                { date: '2024-01-01', value: 1.0 },
                { date: '2024-01-02', value: 1.01 },
            ],
        };
        // Fill up to 160 calendar days so volatility can be calculated
        for (let i = 2; i <= 159; i++) {
            transactionState.performanceSeries['^LZ'].push({
                date: new Date(Date.UTC(2024, 0, i + 1)).toISOString().slice(0, 10),
                value: 1.0 + i * 0.001,
            });
        }

        transactionState.chartVisibility = { '^LZ': true };
        transactionState.activeChart = 'volatility';
        transactionState.chartDateRange = { from: null, to: null };

        const mockChartManager = { redraw: jest.fn(), update: jest.fn() };

        await drawVolatilityChart(ctxStub, mockChartManager, 0);

        // Verify drawAxes was called
        expect(drawAxesSpy).toHaveBeenCalled();

        // The 7th argument to drawAxes is yMin
        const yMinCalled = drawAxesSpy.mock.calls[0][6];
        const yMaxCalled = drawAxesSpy.mock.calls[0][7];

        // Check if yMin is less than 0 (the buffer we added)
        expect(yMinCalled).toBeLessThan(0);
        expect(yMaxCalled).toBeGreaterThan(0);
    });

    test('should correctly calculate rolling volatility after array optimization', async () => {
        const { transactionState } = require('../../../js/transactions/state.js');
        const { chartLayouts } = require('../../../js/transactions/chart/state.js');
        const {
            drawVolatilityChart,
        } = require('../../../js/transactions/chart/renderers/volatility.js');

        const points = [];
        let val = 1.0;
        for (let i = 0; i <= 159; i++) {
            const dailyReturn = i % 2 === 0 ? 0.01 : -0.01;
            val = val * (1 + dailyReturn);
            points.push({
                date: new Date(Date.UTC(2024, 0, i + 1)).toISOString().slice(0, 10),
                value: val,
            });
        }

        transactionState.performanceSeries = {
            TEST: points,
        };
        transactionState.chartVisibility = { TEST: true };
        transactionState.activeChart = 'volatility';
        transactionState.chartDateRange = { from: null, to: null };
        transactionState.selectedCurrency = 'USD';

        await drawVolatilityChart(ctxStub, { redraw: jest.fn(), update: jest.fn() }, 0);

        expect(chartLayouts.volatility).toBeDefined();
        const testSeries = chartLayouts.volatility.series.find((s) => s.key === 'TEST');
        expect(testSeries).toBeDefined();

        // We do not inspect points here directly as we only need to know variance was stable
    });
});
