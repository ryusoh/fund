import { isTradingDay, toLocalIsoDate } from '../utils/date.js';

function sessionDate(iso) {
    if (typeof iso !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
        return null;
    }
    const date = new Date(`${iso}T12:00:00`);
    return Number.isFinite(date.getTime()) && toLocalIsoDate(date) === iso && isTradingDay(date)
        ? date
        : null;
}

export function nextSessionAfter(iso) {
    const date = new Date(`${iso}T12:00:00`);
    if (!Number.isFinite(date.getTime()) || toLocalIsoDate(date) !== iso) {
        return null;
    }
    do {
        date.setDate(date.getDate() + 1);
    } while (!isTradingDay(date));
    return toLocalIsoDate(date);
}

/**
 * Restore the published close under a same-day overlay and omit live-only points.
 * @param {Array<{date:string,value:number,carried?:boolean,provisional?:boolean,settledValue?:number}>} points
 */
export function publishedPoints(points) {
    if (!Array.isArray(points)) {
        return [];
    }
    if (points.every((p) => p && !p.provisional && p.settledValue === undefined)) {
        return points;
    }
    const result = [];
    for (const point of points) {
        if (Number.isFinite(point?.settledValue)) {
            result.push({
                date: point.date,
                value: point.settledValue,
                ...(point.carried ? { carried: true } : {}),
            });
        } else if (point && !point.provisional && point.settledValue === undefined) {
            result.push(point);
        }
    }
    return result;
}

/**
 * Sample closes on the US reporting calendar. A missing trading day breaks both
 * adjacent returns and resets the observation count for rolling statistics.
 * @param {Array<{date:string,value:number,carried?:boolean,provisional?:boolean}>} points
 * @param {(value:number, date:string) => number} [convert]
 * @param {boolean} [wealth] Accept a total loss only on a wealth index.
 */
export function sessionReturns(points, convert = (value) => value, wealth = false) {
    if (!Array.isArray(points) || points.length < 2) {
        return [];
    }
    const sorted = publishedPoints(points)
        .filter((point) => !point?.carried && sessionDate(point?.date))
        .sort((a, b) => a.date.localeCompare(b.date));
    const returns = [];
    /** @type {{date:string, value:number} | null} */
    let previous = null;
    let run = 0;
    for (const { date, value } of sorted) {
        if (previous?.date === date) {
            return [];
        }
        const level = Number.isFinite(value) ? convert(value, date) : NaN;
        if (
            previous &&
            previous.value > 0 &&
            Number.isFinite(level) &&
            (level > 0 || (wealth && value === 0 && level === 0)) &&
            date === nextSessionAfter(previous.date)
        ) {
            run += 1;
            returns.push({ date, value: level / previous.value - 1, run });
        } else {
            run = 0;
        }
        previous = { date, value: Number.isFinite(level) ? level : 0 };
    }
    return returns;
}

/** Annualized sample standard deviation in percent, using 90 consecutive returns. */
export function rollingVolatility(points, convert, wealth = false) {
    const returns = sessionReturns(points, convert, wealth);
    const result = [];
    const size = 90;
    for (let i = size - 1; i < returns.length; i++) {
        if (returns[i].run < size) {
            continue;
        }
        let count = 0;
        let mean = 0;
        let m2 = 0;
        for (let j = i - size + 1; j <= i; j++) {
            const delta = returns[j].value - mean;
            count += 1;
            mean += delta / count;
            m2 += delta * (returns[j].value - mean);
        }
        result.push({ date: returns[i].date, value: 100 * Math.sqrt((252 * m2) / (size - 1)) });
    }
    return result;
}
