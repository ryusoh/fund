/** A held underwriting export contains USD per share, inclusive of distributions. */
function matchesScenario(scenario, anchor) {
    return (
        Array.isArray(anchor) &&
        scenario.growth?.nearTermYears === 2 &&
        scenario.prob === anchor[0] &&
        scenario.growth.nearTermCagr === anchor[1] &&
        scenario.growth.epsCagr === anchor[2] &&
        scenario.valuation?.exitPe === anchor[3]
    );
}

const roles = ['bull', 'base', 'bear'];
const branches = ['open', 'close'];

function validPair(rows, role, anchor) {
    const pair = rows.filter((row) => row?.case === role);
    return (
        pair.length === 2 &&
        branches.every((branch) => pair.some((row) => row.branch === branch)) &&
        pair.every(
            (row) =>
                Number.isFinite(row.prob) &&
                row.prob > 0 &&
                Number.isFinite(row.value) &&
                row.value > 0
        ) &&
        Math.abs(pair[0].prob + pair[1].prob - anchor[0]) < 1e-9
    );
}

function eventOutcome(prob, value, price, years) {
    const multiple = value / price;
    return {
        prob,
        terminalTotalValue: value,
        terminalPrice: null,
        multiple,
        totalReturnCagr: multiple ** (1 / years) - 1,
    };
}

// Condition on the operating case before annualizing. The deal odds can differ by case.
function displayCase(rows, role, price, horizon) {
    const pair = rows.filter((row) => row.case === role);
    const prob = pair.reduce((sum, row) => sum + row.prob, 0);
    const value = pair.reduce((sum, row) => sum + row.prob * row.value, 0) / prob;
    return {
        id: role,
        name: role[0].toUpperCase() + role.slice(1),
        ...eventOutcome(prob, value, price, horizon),
    };
}

function timing(plan, config) {
    const quote = Date.parse(config.priceAsOf ?? config.market?.marketDataUpdatedAt);
    const start = Date.parse(plan.asOf);
    const end = Date.parse(plan.reviewBy);
    const dist = plan.distribution;
    const exDate = Date.parse(dist?.date);
    if (
        !(
            quote >= start - 86400000 &&
            quote < end &&
            end > start &&
            exDate > start &&
            exDate < end
        ) ||
        !Number.isFinite(dist.amount) ||
        dist.amount < 0
    ) {
        return null;
    }
    return {
        elapsed: Math.max(0, Math.floor((quote - start) / 86400000)) / 365.2425,
        paid: quote >= exDate ? dist.amount : 0,
    };
}

function matchesVintage(scenarios, anchors) {
    return roles.every((role) => {
        const scenario = scenarios.find((item) => item.id === role);
        return scenario && matchesScenario(scenario, anchors?.[role]);
    });
}

function validMass(rows, closeProbability) {
    const mass = (branch) =>
        rows.filter((x) => x.branch === branch).reduce((a, x) => a + x.prob, 0);
    return (
        Number.isFinite(closeProbability) &&
        Math.abs(mass('close') - closeProbability) < 1e-9 &&
        Math.abs(mass('open') + closeProbability - 1) < 1e-9
    );
}

export function eventView(config, scenarios, meta) {
    const plan = config.eventForecast;
    const exit = plan?.exits?.[meta.horizon];
    const years = exit?.elapsedYears;
    const rows = exit?.outcomes;
    if (
        !plan ||
        plan.symbol !== config.symbol ||
        plan.eps !== meta.eps ||
        !Number.isFinite(years) ||
        Math.abs(years - meta.horizon) > 0.52 ||
        !Array.isArray(rows) ||
        rows.length !== 6 ||
        scenarios.length !== 3
    ) {
        return null;
    }
    if (
        ![plan.anchors, plan.originalAnchors].some((anchors) => matchesVintage(scenarios, anchors))
    ) {
        return null;
    }
    for (const role of roles) {
        const anchor = plan.anchors?.[role];
        if (!Array.isArray(anchor) || !validPair(rows, role, anchor)) {
            return null;
        }
    }
    return reprice(plan, timing(plan, config), years, rows, meta);
}

function reprice(plan, dates, years, rows, meta) {
    if (
        !dates ||
        !validMass(rows, plan.closeProbability) ||
        years <= dates.elapsed ||
        rows.some((row) => row.value <= dates.paid)
    ) {
        return null;
    }
    const horizon = years - dates.elapsed;
    const remaining = rows.map((row) => ({ ...row, value: row.value - dates.paid }));
    return {
        horizon,
        outcomes: remaining.map((row) => eventOutcome(row.prob, row.value, meta.price, horizon)),
        displayOutcomes: roles.map((role) => displayCase(remaining, role, meta.price, horizon)),
        hold: 'Quarterly validation pending · ' + plan.asOf,
    };
}
