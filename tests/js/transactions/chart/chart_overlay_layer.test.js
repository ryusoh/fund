import { jest } from '@jest/globals';

/**
 * The crosshair is painted on a dedicated overlay canvas (#runningAmountOverlay)
 * so a pointer move repaints a handful of strokes instead of re-rendering and
 * re-rasterizing the whole chart.
 */
describe('crosshair overlay layer', () => {
    const OVERLAY_ID = 'runningAmountOverlay';

    function createCtx() {
        return {
            setTransform: jest.fn(),
            scale: jest.fn(),
            clearRect: jest.fn(),
            save: jest.fn(),
            restore: jest.fn(),
            beginPath: jest.fn(),
            moveTo: jest.fn(),
            lineTo: jest.fn(),
            stroke: jest.fn(),
            fill: jest.fn(),
            arc: jest.fn(),
            fillRect: jest.fn(),
            strokeRect: jest.fn(),
            setLineDash: jest.fn(),
            fillText: jest.fn(),
            measureText: jest.fn(() => ({ width: 10 })),
            createLinearGradient: jest.fn(() => ({ addColorStop: jest.fn() })),
            createRadialGradient: jest.fn(() => ({ addColorStop: jest.fn() })),
        };
    }

    function mountDom({ withOverlay = true } = {}) {
        document.body.innerHTML = `<div id="chartContainer">
            <canvas id="runningAmountCanvas"></canvas>
            ${withOverlay ? `<canvas id="${OVERLAY_ID}"></canvas>` : ''}
        </div>`;
        const base = /** @type {HTMLCanvasElement} */ (
            document.getElementById('runningAmountCanvas')
        );
        const overlay = /** @type {HTMLCanvasElement} */ (document.getElementById(OVERLAY_ID));
        const baseCtx = createCtx();
        const overlayCtx = createCtx();
        Object.defineProperty(base, 'offsetWidth', { value: 100, configurable: true });
        Object.defineProperty(base, 'offsetHeight', { value: 80, configurable: true });
        base.getContext = /** @type {any} */ (jest.fn(() => baseCtx));
        base.addEventListener = jest.fn();
        base.closest = jest.fn(() => null);
        base.setPointerCapture = jest.fn();
        base.releasePointerCapture = jest.fn();
        base.getBoundingClientRect = /** @type {any} */ (
            jest.fn(() => ({
                left: 0,
                top: 0,
                width: 100,
                height: 80,
                right: 100,
                bottom: 80,
            }))
        );
        if (overlay) {
            overlay.getContext = /** @type {any} */ (jest.fn(() => overlayCtx));
        }
        return { base, overlay, baseCtx, overlayCtx };
    }

    function buildLayout() {
        return {
            key: 'contribution',
            minTime: 100,
            maxTime: 1000,
            chartBounds: { left: 0, right: 100, top: 0, bottom: 80 },
            xScale: (time) => (time - 100) / 10,
            yScale: () => 40,
            valueType: 'currency',
            series: [
                {
                    key: 'balance',
                    label: 'Balance',
                    color: '#fff',
                    getValueAtTime: () => 100,
                },
            ],
        };
    }

    async function hydrate() {
        const stateModule = await import('../../../../js/transactions/state.js');
        const chartState = await import('../../../../js/transactions/chart/state.js');
        const interaction = await import('../../../../js/transactions/chart/interaction.js');
        const chartModule = await import('../../../../js/transactions/chart.js');
        return { stateModule, chartState, interaction, chartModule };
    }

    /** Point the chart manager at a stubbed contribution renderer. */
    function createManager({
        chartModule,
        stateModule,
        drawChart = /** @type {(ctx: CanvasRenderingContext2D) => void} */ (() => {}),
    }) {
        chartModule.__chartTestables.rendererCache.contribution = {
            drawContributionChart: drawChart,
        };
        stateModule.transactionState.activeChart = 'contribution';
        return chartModule.createChartManager();
    }

    function captureAnimationFrame() {
        /** @type {any} */
        const holder = { frame: null };
        jest.mocked(global.requestAnimationFrame).mockImplementation((cb) => {
            holder.frame = cb;
            return 1;
        });
        return holder;
    }

    beforeEach(() => {
        jest.resetModules();
        jest.spyOn(global, 'requestAnimationFrame').mockImplementation(() => 1);
        window.devicePixelRatio = 1;
    });

    afterEach(() => {
        jest.mocked(global.requestAnimationFrame).mockRestore();
        document.body.innerHTML = '';
        window.devicePixelRatio = 1;
    });

    it('paints the crosshair on the overlay canvas, not the chart canvas', async () => {
        const { baseCtx, overlayCtx } = mountDom();
        const { chartState, interaction } = await hydrate();
        const layout = buildLayout();
        chartState.chartLayouts.contribution = layout;

        expect(
            interaction.setCrosshairOverlayCanvas(
                /** @type {HTMLCanvasElement} */ (document.getElementById(OVERLAY_ID))
            )
        ).toBe(overlayCtx);

        interaction.crosshairState.active = true;
        interaction.crosshairState.hoverTime = 500;
        interaction.crosshairState.hoverY = 40;

        interaction.drawCrosshairOverlay(baseCtx, layout);

        // Overlay got the crosshair strokes; the chart canvas kept its pixels.
        expect(overlayCtx.clearRect).toHaveBeenCalled();
        expect(overlayCtx.lineTo).toHaveBeenCalled();
        expect(overlayCtx.arc).toHaveBeenCalled();
        expect(baseCtx.lineTo).not.toHaveBeenCalled();
        expect(baseCtx.arc).not.toHaveBeenCalled();

        // Re-painting is idempotent: the layer is cleared first, so stale
        // crosshairs never accumulate.
        interaction.drawCrosshairOverlay(baseCtx, layout);
        expect(overlayCtx.clearRect).toHaveBeenCalledTimes(2);
    });

    it('clears the overlay and hides the tip when the crosshair is inactive', async () => {
        const { baseCtx, overlayCtx } = mountDom();
        const { chartState, interaction } = await hydrate();
        const layout = buildLayout();
        chartState.chartLayouts.contribution = layout;
        interaction.setCrosshairOverlayCanvas(
            /** @type {HTMLCanvasElement} */ (document.getElementById(OVERLAY_ID))
        );

        const onUpdate = jest.fn();
        interaction.setCrosshairExternalUpdate(onUpdate);
        interaction.crosshairState.active = false;

        interaction.drawCrosshairOverlay(baseCtx, layout);

        expect(onUpdate).toHaveBeenCalledWith(null, null);
        expect(overlayCtx.clearRect).toHaveBeenCalled();
        expect(overlayCtx.lineTo).not.toHaveBeenCalled();
    });

    it('falls back to the chart canvas when no overlay layer exists', async () => {
        const { baseCtx } = mountDom({ withOverlay: false });
        const { interaction } = await hydrate();
        const layout = buildLayout();

        expect(interaction.setCrosshairOverlayCanvas(null)).toBeNull();
        interaction.crosshairState.active = true;
        interaction.crosshairState.hoverTime = 500;
        interaction.crosshairState.hoverY = 40;

        interaction.drawCrosshairOverlay(baseCtx, layout);

        expect(baseCtx.lineTo).toHaveBeenCalled();
        expect(baseCtx.arc).toHaveBeenCalled();
    });

    it('sizes and transforms the overlay canvas like the chart canvas', async () => {
        const { base, overlay, overlayCtx } = mountDom();
        window.devicePixelRatio = 2;
        const { chartModule, stateModule } = await hydrate();
        const manager = createManager({ chartModule, stateModule });
        const animation = captureAnimationFrame();

        manager.redraw();
        await animation.frame(1000);

        expect(base.width).toBe(200);
        expect(base.height).toBe(160);
        expect(overlay.width).toBe(200);
        expect(overlay.height).toBe(160);
        expect(overlayCtx.scale).toHaveBeenCalledWith(2, 2);
    });

    it('repaints only the overlay for pointer moves', async () => {
        const { baseCtx, overlayCtx } = mountDom();
        const { chartModule, chartState, stateModule, interaction } = await hydrate();
        const drawChart = jest.fn();
        const manager = createManager({ chartModule, stateModule, drawChart });
        chartState.chartLayouts.contribution = buildLayout();
        const animation = captureAnimationFrame();

        manager.redraw();
        await animation.frame(1000);
        expect(drawChart).toHaveBeenCalledTimes(1);

        interaction.crosshairState.active = true;
        interaction.crosshairState.hoverTime = 500;
        interaction.crosshairState.hoverY = 40;
        baseCtx.clearRect.mockClear();
        overlayCtx.clearRect.mockClear();

        const painted = manager.paintCrosshair();

        expect(painted).toBe(true);
        expect(drawChart).toHaveBeenCalledTimes(1);
        expect(overlayCtx.clearRect).toHaveBeenCalled();
        expect(baseCtx.clearRect).not.toHaveBeenCalled();
    });

    it('skips the overlay paint while a chart render is queued', async () => {
        const { overlayCtx } = mountDom();
        const { chartModule, stateModule } = await hydrate();
        const manager = createManager({ chartModule, stateModule });
        const animation = captureAnimationFrame();

        manager.redraw();
        overlayCtx.clearRect.mockClear();

        expect(manager.paintCrosshair()).toBe(false);
        expect(overlayCtx.clearRect).not.toHaveBeenCalled();

        await animation.frame(1000);
    });

    it('falls back to the chart canvas when the overlay element is detached', async () => {
        const { baseCtx, overlay } = mountDom();
        const { chartState, interaction } = await hydrate();
        const layout = buildLayout();
        chartState.chartLayouts.contribution = layout;
        interaction.setCrosshairOverlayCanvas(
            /** @type {HTMLCanvasElement} */ (document.getElementById(OVERLAY_ID))
        );
        overlay.remove();

        interaction.crosshairState.active = true;
        interaction.crosshairState.hoverTime = 500;
        interaction.crosshairState.hoverY = 40;

        interaction.drawCrosshairOverlay(baseCtx, layout);

        // A detached canvas still accepts drawing; the crosshair must not vanish
        // into it, so it falls back to the visible chart canvas.
        expect(baseCtx.lineTo).toHaveBeenCalled();
    });

    it('falls back to a chart redraw when the overlay element is missing', async () => {
        mountDom({ withOverlay: false });
        const { chartModule, stateModule } = await hydrate();
        const manager = createManager({ chartModule, stateModule });
        jest.spyOn(manager, 'redraw').mockImplementation(() => {});

        expect(manager.paintCrosshair()).toBe(false);
        expect(manager.redraw).toHaveBeenCalled();
    });

    it('animates the glow halo on the overlay without re-rendering the chart', async () => {
        const { baseCtx, overlayCtx } = mountDom();
        const { chartModule, chartState, stateModule } = await hydrate();
        const animation = await import('../../../../js/transactions/chart/animation.js');
        const drawChart = jest.fn((ctx) => {
            animation.drawSeriesGlow(
                ctx,
                {
                    coords: [
                        { x: 10, y: 10 },
                        { x: 20, y: 20 },
                    ],
                    color: '#ff0000',
                    lineWidth: 2,
                },
                { chartKey: 'contribution', seriesIndex: 0, basePhase: 0 }
            );
        });
        const manager = createManager({ chartModule, stateModule, drawChart });
        chartState.chartLayouts.contribution = buildLayout();
        const animationFrame = captureAnimationFrame();

        manager.redraw();
        await animationFrame.frame(1000);

        // The halo is owned by the overlay; the chart canvas only got the tail.
        expect(baseCtx.createRadialGradient).not.toHaveBeenCalled();
        expect(drawChart).toHaveBeenCalledTimes(1);

        baseCtx.clearRect.mockClear();
        overlayCtx.clearRect.mockClear();
        overlayCtx.createRadialGradient.mockClear();

        manager.paintGlow(1016);

        expect(drawChart).toHaveBeenCalledTimes(1);
        expect(baseCtx.clearRect).not.toHaveBeenCalled();
        expect(overlayCtx.clearRect).toHaveBeenCalled();
        expect(overlayCtx.createRadialGradient).toHaveBeenCalled();
    });

    it('keeps the halo on the chart canvas when no overlay layer exists', async () => {
        const { baseCtx } = mountDom({ withOverlay: false });
        const { chartModule, stateModule } = await hydrate();
        const animation = await import('../../../../js/transactions/chart/animation.js');
        const drawChart = jest.fn((ctx) => {
            animation.drawSeriesGlow(
                ctx,
                {
                    coords: [
                        { x: 10, y: 10 },
                        { x: 20, y: 20 },
                    ],
                    color: '#ff0000',
                    lineWidth: 2,
                },
                { chartKey: 'contribution', seriesIndex: 0, basePhase: 0 }
            );
        });
        const manager = createManager({ chartModule, stateModule, drawChart });
        const animationFrame = captureAnimationFrame();

        manager.redraw();
        await animationFrame.frame(1000);

        expect(baseCtx.createRadialGradient).toHaveBeenCalled();

        jest.spyOn(manager, 'redraw').mockImplementation(() => {});
        manager.paintGlow(1016);
        expect(manager.redraw).toHaveBeenCalled();
    });

    it('clears the overlay when the chart canvas collapses', async () => {
        const { base, overlayCtx } = mountDom();
        const { chartModule, stateModule } = await hydrate();
        const manager = createManager({ chartModule, stateModule });
        const animation = captureAnimationFrame();

        manager.redraw();
        await animation.frame(1000);
        overlayCtx.clearRect.mockClear();

        Object.defineProperty(base, 'offsetWidth', { value: 0, configurable: true });
        manager.paintGlow(1001);
        expect(overlayCtx.clearRect).not.toHaveBeenCalled();
        manager.redraw();
        await animation.frame(1001);

        expect(overlayCtx.clearRect).toHaveBeenCalled();
    });
});
