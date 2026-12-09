import { updateCrosshairUI } from './chart/interaction.js';

export const TERMINAL_PANE_SELECTORS = Object.freeze({
    plot: '#runningAmountSection',
    analysis: '#analysisSection',
    table: '.table-responsive-container',
});

/**
 * Shows only the requested terminal content pane ('plot', 'analysis', or 'table')
 * and hides its sibling panes, clearing the crosshair overlay if a visible chart pane is hidden.
 */
export function showOnlyTerminalPane(targetKey) {
    if (typeof document === 'undefined') {
        return null;
    }

    let targetEl = null;
    let hidChartPane = false;

    for (const [key, selector] of Object.entries(TERMINAL_PANE_SELECTORS)) {
        const el = document.querySelector(selector);
        if (!el) {
            continue;
        }
        if (key === targetKey) {
            targetEl = el;
            el.classList.remove('is-hidden');
        } else {
            const wasVisible = !el.classList.contains('is-hidden');
            el.classList.add('is-hidden');
            if (wasVisible && (key === 'plot' || key === 'analysis')) {
                hidChartPane = true;
            }
        }
    }

    if (hidChartPane) {
        updateCrosshairUI(null, null);
    }

    return targetEl;
}

/**
 * Hides all terminal content panes ('plot', 'analysis', and 'table'),
 * clearing the crosshair overlay if a visible chart pane was hidden.
 */
export function hideAllTerminalPanes() {
    if (typeof document === 'undefined') {
        return;
    }

    let hidChartPane = false;

    for (const [key, selector] of Object.entries(TERMINAL_PANE_SELECTORS)) {
        const el = document.querySelector(selector);
        if (!el) {
            continue;
        }
        const wasVisible = !el.classList.contains('is-hidden');
        el.classList.add('is-hidden');
        if (wasVisible && (key === 'plot' || key === 'analysis')) {
            hidChartPane = true;
        }
    }

    if (hidChartPane) {
        updateCrosshairUI(null, null);
    }
}
