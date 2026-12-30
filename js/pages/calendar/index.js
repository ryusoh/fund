import { getNumberFormatter } from '@utils/formatting.js';
import {
    initCurrencyToggle,
    cycleCurrency,
    applyCurrencySelection,
    getStoredCurrency,
} from '@ui/currencyToggleManager.js';
import {
    CURRENCY_SYMBOLS,
    DATA_PATHS,
    CALENDAR_SELECTORS,
    CALENDAR_CONFIG,
    UI_BREAKPOINTS,
    getCalendarRange,
    CALENDAR_ZOOM_REFRACTION,
} from '@js/config.js';
import { LiquidGlassRefraction } from '@ui/liquidGlassRefraction.js';
import { getNyDate } from '@utils/date.js';
import { getCalendarData } from '@services/dataService.js';
import { initCalendarResponsiveHandlers } from '@ui/responsive.js';
import { logger } from '@utils/logger.js';
import { getValueFieldForCurrency } from '@pages/calendar/colorUtils.js';
import { precomputeDisplayCaches } from '@pages/calendar/displayCache.js';
import { loadDisclosures } from '@pages/calendar/disclosures.js';
import { createCalendarRenderer } from '@pages/calendar/renderers/index.js';

// --- STATE ---
// The zoom transform transition runs 0.55s; GPU-heavy effects (optic sweep,
// refraction lens) wait this long after a zoom toggle before starting.
let calendarInstance = null; // Store calendar instance for resize handling
let calendarByDate = new Map(); // Store calendar data for resize handling
let basePaintConfig = null; // Store base paint configuration for resizing
const touchNavigationState = { isNavigating: false }; // Shared touch navigation state
let lastFetchedAt = 0;

const appState = {
    selectedCurrency: 'USD',
    labelsVisible: false,
    rates: {},
    monthlyPnl: new Map(),
    disclosures: new Map(),
    today: null,
    highlightMonthKey: null,
    isAnimating: false,
    isCalendarTransition: false,
};

let viewportUpdateTimer = null;

function scheduleViewportUpdate(delay = 100) {
    if (viewportUpdateTimer) {
        clearTimeout(viewportUpdateTimer);
    }
    viewportUpdateTimer = setTimeout(() => {
        viewportUpdateTimer = null;
        handleViewportChange();
    }, delay);
}

function getLatestMonthlyKey(monthlyPnl) {
    if (!(monthlyPnl instanceof Map) || monthlyPnl.size === 0) {
        return null;
    }
    const keys = Array.from(monthlyPnl.keys());
    return keys[keys.length - 1] || null;
}

let pendingPostPaintFrame = null;
let latestPostPaintArgs = null;
let pendingPostPaintAfterTransition = false;
let pendingDataRefresh = null;
// Set when a scheduled render should fire a callback on completion (used to
// defer the entrance animation until the initial render has fully settled).
// Stored apart from latestPostPaintArgs so it survives the args being
// overwritten by a later schedule call before the queued frame runs.
let pendingRenderCompleteCallback = null;
const fetchedMonthKeys = new Set();
const cachedMonthRange = { min: null, max: null };
let isInitialLoad = true;

function consumeRenderCompleteCallback() {
    const cb = pendingRenderCompleteCallback;
    pendingRenderCompleteCallback = null;
    if (typeof cb === 'function') {
        cb();
    }
}

function queuePostPaintFrame() {
    if (pendingPostPaintFrame !== null) {
        return;
    }

    const scheduler =
        typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function'
            ? window.requestAnimationFrame.bind(window)
            : (cb) => setTimeout(cb, 0);

    pendingPostPaintFrame = scheduler(() => {
        pendingPostPaintFrame = null;
        if (!latestPostPaintArgs) {
            return;
        }
        const args = latestPostPaintArgs;
        // The active renderer decides how to paint colours/labels/bevel for its
        // backend (and whether to stagger on first load). The page stays
        // backend-agnostic — it no longer touches d3/SVG directly.
        try {
            args.cal.renderState({
                byDate: args.byDate,
                state: args.state,
                currencySymbols: args.currencySymbols,
                isInitialLoad,
                onComplete: consumeRenderCompleteCallback,
            });
        } catch (error) {
            // A failed render must not strand the entrance animation.
            logger.error('Post-paint render failed:', error);
            consumeRenderCompleteCallback();
        }
    });
}

function schedulePostPaintUpdates(cal, byDate, state, currencySymbols, onComplete) {
    latestPostPaintArgs = { cal, byDate, state, currencySymbols };
    if (typeof onComplete === 'function') {
        pendingRenderCompleteCallback = onComplete;
    }

    if (state?.isCalendarTransition) {
        pendingPostPaintAfterTransition = true;

        return;
    }

    queuePostPaintFrame();
}

function flushPostPaintAfterTransition() {
    if (pendingPostPaintAfterTransition && latestPostPaintArgs) {
        pendingPostPaintAfterTransition = false;
        queuePostPaintFrame();
    }
}

function formatMonthKey(date) {
    if (!(date instanceof Date) || Number.isNaN(date.getTime())) {
        return null;
    }
    return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, '0')}`;
}

function monthKeyToIndex(key) {
    if (typeof key !== 'string') {
        return null;
    }
    const [yearStr, monthStr] = key.split('-');
    const year = Number(yearStr);
    const month = Number(monthStr);
    if (!Number.isFinite(year) || !Number.isFinite(month)) {
        return null;
    }
    return year * 12 + (month - 1);
}

function dateToMonthIndex(date) {
    if (!(date instanceof Date) || Number.isNaN(date.getTime())) {
        return null;
    }
    return date.getUTCFullYear() * 12 + date.getUTCMonth();
}

function rebuildFetchedMonthIndex(byDate) {
    fetchedMonthKeys.clear();
    cachedMonthRange.min = null;
    cachedMonthRange.max = null;
    if (!byDate) {
        return;
    }
    const addKey = (key) => {
        if (typeof key !== 'string') {
            return;
        }
        const monthKey = key.slice(0, 7);
        fetchedMonthKeys.add(monthKey);
        const index = monthKeyToIndex(monthKey);
        if (index === null) {
            return;
        }
        if (cachedMonthRange.min === null || index < cachedMonthRange.min) {
            cachedMonthRange.min = index;
        }
        if (cachedMonthRange.max === null || index > cachedMonthRange.max) {
            cachedMonthRange.max = index;
        }
    };
    appState.disclosures.forEach((_items, day) => addKey(day));
    if (byDate instanceof Map) {
        byDate.forEach((_value, key) => {
            addKey(key);
        });
    } else if (Array.isArray(byDate)) {
        byDate.forEach((entry) => {
            if (entry?.date) {
                addKey(entry.date);
            }
        });
    }
}

function hasDataForDomain(startDate, endDate) {
    const startIndex = dateToMonthIndex(startDate);
    const endIndex = dateToMonthIndex(endDate);
    let hasData = true;

    if (startIndex === null || endIndex === null) {
        hasData = true;
    } else if (
        cachedMonthRange.min === null ||
        cachedMonthRange.max === null ||
        startIndex < cachedMonthRange.min ||
        endIndex > cachedMonthRange.max
    ) {
        hasData = false;
    } else {
        const iter = new Date(Date.UTC(startDate.getUTCFullYear(), startDate.getUTCMonth(), 1));
        const last = new Date(Date.UTC(endDate.getUTCFullYear(), endDate.getUTCMonth(), 1));
        while (iter <= last) {
            const key = formatMonthKey(iter);
            if (key && !fetchedMonthKeys.has(key)) {
                hasData = false;
                break;
            }
            iter.setUTCMonth(iter.getUTCMonth() + 1);
        }
    }

    return hasData;
}

function utcDay(date) {
    return new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
}

async function loadCalendar() {
    const todayNy = getNyDate();
    const today = utcDay(todayNy).toISOString().slice(0, 10);
    const [data, disclosures] = await Promise.all([
        getCalendarData(DATA_PATHS),
        loadDisclosures(today).catch(() => new Map()),
    ]);
    appState.disclosures = disclosures;
    appState.today = today;
    return { ...data, todayNy };
}

// Keep the opening view anchored to P&L. Only months with disclosures can
// extend its right edge, and a multi-month view must not straddle a gap.
let homeMonth;
let visibleEnd;
let futureMonths = [];

function monthStart(index) {
    return new Date(Date.UTC(Math.floor(index / 12), index % 12, 1));
}

function setCalendarBounds(config, todayNy, lastDataDate) {
    const today = utcDay(todayNy);
    homeMonth = Math.max(dateToMonthIndex(today), dateToMonthIndex(utcDay(lastDataDate)));
    const months = Array.from(appState.disclosures.keys(), monthKeyToIndex);
    futureMonths = [...new Set(months.filter((m) => m > homeMonth))].sort((a, b) => a - b);
    const last = futureMonths[futureMonths.length - 1] ?? homeMonth;
    config.date.max = new Date(Date.UTC(Math.floor(last / 12), (last % 12) + 1, 0));
    config.date.highlight = [today];
}

function setVisibleEnd(end) {
    const config = basePaintConfig;
    const min = dateToMonthIndex(config.date.min);
    const range = Math.max(1, getCalendarRange() || 1);
    let start = end;
    while (start > min && end - start + 1 < range) {
        if (start - 1 > homeMonth && !futureMonths.includes(start - 1)) {
            break;
        }
        start--;
    }
    visibleEnd = end;
    config.range = end - start + 1;
    config.date.start = monthStart(start);
}

function navigateMonth(cal, direction) {
    const previousEnd = visibleEnd;
    const range = basePaintConfig.range;
    let end = previousEnd + direction;
    if (direction === 0) {
        end = homeMonth;
    } else if (direction > 0 && previousEnd >= homeMonth) {
        end = futureMonths.find((m) => m > previousEnd) ?? previousEnd;
    } else if (direction < 0 && previousEnd > homeMonth) {
        end = futureMonths[futureMonths.indexOf(previousEnd) - 1] ?? homeMonth;
    } else {
        end = Math.max(end, dateToMonthIndex(basePaintConfig.date.min) + range - 1);
    }
    setVisibleEnd(end);
    if (
        basePaintConfig.range !== range ||
        (direction && Math.abs(end - previousEnd) > 1) ||
        (!direction && previousEnd > homeMonth)
    ) {
        return cal.paint(basePaintConfig);
    }
    if (!direction) {
        return cal.jumpTo(utcDay(getNyDate()));
    }
    return direction > 0 ? cal.next() : cal.previous();
}

async function refreshCalendarData(domainStart) {
    if (!calendarInstance || !basePaintConfig) {
        return null;
    }
    if (pendingDataRefresh) {
        return pendingDataRefresh;
    }
    pendingDataRefresh = loadCalendar()
        .then(async ({ processedData, byDate, rates, monthlyPnl, todayNy }) => {
            calendarByDate = byDate;
            appState.rates = rates;
            appState.monthlyPnl = monthlyPnl instanceof Map ? monthlyPnl : new Map();
            precomputeDisplayCaches(calendarByDate, CURRENCY_SYMBOLS, appState.rates);
            rebuildFetchedMonthIndex(calendarByDate);
            basePaintConfig = {
                ...basePaintConfig,
                data: {
                    ...basePaintConfig.data,
                    source: processedData,
                },
            };
            const { lastDataDate } = computeDataBounds(processedData);
            setCalendarBounds(basePaintConfig, todayNy, lastDataDate);
            const start = dateToMonthIndex(domainStart ?? basePaintConfig.date.start);
            const end = start + basePaintConfig.range - 1;
            setVisibleEnd(end <= homeMonth || futureMonths.includes(end) ? end : homeMonth);
            await calendarInstance.paint(basePaintConfig);
            lastFetchedAt = Date.now();
            schedulePostPaintUpdates(calendarInstance, calendarByDate, appState, CURRENCY_SYMBOLS);
        })
        .catch((err) => {
            logger.error('Failed to refresh calendar data:', err);
        })
        .finally(() => {
            pendingDataRefresh = null;
        });
    return pendingDataRefresh;
}

function attachDateChangeHandler(cal) {
    const dateChangeHandler = async (context) => {
        const domain = context?.domain || context || {};
        const start =
            domain.start instanceof Date
                ? domain.start
                : domain.start
                  ? new Date(domain.start)
                  : null;
        const end =
            domain.end instanceof Date ? domain.end : domain.end ? new Date(domain.end) : start;
        if (hasDataForDomain(start, end)) {
            schedulePostPaintUpdates(cal, calendarByDate, appState, CURRENCY_SYMBOLS);
            return;
        }
        logger.log('Encountered domain outside cached range, refreshing calendar data');
        await refreshCalendarData(start);
    };
    cal.on('date-change', dateChangeHandler);
}

// --- EVENT HANDLING ---

/* istanbul ignore next: keyboard navigation modifier helper */
function shouldIgnoreCalendarKeydown(e, active) {
    if (e.altKey || e.ctrlKey || e.shiftKey || e.metaKey) {
        return true;
    }
    if (
        active &&
        (active.tagName === 'INPUT' ||
            active.tagName === 'TEXTAREA' ||
            active.tagName === 'SELECT' ||
            active.isContentEditable)
    ) {
        return true;
    }
    return false;
}

/* istanbul ignore next: keyboard navigation action helper */
function emulateTodayDoubleClick(todayBtnEl, getClickTimer, clearClickTimer) {
    const timer = getClickTimer();
    if (timer) {
        clearTimeout(timer);
        clearClickTimer();
    }
    if (todayBtnEl && typeof todayBtnEl.dispatchEvent === 'function') {
        try {
            todayBtnEl.dispatchEvent(
                new MouseEvent('dblclick', { bubbles: true, cancelable: true })
            );
        } catch (error) {
            logger.warn('Calendar index operations failed:', error);
            const evt = document.createEvent('MouseEvents');
            evt.initEvent('dblclick', true, true);
            todayBtnEl.dispatchEvent(evt);
        }
    }
}

/* istanbul ignore next: keyboard navigation action helper */
function handleCalendarArrowKeys(
    e,
    prevBtnEl,
    nextBtnEl,
    todayBtnEl,
    getClickTimer,
    clearClickTimer
) {
    switch (e.key) {
        case 'ArrowLeft':
            if (prevBtnEl && !prevBtnEl.disabled) {
                e.preventDefault();
                prevBtnEl.click();
            }
            break;
        case 'ArrowRight':
            if (nextBtnEl && !nextBtnEl.disabled) {
                e.preventDefault();
                nextBtnEl.click();
            }
            break;
        case 'ArrowDown':
            if (todayBtnEl) {
                e.preventDefault();
                todayBtnEl.click();
            }
            break;
        case 'ArrowUp':
            e.preventDefault();
            emulateTodayDoubleClick(todayBtnEl, getClickTimer, clearClickTimer);
            break;
        default:
            break;
    }
}

/**
 * Sets up event listeners for the calendar and other UI elements.
 * @param {CalHeatmap} cal The CalHeatmap instance.
 * @param {object} state The application state.
 * @param {object} currencySymbols The currency symbols object.
 */
function setupEventListeners(cal, state, currencySymbols) {
    attachDateChangeHandler(cal);
    // Cal-Heatmap emits boundary events, while the DOM renderer calls the
    // callbacks on its paint config directly.
    cal.on('maxDateReached', () => basePaintConfig.onMaxDomainReached(true));
    cal.on('maxDateNotReached', () => basePaintConfig.onMaxDomainReached(false));
    cal.on('fill', () => {
        state.isCalendarTransition = false;
        state.isAnimating = false;
        schedulePostPaintUpdates(cal, calendarByDate, state, currencySymbols);
        flushPostPaintAfterTransition();
        // Reset touch navigation state when calendar updates
        if (touchNavigationState.isNavigating) {
            setTimeout(() => {
                touchNavigationState.isNavigating = false;
                logger.log('Touch navigation reset after calendar fill');
            }, 100);
        }
    });

    window.addEventListener('calendar-zoom-end', () => {
        schedulePostPaintUpdates(cal, calendarByDate, state, currencySymbols);
    });

    // Navigation
    /* istanbul ignore next: event listener registration in test environment */
    document.querySelector(CALENDAR_SELECTORS.prevButton).addEventListener('click', (e) => {
        /* istanbul ignore next: event handler execution in test environment */
        e.preventDefault();
        /* istanbul ignore next: event handler execution in test environment */
        // Reset touch navigation state to prevent conflicts
        touchNavigationState.isNavigating = true;
        /* istanbul ignore next: event handler execution in test environment */
        // Remove focus to prevent shimmer during subsequent swipes on mobile
        /** @type {HTMLElement} */ (e.target).blur();
        /* istanbul ignore next: event handler execution in test environment */
        state.isAnimating = true;
        state.isCalendarTransition = true;

        navigateMonth(cal, -1);
        /* istanbul ignore next: event handler execution in test environment */
        // Release navigation lock after a short delay
        setTimeout(() => {
            touchNavigationState.isNavigating = false;
        }, 150);
    });

    /* istanbul ignore next: event listener registration in test environment */
    document.querySelector(CALENDAR_SELECTORS.nextButton).addEventListener('click', (e) => {
        /* istanbul ignore next: event handler execution in test environment */
        e.preventDefault();
        /* istanbul ignore next: event handler execution in test environment */
        // Reset touch navigation state to prevent conflicts
        touchNavigationState.isNavigating = true;
        /* istanbul ignore next: event handler execution in test environment */
        // Remove focus to prevent shimmer during subsequent swipes on mobile
        /** @type {HTMLElement} */ (e.target).blur();
        /* istanbul ignore next: event handler execution in test environment */
        state.isAnimating = true;
        state.isCalendarTransition = true;

        navigateMonth(cal, 1);
        /* istanbul ignore next: event handler execution in test environment */
        // Release navigation lock after a short delay
        setTimeout(() => {
            touchNavigationState.isNavigating = false;
        }, 150);
    });

    let clickTimer = null;
    /* istanbul ignore next: event listener registration in test environment */
    document.querySelector(CALENDAR_SELECTORS.todayButton).addEventListener('click', (e) => {
        /* istanbul ignore next: event handler execution in test environment */
        e.preventDefault();
        /* istanbul ignore next: event handler execution in test environment */
        // Remove focus to prevent shimmer during subsequent swipes on mobile
        /** @type {HTMLElement} */ (e.target).blur();

        /* istanbul ignore next: event handler execution in test environment */
        if (clickTimer) {
            /* istanbul ignore next: event handler execution in test environment */
            clearTimeout(clickTimer);
            /* istanbul ignore next: event handler execution in test environment */
            clickTimer = null;
        } else {
            /* istanbul ignore next: event handler execution in test environment */
            clickTimer = setTimeout(() => {
                /* istanbul ignore next: event handler execution in test environment */
                // Reset touch navigation state to prevent conflicts
                touchNavigationState.isNavigating = true;
                /* istanbul ignore next: event handler execution in test environment */
                state.isAnimating = true;
                state.isCalendarTransition = true;

                state.labelsVisible = !state.labelsVisible;
                todayBtnEl?.setAttribute?.('aria-pressed', String(state.labelsVisible));
                /* istanbul ignore next: event handler execution in test environment */
                navigateMonth(cal, 0);
                schedulePostPaintUpdates(cal, calendarByDate, state, currencySymbols);
                /* istanbul ignore next: event handler execution in test environment */
                // Release navigation lock after a short delay
                setTimeout(() => {
                    touchNavigationState.isNavigating = false;
                }, 150);
                /* istanbul ignore next: event handler execution in test environment */
                clickTimer = null;
            }, 250);
        }
    });

    // Currency toggle
    document.addEventListener('currencyChangedGlobal', (event) => {
        const newCurrency = /** @type {CustomEvent} */ (event)?.detail?.currency;
        if (!newCurrency) {
            return;
        }
        state.selectedCurrency = newCurrency;
        schedulePostPaintUpdates(cal, calendarByDate, state, currencySymbols);
    });

    // Keyboard navigation: Left/Right for prev/next, Down for today button behavior,
    // Up to emulate a fast second press (double-click) of the center button: cancel pending action
    const prevBtnEl = document.querySelector(CALENDAR_SELECTORS.prevButton);
    const nextBtnEl = document.querySelector(CALENDAR_SELECTORS.nextButton);
    const todayBtnEl = document.querySelector(CALENDAR_SELECTORS.todayButton);

    window.addEventListener('keydown', (e) => {
        // Currency cycling with Cmd/Ctrl + ArrowLeft/Right (avoid conflict with calendar nav)
        /* istanbul ignore next: keyboard navigation edge case in test environment */
        if ((e.metaKey || e.ctrlKey) && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
            /* istanbul ignore next: keyboard navigation edge case in test environment */
            e.preventDefault();
            /* istanbul ignore next: keyboard navigation edge case in test environment */
            cycleCurrency(e.key === 'ArrowRight' ? 1 : -1);
            /* istanbul ignore next: keyboard navigation edge case in test environment */
            return;
        }

        /* istanbul ignore next: keyboard navigation edge case in test environment */
        if (shouldIgnoreCalendarKeydown(e, document.activeElement)) {
            return;
        }

        /* istanbul ignore next: keyboard navigation switch statement in test environment */
        handleCalendarArrowKeys(
            e,
            prevBtnEl,
            nextBtnEl,
            todayBtnEl,
            () => clickTimer,
            () => {
                clickTimer = null;
            }
        );
    });

    // Responsive calendar handling - update range on viewport changes
    window.addEventListener('resize', () => {
        logger.log('Window resize detected, scheduling viewport check');
        scheduleViewportUpdate(150); // Debounce resize events
    });

    // Handle zoom state changes
    window.addEventListener('calendar-zoom-start', () => {
        // Small delay to ensure zoom class is applied
        scheduleViewportUpdate(120);
    });

    window.addEventListener('calendar-zoom-end', () => {
        // Small delay to ensure zoom class is removed
        scheduleViewportUpdate(120);
    });

    // Touch swipe navigation for mobile devices
    setupTouchNavigation(cal, state);
}

// --- TOUCH NAVIGATION ---

/**
 * Sets up touch swipe navigation for the calendar on mobile devices
 * @param {CalHeatmap} cal The CalHeatmap instance
 */
const TOUCH_CONSTANTS = {
    MIN_SWIPE: 50,
    MAX_VERTICAL: 100,
    DEBOUNCE: 300,
};

let touchState = { startX: 0, startY: 0, endX: 0, endY: 0, isSwiping: false, startTime: 0 };

function _resetTouchState(container) {
    touchState = { startX: 0, startY: 0, endX: 0, endY: 0, isSwiping: false, startTime: 0 };
    container.classList.remove('touch-active');
}

function _executeTouchNavigation(horizontalDistance, cal, state) {
    const prevBtn = /** @type {HTMLButtonElement} */ (
        document.querySelector(CALENDAR_SELECTORS.prevButton)
    );
    const nextBtn = /** @type {HTMLButtonElement} */ (
        document.querySelector(CALENDAR_SELECTORS.nextButton)
    );
    touchNavigationState.isNavigating = true;

    /* istanbul ignore next: touch event handling in test environment */
    if (horizontalDistance > 0 && prevBtn && !prevBtn.disabled) {
        logger.log('Touch swipe right detected - navigating to previous month');
        state.isCalendarTransition = true;
        state.isAnimating = true;

        navigateMonth(cal, -1);
    } else if (horizontalDistance <= 0 && nextBtn && !nextBtn.disabled) {
        logger.log('Touch swipe left detected - navigating to next month');
        state.isCalendarTransition = true;
        state.isAnimating = true;

        navigateMonth(cal, 1);
    } else {
        logger.log('Swipe ignored - button disabled');
    }

    /* istanbul ignore next: touch event handling in test environment */
    setTimeout(() => {
        touchNavigationState.isNavigating = false;
        logger.log('Touch navigation unlocked');
    }, TOUCH_CONSTANTS.DEBOUNCE);
}

function setupTouchNavigation(cal, state) {
    const calendarContainer = /** @type {HTMLElement} */ (
        document.querySelector(CALENDAR_SELECTORS.container)
    );
    if (!calendarContainer) {
        return;
    }

    /* istanbul ignore next: touch event handling in test environment */
    calendarContainer.addEventListener(
        'touchstart',
        (e) => {
            if (touchNavigationState.isNavigating) {
                return;
            }
            _resetTouchState(calendarContainer);
            touchState.startX = e.touches[0].clientX;
            touchState.startY = e.touches[0].clientY;
            touchState.isSwiping = true;
            touchState.startTime = Date.now();
            calendarContainer.classList.add('touch-active');
            logger.log('Touch swipe started');
        },
        { passive: true }
    );

    /* istanbul ignore next: touch event handling in test environment */
    calendarContainer.addEventListener(
        'touchmove',
        (e) => {
            if (!touchState.isSwiping) {
                return;
            }
            touchState.endX = e.touches[0].clientX;
            touchState.endY = e.touches[0].clientY;
            const hDist = Math.abs(touchState.endX - touchState.startX);
            const vDist = Math.abs(touchState.endY - touchState.startY);
            if (hDist > vDist && hDist > 20) {
                e.preventDefault();
            }
        },
        { passive: false }
    );

    /* istanbul ignore next: touch event handling in test environment */
    calendarContainer.addEventListener(
        'touchend',
        () => {
            if (!touchState.isSwiping || touchNavigationState.isNavigating) {
                _resetTouchState(calendarContainer);
                return;
            }
            const duration = Date.now() - touchState.startTime;
            if (duration < 50 || duration > 1000) {
                _resetTouchState(calendarContainer);
                return;
            }
            const hDist = touchState.endX - touchState.startX;
            const vDist = Math.abs(touchState.endY - touchState.startY);
            if (
                Math.abs(hDist) >= TOUCH_CONSTANTS.MIN_SWIPE &&
                vDist <= TOUCH_CONSTANTS.MAX_VERTICAL
            ) {
                _executeTouchNavigation(hDist, cal, state);
            }
            _resetTouchState(calendarContainer);
        },
        { passive: true }
    );

    /* istanbul ignore next: touch event handling in test environment */
    calendarContainer.addEventListener(
        'touchcancel',
        () => {
            logger.log('Touch cancelled - resetting state');
            _resetTouchState(calendarContainer);
        },
        { passive: true }
    );
}

// --- VIEWPORT HANDLING ---

/**
 * Handles viewport changes by updating calendar range if needed
 */
function handleViewportChange() {
    if (!calendarInstance || !basePaintConfig) {
        return;
    }

    const currentRange = getCalendarRange();

    try {
        // Check if the range actually needs to change
        const currentCalendarRange = basePaintConfig.range;
        if (currentCalendarRange !== currentRange) {
            logger.log(
                `Updating calendar range from ${currentCalendarRange} to ${currentRange} months`
            );

            // Update the stored config
            setVisibleEnd(visibleEnd);
            appState.isCalendarTransition = true;
            appState.isAnimating = true;

            // Simply re-paint with the updated configuration
            // CalHeatmap should handle the range change gracefully
            calendarInstance
                .paint(basePaintConfig)
                .then(() => {
                    logger.log('Calendar successfully repainted with new range');
                    appState.isCalendarTransition = false;
                    appState.isAnimating = false;
                    schedulePostPaintUpdates(
                        calendarInstance,
                        calendarByDate,
                        appState,
                        CURRENCY_SYMBOLS
                    );
                    flushPostPaintAfterTransition();
                })
                .catch((error) => {
                    logger.error('Error repainting calendar:', error);
                    // If repaint fails, try a full refresh
                    logger.log('Attempting full calendar refresh...');
                    appState.isAnimating = true;
                    try {
                        const calendarElement = document.querySelector(CALENDAR_SELECTORS.heatmap);
                        if (calendarElement) {
                            calendarElement.replaceChildren();
                        }
                        calendarInstance
                            .paint(basePaintConfig)
                            .then(() => {
                                appState.isCalendarTransition = false;
                                appState.isAnimating = false;
                                schedulePostPaintUpdates(
                                    calendarInstance,
                                    calendarByDate,
                                    appState,
                                    CURRENCY_SYMBOLS
                                );
                                flushPostPaintAfterTransition();
                            })
                            .catch((refreshError) => {
                                appState.isAnimating = false;
                                appState.isCalendarTransition = false;
                                logger.error('Full calendar refresh also failed:', refreshError);
                            });
                    } catch (refreshError) {
                        appState.isAnimating = false;
                        appState.isCalendarTransition = false;
                        logger.error('Full calendar refresh also failed:', refreshError);
                    }
                });
        }
    } catch (error) {
        logger.error('Could not update calendar range dynamically:', error);
    }
}

// --- INITIALIZATION HELPERS ---

/**
 * Synchronizes currency toggle state with stored user preferences.
 */
function initCalendarCurrency() {
    initCurrencyToggle();
    const storedCurrency = getStoredCurrency();
    if (storedCurrency) {
        appState.selectedCurrency = storedCurrency;
    }
    applyCurrencySelection(appState.selectedCurrency, { emitEvent: false });
}

/**
 * Parses a YYYY-MM-DD date string into a local Date object.
 *
 * @param {string} dateString
 * @returns {Date|null}
 */
function parseDataDate(dateString) {
    /* istanbul ignore next: defensive check for non-string input */
    if (typeof dateString !== 'string') {
        return null;
    }
    const parts = dateString.split('-');
    if (parts.length !== 3) {
        return null;
    }
    const [yearStr, monthStr, dayStr] = parts;
    const year = Number(yearStr);
    const month = Number(monthStr);
    const day = Number(dayStr);
    if (!Number.isFinite(year) || !Number.isFinite(month) || !Number.isFinite(day)) {
        return null;
    }
    return new Date(year, month - 1, day);
}

/**
 * Determines boundary dates and the earliest month containing active data labels.
 *
 * @param {Array<{date: string, dailyChange?: number}>} processedData
 * @returns {{firstDataDate: Date, lastDataDate: Date, firstMonthWithLabels: Date}}
 */

/**
 * Finds the first month with labels from processed data.
 * @param {Array<{date: string, dailyChange?: number}>} processedData
 * @returns {Date|null}
 */
function _findFirstMonthWithLabels(processedData) {
    for (const entry of processedData) {
        if (typeof entry.dailyChange === 'number' && entry.dailyChange !== 0) {
            const key = entry.date.slice(0, 7);
            const [yearStr, monthStr] = key.split('-');
            const year = Number(yearStr);
            const monthIndex = Number(monthStr) - 1;
            if (!Number.isNaN(year) && !Number.isNaN(monthIndex)) {
                return new Date(Date.UTC(year, monthIndex, 1));
            }
        }
    }
    return null;
}

function computeDataBounds(processedData) {
    /* istanbul ignore next: defensive data parsing fallback in calendar init */
    const firstDataDate =
        (processedData.length > 0 && parseDataDate(processedData[0].date)) || new Date();
    /* istanbul ignore next: defensive data parsing fallback in calendar init */
    const rawLastDate =
        (processedData.length > 0 && parseDataDate(processedData[processedData.length - 1].date)) ||
        firstDataDate;
    /* istanbul ignore next: defensive data parsing fallback in calendar init */
    const lastDataDate = Number.isFinite(rawLastDate.getTime()) ? rawLastDate : firstDataDate;

    // Domain convention: paintConfig declares timezone:'utc', and
    // formatMonthKey/dateToMonthIndex read UTC getters — so every month
    // Date below is UTC-constructed, bridging from local-domain sources
    // (getNyDate wall time, parseDataDate) via their LOCAL components.
    // Mixing the domains shifts a month at either side of UTC
    // (see docs/testing-notes.md § Timezone).
    let firstMonthWithLabels = _findFirstMonthWithLabels(processedData);

    /* istanbul ignore next: fallback for missing month labels edge case */
    if (!firstMonthWithLabels) {
        /* istanbul ignore next: fallback for missing month labels edge case */
        firstMonthWithLabels = new Date(
            Date.UTC(firstDataDate.getFullYear(), firstDataDate.getMonth(), 1)
        );
    }

    return { firstDataDate, lastDataDate, firstMonthWithLabels };
}

/**
 * Builds CalHeatmap tooltip configuration.
 *
 * @param {Array<Object>} processedData
 * @returns {{text: Function}}
 */
function createCalendarTooltip(processedData) {
    /* istanbul ignore next: tooltip configuration object creation */
    return {
        /* istanbul ignore next: tooltip function implementation */
        text: function (date, value, dayjsDate) {
            /* istanbul ignore next: tooltip function implementation */
            const entry = processedData.find((d) => d.date === dayjsDate.format('YYYY-MM-DD'));
            /* istanbul ignore next: tooltip function implementation */
            const pnlPercent = (value * 100).toFixed(2);
            /* istanbul ignore next: tooltip function implementation */
            const totalValue = entry
                ? getNumberFormatter('en-US', 2, 2, {
                      style: 'currency',
                      currency: 'USD',
                  }).format(entry.total)
                : 'N/A';
            /* istanbul ignore next: tooltip function implementation */
            const sign = value > 0 ? '+' : '';
            /* istanbul ignore next: tooltip function implementation */
            const pnlClass = value > 0 ? 'pnl-positive' : value < 0 ? 'pnl-negative' : '';

            /* istanbul ignore next: tooltip function implementation */
            return (
                `${dayjsDate.format('MMMM D, YYYY')}<br>` +
                `<span class="${pnlClass}">P/L: ${sign}${pnlPercent}%</span><br>` +
                `Value: ${totalValue}` +
                (entry?.closed
                    ? `<br>Balance change: ${getNumberFormatter('en-US', 2, 2, { style: 'currency', currency: 'USD' }).format(entry.balanceChange)}`
                    : '')
            );
        },
    };
}

/**
 * Builds paint configuration object for CalHeatmap renderer.
 *
 * @param {Object} params
 * @returns {Object}
 */
function buildCalendarPaintConfig({
    processedData,
    valueField,
    firstMonthWithLabels,
    todayNy,
    lastDataDate,
}) {
    const config = {
        ...CALENDAR_CONFIG,
        data: {
            source: processedData,
            x: 'date',
            y: valueField,
            groupY: 'max',
        },
        date: {
            min: firstMonthWithLabels,
            timezone: 'utc',
        },
        tooltip: createCalendarTooltip(processedData),
        /* istanbul ignore next: calendar domain navigation callback in test environment */
        onMinDomainReached: (isMin) => {
            /* istanbul ignore next: calendar domain navigation callback in test environment */
            const el = /** @type {HTMLButtonElement} */ (
                document.querySelector(CALENDAR_SELECTORS.prevButton)
            );
            if (el) {
                el.disabled = isMin;
            }
        },
        /* istanbul ignore next: calendar domain navigation callback in test environment */
        onMaxDomainReached: (isMax) => {
            /* istanbul ignore next: calendar domain navigation callback in test environment */
            const el = /** @type {HTMLButtonElement} */ (
                document.querySelector(CALENDAR_SELECTORS.nextButton)
            );
            if (el) {
                el.disabled = isMax;
            }
        },
    };
    setCalendarBounds(config, todayNy, lastDataDate);
    return config;
}

/**
 * Renders error message in calendar container upon initialization failure.
 *
 * @param {Error} error
 */
function renderCalendarInitError(error) {
    logger.error('Error initializing calendar:', error);
    logger.log(error);
    const container = document.querySelector(CALENDAR_SELECTORS.container);
    if (container) {
        const p = document.createElement('p');
        p.textContent = error.message;
        if (typeof container.replaceChildren === 'function') {
            container.replaceChildren(p);
        } else {
            // Fallback for extreme environments (like partial JSDOM mocks in some test setups)
            container.textContent = '';
            if (typeof container.appendChild === 'function') {
                container.appendChild(p);
            } else {
                /* istanbul ignore next: fallback for DOM lacking appendChild */
                container.textContent = error.message;
            }
        }
    }
}

/**
 * Handles chart-loaded visibility class and entrance animations.
 */
function triggerCalendarEntrance() {
    const toggleContainer = document.querySelector(CALENDAR_SELECTORS.currencyToggle);
    if (toggleContainer) {
        const activate = () => toggleContainer.classList.add('chart-loaded');
        if (window.innerWidth <= UI_BREAKPOINTS.MOBILE) {
            window.setTimeout(activate, 200);
        } else {
            activate();
        }
    }

    // Trigger entrance animation
    if (typeof window !== 'undefined' && window.requestAnimationFrame) {
        window.requestAnimationFrame(() => {
            const wrapper = document.querySelector(CALENDAR_SELECTORS.pageWrapper);
            if (wrapper) {
                wrapper.classList.add('calendar-ready');
            }
            isInitialLoad = false;
        });
    } else {
        isInitialLoad = false;
    }
}

// --- INITIALIZATION ---

/**
 * Initializes the calendar application.
 */
export async function initCalendar() {
    try {
        // d3 and CalHeatmap are now loaded globally via script tags
        initCalendarCurrency();

        const { processedData, byDate, rates, monthlyPnl, todayNy } = await loadCalendar();
        appState.rates = rates;
        appState.monthlyPnl = monthlyPnl instanceof Map ? monthlyPnl : new Map();
        precomputeDisplayCaches(byDate, CURRENCY_SYMBOLS, appState.rates);
        rebuildFetchedMonthIndex(byDate);
        const latestMonthlyKey = getLatestMonthlyKey(appState.monthlyPnl);
        calendarByDate = byDate; // Store globally for resize handling

        const { firstMonthWithLabels, lastDataDate } = computeDataBounds(processedData);
        const cal = createCalendarRenderer();
        calendarInstance = cal; // Store for resize handling

        setupEventListeners(cal, appState, CURRENCY_SYMBOLS);

        const valueField = getValueFieldForCurrency(appState.selectedCurrency);
        basePaintConfig = buildCalendarPaintConfig({
            processedData,
            valueField,
            firstMonthWithLabels,
            todayNy,
            lastDataDate,
        });

        setVisibleEnd(homeMonth);
        appState.highlightMonthKey = latestMonthlyKey ?? formatMonthKey(monthStart(homeMonth));
        await cal.paint(basePaintConfig);
        lastFetchedAt = Date.now();
        // The entrance (wrapper slide + nav fade-in) starts only once the
        // initial render — including its staggered passes — has completed, so
        // the CSS transition plays against a settled layout.
        schedulePostPaintUpdates(
            cal,
            calendarByDate,
            appState,
            CURRENCY_SYMBOLS,
            triggerCalendarEntrance
        );
        initCalendarResponsiveHandlers();
    } catch (error) {
        renderCalendarInitError(error);
    }
}

// --- ZOOM PANE: CENTERING + LIQUID GLASS ---
// When the calendar zooms, the pane glides to the viewport center and scales
// as one composited transform (--zoom-center-shift is measured here, in the
// same microtask the class flips, so no intermediate frame paints). The
// refraction lens (bezel distortion + edge caustics) attaches to an unscaled
// overlay element sized to the zoomed bounding box after the transform settles —
// placing backdrop-filter on the transformed wrapper causes Chromium to evaluate
// feImage at unscaled border-box dimensions, cutting the lens off mid-pane.
// Disposed on zoom-out so the unzoomed wrapper stays untouched.
let zoomRefraction = null;
let zoomRefractionTimer = null;
let zoomLensOverlay = null;
const ZOOM_SETTLE_MS = 600; // 0.55s CSS transition + 50ms buffer

function initCalendarZoomPane() {
    const wrapper = /** @type {HTMLElement} */ (
        document.querySelector(CALENDAR_SELECTORS.pageWrapper)
    );
    if (!wrapper) {
        return;
    }

    const centerZoomedPane = () => {
        // Layout coordinates (offset* ignores transforms), so the measurement
        // is correct even when re-zooming mid-transition.
        let layoutTop = 0;
        let node = wrapper;
        while (node) {
            layoutTop += node.offsetTop;
            node = /** @type {HTMLElement} */ (node.offsetParent);
        }
        const layoutCenterY = layoutTop + wrapper.offsetHeight / 2 - window.scrollY;
        const shiftY = Math.round(window.innerHeight / 2 - layoutCenterY);
        wrapper.style.setProperty('--zoom-center-shift', `${shiftY}px`);
    };

    const updateOverlayGeometry = () => {
        if (!zoomLensOverlay || !wrapper.classList.contains('zoomed')) {
            return;
        }
        const rect = wrapper.getBoundingClientRect();
        zoomLensOverlay.style.left = `${Math.round(rect.left)}px`;
        zoomLensOverlay.style.top = `${Math.round(rect.top)}px`;
        zoomLensOverlay.style.width = `${Math.round(rect.width)}px`;
        zoomLensOverlay.style.height = `${Math.round(rect.height)}px`;
        if (zoomRefraction) {
            zoomRefraction.update();
        }
    };

    const syncZoomRefraction = () => {
        const isZoomed = wrapper.classList.contains('zoomed');
        if (isZoomed && !zoomRefraction && !zoomRefractionTimer) {
            centerZoomedPane();
            zoomRefractionTimer = window.setTimeout(() => {
                zoomRefractionTimer = null;
                if (!wrapper.classList.contains('zoomed')) {
                    return;
                }
                if (!zoomLensOverlay) {
                    zoomLensOverlay = document.createElement('div');
                    zoomLensOverlay.id = 'calendar-zoom-lens';
                    zoomLensOverlay.setAttribute('aria-hidden', 'true');
                    zoomLensOverlay.style.position = 'fixed';
                    zoomLensOverlay.style.pointerEvents = 'none';
                    zoomLensOverlay.style.borderRadius = '8px';
                    zoomLensOverlay.style.zIndex = '99';
                    document.body.appendChild(zoomLensOverlay);
                }
                const rect = wrapper.getBoundingClientRect();
                zoomLensOverlay.style.left = `${Math.round(rect.left)}px`;
                zoomLensOverlay.style.top = `${Math.round(rect.top)}px`;
                zoomLensOverlay.style.width = `${Math.round(rect.width)}px`;
                zoomLensOverlay.style.height = `${Math.round(rect.height)}px`;
                try {
                    zoomRefraction = new LiquidGlassRefraction(
                        zoomLensOverlay,
                        CALENDAR_ZOOM_REFRACTION
                    );
                } catch (e) {
                    logger.error('Failed to initialize zoom pane effects:', e);
                    zoomRefraction = null;
                }
            }, ZOOM_SETTLE_MS);
        } else if (!isZoomed) {
            if (zoomRefractionTimer) {
                window.clearTimeout(zoomRefractionTimer);
                zoomRefractionTimer = null;
            }
            if (zoomRefraction) {
                zoomRefraction.dispose();
                zoomRefraction = null;
            }
            if (zoomLensOverlay) {
                zoomLensOverlay.remove();
                zoomLensOverlay = null;
            }
        }
    };

    const handleResize = () => {
        if (wrapper.classList.contains('zoomed')) {
            centerZoomedPane();
            updateOverlayGeometry();
        }
    };
    window.addEventListener('resize', handleResize);

    const observer = new window.MutationObserver(syncZoomRefraction);
    observer.observe(wrapper, {
        attributes: true,
        attributeFilter: ['class'],
    });

    syncZoomRefraction();

    window.addEventListener('beforeunload', () => {
        observer.disconnect();
        window.removeEventListener('resize', handleResize);
        if (zoomRefractionTimer) {
            window.clearTimeout(zoomRefractionTimer);
            zoomRefractionTimer = null;
        }
        if (zoomRefraction) {
            zoomRefraction.dispose();
            zoomRefraction = null;
        }
        if (zoomLensOverlay) {
            zoomLensOverlay.remove();
            zoomLensOverlay = null;
        }
    });
}

// --- START ---
// Avoid auto-running during Jest tests to prevent async side-effects
export function autoInitCalendar() {
    if (!(typeof process !== 'undefined' && process.env && process.env.NODE_ENV === 'test')) {
        initCalendar().then(() => {
            initCalendarZoomPane();
        });
    }
}

export const __testables = {
    get isInitialLoad() {
        return isInitialLoad;
    },
    set isInitialLoad(value) {
        isInitialLoad = value;
    },
    resetInitialLoadState: () => {
        isInitialLoad = true;
    },
    queuePostPaintFrame,
    schedulePostPaintUpdates,
    initCalendarZoomPane,
};

// Auto-initialize the calendar
autoInitCalendar();

// Refresh data when the app returns to foreground after 60+ seconds (iOS PWA resume)
document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && Date.now() - lastFetchedAt >= 60_000) {
        refreshCalendarData(basePaintConfig?.date?.start);
    }
});

// iOS PWA bfcache restore — more reliable than visibilitychange on iOS
window.addEventListener('pageshow', (event) => {
    if (event.persisted && Date.now() - lastFetchedAt >= 60_000) {
        refreshCalendarData(basePaintConfig?.date?.start);
    }
});
