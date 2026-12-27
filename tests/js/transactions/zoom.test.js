/* global document */
import { jest } from '@jest/globals';
import { transactionState, setZoomed, isZoomed } from '../../../js/transactions/state.js';

function createDeferredAnimationMock(autoResolve = false) {
    /** @type {Array<{ target: Element, resolve: () => void }>} */
    const pending = [];
    const animateSpy = jest.fn(function () {
        /** @type {() => void} */
        let resolveFn = () => {};
        const finished = autoResolve
            ? Promise.resolve()
            : new Promise((resolve) => {
                  resolveFn = /** @type {() => void} */ (resolve);
              });
        pending.push({ target: this, resolve: resolveFn });
        return { finished, cancel: jest.fn() };
    });
    Element.prototype.animate = /** @type {any} */ (animateSpy);
    return {
        animateSpy,
        pending,
        resolveAll() {
            while (pending.length > 0) {
                pending.shift().resolve();
            }
        },
    };
}

function setupDom() {
    document.body.innerHTML = `
        <div id="terminal">
            <div id="terminalOutput" style="height: 270px; margin-bottom: 20px;"></div>
            <div class="terminal-prompt">
                <input type="text" id="terminalInput" />
            </div>
        </div>
        <section id="runningAmountSection" class="chart-card">
            <canvas id="runningAmountCanvas"></canvas>
        </section>
        <div class="table-responsive-container is-hidden">
            <table></table>
        </div>
    `;

    // Mock getBoundingClientRect
    const terminal = document.getElementById('terminal');
    terminal.getBoundingClientRect = /** @type {() => DOMRect} */ (
        () => ({
            top: 100,
            bottom: 300,
            height: 200,
        })
    );

    // Mock getComputedStyle for margin
    window.getComputedStyle = /** @type {typeof getComputedStyle} */ (
        /** @type {unknown} */ (
            jest.fn((el) => {
                if (el === terminal) {
                    return { marginBottom: '20px' };
                }
                return {};
            })
        )
    );

    const output = document.getElementById('terminalOutput');
    output.getBoundingClientRect = /** @type {() => DOMRect} */ (
        () => ({
            height: 270,
        })
    );

    const chart = document.getElementById('runningAmountSection');
    chart.getBoundingClientRect = /** @type {() => DOMRect} */ (
        () => ({
            top: 320,
            bottom: 600,
            height: 280,
        })
    );

    const table = document.querySelector('.table-responsive-container');
    table.getBoundingClientRect = /** @type {() => DOMRect} */ (
        () => ({
            top: 320,
            bottom: 700,
            height: 380,
        })
    );
}

function resetState() {
    transactionState.isZoomed = false;
}

describe('zoom state management', () => {
    beforeEach(() => {
        resetState();
    });

    test('initial state is not zoomed', () => {
        expect(isZoomed()).toBe(false);
    });

    test('setZoomed(true) sets isZoomed to true', () => {
        setZoomed(true);
        expect(isZoomed()).toBe(true);
    });

    test('setZoomed(false) sets isZoomed to false', () => {
        setZoomed(true);
        expect(isZoomed()).toBe(true);
        setZoomed(false);
        expect(isZoomed()).toBe(false);
    });

    test('setZoomed coerces values to boolean', () => {
        setZoomed(1);
        expect(isZoomed()).toBe(true);
        setZoomed(0);
        expect(isZoomed()).toBe(false);
        setZoomed('truthy');
        expect(isZoomed()).toBe(true);
        setZoomed(null);
        expect(isZoomed()).toBe(false);
    });
});

describe('toggleZoom function', () => {
    let toggleZoom;
    let stateModule;
    let animHarness;

    beforeEach(async () => {
        jest.resetModules();
        setupDom();

        animHarness = createDeferredAnimationMock(false);

        // Import state and zoom from the same module cache
        stateModule = await import('../../../js/transactions/state.js');
        stateModule.transactionState.isZoomed = false;

        // Dynamic import after mocks are set up
        const zoomModule = await import('../../../js/transactions/zoom.js');
        toggleZoom = zoomModule.toggleZoom;
    });

    test('returns error message when terminal element not found', async () => {
        document.body.innerHTML = '';

        const result = await toggleZoom();

        expect(result.message).toContain('Unable to toggle zoom');
    });

    test('returns zoomed: true message when zooming in', async () => {
        const resultPromise = toggleZoom();
        animHarness.resolveAll();
        const result = await resultPromise;

        expect(result.zoomed).toBe(true);
        expect(result.message).toBe('Terminal zoomed in.');
    });

    test('returns zoomed: false message when zooming out', async () => {
        // First set state to zoomed using the same module instance
        stateModule.setZoomed(true);

        const resultPromise = toggleZoom();
        animHarness.resolveAll();
        const result = await resultPromise;

        expect(result.zoomed).toBe(false);
        expect(result.message).toBe('Terminal zoomed out.');
    });

    test('is a no-op when called while animation is in progress', async () => {
        // First call - starts animation (don't resolve yet)
        const firstResult = toggleZoom();
        const callsAfterFirst = animHarness.animateSpy.mock.calls.length;

        // Second call while first is still animating - should be a no-op
        const secondResult = await toggleZoom();

        expect(secondResult.message).toContain('animation in progress');
        expect(secondResult.zoomed).toBe(false); // unchanged from initial state
        expect(animHarness.animateSpy).toHaveBeenCalledTimes(callsAfterFirst);

        // Now complete the first animation
        animHarness.resolveAll();
        const first = await firstResult;
        expect(first.zoomed).toBe(true);
    });

    test('allows toggle after previous animation completes', async () => {
        // First call - zoom in
        const firstPromise = toggleZoom();
        animHarness.resolveAll();
        await firstPromise;

        // Second call - should work since first completed
        const secondPromise = toggleZoom();
        animHarness.resolveAll();
        const secondResult = await secondPromise;

        expect(secondResult.zoomed).toBe(false);
        expect(secondResult.message).toBe('Terminal zoomed out.');
    });

    test('hides table when zooming in if table is visible', async () => {
        const table = document.querySelector('.table-responsive-container');
        table.classList.remove('is-hidden');
        document.getElementById('runningAmountSection').classList.add('is-hidden');

        const togglePromise = toggleZoom();
        const animatedTargets = animHarness.pending.map((item) => item.target);
        animHarness.resolveAll();
        await togglePromise;

        expect(animatedTargets).toContain(table);
        expect(table.classList.contains('chart-zoomed-out')).toBe(true);
    });
});

describe('glass effect sync during zoom animation', () => {
    let toggleZoom;
    let stateModule;
    let glassEffect;
    let animHarness;
    let rafCallbacks;
    let originalRaf;
    let originalCancelRaf;

    beforeEach(async () => {
        jest.resetModules();
        setupDom();

        // Mock the TableGlassEffect instance that tableGlassEffect.js exposes
        // on its container element (container.glassEffect = this)
        glassEffect = {
            pauseResize: jest.fn(),
            resumeResize: jest.fn(),
            syncResize: jest.fn(),
        };
        /** @type {HTMLElement & { glassEffect?: unknown }} */ (
            document.getElementById('terminal')
        ).glassEffect = glassEffect;

        animHarness = createDeferredAnimationMock(false);
        rafCallbacks = [];
        originalRaf = window.requestAnimationFrame;
        originalCancelRaf = window.cancelAnimationFrame;
        window.requestAnimationFrame = /** @type {typeof requestAnimationFrame} */ (
            /** @type {unknown} */ (
                jest.fn((cb) => {
                    rafCallbacks.push(cb);
                    return rafCallbacks.length;
                })
            )
        );
        window.cancelAnimationFrame = jest.fn();

        stateModule = await import('../../../js/transactions/state.js');
        stateModule.transactionState.isZoomed = false;

        const zoomModule = await import('../../../js/transactions/zoom.js');
        toggleZoom = zoomModule.toggleZoom;
    });

    afterEach(() => {
        window.requestAnimationFrame = originalRaf;
        window.cancelAnimationFrame = originalCancelRaf;
    });

    test('zoom-in resizes the glass canvas on every animation tick, not just at the end', async () => {
        const promise = toggleZoom();

        expect(glassEffect.pauseResize).toHaveBeenCalledTimes(1);
        expect(rafCallbacks.length).toBeGreaterThanOrEqual(1);

        // Simulate three animation frames while the pane is still growing
        rafCallbacks.shift()();
        rafCallbacks.shift()();
        rafCallbacks.shift()();

        expect(glassEffect.syncResize).toHaveBeenCalledTimes(3);
        // The canvas must track the pane *before* the animation completes
        expect(glassEffect.resumeResize).not.toHaveBeenCalled();

        animHarness.resolveAll();
        await promise;
        expect(glassEffect.resumeResize).toHaveBeenCalledTimes(1);
    });

    test('zoom-out resizes the glass canvas on every animation tick', async () => {
        stateModule.setZoomed(true);

        const promise = toggleZoom();

        expect(glassEffect.pauseResize).toHaveBeenCalledTimes(1);
        expect(rafCallbacks.length).toBeGreaterThanOrEqual(1);

        rafCallbacks.shift()();
        rafCallbacks.shift()();

        expect(glassEffect.syncResize).toHaveBeenCalledTimes(2);
        expect(glassEffect.resumeResize).not.toHaveBeenCalled();

        animHarness.resolveAll();
        await promise;
        expect(glassEffect.resumeResize).toHaveBeenCalledTimes(1);
    });

    test('zoom still works when no glass effect is attached', async () => {
        /** @type {HTMLElement & { glassEffect?: unknown }} */ (
            document.getElementById('terminal')
        ).glassEffect = null;

        const promise = toggleZoom();
        rafCallbacks.shift()?.();
        animHarness.resolveAll();
        const result = await promise;

        expect(result.zoomed).toBe(true);
    });
});

describe('zoom CSS classes', () => {
    let toggleZoom;
    let stateModule;

    beforeEach(async () => {
        jest.resetModules();
        setupDom();

        createDeferredAnimationMock(true);

        stateModule = await import('../../../js/transactions/state.js');
        stateModule.transactionState.isZoomed = false;

        const zoomModule = await import('../../../js/transactions/zoom.js');
        toggleZoom = zoomModule.toggleZoom;
    });

    test('adds terminal-zoomed class when zooming in', async () => {
        const terminal = document.getElementById('terminal');

        await toggleZoom();

        expect(terminal.classList.contains('terminal-zoomed')).toBe(true);
    });

    test('adds chart-zoomed-out class when zooming in', async () => {
        const chart = document.getElementById('runningAmountSection');

        await toggleZoom();

        expect(chart.classList.contains('chart-zoomed-out')).toBe(true);
    });

    test('returns the visible decision canvas to an interactive state after zoom', async () => {
        document.getElementById('runningAmountSection').classList.add('is-hidden');
        const pane = document.createElement('section');
        pane.id = 'analysisSection';
        document.body.appendChild(pane);
        await toggleZoom();
        expect(pane.classList.contains('chart-zoomed-out')).toBe(true);
        await toggleZoom();
        expect(pane.classList.contains('chart-zoomed-out')).toBe(false);
    });

    test('removes terminal-zoomed class when zooming out', async () => {
        const terminal = document.getElementById('terminal');
        terminal.classList.add('terminal-zoomed');
        stateModule.setZoomed(true);

        await toggleZoom();

        expect(terminal.classList.contains('terminal-zoomed')).toBe(false);
    });

    test('removes chart-zoomed-out class when zooming out', async () => {
        const chart = document.getElementById('runningAmountSection');
        chart.classList.add('chart-zoomed-out');
        stateModule.setZoomed(true);

        await toggleZoom();

        expect(chart.classList.contains('chart-zoomed-out')).toBe(false);
    });
});

describe('getZoomState function', () => {
    let getZoomState;
    let stateModule;

    beforeEach(async () => {
        jest.resetModules();

        stateModule = await import('../../../js/transactions/state.js');
        stateModule.transactionState.isZoomed = false;

        const zoomModule = await import('../../../js/transactions/zoom.js');
        getZoomState = zoomModule.getZoomState;
    });

    test('returns current zoom state', () => {
        expect(getZoomState()).toBe(false);

        stateModule.setZoomed(true);
        expect(getZoomState()).toBe(true);

        stateModule.setZoomed(false);
        expect(getZoomState()).toBe(false);
    });
});
