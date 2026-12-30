/**
 * Converts an instant to a New York wall-clock date.
 * @returns {Date} The date and time in New York.
 */
export const getNyDate = (() => {
    /** @type {Intl.DateTimeFormat | null} */
    let formatter = null;
    return (instant = new Date()) => {
        if (!formatter) {
            formatter = new Intl.DateTimeFormat('en-US', {
                timeZone: 'America/New_York',
                year: 'numeric',
                month: 'numeric',
                day: 'numeric',
                hour: 'numeric',
                minute: 'numeric',
                second: 'numeric',
                hour12: false,
            });
        }
        const parts = formatter.formatToParts(instant);
        let year, month, day, hour, minute, second;
        for (const p of parts) {
            if (p.type === 'year') {
                year = p.value;
            } else if (p.type === 'month') {
                month = p.value.padStart(2, '0');
            } else if (p.type === 'day') {
                day = p.value.padStart(2, '0');
            } else if (p.type === 'hour') {
                hour = p.value === '24' ? '00' : p.value.padStart(2, '0');
            } else if (p.type === 'minute') {
                minute = p.value.padStart(2, '0');
            } else if (p.type === 'second') {
                second = p.value.padStart(2, '0');
            }
        }
        return new Date(`${year}-${month}-${day}T${hour}:${minute}:${second}`);
    };
})();

/**
 * Checks if a given date is a US market holiday.
 * Uses simplified rules for core US market holidays.
 * @param {Date} date The date to check.
 * @returns {boolean} True if it is a holiday.
 */
// Helper: nth day of week in month (e.g., 3rd Monday)
/**
 * @param {Date} date
 * @param {number} n
 * @param {number} targetDayOfWeek
 * @returns {boolean}
 */
function isNthDayOfWeek(date, n, targetDayOfWeek) {
    return date.getDay() === targetDayOfWeek && Math.ceil(date.getDate() / 7) === n;
}

// Helper: Last day of week in month
/**
 * @param {Date} date
 * @param {number} targetDayOfWeek
 * @returns {boolean}
 */
function isLastDayOfWeek(date, targetDayOfWeek) {
    const d = new Date(date.getTime());
    d.setDate(d.getDate() + 7);
    return date.getDay() === targetDayOfWeek && d.getMonth() !== date.getMonth();
}

// Static dates (or observed on nearest weekday)
/**
 * @param {Date} date
 * @param {number} targetMonth
 * @param {number} targetDay
 * @returns {boolean}
 */
function checkStaticHoliday(date, targetMonth, targetDay) {
    const month = date.getMonth();
    const day = date.getDate();
    const dayOfWeek = date.getDay();

    if (month === targetMonth) {
        if (day === targetDay) {
            return true;
        }
        // Observed on Friday if holiday falls on Saturday
        if (day === targetDay - 1 && dayOfWeek === 5) {
            return true;
        }
        // Observed on Monday if holiday falls on Sunday
        if (day === targetDay + 1 && dayOfWeek === 1) {
            return true;
        }
    }
    return false;
}

/**
 * @param {number} year
 * @returns {Date}
 */
function getGoodFriday(year) {
    const a = year % 19;
    const b = Math.floor(year / 100);
    const c = year % 100;
    const d = Math.floor(b / 4);
    const e = b % 4;
    const f = Math.floor((b + 8) / 25);
    const g = Math.floor((b - f + 1) / 3);
    const h = (19 * a + b - d - g + 15) % 30;
    const i = Math.floor(c / 4);
    const k = c % 4;
    const l = (32 + 2 * e + 2 * i - h - k) % 7;
    const m = Math.floor((a + 11 * h + 22 * l) / 451);
    const n = Math.floor((h + l - 7 * m + 114) / 31);
    const p = (h + l - 7 * m + 114) % 31;
    const easter = new Date(year, n - 1, p + 1);
    return new Date(easter.getFullYear(), easter.getMonth(), easter.getDate() - 2);
}

/**
 * @param {number} month
 * @param {Date} date
 * @returns {boolean}
 */
function isNthDayHoliday(month, date) {
    if (month === 0 && isNthDayOfWeek(date, 3, 1)) {
        return true;
    }
    if (month === 1 && isNthDayOfWeek(date, 3, 1)) {
        return true;
    }
    if (month === 8 && isNthDayOfWeek(date, 1, 1)) {
        return true;
    }
    if (month === 10 && isNthDayOfWeek(date, 4, 4)) {
        return true;
    }
    return false;
}

/**
 * @param {Date} date
 * @returns {boolean}
 */
function isDynamicHoliday(date) {
    const month = date.getMonth();
    if (isNthDayHoliday(month, date)) {
        return true;
    }
    if (month === 4 && isLastDayOfWeek(date, 1)) {
        return true;
    }
    return false;
}

/**
 * Checks if a given date is a US market holiday.
 * Uses simplified rules for core US market holidays.
 * @param {Date} date The date to check.
 * @returns {boolean} True if it is a holiday.
 */
function isMarketHoliday(date) {
    const month = date.getMonth();
    const day = date.getDate();

    // NYSE remains open on Dec 31 when Jan 1 falls on Saturday.
    const year = date.getFullYear();
    if (checkStaticHoliday(date, 0, 1)) {
        return true;
    }
    if (
        (year === 2018 && month === 11 && day === 5) ||
        (year === 2025 && month === 0 && day === 9)
    ) {
        return true;
    }
    if (year >= 2022 && checkStaticHoliday(date, 5, 19)) {
        return true;
    }
    if (checkStaticHoliday(date, 6, 4)) {
        return true;
    }
    if (checkStaticHoliday(date, 11, 25)) {
        return true;
    }

    const goodFriday = getGoodFriday(date.getFullYear());
    if (month === goodFriday.getMonth() && day === goodFriday.getDate()) {
        return true;
    }

    return isDynamicHoliday(date);
}

/**
 * Checks if a given date (in NY timezone) is a trading day.
 * Trading days are Monday-Friday, excluding major US holidays.
 * @param {Date} date The date to check (should be in NY timezone).
 * @returns {boolean} True if it's a trading day.
 */
export function isTradingDay(date) {
    const dayOfWeek = date.getDay(); // 0 = Sunday, 6 = Saturday

    // Check if it's a weekend
    if (dayOfWeek === 0 || dayOfWeek === 6) {
        return false; // Sunday or Saturday
    }

    if (isMarketHoliday(date)) {
        return false;
    }

    return true; // Monday through Friday
}

/**
 * Resolves the effective trading session date for a NY wall-clock date under
 * 23/5 trading hours. Sun–Thu from 21:00 ET onward belong to the next
 * calendar day's trading session.
 * @param {Date} [nyDate=getNyDate()] NY wall-clock Date.
 * @returns {Date} Effective trading session Date in NY wall-clock domain.
 */
export function getEffectiveTradingDate(nyDate = getNyDate()) {
    const effective = new Date(nyDate.getTime());
    const dayOfWeek = effective.getDay();
    if (dayOfWeek >= 0 && dayOfWeek <= 4 && effective.getHours() >= 21) {
        effective.setDate(effective.getDate() + 1);
    }
    return effective;
}

/**
 * Gets the current NY date only if it's a trading day, otherwise returns null.
 * @param {Date|null} [dateOverride] - Optional date to check instead of current NY date
 * @returns {Date|null} The current date in New York if it's a trading day, null otherwise.
 */
/**
 * UTC-domain only: extracts the UTC calendar day. Correct for dates built
 * with `Date.UTC(...)` / parsed from bare ISO strings. For dates carrying
 * LOCAL calendar semantics (e.g. from `normalizeDateOnly`/`parseLocalDate`),
 * use {@link toLocalIsoDate} — this one lands on the previous day in UTC+
 * timezones (see docs/testing-notes.md § Timezone).
 * @param {unknown} date
 * @returns {string}
 */
export function toIsoDate(date) {
    if (!(date instanceof Date) || Number.isNaN(date.getTime())) {
        return '';
    }
    // eslint-disable-next-line no-restricted-syntax -- UTC-domain by contract (see JSDoc)
    return date.toISOString().split('T')[0];
}

/**
 * Formats a Date as YYYY-MM-DD using its LOCAL calendar components.
 * Use this (never `toISOString()`) for day keys / display of dates that were
 * normalized to local midnight.
 * @param {unknown} date
 * @returns {string}
 */
export function toLocalIsoDate(date) {
    if (!(date instanceof Date) || Number.isNaN(date.getTime())) {
        return '';
    }
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}

/**
 * @param {unknown} value
 * @returns {number | null}
 */
export function parseYearFromDate(value) {
    if (!value || (typeof value !== 'string' && !(value instanceof Date))) {
        return null;
    }
    if (value instanceof Date) {
        return value.getUTCFullYear();
    }
    const match = String(value).match(/^\s*(\d{4})/);
    if (!match) {
        return null;
    }
    const year = Number.parseInt(match[1], 10);
    return Number.isFinite(year) ? year : null;
}

/**
 * @param {unknown} token
 * @param {unknown} [fallbackYear]
 * @returns {{year: number, quarter: number} | null}
 */
export function parseQuarterToken(token, fallbackYear) {
    if (typeof token !== 'string') {
        return null;
    }
    const explicit = token.match(/^\s*(\d{4})q([1-4])\s*$/i);
    if (explicit) {
        return {
            year: Number.parseInt(explicit[1], 10),
            quarter: Number.parseInt(explicit[2], 10),
        };
    }
    const simple = token.match(/^\s*q([1-4])\s*$/i);
    if (simple && typeof fallbackYear === 'number' && Number.isFinite(fallbackYear)) {
        return {
            year: fallbackYear,
            quarter: Number.parseInt(simple[1], 10),
        };
    }
    return null;
}

/**
 * @param {unknown} year
 * @param {unknown} quarter
 * @param {string} [mode]
 * @returns {{from: string | null, to: string | null}}
 */
export function resolveQuarterRange(year, quarter, mode = 'full') {
    if (
        typeof year !== 'number' ||
        typeof quarter !== 'number' ||
        !Number.isFinite(year) ||
        !Number.isFinite(quarter)
    ) {
        return { from: null, to: null };
    }
    const startDate = new Date(Date.UTC(year, (quarter - 1) * 3, 1));
    const nextQuarter = new Date(Date.UTC(year, quarter * 3, 1));
    const endDate = new Date(nextQuarter.getTime() - 24 * 60 * 60 * 1000);

    const from = toIsoDate(startDate);
    const to = toIsoDate(endDate);

    if (mode === 'start') {
        return { from, to: null };
    }
    if (mode === 'end') {
        return { from: null, to };
    }
    return { from, to };
}

/**
 * @param {string | number | Date | null | undefined | false} input
 * @returns {Date | null}
 */
export function normalizeDateOnly(input) {
    if (!input) {
        return null;
    }
    if (typeof input === 'string') {
        // Bare YYYY-MM-DD strings are calendar dates: construct at LOCAL
        // midnight. new Date('YYYY-MM-DD') parses as UTC midnight, which
        // flooring to local midnight shifts to the PREVIOUS day in UTC−
        // timezones (see docs/testing-notes.md § Timezone).
        const match = input.match(/^\s*(\d{4})-(\d{2})-(\d{2})\s*$/);
        if (match) {
            return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
        }
    }
    const date = new Date(input);
    if (Number.isNaN(date.getTime())) {
        return null;
    }
    date.setHours(0, 0, 0, 0);
    return date;
}
