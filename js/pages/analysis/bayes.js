/**
 * Compute Brier score for resolved predictions.
 * Each declared dependence group contributes its mean loss once.
 * Perfect predictions score 0. A constant 50% forecast scores 0.25.
 *
 * @param {Array<{ resolved?: boolean, outcome?: boolean | number | null, probability?: number, [key: string]: unknown }>} [predictions] - Array of prediction objects
 * @returns {{ count: number, independentGroups: number, brierScore: number, resolved: Array<Record<string, unknown>> } | null}
 */
export function computeBrierScore(predictions = []) {
    if (!Array.isArray(predictions) || predictions.length === 0) {
        return null;
    }

    const groups = new Map();
    const resolved = [];
    for (const item of predictions) {
        if (
            item?.resolved !== true ||
            item.outcome == null ||
            ![true, false, 0, 1].includes(item.outcome) ||
            typeof item.probability !== 'number' ||
            !Number.isFinite(item.probability) ||
            item.probability < 0 ||
            item.probability > 1
        ) {
            continue;
        }
        resolved.push(item);
        const key = item.independenceGroup ? String(item.independenceGroup) : Symbol();
        const group = groups.get(key) || { total: 0, count: 0 };
        group.total += (item.probability - Number(item.outcome)) ** 2;
        group.count++;
        groups.set(key, group);
    }
    if (!groups.size) {
        return null;
    }
    let total = 0;
    for (const group of groups.values()) {
        total += group.total / group.count;
    }
    const brierScore = total / groups.size;
    return {
        count: resolved.length,
        independentGroups: groups.size,
        brierScore: Number(brierScore.toFixed(4)),
        resolved,
    };
}
