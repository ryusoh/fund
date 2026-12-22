/* global ResizeObserver */
import {
    DEFAULT_RISK_FREE_RATE,
    computeIsoCagrBands,
    getBenchmarkRate,
    getEffectiveDividendRate,
    getEffectiveEps,
    getEffectivePrice,
} from './decision.js';
import {
    convertValueToCurrency,
    formatCurrency as formatInSelectedCurrency,
    formatCurrencyCompact as formatCompactInSelectedCurrency,
} from '../../transactions/utils.js';
import { getSelectedCurrency, getShowChartLabels } from '../../transactions/state.js';

import {
    drawEndValue,
    generateYearBasedTicks,
    renderXAxis,
} from '../../transactions/chart/core.js';
import { BENCHMARK_GRADIENTS } from '../../transactions/chart/config.js';
import {
    colorWithAlpha,
    formatCrosshairDateLabel,
    getMonoFontFamily,
} from '../../transactions/chart/helpers.js';
import {
    drawCrosshairLine,
    drawCrosshairPoint,
    updateCrosshairUI,
} from '../../transactions/chart/interaction.js';
import { getChartPadding } from '../../transactions/chart/config.js';

export const CHART_FONT_SIZE = 11;
export const CHART_FONT_FAMILY = `${CHART_FONT_SIZE}px ${getMonoFontFamily()}`;
export const DEFAULT_CHART_PADDING = getChartPadding(false);
export const UNIT_BREAK_LABEL = 'PRICE → TOTAL-RETURN VALUE';

const LATEST_FX_DATE = '9999-12-31';
const YEAR_MS = 365.25 * 86_400_000;
const LOG_MULTIPLIERS = [1, 1.5, 2, 3, 5, 7];
const FORWARD_SAMPLE_COUNT = 25;
const LABEL_MIN_GAP_PX = 12;
const EPS_BASIS_MISMATCH_THRESHOLD = 0.15;
const MIN_PIT_SPAN_PX = 2;
const MIN_VIEWPORT_SCALE = 1;
const MAX_VIEWPORT_SCALE = 4;
const TOUCH_PAN_SLOP_PX = 10;
/** @type {{ scale: number, offsetRatio: number }} */
const DEFAULT_VIEWPORT = Object.freeze({ scale: MIN_VIEWPORT_SCALE, offsetRatio: 0 });

function isFinitePositive(value) {
    return typeof value === 'number' && Number.isFinite(value) && value > 0;
}

function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
}

function normalizeViewport(viewport) {
    const rawScale = Number(viewport?.scale);
    const scale = clamp(
        Number.isFinite(rawScale) ? rawScale : MIN_VIEWPORT_SCALE,
        MIN_VIEWPORT_SCALE,
        MAX_VIEWPORT_SCALE
    );
    const rawOffset = Number(viewport?.offsetRatio);
    return {
        scale,
        offsetRatio: scale === MIN_VIEWPORT_SCALE || !Number.isFinite(rawOffset) ? 0 : rawOffset,
    };
}

function clampViewportOffset(offsetPx, scale, plotWidth) {
    return clamp(offsetPx, plotWidth * (MIN_VIEWPORT_SCALE - scale), 0);
}

function formatPriceValue(usdValue) {
    if (!Number.isFinite(usdValue)) {
        return 'n/a';
    }
    const converted = convertValueToCurrency(usdValue, LATEST_FX_DATE, getSelectedCurrency());
    return formatInSelectedCurrency(converted);
}

function formatCompactPriceValue(usdValue) {
    if (!Number.isFinite(usdValue)) {
        return 'n/a';
    }
    const converted = convertValueToCurrency(usdValue, LATEST_FX_DATE, getSelectedCurrency());
    return formatCompactInSelectedCurrency(converted);
}

function parseUtcDayMs(dateStr) {
    if (typeof dateStr !== 'string') {
        return null;
    }
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(dateStr.trim());
    if (!match) {
        return null;
    }
    const year = Number(match[1]);
    const month = Number(match[2]);
    const day = Number(match[3]);
    const ms = Date.UTC(year, month - 1, day);
    return Number.isFinite(ms) ? ms : null;
}

function resolveTodayMs(config, history, decision) {
    const snapshotDay = parseUtcDayMs(decision?.snapshotDate);
    if (snapshotDay !== null) {
        return snapshotDay;
    }
    const prices = Array.isArray(history?.prices) ? history.prices : [];
    for (let i = prices.length - 1; i >= 0; i--) {
        const ms = parseUtcDayMs(prices[i]?.d);
        if (ms !== null) {
            return ms;
        }
    }
    const marketTs = parseUtcDayMs(config?.market?.marketDataUpdatedAt);
    if (marketTs !== null) {
        return marketTs;
    }
    const metaTs = parseUtcDayMs(config?.meta?.asOf);
    return metaTs !== null ? metaTs : Date.UTC(2026, 10, 20);
}

function collectNiceLogCandidates(yMin, yMax) {
    const candidates = [];
    const minExp = Math.floor(Math.log10(yMin)) - 1;
    const maxExp = Math.ceil(Math.log10(yMax)) + 1;
    for (let exp = minExp; exp <= maxExp; exp++) {
        const base = 10 ** exp;
        for (let i = 0; i < LOG_MULTIPLIERS.length; i++) {
            const val = LOG_MULTIPLIERS[i] * base;
            if (val >= yMin * 0.999 && val <= yMax * 1.001) {
                candidates.push(val);
            }
        }
    }
    return candidates;
}

export function computeLogTicks(
    yMin,
    yMax,
    yScale,
    { fontSize = CHART_FONT_SIZE, anchors = [] } = {}
) {
    if (!isFinitePositive(yMin) || !isFinitePositive(yMax) || yMax <= yMin) {
        return [];
    }
    const minSpacingPixels = Math.floor(fontSize);
    const seen = new Set();
    const pool = [];

    const addCandidate = (value, priority, isAnchor = false) => {
        if (!isFinitePositive(value) || value < yMin * 0.999 || value > yMax * 1.001) {
            return;
        }
        const key = Number(value.toPrecision(6));
        if (seen.has(key)) {
            return;
        }
        seen.add(key);
        const y = yScale(value);
        if (Number.isFinite(y)) {
            pool.push({ value, y, priority, isAnchor });
        }
    };

    for (let i = 0; i < anchors.length; i++) {
        addCandidate(anchors[i], 0, true);
    }

    const niceValues = collectNiceLogCandidates(yMin, yMax);
    if (niceValues.length > 0) {
        addCandidate(niceValues[0], 1);
        addCandidate(niceValues[niceValues.length - 1], 1);
    } else {
        addCandidate(yMin, 1);
        addCandidate(yMax, 1);
    }
    for (let i = 0; i < niceValues.length; i++) {
        addCandidate(niceValues[i], 2);
    }

    pool.sort((a, b) => {
        if (a.priority !== b.priority) {
            return a.priority - b.priority;
        }
        return b.value - a.value;
    });

    const selected = [];
    for (let i = 0; i < pool.length; i++) {
        const cand = pool[i];
        let collides = false;
        for (let j = 0; j < selected.length; j++) {
            if (Math.abs(cand.y - selected[j].y) < minSpacingPixels) {
                collides = true;
                break;
            }
        }
        if (!collides) {
            selected.push(cand);
        }
    }

    selected.sort((a, b) => a.value - b.value);
    return selected;
}

function extractSortedPositiveEps(history, todayMs) {
    const raw = Array.isArray(history?.eps) ? history.eps : [];
    const parsed = [];
    for (let i = 0; i < raw.length; i++) {
        const entry = raw[i];
        const dMs = parseUtcDayMs(entry?.d);
        const v = Number(entry?.v);
        if (dMs !== null && dMs <= todayMs && isFinitePositive(v)) {
            parsed.push({ d: entry.d, dMs, v });
        }
    }
    parsed.sort((a, b) => a.dMs - b.dMs);
    return parsed;
}

function extractSortedPositivePrices(history, minPastMs, todayMs) {
    const raw = Array.isArray(history?.prices) ? history.prices : [];
    const parsed = [];
    for (let i = 0; i < raw.length; i++) {
        const entry = raw[i];
        const dMs = parseUtcDayMs(entry?.d);
        const c = Number(entry?.c);
        if (dMs !== null && dMs >= minPastMs && dMs <= todayMs && isFinitePositive(c)) {
            parsed.push({ d: entry.d, dMs, close: c });
        }
    }
    parsed.sort((a, b) => a.dMs - b.dMs);
    return parsed;
}

function stepHoldEpsAt(epsPoints, dMs) {
    let current = epsPoints[0].v;
    for (let i = 0; i < epsPoints.length; i++) {
        if (epsPoints[i].dMs <= dMs) {
            current = epsPoints[i].v;
        } else {
            break;
        }
    }
    return current;
}

function extractSortedValuationHistory(history, todayMs) {
    const raw = Array.isArray(history?.valuationHistory) ? history.valuationHistory : [];
    const parsed = [];
    for (let i = 0; i < raw.length; i++) {
        const entry = raw[i];
        const dMs = parseUtcDayMs(entry?.d);
        const strongBuy = Number(entry?.strongBuy);
        const buy = Number(entry?.buy);
        const fair = Number(entry?.fair);
        const sell = Number(entry?.sell);
        const validBands =
            isFinitePositive(strongBuy) &&
            isFinitePositive(buy) &&
            isFinitePositive(fair) &&
            isFinitePositive(sell);
        if (dMs !== null && dMs <= todayMs && validBands) {
            parsed.push({ d: entry.d, dMs, strongBuy, buy, fair, sell });
        }
    }
    parsed.sort((a, b) => a.dMs - b.dMs);
    return parsed;
}

function stepHoldBandsAt(pitBands, dMs) {
    if (!Array.isArray(pitBands) || pitBands.length === 0 || dMs < pitBands[0].dMs) {
        return null;
    }
    let current = pitBands[0];
    for (let i = 1; i < pitBands.length; i++) {
        if (pitBands[i].dMs <= dMs) {
            current = pitBands[i];
        } else {
            break;
        }
    }
    return {
        strongBuy: current.strongBuy,
        buy: current.buy,
        fair: current.fair,
        sell: current.sell,
    };
}

function extractSortedPeReference(history, todayMs) {
    const raw = Array.isArray(history?.peReferenceHistory) ? history.peReferenceHistory : [];
    const parsed = [];
    for (let i = 0; i < raw.length; i++) {
        const entry = raw[i];
        const dMs = parseUtcDayMs(entry?.d);
        const p25 = Number(entry?.p25);
        const median = Number(entry?.median);
        const p75 = Number(entry?.p75);
        const valid = isFinitePositive(p25) && isFinitePositive(median) && isFinitePositive(p75);
        if (dMs !== null && dMs <= todayMs && valid) {
            parsed.push({ d: entry.d, dMs, p25, median, p75 });
        }
    }
    parsed.sort((a, b) => a.dMs - b.dMs);
    return parsed;
}

function findPeRefAt(peRefPoints, dMs) {
    if (!Array.isArray(peRefPoints) || peRefPoints.length === 0 || dMs < peRefPoints[0].dMs) {
        return null;
    }
    let current = peRefPoints[0];
    for (let i = 1; i < peRefPoints.length; i++) {
        if (peRefPoints[i].dMs <= dMs) {
            current = peRefPoints[i];
        } else {
            break;
        }
    }
    return {
        p25: current.p25,
        median: current.median,
        p75: current.p75,
    };
}

function hasEpsBasisMismatch(config, epsHistAtToday) {
    const overrideEps = Number(config?.model?.preferences?.overrides?.eps);
    if (!isFinitePositive(overrideEps) || !isFinitePositive(epsHistAtToday)) {
        return false;
    }
    const effectiveEps = getEffectiveEps(config);
    if (!isFinitePositive(effectiveEps)) {
        return false;
    }
    return Math.abs(epsHistAtToday / effectiveEps - 1) > EPS_BASIS_MISMATCH_THRESHOLD;
}

function resolveBandOptions(config, metrics) {
    const prefs = config?.model?.preferences || {};
    const targetCagr = Number.isFinite(Number(metrics?.targetCagr))
        ? Number(metrics.targetCagr)
        : Number(prefs.targetCagr ?? 0.12);
    const benchmark = Number.isFinite(Number(metrics?.benchmark))
        ? Number(metrics.benchmark)
        : getBenchmarkRate(config);
    const riskFreeRate = Number.isFinite(Number(metrics?.riskFreeRate))
        ? Number(metrics.riskFreeRate)
        : Number(prefs.riskFreeRate ?? DEFAULT_RISK_FREE_RATE);
    const horizon = Number.isFinite(Number(metrics?.horizon))
        ? Number(metrics.horizon)
        : Number(prefs.horizon ?? 5);
    const expectedTerminalTotalValue = Number.isFinite(Number(metrics?.expectedTerminalTotalValue))
        ? Number(metrics.expectedTerminalTotalValue)
        : null;
    return {
        targetCagr,
        benchmark,
        riskFreeRate,
        strongCagr: targetCagr + 0.05,
        horizon: horizon > 0 ? horizon : 5,
        expectedTerminalTotalValue,
    };
}

function buildPastPointsAndBands({
    mode,
    pastPrices,
    epsPoints,
    pitBands,
    peRefPoints,
    bandToday,
    epsHistAtToday,
    xPastScale,
}) {
    let multiples = null;
    if (mode === 'eps-corridor' && bandToday && isFinitePositive(epsHistAtToday)) {
        multiples = {
            strongBuy: bandToday.strongBuy / epsHistAtToday,
            buy: bandToday.buy / epsHistAtToday,
            fair: bandToday.fair / epsHistAtToday,
            sell: bandToday.sell / epsHistAtToday,
        };
    }

    const pastPoints = pastPrices.map((pt) => {
        let bands = null;
        if (mode === 'pit-valuation') {
            bands = stepHoldBandsAt(pitBands, pt.dMs);
        } else if (mode === 'eps-corridor' && multiples) {
            const epsVal = stepHoldEpsAt(epsPoints, pt.dMs);
            bands = {
                strongBuy: multiples.strongBuy * epsVal,
                buy: multiples.buy * epsVal,
                fair: multiples.fair * epsVal,
                sell: multiples.sell * epsVal,
            };
        } else if (mode === 'horizontal-bands' && bandToday) {
            bands = { ...bandToday };
        }
        const peRef =
            mode === 'pit-valuation' && bands === null ? findPeRefAt(peRefPoints, pt.dMs) : null;
        return {
            ...pt,
            x: xPastScale(pt.dMs),
            bands,
            peRef,
        };
    });

    return { pastPoints, multiples };
}

function buildForwardCurvesAndRays({
    todayPrice,
    futureYears,
    futureStartYears = 0,
    bandOpts,
    outcomes,
    xFutureScale,
}) {
    const futureCurves = [];
    const futureSpan = futureYears - futureStartYears;
    if (!(futureSpan > 0)) {
        return { futureCurves, scenarioRays: [] };
    }
    for (let i = 0; i < FORWARD_SAMPLE_COUNT; i++) {
        const t = futureStartYears + (i / (FORWARD_SAMPLE_COUNT - 1)) * futureSpan;
        const bands = computeIsoCagrBands(
            bandOpts.expectedTerminalTotalValue,
            bandOpts.horizon,
            bandOpts,
            t
        );
        if (bands) {
            futureCurves.push({ t, x: xFutureScale(t), bands });
        }
    }

    const activeOutcomes = Array.isArray(outcomes) ? outcomes : [];
    const scenarioRays = [];
    for (let i = 0; i < activeOutcomes.length; i++) {
        const outcome = activeOutcomes[i];
        const cagr = Number(outcome?.totalReturnCagr);
        if (!isFinitePositive(todayPrice) || !Number.isFinite(cagr) || 1 + cagr <= 0) {
            continue;
        }
        const points = [];
        for (let s = 0; s < FORWARD_SAMPLE_COUNT; s++) {
            const t = futureStartYears + (s / (FORWARD_SAMPLE_COUNT - 1)) * futureSpan;
            points.push({ t, x: xFutureScale(t), value: todayPrice * (1 + cagr) ** t });
        }
        const endValue = todayPrice * (1 + cagr) ** futureYears;
        const terminalTotalValue = isFinitePositive(Number(outcome.terminalTotalValue))
            ? Number(outcome.terminalTotalValue)
            : todayPrice * (1 + cagr) ** bandOpts.horizon;
        scenarioRays.push({
            id: outcome.id || String(outcome.name || 'scenario').toLowerCase(),
            name: outcome.name || outcome.id || 'Scenario',
            prob: Number(outcome.prob ?? 0),
            totalReturnCagr: cagr,
            endValue,
            terminalTotalValue,
            points,
        });
    }

    return { futureCurves, scenarioRays };
}

function computeYDomain(todayPrice, pastPoints, futureCurves, scenarioRays) {
    const coreValues = [];
    if (isFinitePositive(todayPrice)) {
        coreValues.push(todayPrice);
    }
    for (let i = 0; i < pastPoints.length; i++) {
        if (isFinitePositive(pastPoints[i].close)) {
            coreValues.push(pastPoints[i].close);
        }
    }
    for (let i = 0; i < scenarioRays.length; i++) {
        const pts = scenarioRays[i].points;
        for (let j = 0; j < pts.length; j++) {
            if (isFinitePositive(pts[j].value)) {
                coreValues.push(pts[j].value);
            }
        }
    }

    if (coreValues.length === 0) {
        return { yMin: 1, yMax: 100 };
    }
    const coreMin = Math.min(...coreValues);
    const coreMax = Math.max(...coreValues);
    const clampLo = 0.35 * coreMin;
    const clampHi = 3.0 * coreMax;

    const allValues = [...coreValues];
    const pushClampedBands = (bands) => {
        if (!bands) {
            return;
        }
        [bands.strongBuy, bands.buy, bands.fair, bands.sell].forEach((val) => {
            if (isFinitePositive(val)) {
                allValues.push(clamp(val, clampLo, clampHi));
            }
        });
    };
    pastPoints.forEach((pt) => pushClampedBands(pt.bands));
    futureCurves.forEach((pt) => pushClampedBands(pt.bands));

    const rawMin = Math.min(...allValues);
    const rawMax = Math.max(...allValues);
    const logMin = Math.log(rawMin);
    const logMax = Math.log(rawMax);
    const span = Math.max(logMax - logMin, Math.log(1.2));
    return {
        yMin: Math.exp(logMin - 0.08 * span),
        yMax: Math.exp(logMax + 0.08 * span),
    };
}

function formatEdgePrice(usdValue) {
    if (!Number.isFinite(usdValue)) {
        return 'n/a';
    }
    const converted = convertValueToCurrency(usdValue, LATEST_FX_DATE, getSelectedCurrency());
    if (Math.abs(converted) >= 100) {
        return formatCompactInSelectedCurrency(Math.round(converted));
    }
    return formatInSelectedCurrency(converted);
}

function formatEdgeLabel(ray) {
    return formatEdgePrice(ray.endValue);
}

function packRightEdgeLabels(scenarioRays, yScale, plotTop, plotBottom) {
    const items = scenarioRays
        .map((ray) => {
            const targetY = yScale(ray.endValue);
            const isBase = String(ray.id || ray.name || '')
                .toLowerCase()
                .startsWith('base');
            return {
                id: ray.id,
                isBase,
                targetY,
                y: clamp(targetY, plotTop + 6, plotBottom - 6),
                label: formatEdgeLabel(ray),
                endValue: ray.endValue,
                terminalTotalValue: ray.terminalTotalValue,
            };
        })
        .sort((a, b) => a.targetY - b.targetY);

    for (let i = 1; i < items.length; i++) {
        if (items[i].y - items[i - 1].y < LABEL_MIN_GAP_PX) {
            items[i].y = items[i - 1].y + LABEL_MIN_GAP_PX;
        }
    }
    const maxY = plotBottom - 6;
    if (items.length > 0 && items[items.length - 1].y > maxY) {
        items[items.length - 1].y = maxY;
        for (let i = items.length - 2; i >= 0; i--) {
            if (items[i + 1].y - items[i].y < LABEL_MIN_GAP_PX) {
                items[i].y = Math.max(plotTop + 6, items[i + 1].y - LABEL_MIN_GAP_PX);
            }
        }
    }
    return items;
}

// Gate 1 (thesis broken) is a verdict/summary fact, not a chart mode: the chart
// keeps its normal price/band frame and paints the state as a status line.
function resolveChartMode(pitBands, epsAll, todayMs, config, bandToday) {
    if (pitBands.length >= 1 && bandToday) {
        return 'pit-valuation';
    }
    const twoYearsAgoMs = todayMs - 2 * YEAR_MS;
    const epsInTwoYears = epsAll.filter((pt) => pt.dMs >= twoYearsAgoMs);
    const epsHistAtToday = epsAll.length > 0 ? epsAll[epsAll.length - 1].v : null;
    if (epsInTwoYears.length >= 2 && !hasEpsBasisMismatch(config, epsHistAtToday)) {
        return 'eps-corridor';
    }
    return 'horizontal-bands';
}

function resolveChartSplits(mode, horizonMode, horizon, plotLeft, plotRight) {
    const pastYears = mode === 'horizontal-bands' ? 1 : 2;
    const futureYears = horizonMode === 'full' ? horizon : Math.min(2, horizon);
    const naturalSplit = pastYears / (pastYears + futureYears);
    const splitRatio = clamp(naturalSplit, 0.3, 0.6);
    const hasScaleBreak = Math.abs(splitRatio - naturalSplit) > 0.02;
    const xToday = plotLeft + (plotRight - plotLeft) * splitRatio;
    return { pastYears, futureYears, splitRatio, hasScaleBreak, xToday };
}

function buildViewportTransform({
    pastYears,
    futureYears,
    baseXToday,
    plotLeft,
    plotRight,
    plotWidth,
    todayMs,
    viewport,
}) {
    const baseMinPastMs = todayMs - pastYears * YEAR_MS;
    const resolvedViewport = normalizeViewport(viewport);
    const viewportOffset = clampViewportOffset(
        resolvedViewport.offsetRatio * plotWidth,
        resolvedViewport.scale,
        plotWidth
    );
    resolvedViewport.offsetRatio = viewportOffset / plotWidth;
    const transformX = (x) => plotLeft + (x - plotLeft) * resolvedViewport.scale + viewportOffset;
    const invertTransformedX = (x) =>
        plotLeft + (x - plotLeft - viewportOffset) / resolvedViewport.scale;
    const xPastScale = (dMs) =>
        transformX(
            plotLeft + ((dMs - baseMinPastMs) / (todayMs - baseMinPastMs)) * (baseXToday - plotLeft)
        );
    const xFutureScale = (t) =>
        transformX(baseXToday + (t / futureYears) * (plotRight - baseXToday));
    const invertXPast = (x) =>
        baseMinPastMs +
        ((invertTransformedX(x) - plotLeft) / (baseXToday - plotLeft)) * (todayMs - baseMinPastMs);
    const invertXFuture = (x) =>
        ((invertTransformedX(x) - baseXToday) / (plotRight - baseXToday)) * futureYears;
    const xTimeScale = (timeMs) =>
        timeMs <= todayMs ? xPastScale(timeMs) : xFutureScale((timeMs - todayMs) / YEAR_MS);
    const xToday = transformX(baseXToday);
    const hasPastWindow = xToday > plotLeft;
    const hasFutureWindow = xToday < plotRight;
    const futureStartYears = hasFutureWindow ? clamp(invertXFuture(plotLeft), 0, futureYears) : 0;
    const futureEndYears = hasFutureWindow ? clamp(invertXFuture(plotRight), 0, futureYears) : 0;
    const minPastMs = hasPastWindow
        ? clamp(invertXPast(plotLeft), baseMinPastMs, todayMs)
        : todayMs + futureStartYears * YEAR_MS;
    const maxFutureMs = hasFutureWindow ? todayMs + futureEndYears * YEAR_MS : todayMs;

    return {
        viewport: resolvedViewport,
        xPastScale,
        xFutureScale,
        invertXFuture,
        xTimeScale,
        xToday,
        hasPastWindow,
        futureStartYears,
        futureEndYears,
        minPastMs,
        maxFutureMs,
    };
}

function buildChartMetadata(history, decision, metrics, config, mode) {
    const dividendRate = getEffectiveDividendRate(config) ?? 0;
    const h = history || {};
    const d = decision || {};
    const m = metrics || {};
    return {
        priceBasis: h.priceBasis || 'unavailable',
        priceBasisVerified: Boolean(h.priceBasisVerified),
        epsPointInTimeCertified: Boolean(h.epsPointInTimeCertified),
        valuationPointInTime: mode === 'pit-valuation',
        hasDividends: dividendRate > 0,
        unitBreak: UNIT_BREAK_LABEL,
        verdictLabel: d.verdictLabel || '',
        nextTrigger: d.nextTrigger || null,
        meanCagr: m.expectedCagr !== undefined ? m.expectedCagr : null,
    };
}

/**
 * @param {{
 *   config?: any,
 *   history?: any,
 *   decision?: any,
 *   metrics?: any,
 *   horizonMode?: string,
 *   width?: number,
 *   height?: number,
 *   padding?: { top: number, right: number, bottom: number, left: number },
 *   viewport?: { scale?: number, offsetRatio?: number },
 * }} [options]
 */
export function buildDecisionChartGeometry({
    config,
    history,
    decision,
    metrics,
    horizonMode = '2y',
    width,
    height,
    padding,
    viewport = DEFAULT_VIEWPORT,
} = {}) {
    if (!isFinitePositive(width) || !isFinitePositive(height)) {
        return null;
    }
    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const resolvedPadding = padding || getChartPadding(isMobile);
    const plotLeft = resolvedPadding.left;
    const plotRight = width - resolvedPadding.right;
    const plotTop = resolvedPadding.top;
    const plotBottom = height - resolvedPadding.bottom;
    const plotWidth = plotRight - plotLeft;
    const plotHeight = plotBottom - plotTop;
    if (!(plotWidth > 0) || !(plotHeight > 0)) {
        return null;
    }

    const metricsPrice = Number(metrics && metrics.price);
    const todayPrice = isFinitePositive(metricsPrice) ? metricsPrice : getEffectivePrice(config);
    const bandOpts = resolveBandOptions(config, metrics);
    const todayMs = resolveTodayMs(config, history, decision);

    const bandToday =
        (decision && decision.bands) ||
        computeIsoCagrBands(bandOpts.expectedTerminalTotalValue, bandOpts.horizon, bandOpts, 0);
    const pitBands = extractSortedValuationHistory(history, todayMs);
    const peRefPoints = extractSortedPeReference(history, todayMs);
    const epsAll = extractSortedPositiveEps(history, todayMs);
    const mode = resolveChartMode(pitBands, epsAll, todayMs, config, bandToday);
    const {
        pastYears,
        futureYears,
        splitRatio,
        hasScaleBreak,
        xToday: baseXToday,
    } = resolveChartSplits(mode, horizonMode, bandOpts.horizon, plotLeft, plotRight);

    const {
        viewport: resolvedViewport,
        xPastScale,
        xFutureScale,
        invertXFuture,
        xTimeScale,
        xToday,
        hasPastWindow,
        futureStartYears,
        futureEndYears,
        minPastMs,
        maxFutureMs,
    } = buildViewportTransform({
        pastYears,
        futureYears,
        baseXToday,
        plotLeft,
        plotRight,
        plotWidth,
        todayMs,
        viewport,
    });

    const epsHistAtToday = epsAll.length > 0 ? epsAll[epsAll.length - 1].v : null;

    const pastPrices = hasPastWindow
        ? extractSortedPositivePrices(history, minPastMs, todayMs)
        : [];
    const { pastPoints, multiples } = buildPastPointsAndBands({
        mode,
        pastPrices,
        epsPoints: epsAll,
        pitBands,
        peRefPoints,
        bandToday,
        epsHistAtToday,
        xPastScale,
    });

    const { futureCurves, scenarioRays } = buildForwardCurvesAndRays({
        todayPrice,
        futureYears: futureEndYears,
        futureStartYears,
        bandOpts,
        outcomes: metrics && metrics.outcomes,
        xFutureScale,
    });

    const { yMin, yMax } = computeYDomain(todayPrice, pastPoints, futureCurves, scenarioRays);
    const logMin = Math.log(yMin);
    const logSpan = Math.log(yMax) - logMin;
    const yScale = (val) => {
        if (!isFinitePositive(val) || !(logSpan > 0)) {
            return plotBottom;
        }
        return plotBottom - ((Math.log(val) - logMin) / logSpan) * plotHeight;
    };

    const yTicks = computeLogTicks(yMin, yMax, yScale, {
        fontSize: CHART_FONT_SIZE,
        anchors: isFinitePositive(todayPrice) ? [todayPrice] : [],
    });
    const rightLabels = packRightEdgeLabels(scenarioRays, yScale, plotTop, plotBottom);

    return {
        mode,
        horizonMode,
        horizon: bandOpts.horizon,
        pastYears,
        futureYears,
        splitRatio,
        hasScaleBreak,
        width,
        height,
        padding: resolvedPadding,
        plotLeft,
        plotRight,
        plotTop,
        plotBottom,
        plotWidth,
        plotHeight,
        xToday,
        minPastMs,
        maxFutureMs,
        todayMs,
        todayPrice,
        bandOpts,
        bandToday,
        epsHistAtToday,
        epsMultiples: multiples,
        pitBands,
        peRefPoints,
        firstPitMs: pitBands.length > 0 ? pitBands[0].dMs : null,
        viewport: resolvedViewport,
        xPastScale,
        xFutureScale,
        invertXFuture,
        xTimeScale,
        pastPoints,
        futureCurves,
        scenarioRays,
        rightLabels,
        yMin,
        yMax,
        yScale,
        yTicks,
        ...buildChartMetadata(history, decision, metrics, config, mode),
    };
}

function classifyPointZone(value, bands, mode) {
    if (!bands) {
        return mode === 'pit-valuation' ? 'Untracked' : 'n/a';
    }
    if (!isFinitePositive(value)) {
        return 'n/a';
    }
    if (value <= bands.strongBuy) {
        return 'DEEP';
    }
    if (value <= bands.buy) {
        return 'BUY';
    }
    if (value <= bands.fair) {
        return 'FAIR';
    }
    if (value <= bands.sell) {
        return 'RICH';
    }
    return 'SELL';
}

function findNearestPastPoint(pastPoints, pointerX) {
    if (!pastPoints || pastPoints.length === 0) {
        return null;
    }
    let lo = 0;
    let hi = pastPoints.length - 1;
    while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (pastPoints[mid].x < pointerX) {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    if (lo > 0) {
        const prevDist = Math.abs(pastPoints[lo - 1].x - pointerX);
        const currDist = Math.abs(pastPoints[lo].x - pointerX);
        if (prevDist <= currDist) {
            return pastPoints[lo - 1];
        }
    }
    return pastPoints[lo];
}

function findScenarioRay(rays, role) {
    return rays.find((ray) =>
        String(ray.id || ray.name || '')
            .toLowerCase()
            .startsWith(role)
    );
}

export function resolveCrosshairHit(pointerX, geometry) {
    if (!geometry || !Number.isFinite(pointerX)) {
        return null;
    }
    if (pointerX < geometry.plotLeft || pointerX > geometry.plotRight) {
        return null;
    }
    if (pointerX <= geometry.xToday) {
        const pt = findNearestPastPoint(geometry.pastPoints, pointerX);
        if (!pt) {
            return null;
        }
        const zoneLabel = classifyPointZone(pt.close, pt.bands, geometry.mode);
        const basisLabel = geometry.priceBasisVerified ? 'Raw close' : 'Legacy close (unverified)';
        const epsCaveat =
            geometry.mode === 'eps-corridor'
                ? 'Thesis×EPS cached (not strictly point-in-time; not for backtesting)'
                : null;
        return {
            side: 'past',
            x: pt.x,
            y: geometry.yScale(pt.close),
            date: pt.d,
            close: pt.close,
            bands: pt.bands || null,
            priceBasis: geometry.priceBasis,
            priceBasisVerified: geometry.priceBasisVerified,
            basisLabel,
            zoneLabel,
            epsPointInTimeCertified: geometry.epsPointInTimeCertified,
            epsCaveat,
            peRef: pt.bands === null ? pt.peRef || null : null,
            unit: 'closePrice',
        };
    }

    const yearsAhead = clamp(geometry.invertXFuture(pointerX), 0, geometry.futureYears);
    const rayValue = (role) => {
        const ray = findScenarioRay(geometry.scenarioRays, role);
        if (!ray || !isFinitePositive(geometry.todayPrice)) {
            return null;
        }
        return geometry.todayPrice * (1 + ray.totalReturnCagr) ** yearsAhead;
    };
    const futureBands = computeIsoCagrBands(
        geometry.bandOpts.expectedTerminalTotalValue,
        geometry.horizon,
        geometry.bandOpts,
        yearsAhead
    );
    return {
        side: 'future',
        x: pointerX,
        yearsAhead,
        bullValue: rayValue('bull'),
        baseValue: rayValue('base'),
        bearValue: rayValue('bear'),
        bands: futureBands || null,
        buyEntryValue: futureBands ? futureBands.buy : null,
        fairEntryValue: futureBands ? futureBands.fair : null,
        hasScaleBreak: geometry.hasScaleBreak,
        hasDividends: geometry.hasDividends,
        unit: 'totalReturnValue',
    };
}

/**
 * @param {any} ctx
 * @param {any[]} pts
 * @param {(pt: any) => number} valueFn
 * @param {(val: number) => number} yScale
 * @param {number} plotTop
 * @param {number} plotBottom
 * @param {any} strokeStyle
 * @param {number} lineWidth
 * @param {boolean | number[]} [dashed=false]
 */
function strokeSeriesPath(
    ctx,
    pts,
    valueFn,
    yScale,
    plotTop,
    plotBottom,
    strokeStyle,
    lineWidth,
    dashed = false
) {
    if (pts.length < 2) {
        return;
    }
    ctx.save();
    ctx.strokeStyle = strokeStyle;
    ctx.lineWidth = lineWidth;
    if (dashed) {
        ctx.setLineDash(Array.isArray(dashed) ? dashed : [4, 4]);
    }
    ctx.beginPath();
    let started = false;
    for (let i = 0; i < pts.length; i++) {
        const val = valueFn(pts[i]);
        if (!isFinitePositive(val)) {
            continue;
        }
        const y = clamp(yScale(val), plotTop, plotBottom);
        if (!started) {
            ctx.moveTo(pts[i].x, y);
            started = true;
        } else {
            ctx.lineTo(pts[i].x, y);
        }
    }
    if (started) {
        ctx.stroke();
    }
    ctx.restore();
}

function resolveHorizontalGradient(ctx, x0, x1, startColor, endColor) {
    if (
        typeof ctx.createLinearGradient === 'function' &&
        Number.isFinite(x0) &&
        Number.isFinite(x1)
    ) {
        const grad = ctx.createLinearGradient(x0, 0, x1, 0);
        grad.addColorStop(0, startColor);
        grad.addColorStop(1, endColor);
        return grad;
    }
    return null;
}

function buildPitPastBandSeries(geometry) {
    const { pitBands, bandToday, plotLeft, xToday, minPastMs, todayMs, xPastScale } = geometry;
    if (
        xToday <= plotLeft ||
        !Array.isArray(pitBands) ||
        pitBands.length === 0 ||
        typeof xPastScale !== 'function'
    ) {
        return [];
    }
    const startMs = Math.max(minPastMs, pitBands[0].dMs);
    const xStart = clamp(xPastScale(startMs), plotLeft, xToday);
    if (xToday - xStart < MIN_PIT_SPAN_PX) {
        return [];
    }
    const initialBands = stepHoldBandsAt(pitBands, startMs);
    if (!initialBands) {
        return [];
    }
    const series = [{ x: xStart, bands: initialBands }];
    for (let i = 0; i < pitBands.length; i++) {
        const entry = pitBands[i];
        if (entry.dMs <= startMs || entry.dMs >= todayMs) {
            continue;
        }
        const ex = clamp(xPastScale(entry.dMs), plotLeft, xToday);
        const prevBands = series[series.length - 1].bands;
        series.push({ x: ex, bands: prevBands });
        series.push({
            x: ex,
            bands: {
                strongBuy: entry.strongBuy,
                buy: entry.buy,
                fair: entry.fair,
                sell: entry.sell,
            },
        });
    }
    const tailBands = series[series.length - 1].bands;
    const todayBands = bandToday || tailBands;
    if (series[series.length - 1].x < xToday) {
        series.push({ x: xToday, bands: todayBands });
    }
    return series;
}

function buildPastBandSeries(geometry) {
    if (geometry.xToday <= geometry.plotLeft) {
        return [];
    }
    if (geometry.mode === 'pit-valuation') {
        return buildPitPastBandSeries(geometry);
    }
    const { pastPoints, bandToday, plotLeft, xToday } = geometry;
    const valid = pastPoints.filter((p) => p.bands);
    if (valid.length === 0) {
        return bandToday
            ? [
                  { x: plotLeft, bands: bandToday },
                  { x: xToday, bands: bandToday },
              ]
            : [];
    }
    const series = [...valid];
    if (series[0].x > plotLeft) {
        series.unshift({ x: plotLeft, bands: series[0].bands });
    }
    if (series[series.length - 1].x < xToday) {
        series.push({ x: xToday, bands: bandToday || series[series.length - 1].bands });
    }
    return series;
}

function fillBandPolygon(ctx, pts, topKey, botKey, fillStyle, yScale, plotTop, plotBottom) {
    const valid = pts.filter((p) => p.bands);
    if (valid.length < 2) {
        return;
    }
    ctx.save();
    ctx.fillStyle = fillStyle;
    ctx.beginPath();
    for (let i = 0; i < valid.length; i++) {
        const yVal = topKey ? clamp(yScale(valid[i].bands[topKey]), plotTop, plotBottom) : plotTop;
        if (i === 0) {
            ctx.moveTo(valid[i].x, yVal);
        } else {
            ctx.lineTo(valid[i].x, yVal);
        }
    }
    for (let i = valid.length - 1; i >= 0; i--) {
        const yVal = botKey
            ? clamp(yScale(valid[i].bands[botKey]), plotTop, plotBottom)
            : plotBottom;
        ctx.lineTo(valid[i].x, yVal);
    }
    ctx.closePath();
    ctx.fill();
    ctx.restore();
}

function paintUntrackedPeReference(ctx, geometry) {
    const { mode, peRefPoints, firstPitMs, minPastMs, todayMs, plotLeft, plotTop, plotBottom } =
        geometry;
    const { xToday, xPastScale, yScale } = geometry;
    if (mode !== 'pit-valuation' || typeof xPastScale !== 'function') {
        return;
    }
    if (Array.isArray(peRefPoints) && peRefPoints.length >= 2) {
        const untrackedEndMs = firstPitMs !== null ? Math.min(firstPitMs, todayMs) : todayMs;
        const untrackedPts = peRefPoints
            .filter((pt) => pt.dMs >= minPastMs && pt.dMs <= untrackedEndMs)
            .map((pt) => ({
                x: clamp(xPastScale(pt.dMs), plotLeft, xToday),
                bands: { p25: pt.p25, median: pt.median, p75: pt.p75 },
            }));
        if (untrackedPts.length >= 2) {
            fillBandPolygon(
                ctx,
                untrackedPts,
                'p75',
                'p25',
                'rgba(139, 148, 158, 0.10)',
                yScale,
                plotTop,
                plotBottom
            );
            strokeSeriesPath(
                ctx,
                untrackedPts,
                (pt) => pt.bands.p25,
                yScale,
                plotTop,
                plotBottom,
                'rgba(139, 148, 158, 0.30)',
                1,
                [2, 3]
            );
            strokeSeriesPath(
                ctx,
                untrackedPts,
                (pt) => pt.bands.p75,
                yScale,
                plotTop,
                plotBottom,
                'rgba(139, 148, 158, 0.30)',
                1,
                [2, 3]
            );
            strokeSeriesPath(
                ctx,
                untrackedPts,
                (pt) => pt.bands.median,
                yScale,
                plotTop,
                plotBottom,
                'rgba(139, 148, 158, 0.50)',
                1,
                [4, 3]
            );
        }
    }
    if (firstPitMs !== null) {
        const xPitStart = clamp(xPastScale(firstPitMs), plotLeft, xToday);
        if (xPitStart > plotLeft + MIN_PIT_SPAN_PX && xToday - xPitStart >= MIN_PIT_SPAN_PX) {
            ctx.save();
            ctx.strokeStyle = 'rgba(255, 255, 255, 0.16)';
            ctx.lineWidth = 1;
            ctx.setLineDash([2, 4]);
            ctx.beginPath();
            ctx.moveTo(xPitStart, plotTop);
            ctx.lineTo(xPitStart, plotBottom);
            ctx.stroke();
            ctx.restore();
        }
    }
}

function paintZoneBands(ctx, geometry, colors) {
    const { futureCurves, yScale, plotTop, plotBottom } = geometry;

    paintUntrackedPeReference(ctx, geometry);

    const pastBandSeries = buildPastBandSeries(geometry);

    const greenDeep = colors.greenDeepFill || 'rgba(29, 92, 46, 0.50)';
    const greenBuy = colors.greenFill || 'rgba(29, 92, 46, 0.36)';
    const fairNeutral = colors.fairFill || 'rgba(13, 18, 30, 0.26)';
    const goldRich = colors.goldFill || 'rgba(132, 102, 6, 0.34)';
    const redSell = colors.redFill || 'rgba(129, 37, 29, 0.46)';

    [pastBandSeries, futureCurves].forEach((series) => {
        fillBandPolygon(ctx, series, 'strongBuy', null, greenDeep, yScale, plotTop, plotBottom);
        fillBandPolygon(ctx, series, 'buy', 'strongBuy', greenBuy, yScale, plotTop, plotBottom);
        fillBandPolygon(ctx, series, 'fair', 'buy', fairNeutral, yScale, plotTop, plotBottom);
        fillBandPolygon(ctx, series, 'sell', 'fair', goldRich, yScale, plotTop, plotBottom);
        fillBandPolygon(ctx, series, null, 'sell', redSell, yScale, plotTop, plotBottom);
    });

    const pastBorderSpecs = [
        { key: 'strongBuy', color: colors.greenDeep || '#81c995' },
        { key: 'buy', color: colors.green || '#34a853' },
        { key: 'fair', color: colors.gold || '#f0b90b' },
        { key: 'sell', color: colors.red || '#ea4335' },
    ];
    const pastValidBands = pastBandSeries.filter((p) => p.bands);
    pastBorderSpecs.forEach(({ key, color }) => {
        strokeSeriesPath(
            ctx,
            pastValidBands,
            (pt) => pt.bands[key],
            yScale,
            plotTop,
            plotBottom,
            colorWithAlpha(color, 0.48),
            1,
            false
        );
    });
}

function paintAxesAndGrid(ctx, geometry, colors) {
    const { plotLeft, plotRight, plotTop, plotBottom, yTicks, minPastMs, maxFutureMs, xTimeScale } =
        geometry;
    const plotWidth = plotRight - plotLeft;
    const plotHeight = plotBottom - plotTop;
    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const monoFont = getMonoFontFamily();
    const axisFontSize = isMobile ? 9 : CHART_FONT_SIZE;
    const axisFont = `${axisFontSize}px ${monoFont}`;

    ctx.save();
    ctx.font = axisFont;
    ctx.strokeStyle = colors.grid || 'rgba(255, 255, 255, 0.08)';
    ctx.fillStyle = colors.muted || '#8b949e';
    ctx.lineWidth = 1;

    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    yTicks.forEach((tick) => {
        ctx.beginPath();
        ctx.moveTo(plotLeft, tick.y);
        ctx.lineTo(plotRight, tick.y);
        ctx.stroke();
        ctx.fillStyle = colors.muted || '#8b949e';
        ctx.fillText(formatCompactPriceValue(tick.value), plotLeft - (isMobile ? 8 : 10), tick.y);
    });

    const axisPadding = { left: plotLeft, top: plotTop };
    const yearTicks = generateYearBasedTicks(minPastMs, maxFutureMs);
    ctx.fillStyle = colors.muted || '#8b949e';
    renderXAxis(
        ctx,
        yearTicks,
        xTimeScale,
        axisPadding,
        plotWidth,
        plotHeight,
        isMobile,
        monoFont,
        true
    );
    ctx.strokeStyle = colors.frameBorder || 'rgba(128, 128, 128, 0.5)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.rect(plotLeft, plotTop, plotWidth, plotHeight);
    ctx.stroke();
    ctx.restore();
}

function paintStatusNotice(ctx, geometry, colors) {
    const { plotLeft, priceBasisVerified } = geometry;
    const warnings = [];
    if (!priceBasisVerified) {
        warnings.push('⚑ PRICE BASIS UNVERIFIED');
    }
    if (warnings.length === 0) {
        return;
    }
    ctx.save();
    ctx.font = CHART_FONT_FAMILY;
    ctx.textBaseline = 'top';
    ctx.textAlign = 'left';
    ctx.fillStyle = colors.muted || '#8b949e';
    ctx.fillText(warnings.join(' · '), plotLeft + 4, 2);
    ctx.restore();
}

function paintCurvesAndRays(ctx, geometry, colors) {
    const {
        futureCurves,
        scenarioRays,
        rightLabels,
        yScale,
        plotTop,
        plotBottom,
        xToday,
        plotRight,
    } = geometry;

    const bandKeys = [
        { key: 'strongBuy', color: colors.greenDeep || '#81c995' },
        { key: 'buy', color: colors.green || '#34a853' },
        { key: 'fair', color: colors.gold || '#f0b90b' },
        { key: 'sell', color: colors.red || '#ea4335' },
    ];
    bandKeys.forEach(({ key, color }) => {
        strokeSeriesPath(
            ctx,
            futureCurves,
            (pt) => pt.bands[key],
            yScale,
            plotTop,
            plotBottom,
            colorWithAlpha(color, 0.58),
            1,
            true
        );
    });

    const baseBlueGradient = BENCHMARK_GRADIENTS['^GSPC'] || ['#0d3b66', '#64b5f6'];
    const baseDarkBlue = baseBlueGradient[0];
    const baseLightBlue = colors.blue || baseBlueGradient[1];

    const bullRay = findScenarioRay(scenarioRays, 'bull');
    const bearRay = findScenarioRay(scenarioRays, 'bear');
    if (bullRay && bearRay && bullRay.points.length >= 2 && bearRay.points.length >= 2) {
        ctx.save();
        ctx.fillStyle =
            resolveHorizontalGradient(
                ctx,
                xToday,
                plotRight,
                colorWithAlpha(baseDarkBlue, 0.44),
                colorWithAlpha(baseLightBlue, 0.26)
            ) ||
            colors.scenarioFill ||
            'rgba(13, 59, 102, 0.40)';
        ctx.beginPath();
        for (let i = 0; i < bullRay.points.length; i++) {
            ctx.lineTo(
                bullRay.points[i].x,
                clamp(yScale(bullRay.points[i].value), plotTop, plotBottom)
            );
        }
        for (let i = bearRay.points.length - 1; i >= 0; i--) {
            ctx.lineTo(
                bearRay.points[i].x,
                clamp(yScale(bearRay.points[i].value), plotTop, plotBottom)
            );
        }
        ctx.closePath();
        ctx.fill();
        ctx.restore();
    }

    const baseRayStroke =
        resolveHorizontalGradient(ctx, xToday, plotRight, baseDarkBlue, baseLightBlue) ||
        baseLightBlue;
    const secondaryRayStroke = colorWithAlpha(colors.line || '#c9d1d9', 0.72);
    scenarioRays.forEach((ray) => {
        const isBase = String(ray.id || ray.name || '')
            .toLowerCase()
            .startsWith('base');
        strokeSeriesPath(
            ctx,
            ray.points,
            (pt) => pt.value,
            yScale,
            plotTop,
            plotBottom,
            isBase ? baseRayStroke : secondaryRayStroke,
            isBase ? 1.5 : 1,
            false
        );
    });

    if (!getShowChartLabels()) {
        return;
    }

    const axisPadding = { left: geometry.plotLeft, top: geometry.plotTop };
    const plotWidth = plotRight - geometry.plotLeft;
    const plotHeight = plotBottom - plotTop;
    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const drawnBounds = [];
    const orderedLabels = [...rightLabels].sort((a, b) => Number(b.isBase) - Number(a.isBase));

    ctx.save();
    orderedLabels.forEach((item) => {
        const color = item.isBase ? baseLightBlue : colors.line || '#c9d1d9';
        const bounds = drawEndValue(
            ctx,
            plotRight,
            item.targetY,
            item.label,
            color,
            isMobile,
            axisPadding,
            plotWidth,
            plotHeight,
            (v) => v,
            true,
            drawnBounds
        );
        if (bounds) {
            drawnBounds.push(bounds);
        }
    });
    ctx.restore();
}

function paintTodayAndHistory(ctx, geometry, colors) {
    const { xToday, plotLeft, plotRight, plotTop, plotBottom, pastPoints, todayPrice, yScale } =
        geometry;
    const todayVisible = xToday >= plotLeft && xToday <= plotRight;
    if (todayVisible) {
        ctx.save();
        ctx.strokeStyle = colors.divider || 'rgba(255, 255, 255, 0.25)';
        ctx.lineWidth = 1;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(xToday, plotTop);
        ctx.lineTo(xToday, plotBottom);
        ctx.stroke();
        ctx.restore();
    }

    if (pastPoints.length > 0) {
        const lineColor = colors.line || '#c9d1d9';
        const historyStroke =
            resolveHorizontalGradient(
                ctx,
                plotLeft,
                xToday,
                colorWithAlpha(lineColor, 0.65),
                lineColor
            ) || lineColor;
        ctx.save();
        ctx.strokeStyle = historyStroke;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        for (let i = 0; i < pastPoints.length; i++) {
            const y = clamp(yScale(pastPoints[i].close), plotTop, plotBottom);
            if (i === 0) {
                ctx.moveTo(pastPoints[i].x, y);
            } else {
                ctx.lineTo(pastPoints[i].x, y);
            }
        }
        if (isFinitePositive(todayPrice)) {
            ctx.lineTo(xToday, clamp(yScale(todayPrice), plotTop, plotBottom));
        }
        ctx.stroke();
        ctx.restore();
    }

    if (todayVisible && isFinitePositive(todayPrice)) {
        ctx.save();
        ctx.fillStyle = colors.current || '#ffffff';
        ctx.beginPath();
        ctx.arc(xToday, clamp(yScale(todayPrice), plotTop, plotBottom), 3, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
    }
}

function packColumnPillY(items, plotTop, plotBottom, pillHeight) {
    if (items.length === 0) {
        return [];
    }
    const minY = plotTop + pillHeight / 2;
    const maxY = Math.max(minY, plotBottom - pillHeight / 2);
    const minGap = pillHeight + 2;
    const packed = items
        .map((item) => ({ ...item, y: clamp(item.targetY, minY, maxY) }))
        .sort((a, b) => a.targetY - b.targetY);

    for (let i = 1; i < packed.length; i++) {
        if (packed[i].y - packed[i - 1].y < minGap) {
            packed[i].y = packed[i - 1].y + minGap;
        }
    }
    if (packed[packed.length - 1].y > maxY) {
        packed[packed.length - 1].y = maxY;
        for (let i = packed.length - 2; i >= 0; i--) {
            if (packed[i + 1].y - packed[i].y < minGap) {
                packed[i].y = Math.max(minY, packed[i + 1].y - minGap);
            }
        }
    }
    return packed;
}

function drawPricePill(ctx, text, boxLeft, centerY, textWidth, fontSize, font, color) {
    const bgPadding = 4;
    const boxWidth = textWidth + bgPadding * 2;
    const boxHeight = fontSize + bgPadding * 2;
    const boxTop = centerY - boxHeight / 2;

    ctx.fillStyle = 'rgba(0, 0, 0, 0.45)';
    ctx.beginPath();
    if (typeof ctx.roundRect === 'function') {
        ctx.roundRect(boxLeft, boxTop, boxWidth, boxHeight, 3);
    } else {
        ctx.rect(boxLeft, boxTop, boxWidth, boxHeight);
    }
    ctx.fill();

    ctx.font = font;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = color;
    ctx.fillText(text, boxLeft + bgPadding, centerY);
}

function paintTodayPriceTags(ctx, geometry, colors) {
    if (!getShowChartLabels()) {
        return;
    }
    const { bandToday, todayPrice, yScale, plotLeft, plotRight, plotTop, plotBottom, xToday } =
        geometry;
    if (xToday < plotLeft || xToday > plotRight || (!bandToday && !isFinitePositive(todayPrice))) {
        return;
    }
    const isMobile = typeof window !== 'undefined' ? window.innerWidth <= 768 : false;
    const fontSize = isMobile ? 9 : CHART_FONT_SIZE;
    const font = `${fontSize}px ${getMonoFontFamily()}`;
    const bgPadding = 4;
    const pillHeight = fontSize + bgPadding * 2;

    ctx.save();
    ctx.font = font;

    if (bandToday) {
        const specs = [
            { val: bandToday.sell, color: colors.red || '#ea4335' },
            { val: bandToday.fair, color: colors.gold || '#f0b90b' },
            { val: bandToday.buy, color: colors.green || '#34a853' },
            { val: bandToday.strongBuy, color: colors.greenDeep || '#81c995' },
        ];
        const rawItems = [];
        for (let i = 0; i < specs.length; i++) {
            const spec = specs[i];
            if (!isFinitePositive(spec.val)) {
                continue;
            }
            const label = formatEdgePrice(spec.val);
            const textWidth = ctx.measureText(label).width;
            rawItems.push({
                label,
                textWidth,
                color: spec.color,
                targetY: yScale(spec.val),
            });
        }
        const packed = packColumnPillY(rawItems, plotTop, plotBottom, pillHeight);
        for (let i = 0; i < packed.length; i++) {
            const item = packed[i];
            const pillWidth = item.textWidth + bgPadding * 2;
            const boxRight = Math.min(xToday - 6, plotRight - 2);
            const boxLeft = Math.max(plotLeft + 2, boxRight - pillWidth);
            drawPricePill(
                ctx,
                item.label,
                boxLeft,
                item.y,
                item.textWidth,
                fontSize,
                font,
                item.color
            );
        }
    }

    if (isFinitePositive(todayPrice)) {
        const label = formatEdgePrice(todayPrice);
        const textWidth = ctx.measureText(label).width;
        const pillWidth = textWidth + bgPadding * 2;
        const minY = plotTop + pillHeight / 2;
        const maxY = Math.max(minY, plotBottom - pillHeight / 2);
        const centerY = clamp(yScale(todayPrice), minY, maxY);
        const boxLeft = Math.max(plotLeft + 2, Math.min(xToday + 6, plotRight - pillWidth - 2));
        drawPricePill(
            ctx,
            label,
            boxLeft,
            centerY,
            textWidth,
            fontSize,
            font,
            colors.current || '#ffffff'
        );
    }

    ctx.restore();
}

const ZONE_COLOR_KEYS = {
    DEEP: 'green',
    BUY: 'green',
    FAIR: 'gold',
    RICH: 'gold',
    SELL: 'red',
};

function resolvePastDateLabel(dateStr) {
    const ms = parseUtcDayMs(dateStr);
    if (ms !== null) {
        return formatCrosshairDateLabel(ms) || dateStr;
    }
    return dateStr || '';
}

function formatPeRefPosition(close, peRef) {
    const medStr = formatCompactPriceValue(peRef.median);
    if (!isFinitePositive(close)) {
        return `Med ${medStr}`;
    }
    if (close < peRef.p25) {
        return `Below P25 (Med ${medStr})`;
    }
    if (close <= peRef.median) {
        return `P25–Med (${medStr})`;
    }
    if (close <= peRef.p75) {
        return `Med–P75 (${medStr})`;
    }
    return `Above P75 (Med ${medStr})`;
}

function appendBandCrosshairSeries(series, bands, colors) {
    if (!bands) {
        return;
    }
    const specs = [
        ['sell', 'Sell', colors.red || '#ea4335', bands.sell],
        ['rich', 'Rich', colors.gold || '#f0b90b', bands.fair],
        ['buy', 'Buy', colors.green || '#34a853', bands.buy],
        ['deep', 'Deep', colors.greenDeep || '#81c995', bands.strongBuy],
    ];
    for (let i = 0; i < specs.length; i++) {
        const [key, label, color, value] = specs[i];
        if (isFinitePositive(value)) {
            series.push({ key, label, color, formatted: formatEdgePrice(value) });
        }
    }
}

function buildPastCrosshairSnapshot(crosshairHit, geometry, symbol, colors) {
    const lineColor = colors.line || '#c9d1d9';
    const zoneColorKey = ZONE_COLOR_KEYS[crosshairHit.zoneLabel] || 'muted';
    const zoneColor = colors[zoneColorKey] || colors.muted || '#8b949e';
    const series = [
        {
            key: 'price',
            label: symbol,
            color: lineColor,
            formatted: formatPriceValue(crosshairHit.close),
        },
        {
            key: 'zone',
            label: 'Zone',
            color: zoneColor,
            formatted: crosshairHit.zoneLabel || 'n/a',
        },
    ];
    appendBandCrosshairSeries(series, crosshairHit.bands, colors);
    if (crosshairHit.peRef) {
        series.push({
            key: 'peRef',
            label: 'Hist P/E',
            color: colors.muted || '#8b949e',
            formatted: formatPeRefPosition(crosshairHit.close, crosshairHit.peRef),
        });
    }
    return {
        dateLabel: resolvePastDateLabel(crosshairHit.date),
        chartKey: 'valuation',
        series,
    };
}

function buildFutureCrosshairSnapshot(crosshairHit, colors) {
    const futureLabel = `+${crosshairHit.yearsAhead.toFixed(1)}Y${crosshairHit.hasDividends ? ' · TR' : ''}`;
    const series = [];
    const specs = [
        ['bull', 'Bull', colors.line || '#c9d1d9', crosshairHit.bullValue],
        ['base', 'Base', colors.blue || '#64b5f6', crosshairHit.baseValue],
        ['bear', 'Bear', colors.line || '#c9d1d9', crosshairHit.bearValue],
    ];
    for (const [key, label, color, value] of specs) {
        if (isFinitePositive(value)) {
            series.push({ key, label, color, formatted: formatPriceValue(value) });
        }
    }
    if (crosshairHit.bands) {
        appendBandCrosshairSeries(series, crosshairHit.bands, colors);
    } else if (isFinitePositive(crosshairHit.buyEntryValue)) {
        series.push({
            key: 'buy',
            label: 'Buy',
            color: colors.green || '#34a853',
            formatted: formatEdgePrice(crosshairHit.buyEntryValue),
        });
    }
    return {
        dateLabel: futureLabel,
        chartKey: 'valuation',
        series,
    };
}

export function buildValuationCrosshairSnapshot(crosshairHit, geometry, config, colors = {}) {
    if (!crosshairHit || !geometry) {
        return null;
    }
    const symbol = config?.symbol || 'Price';
    if (crosshairHit.side === 'past') {
        return buildPastCrosshairSnapshot(crosshairHit, geometry, symbol, colors);
    }
    return buildFutureCrosshairSnapshot(crosshairHit, colors);
}

function paintCrosshair(ctx, geometry, crosshairHit, colors) {
    if (!crosshairHit) {
        return;
    }
    const { plotTop, plotBottom, plotLeft, plotRight, yScale } = geometry;
    const cx = clamp(crosshairHit.x, plotLeft, plotRight);
    drawCrosshairLine(
        ctx,
        { chartBounds: { top: plotTop, bottom: plotBottom, left: plotLeft, right: plotRight } },
        cx
    );

    ctx.save();
    if (crosshairHit.side === 'past') {
        const y = clamp(crosshairHit.y, plotTop, plotBottom);
        const color = colors.line || '#c9d1d9';
        drawCrosshairPoint(ctx, cx, y, color);
    } else {
        const rays = [
            { val: crosshairHit.bullValue, color: colors.line || '#c9d1d9' },
            { val: crosshairHit.baseValue, color: colors.blue || '#64b5f6' },
            { val: crosshairHit.bearValue, color: colors.line || '#c9d1d9' },
        ];
        rays.forEach(({ val, color }) => {
            if (isFinitePositive(val)) {
                drawCrosshairPoint(ctx, cx, clamp(yScale(val), plotTop, plotBottom), color);
            }
        });
    }
    ctx.restore();
}

function buildChartAriaLabel(config, decision, metrics, geometry) {
    const symbol = config?.symbol || '';
    const verdict = decision?.verdictDisplay || decision?.verdictLabel || 'HOLD';
    const priceStr = formatPriceValue(geometry.todayPrice);
    const buyVal = geometry.bandToday ? formatPriceValue(geometry.bandToday.buy) : 'n/a';
    const meanStr = Number.isFinite(metrics?.expectedCagr)
        ? `${(metrics.expectedCagr * 100).toFixed(1)}%`
        : 'n/a';
    const trig = decision?.nextTrigger
        ? `${decision.nextTrigger.label} ${formatPriceValue(decision.nextTrigger.price)}`
        : 'n/a';
    return `${symbol} decision chart: ${verdict}, price ${priceStr}, Buy entry ${buyVal}, trigger ${trig}, Mean-wealth CAGR ${meanStr}`;
}

function paintClippedPlot(ctx, geometry, painter) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(geometry.plotLeft, geometry.plotTop, geometry.plotWidth, geometry.plotHeight);
    if (typeof ctx.clip === 'function') {
        ctx.clip();
    }
    painter();
    ctx.restore();
}

export function renderDecisionChart(canvas, payload, colors = {}, crosshairHit = null) {
    if (!canvas || typeof canvas.getContext !== 'function') {
        return null;
    }
    const rect =
        typeof canvas.getBoundingClientRect === 'function'
            ? canvas.getBoundingClientRect()
            : { width: canvas.clientWidth || 0, height: canvas.clientHeight || 0 };
    if (!(rect.width > 0) || !(rect.height > 0)) {
        return null;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) {
        return null;
    }

    const dpr = Math.min((typeof window !== 'undefined' && window.devicePixelRatio) || 1, 2);
    const targetWidth = Math.round(rect.width * dpr);
    const targetHeight = Math.round(rect.height * dpr);
    if (canvas.width !== targetWidth || canvas.height !== targetHeight) {
        canvas.width = targetWidth;
        canvas.height = targetHeight;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);

    const geometry = buildDecisionChartGeometry({
        ...payload,
        width: rect.width,
        height: rect.height,
    });
    if (!geometry) {
        return null;
    }

    paintClippedPlot(ctx, geometry, () => paintZoneBands(ctx, geometry, colors));
    paintAxesAndGrid(ctx, geometry, colors);
    paintStatusNotice(ctx, geometry, colors);
    paintClippedPlot(ctx, geometry, () => {
        paintCurvesAndRays(ctx, geometry, colors);
        paintTodayAndHistory(ctx, geometry, colors);
    });
    paintTodayPriceTags(ctx, geometry, colors);
    paintCrosshair(ctx, geometry, crosshairHit, colors);

    if (typeof canvas.setAttribute === 'function') {
        canvas.setAttribute(
            'aria-label',
            buildChartAriaLabel(payload?.config, payload?.decision, payload?.metrics, geometry)
        );
    }
    return geometry;
}

function buildPayloadKey(args, rect) {
    return `${args?.payload?.config?.symbol || ''}|${args?.payload?.horizonMode || ''}|${rect?.width || 0}x${rect?.height || 0}`;
}

export function attachDecisionChartInteractions(canvas, getRenderArgs) {
    if (!canvas || typeof canvas.addEventListener !== 'function') {
        return () => {};
    }
    if (typeof canvas._decisionChartDetach === 'function') {
        canvas._decisionChartDetach();
    }

    let rafId = null;
    let lastGeometry = null;
    let lastPayloadKey = null;
    let activeHit = null;
    let viewport = { ...DEFAULT_VIEWPORT };
    let touchGesture = null;

    const getArgs = () => (typeof getRenderArgs === 'function' ? getRenderArgs() : null);
    const preventTouchDefault = (event) => {
        if (typeof event?.preventDefault === 'function') {
            event.preventDefault();
        }
    };
    const redraw = (hit = activeHit) => {
        const args = getArgs();
        if (!args || !args.payload) {
            return null;
        }
        lastGeometry = renderDecisionChart(
            canvas,
            { ...args.payload, viewport },
            args.colors || {},
            hit
        );
        return args;
    };
    const syncGeometry = () => {
        const args = getArgs();
        if (args?.payload?.viewport) {
            viewport = normalizeViewport(args.payload.viewport);
        }
        const rect = canvas.getBoundingClientRect();
        const payloadKey = buildPayloadKey(args, rect);
        if (!lastGeometry || payloadKey !== lastPayloadKey) {
            redraw(null);
            lastPayloadKey = payloadKey;
        }
        return lastGeometry;
    };
    const updateViewport = (nextViewport) => {
        viewport = normalizeViewport(nextViewport);
        const args = getArgs();
        if (typeof args?.onViewportChange === 'function') {
            args.onViewportChange(viewport);
        }
    };
    const scheduleViewportRedraw = () => {
        if (rafId !== null) {
            return;
        }
        let flushed = false;
        rafId = requestAnimationFrame(() => {
            flushed = true;
            rafId = null;
            activeHit = null;
            redraw(null);
        });
        if (flushed) {
            rafId = null;
        }
    };
    const clearTouchCrosshair = () => {
        activeHit = null;
        updateCrosshairUI(null, null);
    };
    const getPinchDistance = (touches) =>
        Math.hypot(
            touches[0].clientX - touches[1].clientX,
            touches[0].clientY - touches[1].clientY
        );
    const getPinchCenterX = (touches, rect) =>
        (touches[0].clientX + touches[1].clientX) / 2 - rect.left;

    const onPointerMove = (event) => {
        if (rafId !== null || (touchGesture && event?.pointerType === 'touch')) {
            return;
        }
        const clientX = event?.clientX;
        let flushed = false;
        rafId = requestAnimationFrame(() => {
            flushed = true;
            rafId = null;
            const rect = canvas.getBoundingClientRect();
            const pointerX = Number.isFinite(clientX) ? clientX - rect.left : NaN;
            const geometry = syncGeometry();
            const args = getArgs();
            activeHit = resolveCrosshairHit(pointerX, geometry);
            redraw(activeHit);
            updateCrosshairUI(
                buildValuationCrosshairSnapshot(
                    activeHit,
                    lastGeometry,
                    args?.payload?.config,
                    args?.colors || {}
                ),
                null
            );
        });
        if (flushed) {
            rafId = null;
        }
    };

    const onPointerLeave = () => {
        if (touchGesture) {
            return;
        }
        if (rafId !== null && typeof cancelAnimationFrame === 'function') {
            cancelAnimationFrame(rafId);
            rafId = null;
        }
        activeHit = null;
        redraw(null);
        updateCrosshairUI(null, null);
    };

    const onTouchStart = (event) => {
        const geometry = syncGeometry();
        const touches = event?.touches;
        if (!geometry || !touches) {
            return;
        }
        if (touches.length >= 2) {
            const distance = getPinchDistance(touches);
            if (!(distance > 0)) {
                return;
            }
            const rect = canvas.getBoundingClientRect();
            touchGesture = {
                type: 'pinch',
                startDistance: distance,
                startScale: viewport.scale,
                startOffset: viewport.offsetRatio * geometry.plotWidth,
                startCenterX: getPinchCenterX(touches, rect),
            };
            clearTouchCrosshair();
            preventTouchDefault(event);
            return;
        }
        if (touches.length === 1 && viewport.scale > MIN_VIEWPORT_SCALE) {
            touchGesture = {
                type: 'pan-pending',
                startClientX: touches[0].clientX,
                startClientY: touches[0].clientY,
                startOffset: viewport.offsetRatio * geometry.plotWidth,
            };
        }
    };

    const updatePinchViewport = (event, geometry) => {
        const touches = event.touches;
        if (!touches || touches.length < 2) {
            return;
        }
        const distance = getPinchDistance(touches);
        if (!(distance > 0)) {
            return;
        }
        preventTouchDefault(event);
        const rect = canvas.getBoundingClientRect();
        const scale = clamp(
            touchGesture.startScale * (distance / touchGesture.startDistance),
            MIN_VIEWPORT_SCALE,
            MAX_VIEWPORT_SCALE
        );
        const scaleRatio = scale / touchGesture.startScale;
        const centerX = getPinchCenterX(touches, rect);
        const offset = clampViewportOffset(
            centerX -
                geometry.plotLeft -
                (touchGesture.startCenterX - geometry.plotLeft) * scaleRatio +
                touchGesture.startOffset * scaleRatio,
            scale,
            geometry.plotWidth
        );
        updateViewport({ scale, offsetRatio: offset / geometry.plotWidth });
        scheduleViewportRedraw();
    };

    const updatePanViewport = (event, geometry) => {
        const touch = event.touches?.[0];
        if (!touch) {
            return;
        }
        if (touchGesture.type === 'pan-pending') {
            const deltaX = touch.clientX - touchGesture.startClientX;
            const deltaY = touch.clientY - touchGesture.startClientY;
            if (Math.hypot(deltaX, deltaY) < TOUCH_PAN_SLOP_PX) {
                return;
            }
            if (Math.abs(deltaX) <= Math.abs(deltaY) * 1.2) {
                touchGesture = null;
                return;
            }
            touchGesture.type = 'pan';
            clearTouchCrosshair();
        }
        preventTouchDefault(event);
        const offset = clampViewportOffset(
            touchGesture.startOffset + touch.clientX - touchGesture.startClientX,
            viewport.scale,
            geometry.plotWidth
        );
        updateViewport({ scale: viewport.scale, offsetRatio: offset / geometry.plotWidth });
        scheduleViewportRedraw();
    };

    const onTouchMove = (event) => {
        if (!touchGesture) {
            return;
        }
        const geometry = lastGeometry;
        if (!geometry) {
            return;
        }
        if (touchGesture.type === 'pinch') {
            updatePinchViewport(event, geometry);
        } else {
            updatePanViewport(event, geometry);
        }
    };

    const onTouchEnd = (event) => {
        if (!touchGesture) {
            return;
        }
        preventTouchDefault(event);
        const touches = event.touches || [];
        if (touches.length >= 2) {
            return;
        }
        if (touches.length === 1 && viewport.scale > MIN_VIEWPORT_SCALE && lastGeometry) {
            touchGesture = {
                type: 'pan-pending',
                startClientX: touches[0].clientX,
                startClientY: touches[0].clientY,
                startOffset: viewport.offsetRatio * lastGeometry.plotWidth,
            };
            return;
        }
        touchGesture = null;
    };

    const onTouchCancel = (event) => {
        if (!touchGesture) {
            return;
        }
        preventTouchDefault(event);
        touchGesture = null;
    };

    const onLabelsChanged = () => {
        redraw(activeHit);
    };

    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerleave', onPointerLeave);
    canvas.addEventListener('touchstart', onTouchStart, { passive: false });
    canvas.addEventListener('touchmove', onTouchMove, { passive: false });
    canvas.addEventListener('touchend', onTouchEnd, { passive: false });
    canvas.addEventListener('touchcancel', onTouchCancel, { passive: false });
    if (typeof document !== 'undefined' && typeof document.addEventListener === 'function') {
        document.addEventListener('chartLabelsChanged', onLabelsChanged);
    }

    let resizeObserver = null;
    if (typeof ResizeObserver === 'function') {
        resizeObserver = new ResizeObserver(() => {
            redraw(activeHit);
        });
        resizeObserver.observe(canvas);
    }

    const detach = () => {
        if (rafId !== null && typeof cancelAnimationFrame === 'function') {
            cancelAnimationFrame(rafId);
            rafId = null;
        }
        touchGesture = null;
        canvas.removeEventListener('pointermove', onPointerMove);
        canvas.removeEventListener('pointerleave', onPointerLeave);
        canvas.removeEventListener('touchstart', onTouchStart);
        canvas.removeEventListener('touchmove', onTouchMove);
        canvas.removeEventListener('touchend', onTouchEnd);
        canvas.removeEventListener('touchcancel', onTouchCancel);
        if (typeof document !== 'undefined' && typeof document.removeEventListener === 'function') {
            document.removeEventListener('chartLabelsChanged', onLabelsChanged);
        }
        if (resizeObserver) {
            resizeObserver.disconnect();
            resizeObserver = null;
        }
        if (canvas._decisionChartDetach === detach) {
            delete canvas._decisionChartDetach;
        }
        updateCrosshairUI(null, null);
    };

    canvas._decisionChartDetach = detach;
    return detach;
}
