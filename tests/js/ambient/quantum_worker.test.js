import { requireScript } from '@tests/helpers/requireScript.js';

describe('quantum rendering worker', () => {
    const originalWorker = window.Worker;
    const canvas = window.HTMLCanvasElement.prototype;
    const originalTransfer = canvas.transferControlToOffscreen;
    const frames = [];
    const postMessage = jest.fn();
    const terminate = jest.fn();
    const worker = { postMessage, terminate, onmessage: null, onerror: null };

    beforeEach(() => {
        document.body.replaceChildren();
        jest.resetModules();
        jest.clearAllMocks();
        frames.length = 0;
        jest.spyOn(window, 'requestAnimationFrame').mockImplementation((fn) => frames.push(fn));
        Object.defineProperty(window, 'Worker', {
            configurable: true,
            writable: true,
            value: jest.fn(() => worker),
        });
        Object.defineProperty(canvas, 'transferControlToOffscreen', {
            configurable: true,
            writable: true,
            value: jest.fn(() => ({})),
        });
    });

    afterEach(() => {
        jest.restoreAllMocks();
        window.Worker = originalWorker;
        canvas.transferControlToOffscreen = originalTransfer;
    });

    it('releases the keyboard if worker recovery also fails', async () => {
        jest.doMock('@js/vendor/three.module.js', () => {
            throw new Error('offline');
        });
        jest.spyOn(console, 'warn').mockImplementation(() => {});
        requireScript('@js/ambient/quantum_shader.js');
        worker.onmessage();
        const widget = document.querySelector('.quantum-widget');
        const arrow = () =>
            document.dispatchEvent(
                new KeyboardEvent('keydown', { key: 'ArrowUp', cancelable: true })
            );
        expect(arrow()).toBe(false);
        worker.onerror({ preventDefault: jest.fn() });
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(widget.isConnected).toBe(false);
        expect(arrow()).toBe(true);
        expect(widget.getAttribute('data-ny')).toBe('1');
    });

    it('retains the particle field and pointer state across a change to mobile sizing', async () => {
        const render = jest.fn();
        const createQuantumRenderer = jest.fn(() => ({ render, resize: jest.fn() }));
        jest.doMock('@js/ambient/quantum_renderer.js', () => ({ createQuantumRenderer }));
        jest.doMock('@js/vendor/three.module.js', () => ({}));
        const width = window.innerWidth;
        try {
            requireScript('@js/ambient/quantum_shader.js');
            worker.onmessage();
            document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }));
            frames.shift()(performance.now() + 35);
            const { particles } = postMessage.mock.calls[0][0];
            const { rotationZ } = postMessage.mock.calls[2][0].state;
            Object.defineProperty(window, 'innerWidth', { configurable: true, value: 390 });
            window.dispatchEvent(new Event('resize'));
            window.dispatchEvent(new Event('resize'));
            await new Promise((resolve) => setTimeout(resolve, 0));
            expect(terminate).toHaveBeenCalledTimes(1);
            expect(createQuantumRenderer).toHaveBeenCalledWith(
                expect.anything(),
                expect.objectContaining({ particles })
            );
            frames.pop()(performance.now() + 70);
            const state = render.mock.calls[0][0].state;
            expect(state.nx).toBe(2);
            expect(state.rotationZ).toBeGreaterThan(rotationZ);
        } finally {
            Object.defineProperty(window, 'innerWidth', { configurable: true, value: width });
        }
    });

    it('transfers both surfaces and sends current input only when the renderer is ready', () => {
        requireScript('@js/ambient/quantum_shader.js');
        expect(window.Worker).toHaveBeenCalledWith(
            expect.objectContaining({ pathname: '/js/ambient/quantum_worker.js' }),
            { type: 'module' }
        );
        expect(canvas.transferControlToOffscreen).toHaveBeenCalledTimes(2);
        const [init, transfers] = postMessage.mock.calls[0];
        expect(transfers).toEqual([init.wave, init.background]);
        expect(frames).toHaveLength(0);
        worker.onmessage();
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp' }));
        frames.shift()(125);
        expect(postMessage).toHaveBeenLastCalledWith(
            expect.objectContaining({
                now: 125,
                state: expect.objectContaining({ nx: 1, ny: 1 }),
            })
        );
        expect(frames).toHaveLength(0);
        worker.onmessage();
        expect(frames).toHaveLength(1);
    });

    it('replaces transferred canvases and resumes local drawing on a worker error', async () => {
        const local = { render: jest.fn(), resize: jest.fn() };
        jest.doMock('@js/vendor/three.module.js', () => ({}));
        jest.doMock('@js/ambient/quantum_renderer.js', () => ({
            createQuantumRenderer: () => local,
        }));
        requireScript('@js/ambient/quantum_shader.js');
        const original = document.querySelector('.quantum-wave-canvas');
        worker.onmessage();
        const preventDefault = jest.fn();
        worker.onerror({ preventDefault });
        expect(preventDefault).toHaveBeenCalled();
        expect(terminate).toHaveBeenCalledTimes(1);
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(original.isConnected).toBe(false);
        expect(document.querySelectorAll('.quantum-wave-canvas')).toHaveLength(1);
        expect(document.querySelectorAll('.quantum-background-canvas')).toHaveLength(1);
        expect(local.resize).toHaveBeenCalled();
        frames.pop()(140);
        expect(local.render).toHaveBeenCalledWith(expect.objectContaining({ now: 140 }));
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp' }));
        expect(document.querySelector('.quantum-widget').getAttribute('data-ny')).toBe('1');
    });

    it('acknowledges initialization and finished draws, without granting extra frames on resize', () => {
        const renderer = { render: jest.fn(), resize: jest.fn() };
        const createQuantumRenderer = jest.fn(() => renderer);
        jest.doMock('@js/ambient/quantum_renderer.js', () => ({ createQuantumRenderer }));
        jest.doMock('@js/vendor/three.module.js', () => ({}));
        const reply = jest.spyOn(window, 'postMessage').mockImplementation(() => {});
        const original = window.onmessage;
        try {
            require('@js/ambient/quantum_worker.js');
            const init = { wave: {}, background: {}, pixelRatio: 2 };
            const size = { width: 100, height: 200 };
            const frame = { now: 42, delta: 16, state: { nx: 2, ny: 3, x: 0, y: 1 } };
            for (const data of [init, { size }, frame]) {
                window.onmessage(new window.MessageEvent('message', { data }));
            }
            expect(createQuantumRenderer).toHaveBeenCalledWith(expect.anything(), init);
            expect(renderer.resize).toHaveBeenCalledWith(size);
            expect(renderer.render).toHaveBeenCalledWith(frame);
            expect(reply).toHaveBeenCalledTimes(2);
        } finally {
            window.onmessage = original;
        }
    });
});
