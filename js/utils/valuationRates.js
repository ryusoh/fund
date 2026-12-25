/** @typedef {import('../types/data-contracts.js').AnalysisTickerPayload['derived']} Derived */

/** @param {number|null} value */
export const percent = (value) =>
    value !== null && Number.isFinite(value) ? `${(value * 100).toFixed(2)}%` : 'n/a';
/** @param {number} value */
export const dollars = (value) => `$${value.toFixed(2)}`;

/**
 * @param {string | undefined} day
 * @param {number} maxAge
 */
function fresh(day, maxAge) {
    if (!day) {
        return false;
    }
    const age = Date.parse(new Date().toISOString().slice(0, 10)) - Date.parse(day);
    return age >= 0 && age <= maxAge * 86400000;
}

/**
 * @param {Derived['fundamental']} row
 * @returns {row is NonNullable<Derived['fundamental']>}
 */
function validMetrics(row) {
    return Number.isFinite(row?.fair) && Number.isFinite(row?.cagr);
}

/** @param {Derived | undefined} derived */
export function readRateSnapshot(derived) {
    const info = derived?.rateSensitivity;
    if (!info || info.error) {
        return { error: info?.error || 'Rate snapshot unavailable' };
    }
    const { fundamental, marketAdjusted } = derived;
    const { rates, maxAgeDays, priceDate, price } = info;
    if (!rates || !fresh(rates.date, maxAgeDays)) {
        return { error: 'Treasury data stale. Awaiting refresh.' };
    }
    if (!fresh(priceDate, maxAgeDays)) {
        return { error: 'Stale price' };
    }
    if (
        !validMetrics(fundamental) ||
        !validMetrics(marketAdjusted) ||
        typeof price !== 'number' ||
        !Number.isFinite(price) ||
        ![rates.cash, rates.ten, rates.twenty].every(Number.isFinite)
    ) {
        return { error: 'Rate snapshot unavailable' };
    }
    return { ...info, rates, price, fundamental, marketAdjusted };
}

/** @param {ReturnType<typeof readRateSnapshot>} row */
export function rateComparison(row) {
    if (!('fundamental' in row)) {
        return `Rates · ${row.error}`;
    }
    const { fundamental: base, marketAdjusted: daily } = row;
    return [
        `Rates ${row.rates.date} · Policy → ${row.auto ? 'auto' : 'market'} · ${dollars(row.price)} on ${row.priceDate}`,
        `Fair ${dollars(base.fair)} → ${dollars(daily.fair)} · CAGR ${percent(base.cagr)} → ${percent(daily.cagr)}`,
        `Scaled Kelly before caps ${percent(base.kelly)} → ${percent(daily.kelly)}`,
        ...Object.values(row.auto?.alerts || {}).map((msg) => `Alert · ${msg}`),
    ].join('\n');
}
