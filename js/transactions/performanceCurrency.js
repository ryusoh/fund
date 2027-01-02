import { convertBetweenCurrencies } from './utils.js';

// A real zero can mean a total loss. Missing or malformed observations cannot.
export function performanceLevel(value) {
    if (typeof value === 'string' && value.trim() !== '') {
        return Number(value);
    }
    return Number.isFinite(value) ? value : NaN;
}

// A fund's linked level already accounts for the FX basis of opening capital
// and new deposits. Benchmarks and legacy series only have a quoted level.
export function performancePoints(points, source, target) {
    if (target !== 'USD' && points.some((p) => p.wealth)) {
        const local = [];
        for (const point of points) {
            const value = point.wealth?.[target];
            if (Number.isFinite(value)) {
                local.push({ ...point, value });
            } else if (!point.provisional) {
                return [];
            }
        }
        return local;
    }
    const converted = [];
    for (const point of points) {
        const level = performanceLevel(point?.value);
        if (Number.isFinite(level)) {
            converted.push({
                ...point,
                value: convertBetweenCurrencies(level, source, point.date, target),
            });
        }
    }
    return converted;
}

// Intraday repricing is only allowed for the unchanged closing basket.
export function liveWealth(base, factor, rates) {
    if (!base.wealth) {
        return {};
    }
    const wealth = {};
    for (const [code, level] of Object.entries(base.wealth)) {
        if (!Number.isFinite(level)) {
            continue;
        }
        const prior = base.closingFx?.[code];
        const rate = rates?.[code];
        const next = (level * factor * rate) / prior;
        if (rate > 0 && prior > 0 && Number.isFinite(next)) {
            wealth[code] = next;
        }
    }
    return { wealth };
}
