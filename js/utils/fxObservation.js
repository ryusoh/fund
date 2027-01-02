/** @typedef {Record<string, { date?: string }>} FxObservations */

/** @param {string | undefined} day */
function dayNumber(day) {
    if (!day || !/^\d{4}-\d{2}-\d{2}$/.test(day)) {
        return NaN;
    }
    const time = Date.parse(day);
    return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === day
        ? time / 86400000
        : NaN;
}

/**
 * Carry rates for at most four calendar days from the original observation.
 * Older snapshots without per-currency evidence recorded the oldest day in UTC.
 * @param {{base?: string, rates?: Record<string, number>, observations?: FxObservations, last_updated?: string | null} | null} snapshot
 * @param {string} session
 * @returns {Record<string, number>}
 */
export function liveFxRates(snapshot, session) {
    /** @type {Record<string, number>} */
    const rates = { USD: 1 };
    if (!snapshot?.rates || (snapshot.base ?? 'USD') !== 'USD' || (snapshot.rates.USD ?? 1) !== 1) {
        return rates;
    }
    const target = dayNumber(session);
    const stamp = snapshot.last_updated;
    const legacyDay =
        typeof stamp === 'string' && Number.isFinite(Date.parse(stamp))
            ? stamp.slice(0, 10)
            : undefined;
    for (const [key, rate] of Object.entries(snapshot.rates)) {
        const code = key.toUpperCase();
        const observed =
            snapshot.observations === undefined ? legacyDay : snapshot.observations?.[code]?.date;
        const age = target - dayNumber(observed);
        if (Number.isFinite(rate) && rate > 0 && age >= 0 && age <= 4 && code !== 'USD') {
            rates[code] = rate;
        }
    }
    return rates;
}
