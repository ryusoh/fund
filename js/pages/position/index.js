// Disable double-click zoom
document.addEventListener(
    'dblclick',
    function (event) {
        event.preventDefault();
    },
    { passive: false }
);

// Assuming Chart and ChartDataLabels are globally available from CDN.
import { customArcBordersPlugin } from '@plugins/customArcBordersPlugin.js';
import { waveAnimationPlugin } from '@plugins/waveAnimationPlugin.js';
import { loadAndDisplayPortfolioData } from '@services/dataService.js';
import {
    initCurrencyToggle,
    cycleCurrency,
    applyCurrencySelection,
    getStoredCurrency,
} from '@ui/currencyToggleManager.js';
import { initFooterToggle } from '@ui/footerToggle.js';
import {
    APP_SETTINGS,
    CURRENCY_SYMBOLS,
    PIE_CHART_GLASS_EFFECT,
    UI_BREAKPOINTS,
} from '@js/config.js';
import { triggerCenterToggle, hoverSliceByTicker } from '@charts/allocationChartManager.js';
import { checkAndToggleVerticalScroll, alignToggleWithChartMobile } from '@ui/responsive.js';
import { getBlueColorForSlice, hexToRgba } from '@utils/colors.js';
import { liveFxRates } from '@utils/fxObservation.js';
import { getEffectiveTradingDate, toLocalIsoDate } from '@utils/date.js';
import { logger } from '@utils/logger.js';
import { TABLE_GLASS_EFFECT, DONUT_REFRACTION } from '@js/config.js';
import { TableGlassEffect } from '@ui/tableGlassEffect.js';
import { LiquidGlassRefraction } from '@ui/liquidGlassRefraction.js';

let currentSelectedCurrency = 'USD'; // Default currency
let fxSnapshot = null;

function displayPortfolio() {
    const rates = liveFxRates(fxSnapshot, toLocalIsoDate(getEffectiveTradingDate()));
    if (!rates[currentSelectedCurrency]) {
        currentSelectedCurrency = 'USD';
        applyCurrencySelection('USD', { emitEvent: false, persist: false });
    }
    return loadAndDisplayPortfolioData(currentSelectedCurrency, rates, CURRENCY_SYMBOLS);
}

// Make glass effect config globally available for Chart.js
function cloneGlassEffectConfig(config) {
    const globalClone = typeof globalThis !== 'undefined' ? globalThis.structuredClone : undefined;
    if (typeof globalClone === 'function') {
        return globalClone(config);
    }
    try {
        return JSON.parse(JSON.stringify(config));
    } catch (error) {
        logger.warn('Unable to deep clone glass effect config. Using reference:', error);
        return config;
    }
}

function computeGlassOpacity(glassConfig) {
    if (typeof window === 'undefined' || window === null || !glassConfig) {
        return glassConfig?.opacity;
    }
    const { responsiveOpacity } = glassConfig;
    if (!responsiveOpacity) {
        return glassConfig.opacity;
    }
    const isDesktop = window.innerWidth > UI_BREAKPOINTS.MOBILE;
    const desiredOpacity = isDesktop ? responsiveOpacity.desktop : responsiveOpacity.mobile;
    if (typeof desiredOpacity === 'number') {
        return desiredOpacity;
    }
    return glassConfig.opacity;
}

function _getChartDataset() {
    if (
        typeof window === 'undefined' ||
        typeof Chart === 'undefined' ||
        typeof Chart.getChart !== 'function'
    ) {
        return { chart: null, dataset: null };
    }
    const canvas = document.getElementById('fundPieChart');
    if (!canvas) {
        return { chart: null, dataset: null };
    }
    const chart = Chart.getChart(canvas);
    const dataset = chart?.data?.datasets?.[0];
    return { chart, dataset };
}

function _updateDatasetOpacity(dataset, opacity) {
    if (!dataset || !Array.isArray(dataset.backgroundColor) || typeof opacity !== 'number') {
        return false;
    }
    dataset.backgroundColor = dataset.backgroundColor.map((_, index) => {
        const baseColor = getBlueColorForSlice(index);
        return hexToRgba(baseColor, opacity);
    });
    return true;
}

function applyResponsiveGlassOpacity(targetConfig = window.pieChartGlassEffect) {
    if (!targetConfig) {
        return;
    }
    const resolvedOpacity = computeGlassOpacity(targetConfig);
    targetConfig.opacity =
        typeof resolvedOpacity === 'number' ? resolvedOpacity : targetConfig.opacity;

    const { chart, dataset } = _getChartDataset();
    if (chart && _updateDatasetOpacity(dataset, targetConfig.opacity)) {
        chart.update();
    }
}

if (
    typeof window !== 'undefined' &&
    typeof process !== 'undefined' &&
    process.env &&
    process.env.NODE_ENV === 'test'
) {
    window.__testGlassHelpers = {
        cloneGlassEffectConfig,
        computeGlassOpacity,
        applyResponsiveGlassOpacity,
    };
}

window.pieChartGlassEffect = cloneGlassEffectConfig(PIE_CHART_GLASS_EFFECT);
applyResponsiveGlassOpacity();

// Liquid-glass donut: an annular lens positioned under the pie canvas refracts
// the page background along the ring's rims (bezel distortion + caustics).
// The slices are translucent, so the optics read through them. The overlay
// tracks the chart's arc geometry and follows canvas resizes.
function initDonutRefraction() {
    const container = document.querySelector('#fundPieChartContainer');
    const canvas = document.getElementById('fundPieChart');
    if (!container || !canvas) {
        return;
    }

    const overlay = document.createElement('div');
    overlay.setAttribute('aria-hidden', 'true');
    overlay.style.position = 'absolute';
    overlay.style.pointerEvents = 'none';
    overlay.style.borderRadius = '50%';
    container.insertBefore(overlay, canvas);

    const lens = new LiquidGlassRefraction(overlay, DONUT_REFRACTION);
    if (!lens.enabled) {
        overlay.remove();
        return;
    }

    // The canvas must paint above the positioned overlay.
    canvas.style.position = 'relative';
    canvas.style.zIndex = '1';

    const sync = () => {
        if (typeof Chart === 'undefined' || typeof Chart.getChart !== 'function') {
            return;
        }
        const chart = Chart.getChart(canvas);
        const arc = chart?.getDatasetMeta?.(0)?.data?.[0];
        if (!arc || !(arc.outerRadius > 0)) {
            return;
        }
        const size = Math.ceil(arc.outerRadius * 2);
        overlay.style.left = `${Math.round(canvas.offsetLeft + arc.x - arc.outerRadius)}px`;
        overlay.style.top = `${Math.round(canvas.offsetTop + arc.y - arc.outerRadius)}px`;
        overlay.style.width = `${size}px`;
        overlay.style.height = `${size}px`;
        lens.options.innerRadiusRatio = arc.innerRadius / arc.outerRadius;
        lens.update();
    };

    sync();
    const geometryObserver = new ResizeObserver(() => {
        requestAnimationFrame(sync);
        window.setTimeout(sync, 400); // again after the chart's resize animation settles
    });
    geometryObserver.observe(canvas);
}

// Initialize application with visibility checks
async function startApp() {
    try {
        const fxResponse = await fetch('../data/fx_data.json?t=' + new Date().getTime());
        if (!fxResponse.ok) {
            throw new Error('Failed to load FX data');
        }
        fxSnapshot = await fxResponse.json();
    } catch (error) {
        logger.error('Error loading exchange rates:', error);
        fxSnapshot = null;
    }

    if (typeof Chart !== 'undefined') {
        if (typeof ChartDataLabels !== 'undefined') {
            Chart.register(ChartDataLabels);
        } else {
            logger.warn('ChartDataLabels plugin NOT found. Ensure it is loaded before main.js.');
        }
        Chart.register(customArcBordersPlugin);
        Chart.register(waveAnimationPlugin);

        initCurrencyToggle();
        const storedCurrency = getStoredCurrency();
        if (storedCurrency) {
            currentSelectedCurrency = storedCurrency;
        }
        applyCurrencySelection(currentSelectedCurrency, { emitEvent: false });
        initFooterToggle();

        // Initialize table glass effect
        try {
            new TableGlassEffect('.table-responsive-container', {
                ...TABLE_GLASS_EFFECT,
                // The visible glass pane here is the .content-block wrapper, which
                // already owns the backdrop frost. Mount the lens there: nesting a
                // second backdrop-filter inside it would darken the pane.
                refraction: {
                    ...TABLE_GLASS_EFFECT.refraction,
                    target: '.content-block',
                },
                onHoverRow: (ticker) => hoverSliceByTicker(ticker),
            });
        } catch (e) {
            logger.error('Failed to initialize table glass effect:', e);
        }

        // Wait for multiple animation frames to ensure proper layout in real browsers.
        // In test environments, skip this to avoid flakiness from timer/raf scheduling.
        const isTestEnv =
            typeof process !== 'undefined' && process.env && process.env.NODE_ENV === 'test';
        if (!isTestEnv) {
            await new Promise((resolve) =>
                requestAnimationFrame(() => requestAnimationFrame(resolve))
            );
        }

        try {
            // Load data, render chart (which also calls checkAndToggleVerticalScroll)
            await displayPortfolio();
            // Now that chart is rendered and initial scroll check is done:
            alignToggleWithChartMobile(); // Align toggle based on the rendered chart

            try {
                initDonutRefraction();
            } catch (error) {
                logger.error('Failed to initialize donut refraction:', error);
            }

            // Trigger toggle animation after chart loads (mobile only)
            if (window.innerWidth <= 768) {
                setTimeout(() => {
                    const toggleContainer = document.querySelector('#currencyToggleContainer');
                    if (toggleContainer) {
                        toggleContainer.classList.add('chart-loaded');
                    }
                }, 200); // Small delay to ensure chart is fully rendered
            }
            // Keep initial UI minimal on first load (no footer/table)
        } catch (error) {
            logger.error('Error during initial portfolio data load and display:', error);
        }
    } else {
        logger.error(
            'Chart.js core NOT found. Ensure it is loaded before main.js. App initialization skipped.'
        );
    }
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', startApp);
} else {
    // DOM already ready (e.g., when module is injected after load)
    startApp();
}

// Handle responsive adjustments
window.addEventListener('resize', () => {
    applyResponsiveGlassOpacity();
    checkAndToggleVerticalScroll(); // Handles general scroll state on resize
    alignToggleWithChartMobile(); // Re-align on resize
});

// Keyboard shortcuts
// - ArrowDown/ArrowUp: toggle same behavior as clicking the pie center
// - ArrowLeft/ArrowRight: cycle currencies (also support Cmd+ArrowLeft/Right)
window.addEventListener('keydown', (e) => {
    // Allow Cmd/Ctrl + ArrowLeft/Right for currency cycling even with modifiers
    if ((e.metaKey || e.ctrlKey) && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
        e.preventDefault();
        cycleCurrency(e.key === 'ArrowRight' ? 1 : -1);
        return;
    }
    if (e.altKey || e.ctrlKey || e.shiftKey || e.metaKey) {
        return;
    }
    const active = document.activeElement;
    if (
        active &&
        (active.tagName === 'INPUT' ||
            active.tagName === 'TEXTAREA' ||
            active.tagName === 'SELECT' ||
            /** @type {HTMLElement} */ (active).isContentEditable)
    ) {
        return;
    }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        triggerCenterToggle();
        return;
    }
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        cycleCurrency(e.key === 'ArrowRight' ? 1 : -1);
    }
});

// Listen for global currency changes from the toggle
document.addEventListener('currencyChangedGlobal', async (event) => {
    currentSelectedCurrency = /** @type {CustomEvent} */ (event).detail.currency;
    logger.log(
        `Global currency selected: ${currentSelectedCurrency}. Portfolio display will update.`
    );
    try {
        await displayPortfolio();
        // After chart update, re-align the toggle
        alignToggleWithChartMobile();
    } catch (error) {
        logger.error('Error updating portfolio on currency change:', error);
    }
});

setInterval(async () => {
    try {
        if (typeof document !== 'undefined' && document.hidden) {
            return; // Skip updates when page is not visible
        }
        await displayPortfolio();
        alignToggleWithChartMobile();
    } catch (error) {
        logger.error('Error during scheduled portfolio data update:', error);
    }
}, APP_SETTINGS.DATA_REFRESH_INTERVAL);

async function refreshPortfolioData() {
    try {
        await displayPortfolio();
        alignToggleWithChartMobile();
    } catch (error) {
        logger.error('Error updating portfolio on visibility change:', error);
    }
}

// Refresh when tab becomes visible again (standard browsers)
document.addEventListener('visibilitychange', async () => {
    if (!document.hidden) {
        await refreshPortfolioData();
    }
});

// Refresh when iOS PWA is foregrounded from background (more reliable than visibilitychange on iOS)
window.addEventListener('pageshow', async (event) => {
    if (event.persisted) {
        await refreshPortfolioData();
    }
});
