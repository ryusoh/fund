/** @type {string} */
const DATA_PATH = './twrr.json';

/** @type {unknown} */
const LAYOUT = {
    title: { text: 'Portfolio TWRR', x: 0.04, xanchor: 'left', y: 0.98, yanchor: 'top' },
    xaxis: { automargin: true },
    yaxis: { title: { text: 'Growth of 100' }, automargin: true },
    hovermode: 'x unified',
    template: 'plotly_white',
    margin: { t: 58, r: 24, b: 80, l: 56 },
    legend: { orientation: 'h', x: 0, y: -0.1, yanchor: 'top' },
};

/** @type {unknown} */
const CONFIG = {
    displayModeBar: 'hover',
    displaylogo: false,
    modeBarButtonsToRemove: ['pan2d', 'lasso2d', 'select2d'],
    responsive: true,
};

document.addEventListener('DOMContentLoaded', () => {
    renderTwrrChart().catch((error) => {
        // eslint-disable-next-line no-console
        console.warn('TWRR initialization failed:', error);
        // Fail silently: perf page is optional and should not halt load.
    });
});

/**
 * @returns {Promise<void>}
 */
async function renderTwrrChart() {
    const payload = await loadPayload();
    const chartElement = document.getElementById('twrr-chart');
    if (!chartElement) {
        throw new Error('Missing chart container element');
    }

    const data = Array.isArray(payload.data) ? payload.data : [];
    await window.Plotly.react(chartElement, data, LAYOUT, CONFIG);
}

/**
 * @typedef {Object} TwrrPayload
 * @property {unknown[]} data
 */

/**
 * @returns {Promise<TwrrPayload>}
 */
async function loadPayload() {
    const response = await fetch(DATA_PATH, { cache: 'no-store' });
    if (!response.ok) {
        throw new Error(`Unexpected response ${response.status}`);
    }
    return response.json();
}
