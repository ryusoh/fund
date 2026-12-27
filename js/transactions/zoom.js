/**
 * Zoom module for terminal - handles expanding/collapsing terminal to take over chart area.
 * Uses the Web Animations API with a per-frame RAF sync for the glass refraction canvas.
 */
import { isZoomed, setZoomed } from './state.js';

const ANIMATION_DURATION_MS = 350;
const FADE_DURATION_MS = Math.round(ANIMATION_DURATION_MS * 0.8);
const FADE_IN_DELAY_MS = Math.round(ANIMATION_DURATION_MS * 0.3);
const EASING = 'cubic-bezier(0.45, 0, 0.55, 1)';
let animating = false;

/**
 * Starts a Web Animation on an element with graceful style fallback when WAAPI is unavailable.
 * @param {Element} el
 * @param {Keyframe[]} keyframes
 * @param {KeyframeAnimationOptions} options
 * @returns {{ finished: Promise<void>, cancel: () => void }}
 */
function runElementAnimation(el, keyframes, options) {
    if (typeof el.animate === 'function') {
        const anim = el.animate(keyframes, { ...options, fill: 'forwards' });
        const finished = Promise.resolve(anim.finished).then(
            () => undefined,
            () => undefined
        );
        return {
            finished,
            cancel: () => anim.cancel?.(),
        };
    }
    const finalFrame = keyframes[keyframes.length - 1] || {};
    const htmlEl = /** @type {HTMLElement} */ (el);
    if (htmlEl.style) {
        if (finalFrame.height !== undefined) {
            htmlEl.style.height = String(finalFrame.height);
        }
        if (finalFrame.opacity !== undefined) {
            htmlEl.style.opacity = String(finalFrame.opacity);
        }
        if (finalFrame.transform !== undefined) {
            htmlEl.style.transform = String(finalFrame.transform);
        }
    }
    return { finished: Promise.resolve(), cancel: () => {} };
}

/**
 * Runs animations while syncing the terminal glass canvas on every animation frame.
 * @param {Element & { glassEffect?: { pauseResize?: () => void, syncResize?: () => void, resumeResize?: () => void } }} terminal
 * @param {Array<{ finished: Promise<void>, cancel: () => void }>} animations
 * @returns {Promise<void>}
 */
async function runWithGlassSync(terminal, animations) {
    let active = true;
    let rafId = 0;

    const tick = () => {
        if (!active) {
            return;
        }
        terminal.glassEffect?.syncResize?.();
        if (typeof requestAnimationFrame === 'function') {
            rafId = requestAnimationFrame(tick);
        }
    };

    terminal.glassEffect?.pauseResize?.();
    if (typeof requestAnimationFrame === 'function') {
        rafId = requestAnimationFrame(tick);
    }

    try {
        await Promise.all(animations.map((a) => a.finished));
    } finally {
        active = false;
        if (rafId && typeof cancelAnimationFrame === 'function') {
            cancelAnimationFrame(rafId);
        }
        terminal.glassEffect?.resumeResize?.();
    }
}

/**
 * Gets the elements needed for zoom transitions.
 * @returns {{terminal: HTMLElement, chart: HTMLElement | null, terminalOutput: HTMLElement} | null}
 */
function getZoomElements() {
    const terminal = document.getElementById('terminal');
    const chart = document.getElementById('runningAmountSection');
    const terminalOutput = document.getElementById('terminalOutput');

    if (!terminal || !terminalOutput) {
        return null;
    }

    return { terminal, chart, terminalOutput };
}

/**
 * Calculates the target height for the terminal-output when zoomed.
 * Prioritizes expanding to the bottom of the chart if visible, then the table if visible,
 * otherwise defaults to a calculated height based on typical layout.
 * @param {Element} terminal - The terminal element
 * @param {Element} chart - The chart element
 * @param {Element} terminalOutput - The terminal output element
 * @returns {number} The target height for terminal-output in pixels
 */
function calculateZoomedOutputHeight(terminal, chart, terminalOutput) {
    const terminalRect = terminal.getBoundingClientRect();
    const terminalOutputRect = terminalOutput.getBoundingClientRect();
    const table = document.querySelector('.table-responsive-container');

    let targetBottom;

    const analysisSection = document.getElementById('analysisSection');
    if (chart && !chart.classList.contains('is-hidden')) {
        // Method 1: Expand to chart bottom (primary goal)
        targetBottom = chart.getBoundingClientRect().bottom;
    } else if (analysisSection && !analysisSection.classList.contains('is-hidden')) {
        targetBottom = analysisSection.getBoundingClientRect().bottom;
    } else if (table && !table.classList.contains('is-hidden')) {
        // Method 2: Expand to table bottom if chart is hidden
        targetBottom = table.getBoundingClientRect().bottom;
    } else {
        // Method 3: Default expansion (approximate chart height ~400px + gap)
        // If neither chart nor table is visible, we simulate expanding into that empty space
        const simulatedAdditionalHeight = 420; // Typical chart height + gap
        targetBottom = terminalRect.bottom + simulatedAdditionalHeight;
    }

    // New terminal height = targetBottom - terminalRect.top
    // Additional height for output = (new terminal height) - (other terminal elements)
    // otherTerminalElements = terminalRect.height - terminalOutputRect.height
    const otherTerminalElements = terminalRect.height - terminalOutputRect.height;
    const newTerminalHeight = targetBottom - terminalRect.top;
    const newOutputHeight = newTerminalHeight - otherTerminalElements;

    return Math.max(newOutputHeight, terminalOutputRect.height);
}

/**
 * Animates terminal zoom-in (expand terminal, fade out chart).
 * @param {HTMLElement} terminal
 * @param {HTMLElement | null} chart
 * @param {HTMLElement} terminalOutput
 * @returns {Promise<void>}
 */
async function animateZoomIn(terminal, chart, terminalOutput) {
    const startHeight = terminalOutput.getBoundingClientRect().height;
    const targetHeight = calculateZoomedOutputHeight(terminal, chart, terminalOutput);

    // Store original height for restoration
    terminalOutput.dataset.originalHeight = String(startHeight);

    const animations = [];
    const fadeTargets = [
        chart && !chart.classList.contains('is-hidden') ? chart : null,
        (() => {
            const table = document.querySelector('.table-responsive-container');
            if (table && !table.classList.contains('is-hidden')) {
                table.classList.add('chart-zoomed-out');
                return table;
            }
            return null;
        })(),
        (() => {
            const analysisSection = document.getElementById('analysisSection');
            if (analysisSection && !analysisSection.classList.contains('is-hidden')) {
                analysisSection.classList.add('chart-zoomed-out');
                return analysisSection;
            }
            return null;
        })(),
    ];

    for (const target of fadeTargets) {
        if (!target) {
            continue;
        }
        animations.push(
            runElementAnimation(
                target,
                [
                    { opacity: 1, transform: 'scale(1)' },
                    { opacity: 0, transform: 'scale(0.98)' },
                ],
                { duration: FADE_DURATION_MS, easing: EASING }
            )
        );
    }

    animations.push(
        runElementAnimation(
            terminalOutput,
            [{ height: `${startHeight}px` }, { height: `${targetHeight}px` }],
            { duration: ANIMATION_DURATION_MS, easing: EASING }
        )
    );

    await runWithGlassSync(terminal, animations);

    terminal.classList.add('terminal-zoomed');
    if (chart) {
        chart.classList.add('chart-zoomed-out');
    }
}

/**
 * Animates terminal zoom-out (collapse terminal, fade in chart).
 * @param {HTMLElement} terminal
 * @param {HTMLElement | null} chart
 * @param {HTMLElement} terminalOutput
 * @returns {Promise<void>}
 */
async function animateZoomOut(terminal, chart, terminalOutput) {
    const startHeight = terminalOutput.getBoundingClientRect().height;
    const originalHeight = parseFloat(terminalOutput.dataset.originalHeight) || 270;

    const animations = [
        runElementAnimation(
            terminalOutput,
            [{ height: `${startHeight}px` }, { height: `${originalHeight}px` }],
            { duration: ANIMATION_DURATION_MS, easing: EASING }
        ),
    ];

    const fadeInTargets = [
        chart && !chart.classList.contains('is-hidden') ? chart : null,
        (() => {
            const table = document.querySelector('.table-responsive-container');
            return table && !table.classList.contains('is-hidden') ? table : null;
        })(),
        (() => {
            const analysisSection = document.getElementById('analysisSection');
            return analysisSection && !analysisSection.classList.contains('is-hidden')
                ? analysisSection
                : null;
        })(),
    ];

    for (const target of fadeInTargets) {
        if (!target) {
            continue;
        }
        animations.push(
            runElementAnimation(
                target,
                [
                    { opacity: 0, transform: 'scale(0.98)' },
                    { opacity: 1, transform: 'scale(1)' },
                ],
                { duration: FADE_DURATION_MS, delay: FADE_IN_DELAY_MS, easing: EASING }
            )
        );
    }

    await runWithGlassSync(terminal, animations);

    for (const anim of animations) {
        anim.cancel();
    }
    terminal.classList.remove('terminal-zoomed');
    document.getElementById('analysisSection')?.classList.remove('chart-zoomed-out');
    if (chart) {
        chart.classList.remove('chart-zoomed-out');
        chart.style.opacity = '';
        chart.style.transform = '';
    }
    terminalOutput.style.height = '';
}

/**
 * Toggles the terminal zoom state.
 * When zoomed in, the terminal expands to take over the chart area.
 * When zoomed out, reverts to original layout.
 * @returns {Promise<{zoomed: boolean, message: string}>}
 */
export async function toggleZoom() {
    if (animating) {
        return {
            zoomed: isZoomed(),
            message: 'Toggle skipped: animation in progress.',
        };
    }

    const elements = getZoomElements();
    if (!elements) {
        return {
            zoomed: isZoomed(),
            message: 'Unable to toggle zoom: terminal elements not found.',
        };
    }

    const { terminal, chart, terminalOutput } = elements;
    const currentlyZoomed = isZoomed();

    animating = true;
    try {
        if (currentlyZoomed) {
            await animateZoomOut(terminal, chart, terminalOutput);
            setZoomed(false);
            return {
                zoomed: false,
                message: 'Terminal zoomed out.',
            };
        }
        await animateZoomIn(terminal, chart, terminalOutput);
        setZoomed(true);
        return {
            zoomed: true,
            message: 'Terminal zoomed in.',
        };
    } finally {
        animating = false;
    }
}

/**
 * Returns the current zoom state without modifying it.
 * @returns {boolean}
 */
export function getZoomState() {
    return isZoomed();
}
