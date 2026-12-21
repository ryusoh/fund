import { requireScript } from '@tests/helpers/requireScript.js';

describe('quantum_shader coverage', () => {
    let originalConsoleError;
    let originalConsoleWarn;
    let originalCreateElement;

    beforeEach(() => {
        document.body.innerHTML = '';
        originalConsoleError = console.error;
        console.error = jest.fn();
        originalConsoleWarn = console.warn;
        console.warn = jest.fn();

        // Mock RAF
        jest.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
            setTimeout(() => cb(performance.now()), 0);
            return 1;
        });

        // Mock ResizeObserver
        window.ResizeObserver = class {
            observe() {}
            unobserve() {}
            disconnect() {}
        };

        originalCreateElement = document.createElement.bind(document);

        jest.spyOn(document, 'createElement').mockImplementation((tagName) => {
            const el = originalCreateElement(tagName);
            if (tagName === 'canvas') {
                el.width = 100;
                el.height = 100;
                el.getContext = () => ({
                    createImageData: () => ({
                        data: new Uint8ClampedArray(40000),
                    }),
                    putImageData: jest.fn(),
                    fillRect: jest.fn(),
                    clearRect: jest.fn(),
                    fill: jest.fn(),
                    beginPath: jest.fn(),
                });
            }
            return el;
        });
    });

    afterEach(() => {
        console.error = originalConsoleError;
        console.warn = originalConsoleWarn;
        jest.resetModules();
        jest.restoreAllMocks();
    });

    it('hides quantum widget without three.js', async () => {
        jest.mock(
            '../../../js/vendor/three.module.js',
            () => {
                throw new Error('three module not found');
            },
            { virtual: true }
        );

        requireScript('@js/ambient/quantum_shader.js');
        document.dispatchEvent(new Event('DOMContentLoaded'));

        await new Promise((resolve) => setTimeout(resolve, 0));

        expect(document.querySelector('.quantum-widget')).toBeNull();
        expect(document.querySelector('.quantum-offline')).toBeNull();
        expect(document.querySelector('.quantum-background-canvas')).toBeNull();
    });

    it('hides quantum widget when WebGL context creation fails', async () => {
        jest.mock(
            '../../../js/vendor/three.module.js',
            () => ({
                WebGLRenderer: class {
                    constructor() {
                        throw new Error('Error creating WebGL context.');
                    }
                },
                Vector2: class {
                    constructor(x, y) {
                        this.x = x;
                        this.y = y;
                    }
                },
            }),
            { virtual: true }
        );

        requireScript('@js/ambient/quantum_shader.js');
        document.dispatchEvent(new Event('DOMContentLoaded'));

        await new Promise((resolve) => setTimeout(resolve, 0));

        expect(document.querySelector('.quantum-widget')).toBeNull();
        expect(document.querySelector('.quantum-background-canvas')).toBeNull();
    });

    it('initializes normal rendering path if three.js loads', async () => {
        // Mock three.js
        const mockVector2 = class {
            constructor(x, y) {
                this.x = x;
                this.y = y;
            }
            set(x, y) {
                this.x = x;
                this.y = y;
            }
            copy(v) {
                this.x = v.x;
                this.y = v.y;
            }
            lerp(v, alpha) {
                this.x += (v.x - this.x) * alpha;
                this.y += (v.y - this.y) * alpha;
            }
        };

        const mockColor = class {
            constructor() {}
            setHex() {}
        };

        const mockThree = {
            WebGLRenderer: class {
                constructor() {
                    this.domElement = document.createElement('canvas');
                }
                setSize() {}
                setPixelRatio() {}
                setClearColor() {}
                render() {}
            },
            Scene: class {
                constructor() {
                    this.background = null;
                }
                add() {}
            },
            PerspectiveCamera: class {
                constructor() {
                    this.position = Object.assign(new mockVector2(0, 0), { z: 0 });
                }
                lookAt() {}
                updateProjectionMatrix() {}
            },
            Color: mockColor,
            Vector2: mockVector2,
            Vector3: class {
                constructor(x, y, z) {
                    this.x = x;
                    this.y = y;
                    this.z = z;
                }
            },
            BufferGeometry: class {
                constructor() {}
                setAttribute() {}
            },
            BufferAttribute: class {
                constructor() {}
            },
            PlaneGeometry: class {
                constructor() {}
            },
            RingGeometry: class {
                constructor() {}
            },
            ShaderMaterial: class {
                constructor(opts) {
                    this.uniforms = opts.uniforms;
                }
            },
            Mesh: class {
                constructor() {
                    this.rotation = { x: 0, y: 0, z: 0 };
                    this.position = { x: 0, y: 0, z: 0 };
                }
            },
            Points: class {
                constructor() {
                    this.rotation = { x: 0, y: 0, z: 0 };
                    this.position = { x: 0, y: 0, z: 0 };
                }
            },
            Group: class {
                constructor() {
                    this.rotation = { x: 0, y: 0, z: 0 };
                    this.position = { x: 0, y: 0, z: 0 };
                }
                add() {}
            },
            DoubleSide: 2,
            AdditiveBlending: 2,
        };

        jest.mock('../../../js/vendor/three.module.js', () => mockThree, { virtual: true });

        // Try 'loading' path too
        Object.defineProperty(document, 'readyState', {
            get() {
                return 'loading';
            },
            configurable: true,
        });

        // Trigger the script
        requireScript('@js/ambient/quantum_shader.js');
        document.dispatchEvent(new Event('DOMContentLoaded'));

        // Wait for next tick so promises resolve
        await new Promise((resolve) => setTimeout(resolve, 50));

        const container = document.querySelector('.quantum-widget');
        expect(container).not.toBeNull();

        // Trigger pointer move
        let event = /** @type {any} */ (
            new MouseEvent('pointermove', { clientX: 50, clientY: 50 })
        );
        container.dispatchEvent(event);
        await new Promise((resolve) => requestAnimationFrame(resolve));

        // Trigger pointer down
        event = /** @type {any} */ (new MouseEvent('pointerdown', { clientX: 50, clientY: 50 }));
        event.pointerId = 1;
        container.setPointerCapture = jest.fn();
        container.dispatchEvent(event);

        // Error path for pointer capture
        event = /** @type {any} */ (new MouseEvent('pointerdown', { clientX: 50, clientY: 50 }));
        event.pointerId = 2;
        container.setPointerCapture = jest.fn(() => {
            throw new Error('Capture error');
        });
        container.dispatchEvent(event);

        // Trigger pointer move after down
        event = /** @type {any} */ (new MouseEvent('pointermove', { clientX: 100, clientY: 100 }));
        event.pointerId = 2;
        container.dispatchEvent(event);
        await new Promise((resolve) => requestAnimationFrame(resolve));

        // Different pointer ID
        event = /** @type {any} */ (new MouseEvent('pointermove', { clientX: 100, clientY: 100 }));
        event.pointerId = 1;
        container.dispatchEvent(event);
        await new Promise((resolve) => requestAnimationFrame(resolve));

        // Trigger pointer up
        event = /** @type {any} */ (new MouseEvent('pointerup'));
        event.pointerId = 2;
        container.releasePointerCapture = jest.fn();
        container.hasPointerCapture = jest.fn(() => true);
        container.dispatchEvent(event);

        // pointerup with missing pointerId
        event = /** @type {any} */ (new MouseEvent('pointerup'));
        event.pointerId = 1;
        container.dispatchEvent(event);

        // Error path for pointer release
        event = /** @type {any} */ (new MouseEvent('pointerup'));
        event.pointerId = 2;
        // manually set the pointer back to active
        const downEvent = /** @type {any} */ (
            new MouseEvent('pointerdown', { clientX: 50, clientY: 50 })
        );
        downEvent.pointerId = 2;
        container.setPointerCapture = jest.fn();
        container.dispatchEvent(downEvent);

        container.releasePointerCapture = jest.fn(() => {
            throw new Error('Release error');
        });
        container.dispatchEvent(event);

        // Trigger pointer cancel
        event = /** @type {any} */ (new MouseEvent('pointercancel'));
        event.pointerId = 2;
        container.dispatchEvent(event);

        // Trigger pointer leave
        event = /** @type {any} */ (new MouseEvent('pointerleave'));
        container.dispatchEvent(event);

        // set pointerActive
        const dEvent = /** @type {any} */ (
            new MouseEvent('pointerdown', { clientX: 50, clientY: 50 })
        );
        dEvent.pointerId = 2;
        container.dispatchEvent(dEvent);
        container.dispatchEvent(event); // pointerleave while active

        // context menu
        container.dispatchEvent(new Event('contextmenu'));

        // blur
        window.dispatchEvent(new Event('blur'));

        // Trigger resize
        window.dispatchEvent(new Event('resize'));

        // trigger arrow keys
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp' }));
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', shiftKey: true }));
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft' }));
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', shiftKey: true }));
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Space' })); // unhandled

        // test ignoring keys when active element is contenteditable
        // create a fake target that returns true for isContentEditable
        const mockEvent = new KeyboardEvent('keydown', { key: 'ArrowUp' });
        const mockTarget = document.createElement('div');
        Object.defineProperty(mockTarget, 'isContentEditable', { value: true, enumerable: true });
        Object.defineProperty(mockEvent, 'target', { value: mockTarget, enumerable: true });
        document.dispatchEvent(mockEvent);

        // Ignore inputs
        const input = document.createElement('input');
        document.body.appendChild(input);
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp' }));

        const ta = document.createElement('textarea');
        document.body.appendChild(ta);
        ta.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp' }));
    });

    it('pauses rendering when hidden and recovers from WebGL context loss', async () => {
        const renderSpies = [];
        const setSizeSpies = [];
        let lostState = false;

        const mockVector2 = class {
            constructor(x, y) {
                this.x = x;
                this.y = y;
            }
            set(x, y) {
                this.x = x;
                this.y = y;
            }
            copy(v) {
                this.x = v.x;
                this.y = v.y;
            }
            lerp(v, alpha) {
                this.x += (v.x - this.x) * alpha;
                this.y += (v.y - this.y) * alpha;
            }
        };

        const mockThree = {
            WebGLRenderer: class {
                constructor() {
                    this.domElement = document.createElement('canvas');
                    this.renderSpy = jest.fn();
                    this.setSizeSpy = jest.fn();
                    renderSpies.push(this.renderSpy);
                    setSizeSpies.push(this.setSizeSpy);
                }
                getContext() {
                    return { isContextLost: () => lostState };
                }
                setSize(...args) {
                    this.setSizeSpy(...args);
                }
                setPixelRatio() {}
                setClearColor() {}
                render(...args) {
                    this.renderSpy(...args);
                }
            },
            Scene: class {
                constructor() {
                    this.background = null;
                }
                add() {}
            },
            PerspectiveCamera: class {
                constructor() {
                    this.position = Object.assign(new mockVector2(0, 0), { z: 0 });
                }
                lookAt() {}
                updateProjectionMatrix() {}
            },
            Color: class {
                setHex() {}
            },
            Vector2: mockVector2,
            Vector3: class {
                constructor(x, y, z) {
                    this.x = x;
                    this.y = y;
                    this.z = z;
                }
            },
            BufferGeometry: class {
                setAttribute() {}
            },
            BufferAttribute: class {},
            PlaneGeometry: class {},
            RingGeometry: class {},
            ShaderMaterial: class {
                constructor(opts) {
                    this.uniforms = opts.uniforms;
                }
            },
            Mesh: class {
                constructor() {
                    this.rotation = { x: 0, y: 0, z: 0 };
                    this.position = { x: 0, y: 0, z: 0 };
                }
            },
            Points: class {
                constructor() {
                    this.rotation = { x: 0, y: 0, z: 0 };
                    this.position = { x: 0, y: 0, z: 0 };
                }
            },
            Group: class {
                constructor() {
                    this.rotation = { x: 0, y: 0, z: 0 };
                    this.position = { x: 0, y: 0, z: 0 };
                }
                add() {}
            },
            DoubleSide: 2,
            AdditiveBlending: 2,
        };

        jest.mock('../../../js/vendor/three.module.js', () => mockThree, { virtual: true });
        Object.defineProperty(document, 'readyState', {
            get() {
                return 'complete';
            },
            configurable: true,
        });

        let hidden = true;
        Object.defineProperty(document, 'hidden', {
            get() {
                return hidden;
            },
            configurable: true,
        });

        requireScript('@js/ambient/quantum_shader.js');
        await new Promise((resolve) => setTimeout(resolve, 30));

        expect(renderSpies[0]).not.toHaveBeenCalled();
        expect(renderSpies[1]).not.toHaveBeenCalled();

        hidden = false;
        await new Promise((resolve) => setTimeout(resolve, 30));
        expect(renderSpies[0]).toHaveBeenCalled();
        expect(renderSpies[1]).toHaveBeenCalled();

        const waveCanvas = document.querySelector('.quantum-wave-canvas');
        const bgCanvas = document.querySelector('.quantum-background-canvas');

        const waveLost = new Event('webglcontextlost', { cancelable: true });
        const bgLost = new Event('webglcontextlost', { cancelable: true });
        lostState = true;
        waveCanvas.dispatchEvent(waveLost);
        bgCanvas.dispatchEvent(bgLost);
        expect(waveLost.defaultPrevented).toBe(true);
        expect(bgLost.defaultPrevented).toBe(true);

        renderSpies[0].mockClear();
        renderSpies[1].mockClear();
        setSizeSpies[0].mockClear();
        setSizeSpies[1].mockClear();
        window.dispatchEvent(new Event('resize'));
        await new Promise((resolve) => setTimeout(resolve, 30));
        expect(renderSpies[0]).not.toHaveBeenCalled();
        expect(renderSpies[1]).not.toHaveBeenCalled();
        expect(setSizeSpies[0]).not.toHaveBeenCalled();
        expect(setSizeSpies[1]).not.toHaveBeenCalled();

        lostState = false;
        waveCanvas.dispatchEvent(new Event('webglcontextrestored'));
        bgCanvas.dispatchEvent(new Event('webglcontextrestored'));
        await new Promise((resolve) => setTimeout(resolve, 30));
        expect(setSizeSpies[0]).toHaveBeenCalled();
        expect(setSizeSpies[1]).toHaveBeenCalled();
        expect(renderSpies[0]).toHaveBeenCalled();
        expect(renderSpies[1]).toHaveBeenCalled();

        Object.defineProperty(document, 'hidden', {
            get() {
                return false;
            },
            configurable: true,
        });
    });

    it('covers the else branch for document.readyState', () => {
        Object.defineProperty(document, 'readyState', {
            get() {
                return 'complete';
            },
            configurable: true,
        });

        // Need a clean slate for the module execution
        jest.resetModules();
        jest.mock(
            '../../../js/vendor/three.module.js',
            () => {
                throw new Error('three module not found');
            },
            { virtual: true }
        );
        requireScript('@js/ambient/quantum_shader.js');
    });
});
