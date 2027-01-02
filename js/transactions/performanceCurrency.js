import { convertBetweenCurrencies } from './utils.js';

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
    return points.map((p) => ({
        ...p,
        value: convertBetweenCurrencies(Number(p.value), source, p.date, target),
    }));
}

// Intraday repricing is only allowed for the unchanged closing basket.
export function liveWealth(base, factor, rates) {
    if (!base.wealth) {
        return {};
    }
    const wealth = {};
    for (const [code, level] of Object.entries(base.wealth)) {
        const prior = base.closingFx?.[code];
        const rate = rates?.[code];
        const next = (level * factor * rate) / prior;
        if (rate > 0 && prior > 0 && Number.isFinite(next)) {
            wealth[code] = next;
        }
    }
    return { wealth };
}
