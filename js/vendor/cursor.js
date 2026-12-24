// @ts-nocheck -- vendored third-party bundle; out of scope for checkJs.

const isTouchDevice =
    typeof window !== 'undefined' &&
    ('ontouchstart' in window || matchMedia('(hover: none)').matches);

const lerp = (start, end, alpha) => start + (end - start) * alpha;

const htmlElement = typeof document !== 'undefined' ? document.documentElement : null;
let forceHideRefCount = 0;
const FORCE_HIDE_CLASS = 'force-hide-cursor';
const CURSOR_POSITION_STORAGE_KEY = 'customCursorLastPosition';

const getSessionStorage = () => {
    if (typeof window === 'undefined') return null;
    try {
        return window.sessionStorage;
    } catch (e) {
        // eslint-disable-next-line no-console
        console.warn('Failed to access sessionStorage:', e);
        return null;
    }
};

const readStoredCursorPosition = () => {
    const storage = getSessionStorage();
    if (!storage) return null;
    try {
        const raw = storage.getItem(CURSOR_POSITION_STORAGE_KEY);
        if (!raw) return null;
        const parsed = JSON.parse(raw);
        if (typeof parsed?.x === 'number' && typeof parsed?.y === 'number') {
            return parsed;
        }
    } catch (e) {
        // eslint-disable-next-line no-console
        console.warn('Failed to parse cursor position from sessionStorage:', e);
    }
    return null;
};

const persistCursorPosition = (x, y) => {
    const storage = getSessionStorage();
    if (!storage) return;
    try {
        storage.setItem(
            CURSOR_POSITION_STORAGE_KEY,
            JSON.stringify({
                x,
                y,
            })
        );
    } catch (e) {
        // eslint-disable-next-line no-console
        console.warn('Failed to write cursor position to sessionStorage:', e);
    }
};

// cursor.css covers descendants, including dynamically rendered cells and charts.
const applyForceHideCursor = () => {
    if (++forceHideRefCount === 1) htmlElement.classList.add(FORCE_HIDE_CLASS);
};

const releaseForceHideCursor = () => {
    if (forceHideRefCount && --forceHideRefCount === 0) htmlElement.classList.remove(FORCE_HIDE_CLASS);
};

// ---------------------------------------------------------------------------
// Custom cursor
// ---------------------------------------------------------------------------

export class CustomCursor {
    constructor({
        root = document.body,
        hoverTargets = 'a, button, .nav-link, .fa, i, .container a, .container i, *[class*="nav"], *[class*="back"], *[role="button"], .back-button, .nav-back, .back',
        className = 'custom-cursor',
        hoverClass = 'is-hovered',
        followEase = 0.4,
        fadeEase = 0.1,
        hoverScale = 3,
    } = {}) {
        this.disabled = isTouchDevice;
        if (this.disabled) {
            return;
        }

        this.root = root;
        this.hoverTargets = hoverTargets;
        this.hoverClass = hoverClass;
        this.followEase = followEase;
        this.fadeEase = fadeEase;
        this.hoverScale = hoverScale;

        this.element = document.createElement('div');
        this.element.className = `${className} ${className}--wrapper`;
        this.element.style.position = 'fixed';
        this.element.style.pointerEvents = 'none';
        this.element.style.top = '0';
        this.element.style.left = '0';
        this.element.style.transform = 'translate(-50%, -50%)';

        this.core = document.createElement('div');
        this.core.className = `${className}__core`;
        this.core.style.transformOrigin = '50% 50%';
        this.element.appendChild(this.core);

        const storedPosition = readStoredCursorPosition();
        const initialX = storedPosition?.x ?? window.innerWidth / 2;
        const initialY = storedPosition?.y ?? window.innerHeight / 2;
        this.coords = {
            x: { current: initialX, value: initialX },
            y: { current: initialY, value: initialY },
            opacity: { current: 1, value: 1 },
            scale: { current: 1, value: 1 },
        };
        this.lastFrameTime = null;

        root.appendChild(this.element);
        applyForceHideCursor();

        this.onMouseMove = this.onMouseMove.bind(this);
        this.onMouseOut = this.onMouseOut.bind(this);
        this.onMouseEnter = this.onMouseEnter.bind(this);
        this.onMouseLeave = this.onMouseLeave.bind(this);
        this.loop = this.loop.bind(this);
        this.persistPosition = this.persistPosition.bind(this);
        if (typeof window !== 'undefined') {
            window.addEventListener('pagehide', this.persistPosition);
            window.addEventListener('beforeunload', this.persistPosition);
        }

        window.addEventListener('pointermove', this.onMouseMove, { passive: true, capture: true });
        window.addEventListener('mouseout', this.onMouseOut);
        this.attachHoverTargets();

        if (this.followEase === 1) {
            this.place(initialX, initialY);
        } else {
            this.rafId = requestAnimationFrame(this.loop);
        }
    }

    attachHoverTargets() {
        if (this.disabled) return;
        const nodes = this.root.querySelectorAll(this.hoverTargets);
        nodes.forEach((node) => {
            node.addEventListener('mouseenter', this.onMouseEnter);
            node.addEventListener('mouseleave', this.onMouseLeave);
            node.addEventListener('click', this.onMouseLeave);
        });
    }

    place(x, y) {
        this.coords.x.value = x;
        this.coords.y.value = y;
        this.element.style.transform = `translate3d(${x}px, ${y}px, 0) translate(-50%, -50%)`;
    }

    onMouseMove(event) {
        if (this.followEase === 1) {
            this.place(event.clientX, event.clientY);
            if (!this.coords.opacity.current) {
                this.element.style.transition = '';
                this.element.style.opacity = '1';
            }
        }
        this.coords.x.current = event.clientX;
        this.coords.y.current = event.clientY;
        this.coords.opacity.current = 1;
    }

    onMouseOut(event) {
        if (event.relatedTarget === null) {
            this.coords.opacity.current = 0;
            if (this.followEase === 1) {
                this.element.style.transition = 'opacity 350ms ease-out';
                this.element.style.opacity = '0';
            }
        }
    }

    onMouseEnter() {
        this.core.classList.add(this.hoverClass);
    }

    onMouseLeave() {
        this.core.classList.remove(this.hoverClass);
    }

    loop(timestamp) {
        // Frame-rate independent easing: a fixed per-frame lerp alpha makes the
        // chase speed proportional to fps, so any jank (e.g. repaint-heavy
        // pages at high browser zoom) makes the cursor crawl. Scale the alpha
        // by elapsed time instead.
        const now = typeof timestamp === 'number' ? timestamp : performance.now();
        const dt = this.lastFrameTime === null ? 1000 / 60 : Math.max(now - this.lastFrameTime, 0);
        this.lastFrameTime = now;
        const frameScale = dt / (1000 / 60);
        const followAlpha = 1 - Math.pow(1 - this.followEase, frameScale);
        const fadeAlpha = 1 - Math.pow(1 - this.fadeEase, frameScale);

        this.coords.opacity.value = lerp(
            this.coords.opacity.value,
            this.coords.opacity.current,
            fadeAlpha
        );
        this.coords.x.value = lerp(this.coords.x.value, this.coords.x.current, followAlpha);
        this.coords.y.value = lerp(this.coords.y.value, this.coords.y.current, followAlpha);

        this.element.style.transform = `translate3d(${this.coords.x.value}px, ${this.coords.y.value}px, 0)`;
        this.element.style.opacity = this.coords.opacity.value;

        this.rafId = requestAnimationFrame(this.loop);
    }

    persistPosition() {
        persistCursorPosition(this.coords.x.current, this.coords.y.current);
    }

    destroy() {
        if (this.disabled || !this.element) return;
        if (this.rafId != null) cancelAnimationFrame(this.rafId);
        this.persistPosition();
        if (typeof window !== 'undefined') {
            window.removeEventListener('pagehide', this.persistPosition);
            window.removeEventListener('beforeunload', this.persistPosition);
        }
        window.removeEventListener('pointermove', this.onMouseMove, true);
        window.removeEventListener('mouseout', this.onMouseOut);

        this.root.querySelectorAll(this.hoverTargets).forEach((node) => {
            node.removeEventListener('mouseenter', this.onMouseEnter);
            node.removeEventListener('mouseleave', this.onMouseLeave);
            node.removeEventListener('click', this.onMouseLeave);
        });
        this.element.remove();
        releaseForceHideCursor();
    }
}

/**
 * Helper to instantiate just the cursor enhancement.
 */
export function initCursor({ cursor } = {}) {
    const cursorInstance = isTouchDevice ? null : new CustomCursor(cursor);
    return { cursor: cursorInstance };
}
