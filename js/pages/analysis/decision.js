import { eventView } from './eventModel.js';
import { computeBrierScore } from './bayes.js';

/** @typedef {import('@js/types/data-contracts').AnalysisTickerPayload} AnalysisTickerPayload */
/** @typedef {import('@js/types/data-contracts').EventFlagItem} EventFlagItem */

export const GH7_NODES = [
    -3.7504397177, -2.3667594107, -1.1544053947, 0.0, 1.1544053947, 2.3667594107, 3.7504397177,
];

export const GH7_WEIGHTS = [
    0.0005482688559722135, 0.03075712396758647, 0.24012317860501278, 0.4571428571428571,
    0.24012317860501278, 0.03075712396758647, 0.0005482688559722135,
];

export const DEFAULT_RISK_FREE_RATE = 0.04;
export const KELLY_FRACTION_CAP = 1;
export const DEFAULT_MAX_DRAWDOWN = 0.3;
export const DEFAULT_DRAWDOWN_TOLERANCE = 0.05;

const DAY_MS = 86_400_000;
const STALE_AGE_MS = 7 * DAY_MS;
const FILING_ACTIVE_DAYS = 30;
const NEAR_BOUNDARY_PCT = 0.02;

function isFiniteNumber(value) {
    return typeof value === 'number' && Number.isFinite(value);
}

function toFiniteNumber(value) {
    if (value === null || value === undefined || value === '' || typeof value === 'boolean') {
        return null;
    }
    const num = Number(value);
    return Number.isFinite(num) ? num : null;
}

function pickFiniteNumber(candidates, fallback = null) {
    for (let i = 0; i < candidates.length; i++) {
        const val = toFiniteNumber(candidates[i]);
        if (val !== null) {
            return val;
        }
    }
    return fallback;
}

function formatUtcIsoDate(ms) {
    const dt = new Date(ms);
    const year = dt.getUTCFullYear();
    const month = String(dt.getUTCMonth() + 1).padStart(2, '0');
    const day = String(dt.getUTCDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

function parseIsoDayMs(value) {
    if (typeof value !== 'string') {
        return null;
    }
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value.trim());
    if (!match) {
        return null;
    }
    const year = Number(match[1]);
    const month = Number(match[2]);
    const day = Number(match[3]);
    const ms = Date.UTC(year, month - 1, day);
    const check = new Date(ms);
    if (
        check.getUTCFullYear() !== year ||
        check.getUTCMonth() !== month - 1 ||
        check.getUTCDate() !== day
    ) {
        return null;
    }
    return ms;
}

function parseTimestampMs(value) {
    if (typeof value !== 'string' || !value.trim()) {
        return null;
    }
    const parsed = Date.parse(value);
    return Number.isFinite(parsed) ? parsed : null;
}

function getObjectField(obj, key) {
    if (obj && typeof obj === 'object') {
        const val = obj[key];
        if (val && typeof val === 'object') {
            return val;
        }
    }
    return {};
}

function getPreferences(config) {
    const model = getObjectField(config, 'model');
    return getObjectField(model, 'preferences');
}

function getOverrides(config) {
    return getObjectField(getPreferences(config), 'overrides');
}

export function getBenchmarkRate(config) {
    const prefs = getPreferences(config);
    const benchmark = prefs.benchmark;
    if (benchmark && typeof benchmark === 'object') {
        return pickFiniteNumber([benchmark.value], 0.065);
    }
    return pickFiniteNumber([benchmark], 0.065);
}

export function getEffectivePrice(config) {
    const overrides = getOverrides(config);
    if (overrides.price !== null && overrides.price !== undefined && overrides.price !== '') {
        const overridePrice = toFiniteNumber(overrides.price);
        return overridePrice ?? 0;
    }
    const market = getObjectField(config, 'market');
    return pickFiniteNumber([market.price], 0);
}

export function getEffectiveEps(config) {
    const overrides = getOverrides(config);
    if (overrides.eps !== null && overrides.eps !== undefined && overrides.eps !== '') {
        const overrideEps = toFiniteNumber(overrides.eps);
        return overrideEps ?? 0;
    }
    const market = getObjectField(config, 'market');
    return pickFiniteNumber([market.eps], 0);
}

export function getEffectiveVolatility(config) {
    const overrides = getOverrides(config);
    const risk = getObjectField(config, 'risk');
    const market = getObjectField(config, 'market');
    const candidates = [overrides.volatility, risk.volatility, market.volatility];
    for (let i = 0; i < candidates.length; i++) {
        const raw = candidates[i];
        if (raw === null || raw === undefined || raw === '') {
            continue;
        }
        const num = toFiniteNumber(raw);
        if (num !== null && num >= 0) {
            return num;
        }
        return null;
    }
    return null;
}

export function getEffectiveDividendRate(config) {
    const market = getObjectField(config, 'market');
    const raw = market.dividendYield;
    if (raw === null || raw === undefined || raw === '') {
        return 0;
    }
    const num = toFiniteNumber(raw);
    if (num === null) {
        return null;
    }
    return Math.min(0.25, Math.max(0, num / 100));
}

export function isRetiredScenario(scenario) {
    const rawName = scenario && scenario.name ? scenario.name : '';
    return String(rawName).trim().toUpperCase().startsWith('RETIRED');
}

export function getLatestJournalEntry(journal) {
    if (!Array.isArray(journal) || journal.length === 0) {
        return null;
    }
    const indexed = [];
    for (let i = 0; i < journal.length; i++) {
        const entry = journal[i];
        if (entry && typeof entry === 'object') {
            indexed.push({ entry, idx: i, dateStr: String(entry.date || '') });
        }
    }
    if (indexed.length === 0) {
        return null;
    }
    indexed.sort((a, b) => {
        if (a.dateStr < b.dateStr) {
            return -1;
        }
        if (a.dateStr > b.dateStr) {
            return 1;
        }
        return a.idx - b.idx;
    });
    return indexed[indexed.length - 1].entry;
}

function buildPrecomputedOutcome(scenario, base, precomputedMultiple, price, safeHorizon) {
    const totalReturnCagr = precomputedMultiple ** (1 / safeHorizon) - 1;
    const terminalTotalValue =
        isFiniteNumber(price) && price > 0 ? precomputedMultiple * price : null;
    return {
        ...base,
        multiple: precomputedMultiple,
        totalReturnCagr,
        earningsCagr: toFiniteNumber(scenario.precomputedEarningsCagr),
        terminalEps: pickFiniteNumber([scenario.precomputedTerminalEps, scenario.terminalEps]),
        terminalPrice: null,
        terminalTotalValue,
    };
}

function resolveScenarioTerminalEps(eps, growth, epsCagr, safeHorizon) {
    const nearCagr = toFiniteNumber(growth.nearTermCagr);
    const nearYears = toFiniteNumber(growth.nearTermYears);
    if (nearCagr !== null && nearYears !== null && nearYears > 0 && nearYears < safeHorizon) {
        if (1 + nearCagr <= 0) {
            return null;
        }
        return eps * (1 + nearCagr) ** nearYears * (1 + epsCagr) ** (safeHorizon - nearYears);
    }
    return eps * (1 + epsCagr) ** safeHorizon;
}

function buildInvalidDerivedOutcome(base, epsCagr) {
    return {
        ...base,
        multiple: 0,
        totalReturnCagr: null,
        earningsCagr: epsCagr,
        terminalEps: null,
        terminalPrice: null,
        terminalTotalValue: null,
    };
}

function isValidDerivedInputs(eps, epsCagr, exitPe, dilutionRate) {
    const validDilution = isFiniteNumber(dilutionRate) && dilutionRate >= 0 && dilutionRate < 1;
    return (
        isFiniteNumber(eps) &&
        eps > 0 &&
        isFiniteNumber(epsCagr) &&
        1 + epsCagr > 0 &&
        isFiniteNumber(exitPe) &&
        exitPe > 0 &&
        validDilution
    );
}

function computeCashCredit(netCashPerShare, cashHaircut) {
    return isFiniteNumber(cashHaircut) &&
        cashHaircut > 0 &&
        cashHaircut <= 1 &&
        isFiniteNumber(netCashPerShare)
        ? netCashPerShare * cashHaircut
        : 0;
}

function buildDerivedOutcome(
    item,
    base,
    price,
    eps,
    safeHorizon,
    divRate,
    { dilutionRate = 0, netCashPerShare = 0, cashHaircut = 0 } = {}
) {
    const growth = getObjectField(item, 'growth');
    const valuation = getObjectField(item, 'valuation');
    const epsCagr = pickFiniteNumber([growth.epsCagr, item.epsCagr], null);
    const exitPe = pickFiniteNumber([valuation.exitPe, item.exitPe], null);
    if (!isValidDerivedInputs(eps, epsCagr, exitPe, dilutionRate)) {
        return buildInvalidDerivedOutcome(base, epsCagr);
    }

    const rawTerminalEps = resolveScenarioTerminalEps(eps, growth, epsCagr, safeHorizon);
    const cashCredit =
        'exitCashPerShare' in valuation
            ? valuation.exitCashPerShare
            : computeCashCredit(netCashPerShare, cashHaircut);
    if (!isFiniteNumber(cashCredit)) {
        return buildInvalidDerivedOutcome(base, epsCagr);
    }
    const terminalEps =
        rawTerminalEps !== null ? rawTerminalEps / (1 + dilutionRate) ** safeHorizon : null;
    const terminalPrice = terminalEps !== null ? terminalEps * exitPe + cashCredit : null;
    if (terminalEps === null || !isFiniteNumber(terminalPrice) || terminalPrice <= 0) {
        return buildInvalidDerivedOutcome(base, epsCagr);
    }

    const safeDivRate = isFiniteNumber(divRate) ? Math.min(0.25, Math.max(0, divRate)) : 0;
    const terminalTotalValue = terminalPrice * (1 + safeDivRate) ** safeHorizon;
    const multiple = isFiniteNumber(price) && price > 0 ? terminalTotalValue / price : 0;
    const totalReturnCagr = multiple > 0 ? multiple ** (1 / safeHorizon) - 1 : null;
    const earningsCagr = terminalEps > 0 ? (terminalEps / eps) ** (1 / safeHorizon) - 1 : epsCagr;
    return {
        ...base,
        multiple,
        totalReturnCagr,
        earningsCagr,
        terminalEps,
        terminalPrice,
        terminalTotalValue,
    };
}

function consistentReturns(item, { multiple, totalReturnCagr }) {
    const expected = {
        multiple,
        precomputedMultiple: multiple,
        precomputedCagr: totalReturnCagr,
        scenarioCagr: totalReturnCagr,
    };
    return Object.entries(expected).every(([key, value]) => {
        if (!(key in item)) {
            return true;
        }
        const raw = item[key];
        return (
            isFiniteNumber(raw) &&
            isFiniteNumber(value) &&
            Math.abs(raw - value) <=
                Math.max(1e-12, 1e-9 * Math.max(Math.abs(raw), Math.abs(value)))
        );
    });
}

export function computeScenarioOutcome(
    scenario,
    { price, eps, horizon, divRate = 0, dilutionRate = 0, netCashPerShare = 0, cashHaircut = 0 }
) {
    const safeHorizon = isFiniteNumber(horizon) && horizon > 0 ? horizon : 1;
    const item = scenario && typeof scenario === 'object' ? scenario : {};
    const prob = pickFiniteNumber([item.prob], 0);
    const base = {
        id: item.id || item.name || 'scenario',
        name: item.name || item.id || 'Scenario',
        prob,
        macroState: item.macroState ?? null,
    };

    const precomputedMultiple = pickFiniteNumber([item.precomputedMultiple, item.multiple]);
    const derived = ['growth', 'valuation', 'epsCagr', 'exitPe'].some((key) => key in item);
    const outcome =
        !derived && precomputedMultiple !== null && precomputedMultiple > 0
            ? buildPrecomputedOutcome(item, base, precomputedMultiple, price, safeHorizon)
            : buildDerivedOutcome(item, base, price, eps, safeHorizon, divRate, {
                  dilutionRate,
                  netCashPerShare,
                  cashHaircut,
              });
    return consistentReturns(item, outcome) ? outcome : buildInvalidDerivedOutcome(base, null);
}

export function computeGeometricCagr(kellyReturns) {
    if (!Array.isArray(kellyReturns) || kellyReturns.length === 0) {
        return null;
    }
    let sum = 0;
    for (let i = 0; i < kellyReturns.length; i++) {
        const ret = kellyReturns[i].ret;
        if (!isFiniteNumber(ret) || ret <= -1) {
            return ret === -1 ? -1 : null;
        }
        sum += kellyReturns[i].prob * Math.log(1 + ret);
    }
    return Math.exp(sum) - 1;
}

export function computeScenarioVolatility(kellyReturns) {
    if (!Array.isArray(kellyReturns) || kellyReturns.length === 0) {
        return null;
    }
    let mean = 0;
    for (let i = 0; i < kellyReturns.length; i++) {
        mean += kellyReturns[i].prob * kellyReturns[i].ret;
    }
    let variance = 0;
    for (let i = 0; i < kellyReturns.length; i++) {
        variance += kellyReturns[i].prob * (kellyReturns[i].ret - mean) ** 2;
    }
    return Math.sqrt(variance);
}

export function computeResidualVolatility(totalSigma, kellyReturns) {
    const scenarioSigma = computeScenarioVolatility(kellyReturns);
    if (
        !isFiniteNumber(totalSigma) ||
        totalSigma < 0 ||
        totalSigma > MAX_SIGMA ||
        !isFiniteNumber(scenarioSigma)
    ) {
        return null;
    }
    if (totalSigma <= scenarioSigma) {
        return 0;
    }
    const grossSecond = kellyReturns.reduce((sum, { prob, ret }) => sum + prob * (1 + ret) ** 2, 0);
    return Math.sqrt((totalSigma ** 2 - scenarioSigma ** 2) / grossSecond);
}

function kellyGrowthDerivative(fraction, states, riskFreeRate) {
    let sum = 0;
    for (let i = 0; i < states.length; i++) {
        const { prob, ret } = states[i];
        const excess = ret - riskFreeRate;
        const wealth = 1 + riskFreeRate + fraction * excess;
        if (wealth <= 0) {
            return -Infinity;
        }
        sum += (prob * excess) / wealth;
    }
    return sum;
}

const MAX_SIGMA = 50;

// Fit the moments of the discrete multipliers, including the high-volatility tail.
function gh7Multipliers(sigma) {
    if (sigma === 0) {
        return [1];
    }
    const target = sigma * sigma;
    let lo = 0;
    let hi = 8;
    let shocks = [];
    let error = Infinity;
    for (let i = 0; i < 52; i++) {
        const mid = (lo + hi) / 2;
        const levels = GH7_NODES.map((z) => Math.exp(mid * z));
        const mean = levels.reduce((sum, x, k) => sum + GH7_WEIGHTS[k] * x, 0);
        shocks = levels.map((x) => x / mean);
        const variance = shocks.reduce((sum, x, k) => sum + GH7_WEIGHTS[k] * (x - 1) ** 2, 0);
        error = Math.abs(variance - target);
        if (error <= Math.max(1e-24, 1e-13 * target)) {
            return shocks;
        }
        if (variance < target) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return error <= Math.max(1e-16, 1e-10 * target) ? shocks : null;
}

function expandScenarioShock(prob, ret, shocks, states) {
    if (shocks.length === 1) {
        states.push({ prob, ret });
        return true;
    }
    for (let k = 0; k < shocks.length; k++) {
        const shocked = (1 + ret) * shocks[k] - 1;
        if (!Number.isFinite(shocked) || shocked <= -1) {
            return false;
        }
        states.push({ prob: prob * GH7_WEIGHTS[k], ret: shocked });
    }
    return true;
}

function expandGh7States(kellyReturns, sigma) {
    if (!Array.isArray(kellyReturns) || kellyReturns.length === 0) {
        return null;
    }
    const shocks = gh7Multipliers(sigma);
    if (!shocks) {
        return null;
    }
    let probSum = 0;
    const states = [];
    for (let i = 0; i < kellyReturns.length; i++) {
        const prob = kellyReturns[i].prob;
        const ret = kellyReturns[i].ret;
        if (!isFiniteNumber(prob) || prob < 0 || prob > 1 || !isFiniteNumber(ret) || 1 + ret <= 0) {
            return null;
        }
        probSum += prob;
        if (prob > 0 && !expandScenarioShock(prob, ret, shocks, states)) {
            return null;
        }
    }
    return Math.abs(probSum - 1) <= 1e-9 && states.length > 0 ? states : null;
}

export function solveGh7Kelly(
    kellyReturns,
    sigma,
    riskFreeRate = DEFAULT_RISK_FREE_RATE,
    cap = KELLY_FRACTION_CAP
) {
    if (
        !isFiniteNumber(sigma) ||
        sigma < 0 ||
        sigma > MAX_SIGMA ||
        !isFiniteNumber(cap) ||
        cap < 0
    ) {
        return null;
    }
    if (!isFiniteNumber(riskFreeRate) || 1 + riskFreeRate <= 0) {
        return null;
    }
    const states = expandGh7States(kellyReturns, sigma);
    if (!states) {
        return null;
    }
    if (cap === 0) {
        return 0;
    }

    let hi = cap;
    for (let i = 0; i < states.length; i++) {
        const ret = states[i].ret;
        if (ret < riskFreeRate) {
            hi = Math.min(hi, ((1 + riskFreeRate) / (riskFreeRate - ret)) * (1 - 1e-7));
        }
    }

    if (kellyGrowthDerivative(0, kellyReturns, riskFreeRate) <= Number.EPSILON) {
        return 0;
    }
    if (kellyGrowthDerivative(hi, states, riskFreeRate) >= 0) {
        return hi;
    }

    let lo = 0;
    for (let i = 0; i < 80; i++) {
        const mid = (lo + hi) / 2;
        if (kellyGrowthDerivative(mid, states, riskFreeRate) > 0) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return (lo + hi) / 2;
}

function computeBrbLambda(maxDrawdown, drawdownTolerance) {
    if (!isFiniteNumber(maxDrawdown) || maxDrawdown <= 0 || maxDrawdown >= 1) {
        return null;
    }
    if (!isFiniteNumber(drawdownTolerance) || drawdownTolerance <= 0 || drawdownTolerance >= 1) {
        return null;
    }
    return Math.log(drawdownTolerance) / Math.log(1 - maxDrawdown);
}

function computeBrbMoment(states, riskFreeRate, fraction, lam, excessOnly) {
    const num = excessOnly ? 1 + riskFreeRate : 1;
    let total = 0;
    for (let i = 0; i < states.length; i++) {
        const { prob, ret } = states[i];
        const ratio = (1 + riskFreeRate + fraction * (ret - riskFreeRate)) / num;
        if (ratio <= 0) {
            return Infinity;
        }
        const exponent = -lam * Math.log(ratio);
        if (exponent > 700) {
            return Infinity;
        }
        total += prob * Math.exp(exponent);
    }
    return total;
}

function areBrbBaseParamsValid(sigma, riskFreeRate, extraNonNegative) {
    if (!isFiniteNumber(sigma) || sigma < 0 || sigma > MAX_SIGMA) {
        return false;
    }
    if (!isFiniteNumber(riskFreeRate) || 1 + riskFreeRate <= 0) {
        return false;
    }
    return isFiniteNumber(extraNonNegative) && extraNonNegative >= 0;
}

// With negative cash the convex raw moment can exceed one at both endpoints.
function brbFeasiblePoint(states, rate, hi, lam) {
    let lo = 0;
    const worst = states.reduce((min, { ret }) => Math.min(min, ret), Infinity);
    for (let i = 0; i < 80; i++) {
        const mid = (lo + hi) / 2;
        if (computeBrbMoment(states, rate, mid, lam, false) <= 1) {
            return mid;
        }
        // Scaling the negative derivative by the smallest gross return prevents overflow.
        const floor = 1 + rate + mid * (worst - rate);
        const descent = states.reduce((sum, { prob, ret }) => {
            const excess = ret - rate;
            return sum + prob * excess * (floor / (1 + rate + mid * excess)) ** (lam + 1);
        }, 0);
        if (descent > 0) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return null;
}

function bisectBrbFraction(states, riskFreeRate, lo, hi, lam, excessOnly) {
    for (let i = 0; i < 80; i++) {
        const mid = (lo + hi) / 2;
        if (computeBrbMoment(states, riskFreeRate, mid, lam, excessOnly) <= 1) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return lo;
}

export function solveBrbKelly(
    kellyReturns,
    sigma,
    {
        riskFreeRate = DEFAULT_RISK_FREE_RATE,
        cap = KELLY_FRACTION_CAP,
        maxDrawdown = DEFAULT_MAX_DRAWDOWN,
        drawdownTolerance = DEFAULT_DRAWDOWN_TOLERANCE,
        excessOnly = false,
    } = {}
) {
    const lam = computeBrbLambda(maxDrawdown, drawdownTolerance);
    if (!areBrbBaseParamsValid(sigma, riskFreeRate, cap) || lam === null) {
        return null;
    }
    const states = expandGh7States(kellyReturns, sigma);
    const fullKelly = states ? solveGh7Kelly(kellyReturns, sigma, riskFreeRate, cap) : null;
    if (fullKelly === null) {
        return null;
    }
    const negativeCash = !excessOnly && riskFreeRate < 0;
    if (fullKelly === 0) {
        return negativeCash ? null : 0;
    }
    if (computeBrbMoment(states, riskFreeRate, fullKelly, lam, excessOnly) <= 1) {
        return fullKelly;
    }
    const lo = negativeCash ? brbFeasiblePoint(states, riskFreeRate, fullKelly, lam) : 0;
    return lo === null
        ? null
        : bisectBrbFraction(states, riskFreeRate, lo, fullKelly, lam, excessOnly);
}

function collectBrbStateRatios(states, riskFreeRate, fraction, excessOnly) {
    const num = excessOnly ? 1 + riskFreeRate : 1;
    const ratios = [];
    for (let i = 0; i < states.length; i++) {
        const ratio = (1 + riskFreeRate + fraction * (states[i].ret - riskFreeRate)) / num;
        if (ratio <= 0) {
            return null;
        }
        ratios.push({ prob: states[i].prob, ratio });
    }
    return ratios;
}

function summarizeRatioGrowth(ratios) {
    let logGrowth = 0;
    let allAboveOne = true;
    for (let i = 0; i < ratios.length; i++) {
        logGrowth += ratios[i].prob * Math.log(ratios[i].ratio);
        if (ratios[i].ratio < 1) {
            allAboveOne = false;
        }
    }
    return { logGrowth, allAboveOne };
}

function solveBrbLambdaRoot(states, riskFreeRate, fraction, excessOnly) {
    let lamHi = 1;
    while (
        computeBrbMoment(states, riskFreeRate, fraction, lamHi, excessOnly) <= 1 &&
        lamHi < 1e6
    ) {
        lamHi *= 2;
    }
    if (computeBrbMoment(states, riskFreeRate, fraction, lamHi, excessOnly) <= 1) {
        return null;
    }
    let lo = 0;
    let hi = lamHi;
    for (let i = 0; i < 80; i++) {
        const mid = (lo + hi) / 2;
        if (computeBrbMoment(states, riskFreeRate, fraction, mid, excessOnly) <= 1) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return (lo + hi) / 2;
}

export function computeBrbDrawdownBound(
    kellyReturns,
    sigma,
    fraction,
    {
        riskFreeRate = DEFAULT_RISK_FREE_RATE,
        maxDrawdown = DEFAULT_MAX_DRAWDOWN,
        excessOnly = false,
    } = {}
) {
    if (
        !areBrbBaseParamsValid(sigma, riskFreeRate, fraction) ||
        !isFiniteNumber(maxDrawdown) ||
        maxDrawdown <= 0 ||
        maxDrawdown >= 1
    ) {
        return null;
    }
    const states = expandGh7States(kellyReturns, sigma);
    if (!states) {
        return null;
    }
    const ratios = collectBrbStateRatios(states, riskFreeRate, fraction, excessOnly);
    if (!ratios) {
        return 1;
    }
    const { logGrowth, allAboveOne } = summarizeRatioGrowth(ratios);
    if (allAboveOne) {
        return 0;
    }
    if (logGrowth <= 0) {
        return 1;
    }
    const lamStar = solveBrbLambdaRoot(states, riskFreeRate, fraction, excessOnly);
    if (lamStar === null) {
        return 0;
    }
    return Math.min(1, Math.max(0, Math.exp(lamStar * Math.log(1 - maxDrawdown))));
}

function computeBrbMetrics(kellyReturns, volatility, riskFreeRate, scaledKelly, preferences) {
    const maxDrawdown = pickFiniteNumber([preferences.maxDrawdown], DEFAULT_MAX_DRAWDOWN);
    const drawdownTolerance = pickFiniteNumber(
        [preferences.drawdownTolerance],
        DEFAULT_DRAWDOWN_TOLERANCE
    );
    const brbKelly = solveBrbKelly(kellyReturns, volatility, {
        riskFreeRate,
        cap: KELLY_FRACTION_CAP,
        maxDrawdown,
        drawdownTolerance,
    });
    const brbDrawdownBound =
        scaledKelly !== null
            ? computeBrbDrawdownBound(kellyReturns, volatility, scaledKelly, {
                  riskFreeRate,
                  maxDrawdown,
              })
            : null;
    return { brbKelly, brbDrawdownBound };
}

function buildEmptyMetrics(baseMeta, outcomes) {
    return {
        ...baseMeta,
        outcomes,
        expectedMultiple: null,
        expectedCagr: null,
        geometricCagr: null,
        edge: null,
        fullKelly: null,
        scaledKelly: null,
        brbKelly: null,
        brbDrawdownBound: null,
        scenarioVolatility: null,
        residualVolatility: null,
        kellyReturns: [],
        expectedTerminalPrice: null,
        expectedTerminalTotalValue: null,
        entryPriceForTarget: null,
    };
}

function aggregateOutcomes(outcomes) {
    let expectedMultiple = 0;
    let probTotal = 0;
    const kellyReturns = [];
    for (let i = 0; i < outcomes.length; i++) {
        const outcome = outcomes[i];
        const validProb = isFiniteNumber(outcome.prob) && outcome.prob >= 0 && outcome.prob <= 1;
        const validOutcome =
            isFiniteNumber(outcome.multiple) &&
            outcome.multiple > 0 &&
            isFiniteNumber(outcome.totalReturnCagr);
        if (!validProb || !validOutcome) {
            return null;
        }
        expectedMultiple += outcome.prob * outcome.multiple;
        probTotal += outcome.prob;
        if (outcome.prob > 0) {
            kellyReturns.push({ prob: outcome.prob, ret: outcome.totalReturnCagr });
        }
    }
    if (Math.abs(probTotal - 1) > 1e-9 || !(expectedMultiple > 0)) {
        return null;
    }
    return { expectedMultiple, kellyReturns };
}

/**
 * @param {AnalysisTickerPayload | Record<string, any>} config
 */
export function computeMetrics(config) {
    const refresh = getObjectField(config, 'refresh');
    const now = Date.now();
    const guarded = config.refresh !== undefined;
    const observed = Date.parse(refresh.observedAt);
    const expired = guarded && !(observed <= now && now < Date.parse(refresh.valuationUntil));
    const preferences = getPreferences(config);
    const price = getEffectivePrice(config);
    const eps = getEffectiveEps(config);
    const volatility =
        guarded && !(now < Date.parse(refresh.sizingUntil)) ? null : getEffectiveVolatility(config);
    const divRate = getEffectiveDividendRate(config);
    const horizon = toFiniteNumber(preferences.horizon);
    const safeHorizon = horizon !== null && horizon > 0 ? horizon : null;
    const benchmark = getBenchmarkRate(config);
    const riskFreeRate = pickFiniteNumber([preferences.riskFreeRate], DEFAULT_RISK_FREE_RATE);
    const kellyScale = pickFiniteNumber([preferences.kellyScale], 0.5);
    const targetCagr = pickFiniteNumber([preferences.targetCagr], 0.12);

    const rawScenarios = Array.isArray(config?.scenarios) ? config.scenarios : [];
    const activeScenarios = rawScenarios.filter((s) => !isRetiredScenario(s));
    const baseMeta = {
        price,
        eps,
        horizon: safeHorizon ?? 1,
        benchmark,
        riskFreeRate,
        volatility,
        kellyScale,
        targetCagr,
        dividendRate: divRate ?? 0,
    };

    if (expired) {
        return { ...buildEmptyMetrics(baseMeta, []), eventHold: 'Valuation inputs need review' };
    }
    if (activeScenarios.length === 0 || safeHorizon === null || divRate === null || !(price > 0)) {
        return buildEmptyMetrics(baseMeta, []);
    }

    if ('eventForecast' in config || refresh.eventHold) {
        const view = eventView(config, activeScenarios, baseMeta);
        if (!view) {
            return { ...buildEmptyMetrics(baseMeta, []), eventHold: 'Event forecast unavailable' };
        }
        return summarizeMetrics({ ...baseMeta, horizon: view.horizon }, preferences, view);
    }
    const market = getObjectField(config, 'market');
    const dilutionRate = pickFiniteNumber([preferences.dilutionRate], 0);
    const cashHaircut = pickFiniteNumber([preferences.cashHaircut], 0);
    const netCashPerShare = pickFiniteNumber([market.netCashPerShare], 0);

    const outcomes = activeScenarios.map((scenario) =>
        computeScenarioOutcome(scenario, {
            price,
            eps,
            horizon: safeHorizon,
            divRate,
            dilutionRate,
            netCashPerShare,
            cashHaircut,
        })
    );
    return summarizeMetrics(baseMeta, preferences, { outcomes });
}

function summarizeMetrics(
    baseMeta,
    preferences,
    { outcomes, displayOutcomes = outcomes, hold = null }
) {
    const {
        price,
        horizon: safeHorizon,
        benchmark,
        volatility,
        riskFreeRate,
        kellyScale,
        targetCagr,
    } = baseMeta;
    const agg = aggregateOutcomes(outcomes);
    if (!agg) {
        return buildEmptyMetrics(baseMeta, outcomes);
    }

    const { expectedMultiple, kellyReturns } = agg;
    const expectedCagr = expectedMultiple ** (1 / safeHorizon) - 1;
    const geometricCagr = computeGeometricCagr(kellyReturns);
    const scenarioVolatility = computeScenarioVolatility(kellyReturns);
    const residualVolatility = computeResidualVolatility(volatility, kellyReturns);
    const fullKelly = solveGh7Kelly(
        kellyReturns,
        residualVolatility,
        riskFreeRate,
        KELLY_FRACTION_CAP
    );
    const scaledKelly = fullKelly !== null && kellyScale >= 0 ? fullKelly * kellyScale : null;
    const { brbKelly, brbDrawdownBound } = computeBrbMetrics(
        kellyReturns,
        residualVolatility,
        riskFreeRate,
        scaledKelly,
        preferences
    );
    const expectedTerminalTotalValue = expectedMultiple * price;
    const hasPriceOnly = outcomes.every((o) => isFiniteNumber(o.terminalPrice));
    const expectedTerminalPrice = hasPriceOnly
        ? outcomes.reduce((sum, o) => sum + o.prob * o.terminalPrice, 0)
        : null;
    const entryPriceForTarget =
        targetCagr > -1 ? expectedTerminalTotalValue / (1 + targetCagr) ** safeHorizon : null;

    return {
        ...baseMeta,
        // Only the chart and snapshot use the blended cases. Risk and EV use the full distribution.
        outcomes: displayOutcomes,
        expectedMultiple,
        expectedCagr,
        geometricCagr,
        geometricTerminalTotalValue:
            preferences.overrides?.epsBasis === 'taxedOperating' && isFiniteNumber(geometricCagr)
                ? price * (1 + geometricCagr) ** safeHorizon
                : null,
        edge: expectedCagr - benchmark,
        // Research holds block recommendations in Gate 3 while preserving the diagnostic solver.
        eventHold: preferences.researchHold || hold,
        fullKelly: hold ? null : fullKelly,
        scaledKelly: hold ? null : scaledKelly,
        brbKelly: hold ? null : brbKelly,
        brbDrawdownBound: hold ? null : brbDrawdownBound,
        scenarioVolatility,
        residualVolatility,
        kellyReturns,
        expectedTerminalPrice,
        expectedTerminalTotalValue,
        entryPriceForTarget,
    };
}

function areValidBandRates(rates) {
    for (let i = 0; i < rates.length; i++) {
        if (rates[i] === null || 1 + rates[i] <= 0) {
            return false;
        }
    }
    return true;
}

/**
 * @param {number | null | undefined} expectedTerminalTotalValue
 * @param {number | null | undefined} horizon
 * @param {{ targetCagr?: number | null, benchmark?: number | null, riskFreeRate?: number | null, strongCagr?: number | null, geometricTerminalTotalValue?: number | null }} [rates]
 * @param {number} [t]
 */
export function computeIsoCagrBands(
    expectedTerminalTotalValue,
    horizon,
    {
        targetCagr,
        benchmark,
        riskFreeRate = DEFAULT_RISK_FREE_RATE,
        strongCagr,
        geometricTerminalTotalValue,
    } = {},
    t = 0
) {
    const validHorizon = isFiniteNumber(horizon) && horizon > 0;
    const validT = isFiniteNumber(t) && t >= 0 && t <= horizon;
    const validTv = isFiniteNumber(expectedTerminalTotalValue) && expectedTerminalTotalValue > 0;
    if (!validTv || !validHorizon || !validT) {
        return null;
    }
    const target = toFiniteNumber(targetCagr);
    const bench = toFiniteNumber(benchmark);
    const rf = toFiniteNumber(riskFreeRate);
    const strong = toFiniteNumber(strongCagr ?? (target !== null ? target + 0.05 : null));
    if (!areValidBandRates([target, bench, rf, strong])) {
        return null;
    }

    const remaining = horizon - t;
    const geo = isFiniteNumber(geometricTerminalTotalValue)
        ? geometricTerminalTotalValue
        : Infinity;
    return {
        strongBuy: Math.min(
            expectedTerminalTotalValue / (1 + strong) ** remaining,
            geo / (1 + target) ** remaining
        ),
        buy: Math.min(
            expectedTerminalTotalValue / (1 + target) ** remaining,
            geo / (1 + bench) ** remaining
        ),
        fair: expectedTerminalTotalValue / (1 + bench) ** remaining,
        sell: expectedTerminalTotalValue / (1 + rf) ** remaining,
    };
}

function evaluateGate1(config, latestJournal, scenarios) {
    const actionText = latestJournal && latestJournal.action ? latestJournal.action : '';
    const action = String(actionText).trim().toUpperCase();
    const journalClosed = action === 'CLOSE_LONG' || action === 'EXIT';
    const allScenariosRetired =
        scenarios.length > 0 && scenarios.every((s) => isRetiredScenario(s));
    const effectiveEps = getEffectiveEps(config);
    const nonPositiveEps = !isFiniteNumber(effectiveEps) || effectiveEps <= 0;

    const beliefState = getObjectField(config, 'belief_state');
    const thesisIntactProbability = toFiniteNumber(beliefState.thesis_intact_probability);
    const hasThesisIntactProbability = thesisIntactProbability !== null;
    const lowThesisProb = hasThesisIntactProbability && thesisIntactProbability < 0.15;

    const reasons = [];
    if (journalClosed) {
        reasons.push('journal-closed');
    }
    if (allScenariosRetired) {
        reasons.push('scenarios-retired');
    }
    if (nonPositiveEps) {
        reasons.push('non-positive-eps');
    }
    if (lowThesisProb) {
        reasons.push('thesis-intact-low');
    }

    return {
        gate1Broken: reasons.length > 0,
        reasons,
        allScenariosRetired,
        hasThesisIntactProbability,
        thesisIntactProbability,
    };
}

function isTickerFlagActive(flag, symbol, snapshotDate, snapshotDayMs) {
    if (!flag || (flag.ticker && String(flag.ticker).toUpperCase() !== symbol)) {
        return false;
    }
    const flagDayMs = parseIsoDayMs(flag.date);
    if (flagDayMs === null || snapshotDayMs === null) {
        return false;
    }
    if (flag.kind === 'filing') {
        const ageDays = Math.round((snapshotDayMs - flagDayMs) / DAY_MS);
        return ageDays >= 0 && ageDays <= FILING_ACTIVE_DAYS;
    }
    if (flag.kind === 'review-date') {
        return flag.date <= snapshotDate;
    }
    return false;
}

function collectTickerWarnings(
    activeEventFlags,
    overduePredictions,
    lowConfidence,
    marketStale,
    marketAgeUnknown
) {
    const warnings = [];
    for (let i = 0; i < activeEventFlags.length; i++) {
        const flag = activeEventFlags[i];
        if (flag.kind === 'filing') {
            warnings.push(`${flag.form || 'FILING'} ${flag.date}`);
        } else if (flag.kind === 'review-date') {
            warnings.push(`REVIEW ${flag.date}`);
        }
    }
    if (overduePredictions.length > 0) {
        warnings.push(`${overduePredictions.length} PRED OVERDUE`);
    }
    if (lowConfidence) {
        warnings.push('LOW CONF');
    }
    if (marketStale) {
        warnings.push('MARKET STALE');
    }
    if (marketAgeUnknown) {
        warnings.push('MARKET AGE UNKNOWN');
    }
    return warnings;
}

function evaluateFlagsAndStaleness(config, eventFlags, flagsGeneratedAt, nowMs) {
    const snapshotDate = formatUtcIsoDate(nowMs);
    const snapshotDayMs = parseIsoDayMs(snapshotDate);

    const market = getObjectField(config, 'market');
    const marketMs = parseTimestampMs(market.marketDataUpdatedAt);
    const marketAgeUnknown = marketMs === null;
    const marketStale = marketMs !== null && (marketMs > nowMs || nowMs - marketMs > STALE_AGE_MS);

    const flagsGenMs = parseTimestampMs(flagsGeneratedAt);
    const flagsStale = flagsGenMs !== null && nowMs - flagsGenMs > STALE_AGE_MS;

    const symbol = String(config && config.symbol ? config.symbol : '').toUpperCase();
    const list = Array.isArray(eventFlags) ? eventFlags : [];
    const activeEventFlags = list.filter((flag) =>
        isTickerFlagActive(flag, symbol, snapshotDate, snapshotDayMs)
    );

    const predictions = Array.isArray(config?.predictions) ? config.predictions : [];
    const overduePredictions = predictions.filter((pred) => {
        if (!pred || pred.resolved) {
            return false;
        }
        const dueField = pred.target_date || pred.review_date || pred.dueDate;
        const dueDayMs = parseIsoDayMs(dueField);
        return dueDayMs !== null && dueField < snapshotDate;
    });

    const beliefState = getObjectField(config, 'belief_state');
    const confidence = toFiniteNumber(beliefState.confidence);
    const lowConfidence = confidence !== null && confidence < 0.5;
    const tickerWarnings = collectTickerWarnings(
        activeEventFlags,
        overduePredictions,
        lowConfidence,
        marketStale,
        marketAgeUnknown
    );

    return {
        snapshotDate,
        marketStale,
        marketAgeUnknown,
        flagsStale,
        activeEventFlags,
        overduePredictions,
        lowConfidence,
        confidence,
        tickerWarnings,
    };
}

function classifyGate2Zone(price, bands, geometricCagr, targetCagr, benchmark = 0.065) {
    if (!bands || !(price > 0)) {
        return {
            zone: 'UNAVAILABLE',
            nextTrigger: null,
            triggerDistancePct: null,
            nearBoundary: false,
        };
    }

    let zone;
    if (price <= bands.strongBuy && isFiniteNumber(geometricCagr) && geometricCagr >= targetCagr) {
        zone = 'DEEP_VALUE';
    } else if (
        price <= bands.buy &&
        (!isFiniteNumber(geometricCagr) || geometricCagr >= benchmark)
    ) {
        zone = 'BUY';
    } else if (price <= bands.fair) {
        zone = 'FAIR';
    } else if (price <= bands.sell) {
        zone = 'RICH';
    } else {
        zone = 'OVERVALUED';
    }

    const triggerDistancePct = bands.buy / price - 1;
    const nextTrigger = {
        label: price <= bands.buy ? 'Fair >' : 'Buy <',
        price: bands.buy,
        distancePct: triggerDistancePct,
    };
    const nearBoundary = Math.abs(triggerDistancePct) < NEAR_BOUNDARY_PCT;

    return { zone, nextTrigger, triggerDistancePct, nearBoundary };
}

function formatPctLabel(fraction) {
    return `${(fraction * 100).toFixed(1)}%`;
}

function formatSignedDeltaPct(delta) {
    const sign = delta >= 0 ? '+' : '-';
    return `${sign}${(Math.abs(delta) * 100).toFixed(1)}%`;
}

function buildVerdict(
    baseSizing,
    verdictCode,
    verdictLabel,
    verdictDisplay,
    verdictTone,
    sortPriority
) {
    return {
        ...baseSizing,
        verdictCode,
        verdictLabel,
        verdictDisplay,
        verdictTone,
        sortPriority,
    };
}

function synthesizeBuyZoneVerdict({ isDeep, wCurr, wMax, wRec, wDelta, delta, baseSizing }) {
    if (wCurr === 0 && wRec > 0) {
        const label = isDeep ? 'STRONG BUY' : 'BUY · INITIATE';
        const code = isDeep ? 'STRONG_BUY_INITIATE' : 'BUY_INITIATE';
        return buildVerdict(
            baseSizing,
            code,
            label,
            `${label} (≤${formatPctLabel(wRec)})`,
            'green',
            3
        );
    }
    if (wCurr > wMax + delta && wRec >= wMax) {
        return buildVerdict(
            baseSizing,
            'TRIM_TO_CAP',
            'TRIM TO CAP',
            `TRIM TO CAP (${formatSignedDeltaPct(wMax - wCurr)})`,
            'red',
            2
        );
    }
    if (wCurr > wRec + delta) {
        return buildVerdict(
            baseSizing,
            'TRIM_OVER_KELLY',
            'TRIM · OVER KELLY',
            `TRIM · OVER KELLY (${formatSignedDeltaPct(wDelta)})`,
            'red',
            2
        );
    }
    if (wDelta > delta) {
        const label = isDeep ? 'STRONG BUY' : 'ADD';
        const code = isDeep ? 'STRONG_BUY_ADD' : 'ADD';
        const suffix =
            wRec >= wMax ? `${formatSignedDeltaPct(wDelta)} to cap` : formatSignedDeltaPct(wDelta);
        return buildVerdict(baseSizing, code, label, `${label} (${suffix})`, 'green', 3);
    }
    if (wCurr > wMax && wCurr <= wMax + delta) {
        return buildVerdict(
            baseSizing,
            'HOLD_AT_CAP',
            'HOLD · AT CAP',
            'HOLD · AT CAP',
            'muted',
            5
        );
    }
    if (wCurr === 0 && wRec === 0) {
        return buildVerdict(baseSizing, 'WATCH', 'WATCH', 'WATCH', 'muted', 6);
    }
    return buildVerdict(
        baseSizing,
        'HOLD_AT_TARGET',
        'HOLD · AT TARGET',
        'HOLD · AT TARGET',
        'muted',
        5
    );
}

function synthesizeFairZoneVerdict({ wCurr, wMax, wRec, wDelta, delta, nextTrigger, baseSizing }) {
    if (wCurr > wMax + delta && wRec >= wMax) {
        return buildVerdict(
            baseSizing,
            'TRIM_TO_CAP',
            'TRIM TO CAP',
            `TRIM TO CAP (${formatSignedDeltaPct(wMax - wCurr)})`,
            'red',
            2
        );
    }
    if (wCurr > wRec + delta) {
        return buildVerdict(
            baseSizing,
            'TRIM_OVER_KELLY',
            'TRIM · OVER KELLY',
            `TRIM · OVER KELLY (${formatSignedDeltaPct(wDelta)})`,
            'red',
            2
        );
    }
    if (wCurr > 0) {
        return buildVerdict(baseSizing, 'HOLD', 'HOLD', 'HOLD', 'muted', 5);
    }
    const buyStr = nextTrigger ? ` (< $${nextTrigger.price.toFixed(1)})` : '';
    return buildVerdict(baseSizing, 'WATCH', 'WATCH', `WATCH${buyStr}`, 'muted', 6);
}

function synthesizeRichZoneVerdict({ wCurr, wMax, wRec, delta, baseSizing }) {
    const wRich = Math.min(wRec, 0.5 * wMax);
    const richSizing = { ...baseSizing, richTargetWeight: wRich };
    if (wCurr > wRich + delta) {
        return buildVerdict(
            richSizing,
            'TRIM_RICH',
            'TRIM',
            `TRIM (${formatSignedDeltaPct(wRich - wCurr)})`,
            'gold',
            4
        );
    }
    if (wCurr > 0) {
        return buildVerdict(richSizing, 'HOLD_RICH', 'HOLD · RICH', 'HOLD · RICH', 'gold', 5);
    }
    return buildVerdict(richSizing, 'PASS', 'PASS', 'PASS', 'muted', 6);
}

function synthesizeGate3Verdict({
    zone,
    bands,
    currentWeight,
    maxWeight,
    scaledKelly,
    nextTrigger,
}) {
    const wCurr = isFiniteNumber(currentWeight) && currentWeight > 0 ? currentWeight : 0;
    const wMax = isFiniteNumber(maxWeight) && maxWeight >= 0 ? maxWeight : 0.3;
    const delta = Math.max(0.005, 0.1 * wMax);

    if (!bands || zone === 'UNAVAILABLE' || !isFiniteNumber(scaledKelly)) {
        const verdictLabel = wCurr > 0 ? 'HOLD · DATA' : 'WATCH · DATA';
        const code = wCurr > 0 ? 'HOLD_DATA' : 'WATCH_DATA';
        return {
            verdictCode: code,
            verdictLabel,
            verdictDisplay: verdictLabel,
            verdictTone: 'muted',
            sortPriority: 5,
            targetWeight: null,
            richTargetWeight: null,
            weightDelta: null,
            deadband: delta,
            kellyUnavailable: true,
        };
    }

    const wRec = Math.min(scaledKelly, wMax);
    const wDelta = wRec - wCurr;
    const baseSizing = {
        targetWeight: wRec,
        richTargetWeight: null,
        weightDelta: wDelta,
        deadband: delta,
        kellyUnavailable: false,
    };

    if (zone === 'DEEP_VALUE' || zone === 'BUY') {
        return synthesizeBuyZoneVerdict({
            isDeep: zone === 'DEEP_VALUE',
            wCurr,
            wMax,
            wRec,
            wDelta,
            delta,
            baseSizing,
        });
    }
    if (zone === 'FAIR') {
        return synthesizeFairZoneVerdict({
            wCurr,
            wMax,
            wRec,
            wDelta,
            delta,
            nextTrigger,
            baseSizing,
        });
    }
    if (zone === 'RICH') {
        return synthesizeRichZoneVerdict({ wCurr, wMax, wRec, delta, baseSizing });
    }
    if (wCurr > 0) {
        return buildVerdict(baseSizing, 'SELL_TRIM', 'SELL / TRIM', 'SELL / TRIM', 'red', 1);
    }
    return buildVerdict(baseSizing, 'AVOID', 'AVOID', 'AVOID', 'red', 6);
}

function summarizeScenarioSplit(scenarios, allRetired) {
    if (allRetired) {
        return 'RETIRED';
    }
    const active = (Array.isArray(scenarios) ? scenarios : []).filter((s) => !isRetiredScenario(s));
    if (active.length === 0) {
        return 'RETIRED';
    }
    const byRole = { bull: null, base: null, bear: null };
    for (let i = 0; i < active.length; i++) {
        const item = active[i];
        const rawKey = item && (item.id || item.name) ? item.id || item.name : '';
        const key = String(rawKey).trim().toLowerCase();
        if (key.startsWith('bull')) {
            byRole.bull = item.prob;
        } else if (key.startsWith('base')) {
            byRole.base = item.prob;
        } else if (key.startsWith('bear')) {
            byRole.bear = item.prob;
        }
    }
    if (byRole.bull !== null && byRole.base !== null && byRole.bear !== null) {
        return `${Math.round(byRole.bull * 100)}/${Math.round(byRole.base * 100)}/${Math.round(byRole.bear * 100)}`;
    }
    return active.map((s) => Math.round((toFiniteNumber(s.prob) ?? 0) * 100)).join('/');
}

function describeSplit(metrics, gate1, scenarios) {
    if (metrics?.eventHold && !gate1.allScenariosRetired) {
        return metrics.outcomes.length
            ? summarizeScenarioSplit(metrics.outcomes, false)
            : 'No forecast';
    }
    return summarizeScenarioSplit(scenarios, gate1.allScenariosRetired);
}

function sizingWarnings(flags, metrics, unavailable) {
    const warnings = [...flags];
    if (unavailable) {
        warnings.push(metrics?.eventHold || 'KELLY UNAVAILABLE');
    }
    if (isFiniteNumber(metrics?.volatility) && metrics.scenarioVolatility > metrics.volatility) {
        warnings.push('SCENARIO VOL FLOOR');
    }
    return warnings;
}

function resolveBandInputs(config, metrics) {
    const prefs = getPreferences(config);
    const m = metrics && typeof metrics === 'object' ? metrics : {};
    const price = pickFiniteNumber([m.price], getEffectivePrice(config));
    const horizon = pickFiniteNumber([m.horizon, prefs.horizon], 5);
    const targetCagr = pickFiniteNumber([m.targetCagr, prefs.targetCagr], 0.12);
    const benchmark = pickFiniteNumber([m.benchmark], getBenchmarkRate(config));
    const riskFreeRate = pickFiniteNumber(
        [m.riskFreeRate, prefs.riskFreeRate],
        DEFAULT_RISK_FREE_RATE
    );
    const fallbackTv =
        isFiniteNumber(m.expectedMultiple) && price > 0 ? m.expectedMultiple * price : null;
    const expectedTerminalTotalValue = pickFiniteNumber([m.expectedTerminalTotalValue, fallbackTv]);
    return {
        price,
        horizon,
        targetCagr,
        benchmark,
        riskFreeRate,
        expectedTerminalTotalValue,
        geometricCagr: toFiniteNumber(m.geometricCagr),
        scaledKelly: toFiniteNumber(m.scaledKelly),
    };
}

function buildBrokenDecision({
    symbol,
    gate1,
    flagState,
    wCurr,
    maxWeight,
    scenarioSplit,
    confidencePct,
    reviewDate,
}) {
    const brokenLabel = wCurr > 0 ? 'EXIT · THESIS BROKEN' : 'AVOID · THESIS BROKEN';
    const hasTickerFlag = flagState.tickerWarnings.length > 0;
    return {
        symbol,
        gate1Broken: true,
        gate1Reasons: gate1.reasons,
        hasThesisIntactProbability: gate1.hasThesisIntactProbability,
        thesisIntactProbability: gate1.thesisIntactProbability,
        zone: 'THESIS_BROKEN',
        bands: null,
        nextTrigger: null,
        triggerDistancePct: null,
        nearBoundary: false,
        verdictCode: wCurr > 0 ? 'EXIT_BROKEN' : 'AVOID_BROKEN',
        verdictLabel: brokenLabel,
        verdictDisplay: brokenLabel,
        verdictTone: 'red',
        sortPriority: 0,
        currentWeight: wCurr,
        targetWeight: 0,
        richTargetWeight: null,
        maxWeight,
        weightDelta: -wCurr,
        deadband: Math.max(0.005, 0.1 * maxWeight),
        kellyUnavailable: false,
        scenarioSplit,
        confidence: flagState.confidence,
        confidencePct,
        reviewDate,
        ...flagState,
        hasTickerFlag,
        hasFlag: hasTickerFlag || flagState.flagsStale,
    };
}

function eligibleKelly(flagState, scaled, current, cap) {
    if ((flagState.marketStale || flagState.marketAgeUnknown) && Math.min(scaled, cap) > current) {
        return null;
    }
    return scaled;
}

function evaluateValuationAndSizing(config, metrics, flagState, wCurr, safeMaxWeight) {
    const inputs = resolveBandInputs(config, metrics);
    const bands = computeIsoCagrBands(
        inputs.expectedTerminalTotalValue,
        inputs.horizon,
        {
            targetCagr: inputs.targetCagr,
            benchmark: inputs.benchmark,
            riskFreeRate: inputs.riskFreeRate,
            strongCagr: inputs.targetCagr + 0.05,
            geometricTerminalTotalValue: metrics?.geometricTerminalTotalValue,
        },
        0
    );
    const gate2 = classifyGate2Zone(
        inputs.price,
        bands,
        inputs.geometricCagr,
        inputs.targetCagr,
        inputs.benchmark
    );
    const researchHold = getPreferences(config).researchHold;
    if (researchHold && gate2.nextTrigger) {
        gate2.nextTrigger.label = 'Review at';
    }
    const gate3 = synthesizeGate3Verdict({
        zone: gate2.zone,
        bands,
        currentWeight: wCurr,
        maxWeight: safeMaxWeight,
        scaledKelly: researchHold
            ? null
            : eligibleKelly(flagState, inputs.scaledKelly, wCurr, safeMaxWeight),
        nextTrigger: gate2.nextTrigger,
    });

    if (researchHold) {
        gate3.verdictLabel = wCurr > 0 ? 'HOLD · RESEARCH' : 'WATCH · RESEARCH';
        gate3.verdictDisplay = gate3.verdictLabel;
    }
    return { bands, gate2, gate3 };
}

/**
 * @param {AnalysisTickerPayload | Record<string, any>} config
 * @param {Record<string, any> | null | undefined} metrics
 * @param {{ currentWeight?: number, eventFlags?: EventFlagItem[], flagsGeneratedAt?: string | number | null, nowMs?: number }} [options]
 */
export function evaluateTickerDecision(
    config,
    metrics,
    { currentWeight = 0, eventFlags = [], flagsGeneratedAt = null, nowMs } = {}
) {
    if (!isFiniteNumber(nowMs)) {
        throw new Error('evaluateTickerDecision requires a finite nowMs timestamp');
    }

    const scenarios = Array.isArray(config?.scenarios) ? config.scenarios : [];
    const latestJournal = getLatestJournalEntry(config?.decision_journal);
    const reviewDate = latestJournal?.review_date ? String(latestJournal.review_date) : null;

    const gate1 = evaluateGate1(config, latestJournal, scenarios);
    const flagState = evaluateFlagsAndStaleness(config, eventFlags, flagsGeneratedAt, nowMs);

    const wCurr = isFiniteNumber(currentWeight) && currentWeight > 0 ? currentWeight : 0;
    const constraints = getObjectField(getObjectField(config, 'position'), 'constraints');
    const maxWeight = pickFiniteNumber([constraints.maxWeight], 0.3);
    const safeMaxWeight = maxWeight >= 0 ? maxWeight : 0.3;
    const scenarioSplit = describeSplit(metrics, gate1, scenarios);
    const confidencePct =
        flagState.confidence !== null ? Math.round(flagState.confidence * 100) : null;
    const symbol = config && config.symbol ? config.symbol : '';

    if (gate1.gate1Broken) {
        return buildBrokenDecision({
            symbol,
            gate1,
            flagState,
            wCurr,
            maxWeight: safeMaxWeight,
            scenarioSplit,
            confidencePct,
            reviewDate,
        });
    }

    const { bands, gate2, gate3 } = evaluateValuationAndSizing(
        config,
        metrics,
        flagState,
        wCurr,
        safeMaxWeight
    );
    const tickerWarnings = sizingWarnings(
        flagState.tickerWarnings,
        metrics,
        gate3.kellyUnavailable
    );
    const hasTickerFlag = tickerWarnings.length > 0;

    return {
        symbol,
        gate1Broken: false,
        gate1Reasons: [],
        hasThesisIntactProbability: gate1.hasThesisIntactProbability,
        thesisIntactProbability: gate1.thesisIntactProbability,
        zone: gate2.zone,
        bands,
        nextTrigger: gate2.nextTrigger,
        triggerDistancePct: gate2.triggerDistancePct,
        nearBoundary: gate2.nearBoundary,
        ...gate3,
        currentWeight: wCurr,
        maxWeight: safeMaxWeight,
        scenarioSplit,
        confidence: flagState.confidence,
        confidencePct,
        reviewDate,
        ...flagState,
        tickerWarnings,
        hasTickerFlag,
        hasFlag: hasTickerFlag || flagState.flagsStale,
    };
}

function formatTriggerSummary(nextTrigger) {
    if (!nextTrigger) {
        return 'n/a';
    }
    return `${nextTrigger.label} $${nextTrigger.price.toFixed(nextTrigger.label === 'Review at' ? 2 : 1)} (${formatSignedDeltaPct(nextTrigger.distancePct)})`;
}

function orNull(value) {
    return value === undefined ? null : value;
}

function defaultFormatPrice(value) {
    if (!isFiniteNumber(value)) {
        return 'n/a';
    }
    const sign = value < 0 ? '-' : '';
    const abs = Math.abs(value);
    if (abs >= 1000) {
        return `${sign}$${(abs / 1000).toFixed(2)}k`;
    }
    if (abs >= 100) {
        return `${sign}$${Math.round(abs)}`;
    }
    return `${sign}$${abs.toFixed(2)}`;
}

function shortOutcomeLabel(out) {
    const raw = String(out?.name || out?.id || 'Case').trim();
    return raw.split(/[\s–-]+/)[0] || 'Case';
}

function formatOutcomeRange(out, formatPrice) {
    const pFinite = isFiniteNumber(out?.terminalPrice);
    const tvFinite = isFiniteNumber(out?.terminalTotalValue);
    if (pFinite && tvFinite) {
        const pStr = formatPrice(out.terminalPrice);
        const tvStr = formatPrice(out.terminalTotalValue);
        return pStr === tvStr ? pStr : `${pStr}→${tvStr}`;
    }
    if (tvFinite) {
        return formatPrice(out.terminalTotalValue);
    }
    return pFinite ? formatPrice(out.terminalPrice) : 'n/a';
}

function formatSnapshotScenarios(metrics, dec, formatPrice) {
    const outcomes = Array.isArray(metrics?.outcomes) ? metrics.outcomes : [];
    if (outcomes.length === 0) {
        return '';
    }
    const items = outcomes.map((out) => {
        const probPct = isFiniteNumber(out?.prob) ? `${Math.round(out.prob * 100)}%` : '';
        const range = formatOutcomeRange(out, formatPrice);
        return `${shortOutcomeLabel(out)} ${probPct} ${range}`.trim();
    });
    const confBit = isFiniteNumber(dec?.confidencePct) ? `c${Math.round(dec.confidencePct)}%` : '';
    const metaParts = [dec?.scenarioSplit || '', confBit].filter(Boolean).join(' ');
    const header = metaParts ? `Scenarios (${metaParts})` : 'Scenarios';
    return `${header}: ${items.join(' | ')}`;
}

function formatKellyScaleLabel(kellyScale) {
    const scale = isFiniteNumber(kellyScale) ? kellyScale : 0.5;
    if (Math.abs(scale - 0.5) < 1e-6) {
        return '½K';
    }
    return `${Number(scale.toFixed(2))}×K`;
}

function formatHalfKellySummary(metrics) {
    const scale = isFiniteNumber(metrics?.kellyScale) ? metrics.kellyScale : 0.5;
    const label = formatKellyScaleLabel(scale);
    if (isFiniteNumber(metrics?.fullKelly) && metrics.fullKelly >= 1 - 1e-6) {
        return `${label} ≥${Math.round(scale * 100)}% (cap)`;
    }
    if (isFiniteNumber(metrics?.scaledKelly)) {
        return `${label} ${(metrics.scaledKelly * 100).toFixed(0)}%`;
    }
    return `${label} n/a`;
}

function formatCalibrationSummary(calibration) {
    if (!calibration || !isFiniteNumber(calibration.brierScore) || calibration.count < 1) {
        return '';
    }
    const groups = calibration.independentGroups;
    const label =
        groups === calibration.count
            ? `n=${groups}`
            : `groups=${groups} / forecasts=${calibration.count}`;
    const lowSuffix = groups < 5 ? ' · low-N' : '';
    return `Brier ${calibration.brierScore.toFixed(3)} (${label}${lowSuffix})`;
}

function formatSnapshotSizing(metrics, dec, deltaUsdFormatted, calibration = null) {
    const wCurrStr = isFiniteNumber(dec?.currentWeight)
        ? `${(dec.currentWeight * 100).toFixed(1)}%`
        : '0.0%';
    let sizingCore;
    if (dec?.kellyUnavailable) {
        const capStr = isFiniteNumber(dec?.maxWeight)
            ? `${(dec.maxWeight * 100).toFixed(0)}%`
            : '30%';
        sizingCore = `${wCurrStr} / cap ${capStr} · Kelly n/a`;
    } else {
        const wRecStr = isFiniteNumber(dec?.targetWeight)
            ? `${(dec.targetWeight * 100).toFixed(1)}%`
            : 'n/a';
        const delta = isFiniteNumber(dec?.weightDelta) ? dec.weightDelta : 0;
        const usdBit = deltaUsdFormatted ? ` · ${deltaUsdFormatted}` : '';
        sizingCore = `${wCurrStr} / ${wRecStr} target (${formatSignedDeltaPct(delta)}${usdBit}) · ${formatHalfKellySummary(metrics)}`;
    }
    const geoBit = isFiniteNumber(metrics?.geometricCagr)
        ? ` · Geo ${(metrics.geometricCagr * 100).toFixed(1)}%`
        : '';
    const revBit = dec?.reviewDate ? ` · Rev ${dec.reviewDate}` : '';
    const calSummary = formatCalibrationSummary(calibration);
    const calBit = calSummary ? ` · ${calSummary}` : '';
    return `Sizing: ${sizingCore}${geoBit}${revBit}${calBit}`;
}

function resolveLatestArtifactPath(journal) {
    if (!Array.isArray(journal) || journal.length === 0) {
        return null;
    }
    let bestPath = null;
    let bestDate = '';
    for (let i = 0; i < journal.length; i++) {
        const entry = journal[i];
        const rawPath =
            entry && typeof entry.artifact_path === 'string' ? entry.artifact_path.trim() : '';
        if (!rawPath) {
            continue;
        }
        const dateStr = typeof entry.date === 'string' ? entry.date : '';
        if (!bestPath || dateStr >= bestDate) {
            bestPath = rawPath;
            bestDate = dateStr;
        }
    }
    return bestPath;
}

function formatQualitySummary(config) {
    const market = getObjectField(config, 'market');
    const prefs = getPreferences(config);
    const parts = [];

    const fcfConv = toFiniteNumber(market.fcfConversion);
    if (fcfConv !== null) {
        parts.push(`FCF/NI ${Math.round(fcfConv * 100)}%`);
    }

    const shareDrift = toFiniteNumber(market.netShareChange3y);
    if (shareDrift !== null) {
        const pct = shareDrift * 100;
        const sign = pct >= 0 ? '+' : '';
        parts.push(`Net Shares ${sign}${pct.toFixed(1)}%/yr`);
    }

    const hist = getObjectField(market, 'historicalMultiples');
    const peMed = toFiniteNumber(hist.peMedian);
    if (peMed !== null) {
        const p25 = toFiniteNumber(hist.peP25);
        const p75 = toFiniteNumber(hist.peP75);
        const band =
            p25 !== null && p75 !== null ? ` (p25–p75 ${p25.toFixed(1)}–${p75.toFixed(1)}x)` : '';
        parts.push(`Hist P/E med ${peMed.toFixed(1)}x${band}`);
    }

    const fwdGrowth = toFiniteNumber(market.consensusEpsCagr2y);
    if (fwdGrowth !== null) {
        const pct = fwdGrowth * 100;
        const sign = pct >= 0 ? '+' : '';
        parts.push(`Street Fwd ${sign}${pct.toFixed(1)}%`);
    }

    if (typeof prefs.preferredMetric === 'string' && prefs.preferredMetric.trim()) {
        parts.push(`Metric ${prefs.preferredMetric.trim().toUpperCase()}`);
    }

    return parts.join(' · ');
}

function formatSnapshotText(
    symbol,
    verdict,
    metrics,
    dec,
    options,
    calibration,
    latestArtifactPath,
    qualitySummary
) {
    const formatPrice =
        typeof options.formatPrice === 'function' ? options.formatPrice : defaultFormatPrice;
    const meanStr = isFiniteNumber(metrics.expectedCagr)
        ? `${(metrics.expectedCagr * 100).toFixed(1)}%`
        : 'n/a';
    const triggerStr = formatTriggerSummary(dec.nextTrigger);
    const hurdle =
        isFiniteNumber(metrics.geometricTerminalTotalValue) &&
        isFiniteNumber(metrics.entryPriceForTarget)
            ? ` · Mean hurdle $${metrics.entryPriceForTarget.toFixed(2)}`
            : '';
    const headline = `${symbol}: ${verdict} · Mean ${meanStr}${hurdle} · ${triggerStr}`;
    // Gate 1 (thesis broken) no longer has its own chart mode; it is stated here.
    const gateLine = formatBrokenThesisLine(dec);
    const scenariosLine = formatSnapshotScenarios(metrics, dec, formatPrice);
    const sizingLine = formatSnapshotSizing(
        metrics,
        dec,
        options.deltaUsdFormatted || null,
        calibration
    );
    const qualityLine = qualitySummary ? `Quality: ${qualitySummary}` : '';
    const refLine = latestArtifactPath ? `Ref: ${latestArtifactPath}` : '';
    return [headline, gateLine, metrics.eventHold, scenariosLine, sizingLine, qualityLine, refLine]
        .filter(Boolean)
        .join('\n');
}

function formatBrokenThesisLine(dec) {
    if (!dec?.gate1Broken) {
        return '';
    }
    const reasons = Array.isArray(dec.gate1Reasons) ? dec.gate1Reasons.filter(Boolean) : [];
    const probBit =
        dec.hasThesisIntactProbability && isFiniteNumber(dec.thesisIntactProbability)
            ? `thesis-intact p ${Math.round(dec.thesisIntactProbability * 100)}%`
            : '';
    const detail = [...reasons, probBit].filter(Boolean).join(', ');
    return detail ? `Gate 1 THESIS BROKEN (${detail})` : 'Gate 1 THESIS BROKEN';
}

function isProspective(pred, asOf) {
    const start = parseIsoDayMs(pred?.registered_date);
    const known = parseIsoDayMs(pred?.outcome_available_date);
    const end = parseIsoDayMs(pred?.resolved_date);
    return (
        start !== null &&
        known !== null &&
        end !== null &&
        start < known &&
        known <= end &&
        end <= asOf &&
        !String(pred.id).startsWith('checkpoint:') &&
        isFiniteNumber(pred.probability) &&
        pred.probability >= 0 &&
        pred.probability <= 1 &&
        [true, false, 0, 1].includes(pred.outcome)
    );
}

export function buildDecisionSnapshot(config, decision, metricsArg = null, options = {}) {
    const cfg = config || {};
    const metrics = metricsArg || cfg.metrics || {};
    const dec = decision || {};
    const symbol = cfg.symbol || dec.symbol || '';
    const verdict = dec.verdictDisplay || dec.verdictLabel || 'HOLD';
    const calibration = computeBrierScore(
        Array.isArray(cfg.predictions)
            ? cfg.predictions.filter((p) =>
                  isProspective(p, parseIsoDayMs(dec.snapshotDate) ?? Date.now())
              )
            : []
    );
    const latestArtifactPath = resolveLatestArtifactPath(cfg.decision_journal);
    const qualitySummary = formatQualitySummary(cfg);
    const text = formatSnapshotText(
        symbol,
        verdict,
        metrics,
        dec,
        options,
        calibration,
        latestArtifactPath,
        qualitySummary
    );
    return {
        symbol,
        name: cfg.name || symbol,
        verdict,
        verdictCode: orNull(dec.verdictCode),
        gate1Broken: Boolean(dec.gate1Broken),
        zone: orNull(dec.zone),
        meanCagr: orNull(metrics.expectedCagr),
        geoCagr: orNull(metrics.geometricCagr),
        expectedMultiple: orNull(metrics.expectedMultiple),
        currentWeight: isFiniteNumber(dec.currentWeight) ? dec.currentWeight : 0,
        targetWeight: orNull(dec.targetWeight),
        maxWeight: orNull(dec.maxWeight),
        weightDelta: orNull(dec.weightDelta),
        nextTrigger: orNull(dec.nextTrigger),
        triggerDistancePct: orNull(dec.triggerDistancePct),
        nearBoundary: Boolean(dec.nearBoundary),
        scenarioSplit: dec.scenarioSplit || '',
        confidencePct: orNull(dec.confidencePct),
        reviewDate: orNull(dec.reviewDate),
        hasFlag: Boolean(dec.hasFlag),
        brierScore: calibration ? calibration.brierScore : null,
        resolvedPredictions: calibration ? calibration.count : 0,
        latestArtifactPath,
        qualitySummary: qualitySummary || null,
        text,
    };
}

function resolveBoardWeight(row) {
    if (isFiniteNumber(row?.decision?.currentWeight)) {
        return row.decision.currentWeight;
    }
    if (isFiniteNumber(row?.config?.weight)) {
        return row.config.weight;
    }
    return 0;
}

const DEFAULT_THEMATIC_CLUSTERS = [
    {
        id: 'ai_capex',
        label: 'AI Hyperscaler Capex',
        tickers: ['ANET', 'GOOG', 'AEHR', 'CBRS', 'NVDA', 'CLS'],
        warn: 0.6,
        critical: 0.75,
    },
];

function sumClusterWeights(tickers, sortedRows) {
    let currentWeight = 0;
    let targetWeight = 0;
    for (let j = 0; j < sortedRows.length; j++) {
        const row = sortedRows[j];
        const sym = String(row?.symbol || row?.config?.symbol || '').toUpperCase();
        if (!tickers.has(sym)) {
            continue;
        }
        currentWeight += resolveBoardWeight(row);
        const recW = row?.decision?.targetWeight;
        targetWeight += isFiniteNumber(recW) ? recW : 0;
    }
    return { currentWeight, targetWeight };
}

function summarizeCluster(cluster, sortedRows) {
    const tickers = new Set(
        (Array.isArray(cluster?.tickers) ? cluster.tickers : []).map((t) => String(t).toUpperCase())
    );
    if (tickers.size === 0) {
        return null;
    }
    const { currentWeight, targetWeight } = sumClusterWeights(tickers, sortedRows);
    const warn = isFiniteNumber(cluster?.warn) ? cluster.warn : 0.6;
    const critical = isFiniteNumber(cluster?.critical) ? cluster.critical : 0.75;
    return {
        id: cluster.id || 'cluster',
        label: cluster.label || cluster.id || 'Cluster',
        currentWeight,
        targetWeight,
        warn,
        critical,
        breached: currentWeight >= critical || targetWeight >= critical,
        warned: currentWeight >= warn || targetWeight >= warn,
    };
}

function computeClusterSummary(sortedRows, riskPolicy) {
    const rawClusters = Array.isArray(riskPolicy?.thematicClusters)
        ? riskPolicy.thematicClusters
        : DEFAULT_THEMATIC_CLUSTERS;
    const out = [];
    for (let i = 0; i < rawClusters.length; i++) {
        const summary = summarizeCluster(rawClusters[i], sortedRows);
        if (summary !== null) {
            out.push(summary);
        }
    }
    return out;
}

export function buildBoardSnapshot(rows = [], metadata = {}) {
    const sorted = [...rows].sort((a, b) => {
        const wa = resolveBoardWeight(a);
        const wb = resolveBoardWeight(b);
        if (Math.abs(wb - wa) > 1e-12) {
            return wb - wa;
        }
        const ta = isFiniteNumber(a?.decision?.targetWeight) ? a.decision.targetWeight : -1;
        const tb = isFiniteNumber(b?.decision?.targetWeight) ? b.decision.targetWeight : -1;
        if (Math.abs(tb - ta) > 1e-12) {
            return tb - ta;
        }
        const pa = a?.decision?.sortPriority ?? 99;
        const pb = b?.decision?.sortPriority ?? 99;
        if (pa !== pb) {
            return pa - pb;
        }
        return String(a?.symbol || '').localeCompare(String(b?.symbol || ''));
    });

    let totalCurrentWeight = 0;
    let totalRecommendedWeight = 0;
    let thesisProbUnmigrated = false;
    let anyRowFlagsStale = false;

    for (let i = 0; i < sorted.length; i++) {
        const dec = sorted[i] && sorted[i].decision;
        if (!dec) {
            continue;
        }
        totalCurrentWeight += isFiniteNumber(dec.currentWeight) ? dec.currentWeight : 0;
        totalRecommendedWeight += isFiniteNumber(dec.targetWeight) ? dec.targetWeight : 0;
        if (!dec.hasThesisIntactProbability) {
            thesisProbUnmigrated = true;
        }
        if (dec.flagsStale) {
            anyRowFlagsStale = true;
        }
    }

    const flagsGenMs = parseTimestampMs(metadata.flagsGeneratedAt);
    const nowMs = metadata.nowMs;
    const metaFlagsStale =
        flagsGenMs !== null && isFiniteNumber(nowMs) && nowMs - flagsGenMs > STALE_AGE_MS;
    const flagsStale = Boolean(metadata.flagsStale || metaFlagsStale || anyRowFlagsStale);
    const residualTargetCash = 1 - totalRecommendedWeight;
    const budgetExceeded = totalRecommendedWeight > 1 + 1e-9;

    const warnings = [];
    if (thesisProbUnmigrated) {
        warnings.push('THESIS PROB UNMIGRATED');
    }
    if (flagsStale) {
        warnings.push('FLAGS STALE');
    }
    if (budgetExceeded) {
        warnings.push('Budget >100% — scale ADDs pro-rata');
    }

    const clusterSummary = computeClusterSummary(sorted, metadata.riskPolicy);
    for (let i = 0; i < clusterSummary.length; i++) {
        const c = clusterSummary[i];
        if (c.warned) {
            warnings.push(
                `${c.label}: curr ${formatPctLabel(c.currentWeight)} / target ${formatPctLabel(c.targetWeight)}`
            );
        }
    }

    return {
        rows: sorted,
        totalCurrentWeight,
        totalRecommendedWeight,
        residualTargetCash,
        residualTargetCashLabel: 'Residual Target Cash',
        budgetExceeded,
        thesisProbUnmigrated,
        flagsStale,
        clusterSummary,
        warnings,
    };
}
