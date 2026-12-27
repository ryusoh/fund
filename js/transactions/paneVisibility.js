import { updateCrosshairUI } from './chart/interaction.js';

let paneRevision = 0;

// A slow chart must not reopen a pane after a newer selection or reset.
export function beginPaneRequest() {
    const revision = ++paneRevision;
    return () => revision === paneRevision;
}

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
    paneRevision++;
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

    paneRevision++;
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
