// js/ambient/quantum_shader.js
// Immersive monochrome quantum harmonic oscillator playground.

const MAX_N = 8;
const POINTER_SMOOTHING = 0.08;

function createParticles() {
    const particleCount = 1400;
    const positions = new Float32Array(particleCount * 3);
    const sizes = new Float32Array(particleCount);
    for (let i = 0; i < particleCount; i += 1) {
        const angle = Math.random() * Math.PI * 2;
        const radius = 3.5 + Math.random() * 12.0;
        const height = -6 + Math.random() * 12;
        positions[i * 3 + 0] = Math.cos(angle) * radius;
        positions[i * 3 + 1] = height;
        positions[i * 3 + 2] = Math.sin(angle) * radius;
        sizes[i] = 0.04 + Math.random() * 0.16;
    }
    return { positions, sizes };
}

function createContainer() {
    const wrap = document.createElement('div');
    wrap.className = 'quantum-widget';
    document.body.appendChild(wrap);
    return wrap;
}

function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
}

function initControls(container, surface, state, onStateChange) {
    const onKeyDown = (event) => {
        const target = /** @type {HTMLElement | null} */ (event.target);
        const tag = target?.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA' || target?.isContentEditable) {
            return;
        }

        let handled = true;
        const step = event.shiftKey ? 2 : 1;
        if (event.key === 'ArrowUp') {
            state.ny = clamp(state.ny + step, 0, MAX_N);
        } else if (event.key === 'ArrowDown') {
            state.ny = clamp(state.ny - step, 0, MAX_N);
        } else if (event.key === 'ArrowRight') {
            state.nx = clamp(state.nx + step, 0, MAX_N);
        } else if (event.key === 'ArrowLeft') {
            state.nx = clamp(state.nx - step, 0, MAX_N);
        } else {
            handled = false;
        }

        if (handled) {
            event.preventDefault();
            onStateChange();
        }
    };
    document.addEventListener('keydown', onKeyDown);

    let pointerActive = false;
    let pointerId = null;
    let start = { x: 0, y: 0, nx: state.nx, ny: state.ny };

    const updatePointerUniform = (x, y) => {
        const rect = surface.getBoundingClientRect();
        const px = clamp((x - rect.left) / rect.width, 0, 1);
        const py = clamp((y - rect.top) / rect.height, 0, 1);
        state.x = px;
        state.y = 1 - py;
    };

    const onPointerDown = (event) => {
        pointerActive = true;
        pointerId = event.pointerId;
        start = {
            x: event.clientX,
            y: event.clientY,
            nx: state.nx,
            ny: state.ny,
        };
        if (typeof surface.setPointerCapture === 'function') {
            try {
                surface.setPointerCapture(pointerId);
            } catch (error) {
                // eslint-disable-next-line no-console
                console.warn('Quantum shader WebGL failed:', error);
                // Ignore pointer capture failures on platforms that disallow it.
            }
        }
        updatePointerUniform(event.clientX, event.clientY);
        container.classList.add('is-dragging');
    };

    let pointerMoveRafId = null;
    let pendingPointerMoveEvent = null;

    const processPointerMove = () => {
        pointerMoveRafId = null;
        const event = pendingPointerMoveEvent;
        if (!pointerActive) {
            updatePointerUniform(event.clientX, event.clientY);
            return;
        }
        if (pointerId !== event.pointerId) {
            return;
        }

        const deltaX = (event.clientX - start.x) / 60;
        const deltaY = (event.clientY - start.y) / 60;
        const newNx = clamp(Math.round(start.nx + deltaX), 0, MAX_N);
        const newNy = clamp(Math.round(start.ny - deltaY), 0, MAX_N);

        if (newNx !== state.nx || newNy !== state.ny) {
            state.nx = newNx;
            state.ny = newNy;
            onStateChange();
        }

        updatePointerUniform(event.clientX, event.clientY);
    };

    const onPointerMove = (event) => {
        pendingPointerMoveEvent = event;
        if (!pointerMoveRafId) {
            pointerMoveRafId = requestAnimationFrame(processPointerMove);
        }
    };

    const releasePointer = (event) => {
        if (pointerId !== event.pointerId) {
            return;
        }
        pointerActive = false;
        pointerId = null;
        try {
            if (
                typeof surface.releasePointerCapture === 'function' &&
                (typeof surface.hasPointerCapture !== 'function' ||
                    surface.hasPointerCapture(event.pointerId))
            ) {
                surface.releasePointerCapture(event.pointerId);
            }
        } catch (error) {
            // eslint-disable-next-line no-console
            console.warn('Quantum shader WebGL failed:', error);
            // Ignore errors from releasePointerCapture on browsers without support.
        }
        container.classList.remove('is-dragging');
    };

    surface.addEventListener('pointerdown', onPointerDown);
    surface.addEventListener('pointermove', onPointerMove);
    surface.addEventListener('pointerup', releasePointer);
    surface.addEventListener('pointercancel', releasePointer);
    surface.addEventListener('pointerleave', () => {
        if (!pointerActive) {
            state.x = 0.5;
            state.y = 0.5;
        }
    });
    surface.addEventListener('contextmenu', (event) => event.preventDefault());

    const onBlur = () => {
        pointerActive = false;
        container.classList.remove('is-dragging');
        state.x = 0.5;
        state.y = 0.5;
    };
    window.addEventListener('blur', onBlur, { passive: true });
    return () => {
        document.removeEventListener('keydown', onKeyDown);
        window.removeEventListener('blur', onBlur);
        if (pointerMoveRafId !== null) {
            window.cancelAnimationFrame(pointerMoveRafId);
        }
    };
}

function hideQuantumWidget(container) {
    container.classList.add('is-offline');
    container.hidden = true;
    container.replaceChildren();
    container.remove();
    document.querySelectorAll('.quantum-background-canvas').forEach((el) => el.remove());
}

function surface(parent, name) {
    const canvas = document.createElement('canvas');
    canvas.className = name;
    canvas.setAttribute('aria-hidden', 'true');
    parent.appendChild(canvas);
    return canvas;
}

function measure(container) {
    const { width, height } = container.getBoundingClientRect();
    return { width: window.innerWidth, height: window.innerHeight, rect: { width, height } };
}

function init() {
    const container = createContainer();
    const state = {
        nx: 1,
        ny: 0,
        x: 0.5,
        y: 0.5,
        pointerX: 0.5,
        pointerY: 0.5,
        rotationY: 0,
        rotationZ: 0,
    };
    const particles = createParticles();
    const syncStateMeta = () => {
        const energy = state.nx + state.ny + 1;
        container.dataset.nx = String(state.nx);
        container.dataset.ny = String(state.ny);
        container.dataset.energy = String(energy);
        const glow = 0.35 + Math.min(energy, 10) * 0.045;
        container.style.setProperty('--quantum-glow', glow.toFixed(3));
    };
    let frameId;
    let lastTime;
    let target;
    let resizeObserver;
    let releaseControls;
    let worker;

    const resize = () => {
        if (worker && window.innerWidth <= 768) {
            recover();
        } else {
            target?.resize(measure(container));
        }
    };
    const render = (now) => {
        const delta = Math.min(Math.max(now - lastTime, 0), 100);
        lastTime = now;
        if (document.hidden) {
            frameId = requestAnimationFrame(render);
            return;
        }
        const alpha = 1 - Math.exp(-POINTER_SMOOTHING * delta * 0.06);
        state.pointerX += (state.x - state.pointerX) * alpha;
        state.pointerY += (state.y - state.pointerY) * alpha;
        state.rotationY += delta * 0.00022;
        state.rotationZ += delta * 0.00011;
        target.render({ now, state });
    };

    function start(renderer) {
        if (lastTime === undefined) {
            lastTime = window.performance.now();
            releaseControls = initControls(container, container, state, syncStateMeta);
            if (typeof window.ResizeObserver === 'function') {
                resizeObserver = new window.ResizeObserver(resize);
                resizeObserver.observe(container);
            }
            window.addEventListener('resize', resize, { passive: true });
        }
        target = renderer;
        syncStateMeta();
        frameId = requestAnimationFrame(render);
        resize();
    }

    const pixelRatio = Math.min(window.devicePixelRatio, 2);
    let wave = surface(container, 'quantum-wave-canvas');
    let background = surface(document.body, 'quantum-background-canvas');

    async function fallback(transferred = false) {
        try {
            const [THREE, { createQuantumRenderer }] = await Promise.all([
                import('../vendor/three.module.js'),
                import('./quantum_renderer.js'),
            ]);
            if (transferred) {
                // A transferred canvas cannot acquire a local context.
                wave.remove();
                background.remove();
                wave = surface(container, 'quantum-wave-canvas');
                background = surface(document.body, 'quantum-background-canvas');
            }
            const local = createQuantumRenderer(THREE, { wave, background, pixelRatio, particles });
            start({
                resize: local.resize,
                render(frame) {
                    local.render(frame);
                    frameId = requestAnimationFrame(render);
                },
            });
        } catch (error) {
            // eslint-disable-next-line no-console
            console.warn('[quantum-shader] failed to render; hiding widget', error);
            releaseControls?.();
            resizeObserver?.disconnect();
            window.removeEventListener('resize', resize);
            hideQuantumWidget(container);
        }
    }

    // The mobile wave spans 220vw with a drop shadow. Transferred canvases
    // can sample fractional CSS pixels differently on that surface.
    if (window.innerWidth <= 768 || !window.Worker || !wave.transferControlToOffscreen) {
        void fallback();
        return;
    }
    const recover = () => {
        if (worker) {
            worker.onmessage = null;
            worker.onerror = null;
            worker.terminate();
            worker = null;
        }
        target = null;
        window.cancelAnimationFrame(frameId);
        void fallback(true);
    };
    try {
        worker = new window.Worker(new URL('./js/ambient/quantum_worker.js', document.baseURI), {
            type: 'module',
        });
        worker.onerror = (event) => {
            event.preventDefault();
            recover();
        };
        worker.onmessage = () => {
            // Only request a new frame once both draws have been submitted.
            if (target) {
                frameId = requestAnimationFrame(render);
                return;
            }
            start({
                resize: (size) => worker.postMessage({ size }),
                render: (frame) => worker.postMessage(frame),
            });
        };
        const front = wave.transferControlToOffscreen();
        const back = background.transferControlToOffscreen();
        worker.postMessage({ wave: front, background: back, pixelRatio, particles }, [front, back]);
    } catch {
        recover();
    }
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
} else {
    init();
}
