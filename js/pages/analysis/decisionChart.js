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
import { pinchHorizon } from '../../transactions/chart/mobileTimeline.js';

import {
    centeredLabelY,
    drawEndValue,
    generateYearBasedTicks,
    generateConcreteTicks,
    renderXAxis,
} from '../../transactions/chart/core.js';
import {
    BENCHMARK_GRADIENTS,
    CHART_LABEL_BACKGROUND,
    getChartPadding,
} from '../../transactions/chart/config.js';
import {
    colorWithAlpha,
    formatCrosshairDateLabel,
    getMonoFontFamily,
    parseLocalDate,
} from '../../transactions/chart/helpers.js';
import {
    drawCrosshairLine,
    drawCrosshairPoint,
    updateCrosshairUI,
} from '../../transactions/chart/interaction.js';
import {
    availableDay,
    dailyStudies,
    divergenceLabel,
    logChannel,
    weeklyStudies,
    studyDescription,
    watchLevels,
} from './decisionTechnicals.js';
import { paintSchedule, timingCue } from './decisionTiming.js';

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
const WATCH_COLOR = '#89d8ff';
const HIGH_COLOR = '#ffae91';
const LOW_COLOR = '#89d8ff';

function isMobileLayout() {
    return typeof window !== 'undefined' && window.innerWidth <= 768;
}

function isFinitePositive(value) {
    return typeof value === 'number' && Number.isFinite(value) && value > 0;
}

function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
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

    let niceValues = collectNiceLogCandidates(yMin, yMax);
    if (niceValues.length < 3) {
        niceValues = generateConcreteTicks(yMin, yMax, false, 'USD').filter(isFinitePositive);
    }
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

function extractSortedEps(history, todayMs) {
    const raw = Array.isArray(history?.eps) ? history.eps : [];
    const parsed = [];
    for (let i = 0; i < raw.length; i++) {
        const entry = raw[i];
        const dMs = parseUtcDayMs(entry?.d);
        const v = Number(entry?.v);
        if (dMs !== null && dMs <= todayMs && Number.isFinite(entry?.v)) {
            parsed.push({ d: entry.d, dMs, v });
        }
    }
    parsed.sort((a, b) => a.dMs - b.dMs);
    return parsed;
}

function extractSortedPositivePrices(history, todayMs) {
    const raw = Array.isArray(history?.prices) ? history.prices : [];
    const parsed = [];
    for (let i = 0; i < raw.length; i++) {
        const entry = raw[i];
        const dMs = parseUtcDayMs(entry?.d);
        const c = Number(entry?.c);
        if (dMs !== null && dMs <= todayMs && isFinitePositive(c)) {
            parsed.push({ d: entry.d, dMs, close: c });
        }
    }
    parsed.sort((a, b) => a.dMs - b.dMs);
    return parsed;
}

// Snapshot text and chart redraws share the same immutable weekly price series.
// Daily studies also have a live preview that can expire between renders.
const studiesByPrices = new WeakMap();

function technicalHistory(history, todayMs, todayPrice, config) {
    const verified = history?.priceBasisVerified && history.priceBasis === 'rawClose';
    if (verified) {
        const daily = dailyStudies(history, config, todayMs, todayPrice);
        if (daily) {
            return daily;
        }
    }
    const raw = history?.prices;
    const cutoff = verified ? (parseUtcDayMs(history.asOf) ?? todayMs) : null;
    const cached = studiesByPrices.get(raw);
    if (
        cached &&
        cached.todayMs === todayMs &&
        cached.todayPrice === todayPrice &&
        cached.cutoff === cutoff
    ) {
        return cached;
    }
    const prices = extractSortedPositivePrices(history, todayMs);
    const latest = cutoff === null ? null : weeklyStudies(prices, todayMs, todayPrice, cutoff);
    const result = { prices, latest, todayMs, todayPrice, cutoff };
    if (Array.isArray(raw)) {
        studiesByPrices.set(raw, result);
    }
    return result;
}

export function technicalSummary(config) {
    if (config.decision?.gate1Broken || !config.history?.priceBasisVerified) {
        return '';
    }
    const todayMs = resolveTodayMs(config, config.history, config.decision);
    const price = isFinitePositive(config.metrics?.price)
        ? config.metrics.price
        : getEffectivePrice(config);
    const { latest } = technicalHistory(config.history, todayMs, price, config);
    return studyDescription(latest, formatPriceValue);
}

function stepHoldEpsAt(epsPoints, dMs) {
    let current = null;
    for (let i = 0; i < epsPoints.length; i++) {
        if (epsPoints[i].dMs <= dMs) {
            current = epsPoints[i].v;
        } else {
            break;
        }
    }
    return current;
}

const REPLAY_LABELS = {
    consensus: 'Street EPS',
    filed: 'Filed EPS',
    thin: 'Thin EPS',
    fund: 'Fund yield',
};

function verifiedReplay(history, config) {
    const symbol = config?.symbol;
    const replay = history?.replay;
    if (
        !replay ||
        history.priceBasis !== 'rawClose' ||
        !history.priceBasisVerified ||
        history.symbol !== symbol ||
        replay.symbol !== symbol ||
        !Array.isArray(replay.rows) ||
        !Array.isArray(replay.weeks)
    ) {
        return null;
    }
    // Subsequent splits invalidate all dollar levels in this archive.
    const checkpoint = history.daily?.bars?.find((bar) => bar.d === replay.asOf);
    if (
        !isFinitePositive(replay.anchor) ||
        !(Math.abs(checkpoint?.c / replay.anchor - 1) <= 1e-5)
    ) {
        return null;
    }
    return replay;
}

function replayIntervals(replay, todayMs, recorded) {
    if (!replay) {
        return [];
    }
    const stop = Math.min(
        todayMs,
        parseUtcDayMs(replay.asOf) + 86400000,
        recorded[0]?.dMs ?? Infinity
    );
    const rows = [];
    for (const row of replay.rows) {
        const dMs = parseUtcDayMs(row?.d);
        if (
            dMs === null ||
            dMs >= stop ||
            !Object.prototype.hasOwnProperty.call(REPLAY_LABELS, row.source) ||
            ![row.strongBuy, row.buy, row.fair, row.sell].every(isFinitePositive) ||
            !(row.strongBuy < row.buy && row.buy < row.fair && row.fair < row.sell)
        ) {
            continue;
        }
        rows.push({ ...row, dMs, until: Math.min(dMs + 7 * 86400000, stop) });
    }
    return rows;
}

function earlierCloses(replay, prices, todayMs) {
    if (!replay || !prices[0]?.daily) {
        return prices;
    }
    const prior = [];
    for (const pair of replay.weeks) {
        const dMs = parseUtcDayMs(pair?.[0]);
        if (
            dMs !== null &&
            dMs < prices[0].dMs &&
            dMs > (prior[prior.length - 1]?.dMs ?? 0) &&
            isFinitePositive(pair[1])
        ) {
            prior.push({
                d: pair[0],
                dMs,
                close: pair[1],
                daily: true,
                archivedWeek: true,
                study: undefined,
            });
        }
    }
    weeklyStudies(prior, todayMs, null);
    return [...prior.map((point) => ({ ...point, weekly: point.study })), ...prices];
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
        geometricTerminalTotalValue: metrics?.geometricTerminalTotalValue,
        horizon: horizon > 0 ? horizon : 5,
        expectedTerminalTotalValue,
    };
}

function buildPastPointsAndBands({
    mode,
    pastPrices,
    epsPoints,
    pitBands,
    replayRows,
    peRefPoints,
    bandToday,
    epsHistAtToday,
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
        if (mode === 'pit-valuation' || mode === 'replay') {
            bands =
                stepHoldBandsAt(pitBands, pt.dMs) ??
                replayRows.find((row) => row.dMs <= pt.dMs && pt.dMs < row.until) ??
                null;
        } else if (mode === 'eps-corridor' && multiples) {
            const epsVal = stepHoldEpsAt(epsPoints, pt.dMs);
            if (isFinitePositive(epsVal)) {
                bands = {
                    strongBuy: multiples.strongBuy * epsVal,
                    buy: multiples.buy * epsVal,
                    fair: multiples.fair * epsVal,
                    sell: multiples.sell * epsVal,
                };
            }
        } else if (mode === 'horizontal-bands' && bandToday) {
            bands = { ...bandToday };
        }
        const peRef =
            mode === 'pit-valuation' && bands === null ? findPeRefAt(peRefPoints, pt.dMs) : null;
        return {
            ...pt,
            bands,
            peRef,
        };
    });

    return { pastPoints, multiples };
}

function buildForwardCurvesAndRays({
    todayPrice,
    startYears,
    futureYears,
    bandOpts,
    outcomes,
    xFutureScale,
}) {
    if (futureYears <= startYears) {
        return { futureCurves: [], scenarioRays: [] };
    }
    const sampleTime = (index) =>
        startYears + (index / (FORWARD_SAMPLE_COUNT - 1)) * (futureYears - startYears);
    const futureCurves = [];
    for (let i = 0; i < FORWARD_SAMPLE_COUNT; i++) {
        const t = sampleTime(i);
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
            const t = sampleTime(s);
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
    // Keep nearby valuation curves in view. A remote entry hurdle must not
    // flatten the observed closes and in-window scenario paths.
    const margin = (coreMax / coreMin) ** 0.3;
    const allValues = [...coreValues];
    for (const key of ['strongBuy', 'buy', 'fair', 'sell']) {
        const values = futureCurves.map((pt) => pt.bands[key]).filter(isFinitePositive);
        if (values.every((v) => v >= coreMin / margin && v <= coreMax * margin)) {
            allValues.push(...values);
        }
    }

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

export const PENDING_HISTORY = Object.freeze({});

// Gate 1 (thesis broken) is a verdict/summary fact, not a chart mode: the chart
// keeps its normal price/band frame and paints the state as a status line.
function resolveChartMode(pitBands, epsAll, todayMs, config, bandToday, history, replayRows) {
    // Reserve the usual history window while loading so TODAY stays in place.
    if (history === PENDING_HISTORY) {
        return 'loading';
    }
    if (pitBands.length >= 1 && bandToday) {
        return 'pit-valuation';
    }
    if (replayRows.length) {
        return 'replay';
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
    const pastYears = horizonMode === '1y' || mode === 'horizontal-bands' ? 1 : 2;
    const futureYears =
        horizonMode === 'full' ? horizon : Math.min(horizonMode === '1y' ? 1 : 2, horizon);
    const naturalSplit = pastYears / (pastYears + futureYears);
    const splitRatio = clamp(naturalSplit, 0.3, 0.6);
    const hasScaleBreak = Math.abs(splitRatio - naturalSplit) > 0.02;
    const xToday = plotLeft + (plotRight - plotLeft) * splitRatio;
    return { pastYears, futureYears, splitRatio, hasScaleBreak, xToday };
}

function adjacentYear(ms, offset) {
    const date = new Date(ms);
    const month = date.getUTCMonth();
    date.setUTCFullYear(date.getUTCFullYear() + offset);
    // Feb 29 rolls into March in a non-leap year.
    if (date.getUTCMonth() !== month) {
        date.setUTCDate(0);
    }
    return date.getTime();
}

function hasEarlierHistory(mode, prices, range) {
    return !range && mode === 'full' && prices[0]?.archivedWeek;
}

// Calendar filters are a viewport over the original price history and model.
function chartWindow({
    mode,
    horizonMode,
    horizon,
    plotLeft,
    plotRight,
    todayMs,
    dateRange,
    prices,
}) {
    const split = resolveChartSplits(mode, horizonMode, horizon, plotLeft, plotRight);
    const extended = hasEarlierHistory(horizonMode, prices, dateRange);
    if (!dateRange && !extended) {
        const { pastYears, futureYears, xToday } = split;
        const short = horizonMode === '1y';
        const minPastMs = short ? adjacentYear(todayMs, -1) : todayMs - pastYears * YEAR_MS;
        const maxFutureMs =
            short && futureYears === 1 ? adjacentYear(todayMs, 1) : todayMs + futureYears * YEAR_MS;
        const xPastScale = (ms) =>
            plotLeft + ((ms - minPastMs) / (todayMs - minPastMs)) * (xToday - plotLeft);
        const xFutureScale = (t) => xToday + (t / futureYears) * (plotRight - xToday);
        const xTimeScale = (ms) =>
            ms <= todayMs
                ? xPastScale(ms)
                : xToday + ((ms - todayMs) / (maxFutureMs - todayMs)) * (plotRight - xToday);
        return {
            ...split,
            channelWeeks: short ? 52 : 104,
            minPastMs,
            maxFutureMs,
            startYears: 0,
            includesToday: true,
            xPastScale,
            xFutureScale,
            xTimeScale,
        };
    }

    const first = prices[0]?.dMs ?? todayMs;
    const last = todayMs + horizon * YEAR_MS;
    const minPastMs = Math.max(first, parseUtcDayMs(dateRange?.from) ?? first);
    const openEnd = minPastMs <= todayMs && !extended ? todayMs : last;
    const maxFutureMs = Math.min(last, parseUtcDayMs(dateRange?.to) ?? openEnd);
    if (maxFutureMs <= minPastMs) {
        return null;
    }
    const span = maxFutureMs - minPastMs;
    const splitRatio = clamp((todayMs - minPastMs) / span, 0, 1);
    const xTimeScale = (ms) => plotLeft + ((ms - minPastMs) / span) * (plotRight - plotLeft);
    return {
        minPastMs,
        maxFutureMs,
        splitRatio,
        channelWeeks: minPastMs >= adjacentYear(Math.min(todayMs, maxFutureMs), -1) ? 52 : 104,
        hasScaleBreak: false,
        includesToday: minPastMs <= todayMs && maxFutureMs >= todayMs,
        pastYears: Math.max(0, (todayMs - minPastMs) / YEAR_MS),
        startYears: Math.max(0, (minPastMs - todayMs) / YEAR_MS),
        futureYears: Math.max(0, (maxFutureMs - todayMs) / YEAR_MS),
        xToday: plotLeft + (plotRight - plotLeft) * splitRatio,
        xPastScale: xTimeScale,
        xTimeScale,
        xFutureScale: (t) => xTimeScale(todayMs + t * YEAR_MS),
    };
}

function historyInView(prices, view, history, todayMs, filtered) {
    // A Monday-stamped weekly close may become available in the next quarter.
    const cutoff = Math.min(todayMs, view.maxFutureMs, parseUtcDayMs(history?.asOf) ?? todayMs);
    const points = prices
        .filter(
            (pt) =>
                !filtered ||
                (pt.daily ? pt.dMs <= view.maxFutureMs : availableDay(pt.dMs) <= cutoff)
        )
        .map((pt) => ({ ...pt, x: view.xPastScale(pt.dMs) }));
    const studyPoints = points[0]?.daily
        ? points.filter((p) => p.weekly).map((p) => ({ ...p, study: p.weekly }))
        : points;
    return { studyPoints, pastPrices: points.filter((pt) => pt.dMs >= view.minPastMs) };
}

function priceAxis({
    view,
    todayPrice,
    pastPoints,
    futureCurves,
    scenarioRays,
    plotTop,
    plotBottom,
    plotRight,
    filtered,
}) {
    const plotHeight = plotBottom - plotTop;
    const visibleQuote = view.includesToday ? todayPrice : null;
    const { yMin, yMax } = computeYDomain(visibleQuote, pastPoints, futureCurves, scenarioRays);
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
        anchors: isFinitePositive(visibleQuote) ? [visibleQuote] : [],
    });
    const showForwardLabels = !filtered || plotRight - view.xToday >= 120;
    const rightLabels = showForwardLabels
        ? packRightEdgeLabels(scenarioRays, yScale, plotTop, plotBottom)
        : [];

    return { yMin, yMax, yScale, yTicks, rightLabels, showForwardLabels };
}

function buildChartMetadata(history, decision, metrics, config, mode, replayRows) {
    const dividendRate = getEffectiveDividendRate(config) ?? 0;
    const h = history || {};
    const d = decision || {};
    const m = metrics || {};
    return {
        priceBasis: h.priceBasis || 'unavailable',
        priceBasisVerified: Boolean(h.priceBasisVerified),
        epsPointInTimeCertified: Boolean(h.epsPointInTimeCertified),
        valuationPointInTime: mode === 'pit-valuation' && !replayRows.length,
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
 *   dateRange?: {from?: string | null, to?: string | null} | null,
 *   width?: number,
 *   height?: number,
 *   padding?: { top: number, right: number, bottom: number, left: number },
 * }} [options]
 */
export function buildDecisionChartGeometry({
    config,
    history,
    decision,
    metrics,
    horizonMode = '2y',
    dateRange = null,
    width,
    height,
    padding,
} = {}) {
    if (!isFinitePositive(width) || !isFinitePositive(height)) {
        return null;
    }
    const isMobile = isMobileLayout();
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
    const epsAll = extractSortedEps(history, todayMs);
    const replay = verifiedReplay(history, config);
    const intervals = replayIntervals(replay, todayMs, pitBands);
    const mode = resolveChartMode(pitBands, epsAll, todayMs, config, bandToday, history, intervals);
    const { prices: current, latest } = technicalHistory(history, todayMs, todayPrice, config);
    const prices = earlierCloses(replay, current, todayMs);
    const view = chartWindow({
        mode,
        horizonMode,
        horizon: bandOpts.horizon,
        plotLeft,
        plotRight,
        todayMs,
        dateRange,
        prices,
    });
    if (!view) {
        return null;
    }
    const { futureYears, startYears, xFutureScale } = view;
    const epsHistAtToday = epsAll.length > 0 ? epsAll[epsAll.length - 1].v : null;
    const { studyPoints, pastPrices } = historyInView(
        prices,
        view,
        history,
        todayMs,
        Boolean(dateRange)
    );
    if (view.maxFutureMs < todayMs && !pastPrices.length) {
        return null;
    }
    const replayRows = intervals.filter(
        (row) => row.until > view.minPastMs && row.dMs <= view.maxFutureMs
    );
    const { pastPoints, multiples } = buildPastPointsAndBands({
        replayRows,
        mode,
        pastPrices,
        epsPoints: epsAll,
        pitBands,
        peRefPoints,
        bandToday,
        epsHistAtToday,
    });

    const { futureCurves, scenarioRays } = buildForwardCurvesAndRays({
        todayPrice,
        startYears,
        futureYears,
        bandOpts,
        outcomes: metrics && metrics.outcomes,
        xFutureScale,
    });

    const axis = priceAxis({
        view,
        todayPrice,
        pastPoints,
        futureCurves,
        scenarioRays,
        plotTop,
        plotBottom,
        plotRight,
        filtered: Boolean(dateRange),
    });
    return {
        mode,
        horizonMode,
        horizon: bandOpts.horizon,
        ...view,
        dateRange,
        ...axis,
        width,
        height,
        padding: resolvedPadding,
        plotLeft,
        plotRight,
        plotTop,
        plotBottom,
        plotWidth,
        plotHeight,
        todayMs,
        todayPrice,
        bandOpts,
        bandToday,
        epsHistAtToday,
        epsMultiples: multiples,
        latest,
        watchRows: axis.showForwardLabels
            ? layoutWatchLevels(latest, axis.yScale, plotTop, plotBottom)
            : [],
        pitBands,
        peRefPoints,
        replayRows,
        firstPitMs: pitBands.length > 0 ? pitBands[0].dMs : null,
        pastPoints,
        studyPoints,
        futureCurves,
        scenarioRays,

        ...buildChartMetadata(history, decision, metrics, config, mode, replayRows),
    };
}

function classifyPointZone(value, bands, mode) {
    if (!bands) {
        return mode === 'pit-valuation' || mode === 'replay' ? 'Untracked' : 'n/a';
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

function pointBasis(point, verified) {
    if (point.study?.provisional) {
        return { basisLabel: 'Live quote', unit: 'quotePrice' };
    }
    return { basisLabel: verified ? 'Raw close' : 'Legacy close (unverified)', unit: 'closePrice' };
}

export function resolveCrosshairHit(pointerX, geometry) {
    if (!geometry || !Number.isFinite(pointerX)) {
        return null;
    }
    if (pointerX < geometry.plotLeft || pointerX > geometry.plotRight) {
        return null;
    }
    if (geometry.startYears === 0 && pointerX <= geometry.xToday) {
        const pt = findNearestPastPoint(geometry.pastPoints, pointerX);
        if (!pt) {
            return null;
        }
        const zoneLabel = classifyPointZone(pt.close, pt.bands, geometry.mode);
        const { basisLabel, unit } = pointBasis(pt, geometry.priceBasisVerified);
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
            study: pt.study,
            channel: pt.study
                ? logChannel(geometry.studyPoints, pt.x, geometry.channelWeeks)
                : null,
            bands: pt.bands || null,
            priceBasis: geometry.priceBasis,
            priceBasisVerified: geometry.priceBasisVerified,
            basisLabel,
            unit,
            zoneLabel,
            epsPointInTimeCertified: geometry.epsPointInTimeCertified,
            epsCaveat,
            peRef: pt.bands === null ? pt.peRef || null : null,
        };
    }

    const futureSpan = geometry.plotRight - geometry.xToday;
    const yearsAhead =
        futureSpan > 0
            ? clamp(
                  geometry.startYears +
                      ((pointerX - geometry.xToday) / futureSpan) *
                          (geometry.futureYears - geometry.startYears),
                  geometry.startYears,
                  geometry.futureYears
              )
            : 0;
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
        date: geometry.dateRange
            ? new Date(geometry.todayMs + yearsAhead * YEAR_MS).toISOString().slice(0, 10)
            : null,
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
    ctx.beginPath();
    const left = pts[0].x;
    ctx.rect(left, plotTop, pts[pts.length - 1].x - left, plotBottom - plotTop);
    ctx.clip();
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
        const y = yScale(val);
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

// Keep each recorded valuation in effect until its successor. A new snapshot
// changes the color at its own date, never on an earlier week.
function historicalZones(geometry) {
    const { pitBands, xPastScale, minPastMs, xToday } = geometry;
    const end = Math.min(geometry.todayMs, geometry.maxFutureMs);
    if (geometry.mode !== 'pit-valuation' || !pitBands.length) {
        return [];
    }
    const start = Math.max(minPastMs, pitBands[0].dMs);
    if (start >= end) {
        return [];
    }
    let bands = stepHoldBandsAt(pitBands, start);
    const series = [{ x: xPastScale(start), bands }];
    for (const entry of pitBands) {
        if (entry.dMs > start && entry.dMs < end) {
            const x = xPastScale(entry.dMs);
            series.push({ x, bands }, { x, bands: entry });
            bands = entry;
        }
    }
    series.push({ x: xToday, bands });
    return series;
}

function paintReplay(ctx, geometry, colors) {
    if (!geometry.replayRows.length) {
        return;
    }
    const { xPastScale, yScale, minPastMs, maxFutureMs, plotTop, plotBottom } = geometry;
    ctx.save();
    for (const row of geometry.replayRows) {
        const left = xPastScale(Math.max(minPastMs, row.dMs));
        const right = xPastScale(Math.min(maxFutureMs, row.until));
        ctx.globalAlpha = row.source === 'thin' ? 0.2 : 0.4;
        fillZones(
            ctx,
            [
                { x: left, bands: row },
                { x: right, bands: row },
            ],
            geometry,
            colors
        );
        const y = yScale(row.fair);
        if (y >= plotTop && y <= plotBottom) {
            ctx.globalAlpha = 0.85;
            ctx.strokeStyle = colors.gold || '#f0b90b';
            ctx.setLineDash([3, 3]);
            ctx.beginPath();
            ctx.moveTo(left, y);
            ctx.lineTo(right, y);
            ctx.stroke();
        }
    }
    ctx.restore();
}

function paintZoneBands(ctx, geometry, colors) {
    paintReplay(ctx, geometry, colors);
    const history = historicalZones(geometry);
    if (history.length) {
        ctx.save();
        ctx.globalAlpha = 0.55;
        fillZones(ctx, history, geometry, colors);
        ctx.restore();
    }
    fillZones(ctx, geometry.futureCurves, geometry, colors);
}

function fillZones(ctx, series, geometry, colors) {
    const { yScale, plotTop, plotBottom } = geometry;
    const greenDeep = colors.greenDeepFill || 'rgba(29, 92, 46, 0.50)';
    const greenBuy = colors.greenFill || 'rgba(29, 92, 46, 0.36)';
    const fairNeutral = colors.fairFill || 'rgba(13, 18, 30, 0.26)';
    const goldRich = colors.goldFill || 'rgba(132, 102, 6, 0.34)';
    const redSell = colors.redFill || 'rgba(129, 37, 29, 0.46)';

    fillBandPolygon(ctx, series, 'strongBuy', null, greenDeep, yScale, plotTop, plotBottom);
    fillBandPolygon(ctx, series, 'buy', 'strongBuy', greenBuy, yScale, plotTop, plotBottom);
    fillBandPolygon(ctx, series, 'fair', 'buy', fairNeutral, yScale, plotTop, plotBottom);
    fillBandPolygon(ctx, series, 'sell', 'fair', goldRich, yScale, plotTop, plotBottom);
    fillBandPolygon(ctx, series, null, 'sell', redSell, yScale, plotTop, plotBottom);
}

function paintRibbon(ctx, geometry, colors) {
    const { pastPoints, yScale, plotTop, plotBottom } = geometry;
    const silver = colors.line || '#c9d1d9';
    let run = [];
    function flush() {
        const fill = colorWithAlpha(silver, 0.12);
        const fade = resolveHorizontalGradient(
            ctx,
            run[0].x,
            run[run.length - 1].x,
            colorWithAlpha(silver, 0),
            fill
        );
        if (fade) {
            fade.addColorStop(0.14, fill);
        }
        fillBandPolygon(ctx, run, 'upper', 'lower', fade || fill, yScale, plotTop, plotBottom);
        for (const key of ['upper', 'lower']) {
            strokeSeriesPath(
                ctx,
                run,
                (p) => p.bands[key],
                yScale,
                plotTop,
                plotBottom,
                colorWithAlpha(silver, 0.4),
                0.9
            );
        }
        strokeSeriesPath(
            ctx,
            run,
            (p) => p.bands.mean,
            yScale,
            plotTop,
            plotBottom,
            colorWithAlpha(silver, 0.46),
            1,
            [2, 3]
        );
        run = [];
    }
    for (const pt of pastPoints) {
        const bands = pt.study?.bands;
        if (bands?.lower > 0) {
            run.push({ x: pt.x, bands });
        } else if (run.length) {
            flush();
        }
    }
    if (run.length) {
        flush();
    }
}

function paintLogChannel(ctx, geometry, colors, hit) {
    if (!geometry.pastPoints.length) {
        return;
    }
    const { studyPoints, xToday, yScale, plotLeft, plotTop, plotBottom } = geometry;
    const inspecting = hit?.side === 'past';
    const fit = inspecting ? hit.channel : logChannel(studyPoints, xToday, geometry.channelWeeks);
    if (!fit) {
        return;
    }
    const blue = colors.blue || '#64b5f6';
    ctx.save();
    ctx.beginPath();
    ctx.rect(plotLeft, plotTop, xToday - plotLeft, plotBottom - plotTop);
    ctx.clip();
    // Keep the 1σ guides lighter than the outer rails and the dashed trend.
    const opacity = inspecting ? 0.9 : 0.64;
    for (const { sigma, start, end } of fit.levels) {
        const inner = Math.abs(sigma) === 1;
        ctx.lineWidth = inner ? 0.8 : 1;
        ctx.strokeStyle = colorWithAlpha(blue, inner ? opacity * 0.68 : opacity);
        ctx.setLineDash(sigma === 0 ? [6, 4] : []);
        ctx.beginPath();
        ctx.moveTo(fit.x1, yScale(start));
        ctx.lineTo(fit.x2, yScale(end));
        ctx.stroke();
    }
    ctx.restore();
}

function layoutWatchLevels(latest, yScale, plotTop, plotBottom) {
    const rows = [];
    for (const { anchor, turns, level } of watchLevels(latest)) {
        const y = yScale(level);
        if (y < plotTop + 5 || y > plotBottom - 5) {
            continue;
        }
        const gap = Math.min(...rows.map((other) => Math.abs(other.y - y)));
        if (gap >= 10) {
            rows.push({ turns, level, y, gap, clockwise: level > anchor });
        }
    }
    return rows;
}

// Draw the guides behind all price labels and only on the forward half.
function paintWatchGuides(ctx, watchRows, startX, endX) {
    ctx.save();
    ctx.strokeStyle = colorWithAlpha(WATCH_COLOR, 0.5);
    ctx.lineWidth = 1;
    ctx.lineCap = 'round';
    ctx.setLineDash([1, 4]);
    for (const { y } of watchRows) {
        ctx.beginPath();
        ctx.moveTo(startX, y);
        ctx.lineTo(endX, y);
        ctx.stroke();
    }
    ctx.restore();
}

function paintTurnMarker(ctx, x, y, turns, clockwise) {
    ctx.lineWidth = 1.2;
    ctx.strokeStyle = WATCH_COLOR;
    ctx.fillStyle = '#05070d';
    ctx.beginPath();
    ctx.arc(x, y, 3.6, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    if (!Number.isInteger(turns)) {
        ctx.beginPath();
        // Both half turns start at twelve o'clock.
        ctx.arc(x, y, 3.6, -Math.PI / 2, Math.PI / 2, !clockwise);
        ctx.fillStyle = WATCH_COLOR;
        ctx.fill();
    }
}

function paintWatchLevels(ctx, geometry, drawnBounds, todayBounds, isMobile) {
    const { watchRows, plotRight, xToday } = geometry;
    const size = isMobile ? 9 : CHART_FONT_SIZE;
    const font = size + 'px ' + getMonoFontFamily();
    // Reserve a single column inside the scenario labels. Never shift a level in price.
    const edge = Math.min(plotRight - 5, ...drawnBounds.map((box) => box.x - 10));
    const crowding = watchRows.some(({ y }) =>
        todayBounds.some((box) => Math.abs(box.y - y) < size + 8 && box.right + 16 > edge)
    );
    const markerX = crowding || edge < xToday + 18 ? plotRight + 6 : edge - 8;
    if (markerX > plotRight) {
        paintWatchGuides(ctx, watchRows, plotRight, markerX);
    }
    ctx.save();
    ctx.font = font;
    for (const { turns, level, y, gap, clockwise } of watchRows) {
        const label = isMobile ? formatEdgePrice(level) : formatPriceValue(level);
        const width = ctx.measureText(label).width;
        const left = markerX - width - 12;
        const nearQuote = todayBounds.some(
            (box) => Math.abs(box.y - y) < size + 8 && box.right + 4 > left
        );
        const nearScenario = drawnBounds.some(
            (box) => Math.abs(box.y - y) < (box.height + size + 8) / 2 && markerX > box.x - 14
        );
        if (gap >= size + 10 && left > xToday + 5 && !nearQuote && !nearScenario) {
            drawPricePill(ctx, label, left, y, width + 12, size, font, WATCH_COLOR);
        }
        paintTurnMarker(ctx, markerX, y, turns, clockwise);
    }
    ctx.restore();
}

function calendarTicks(start, end) {
    // Shared tick generation works in local calendar days. Chart coordinates use UTC.
    const local = (ms) => parseLocalDate(new Date(ms).toISOString().slice(0, 10)).getTime();
    return generateYearBasedTicks(local(start), local(end))
        .map((tick) => {
            const d = new Date(tick.time);
            return { ...tick, time: Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) };
        })
        .filter((tick) => tick.time >= start && tick.time <= end);
}

function paintAxesAndGrid(ctx, geometry, colors) {
    const { plotLeft, plotRight, plotTop, plotBottom, yTicks, minPastMs, maxFutureMs, xTimeScale } =
        geometry;
    const plotWidth = plotRight - plotLeft;
    const plotHeight = plotBottom - plotTop;
    const isMobile = isMobileLayout();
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
        if (geometry.includesToday && getShowChartLabels() && tick.value === geometry.todayPrice) {
            return;
        }
        ctx.beginPath();
        ctx.moveTo(plotLeft, tick.y);
        ctx.lineTo(plotRight, tick.y);
        ctx.stroke();
        ctx.fillStyle = colors.muted || '#8b949e';
        ctx.fillText(formatCompactPriceValue(tick.value), plotLeft - (isMobile ? 8 : 10), tick.y);
    });

    const axisPadding = { left: plotLeft, top: plotTop };
    const yearTicks =
        geometry.dateRange || geometry.horizonMode === '1y'
            ? calendarTicks(minPastMs, maxFutureMs)
            : generateYearBasedTicks(minPastMs, maxFutureMs);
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
    if (priceBasisVerified || geometry.mode === 'loading') {
        return;
    }
    ctx.save();
    ctx.font = CHART_FONT_FAMILY;
    ctx.textBaseline = 'top';
    ctx.textAlign = 'left';
    ctx.fillStyle = colors.muted || '#8b949e';
    ctx.fillText('⚑ PRICE BASIS UNVERIFIED', plotLeft + 4, 2);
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
        return [];
    }

    paintWatchGuides(ctx, geometry.watchRows, xToday, plotRight);
    const axisPadding = { left: geometry.plotLeft, top: geometry.plotTop };
    const plotWidth = plotRight - geometry.plotLeft;
    const plotHeight = plotBottom - plotTop;
    const isMobile = isMobileLayout();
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
    return drawnBounds;
}

function paintStructure(ctx, geometry, point, hit) {
    const { side, price, dMs } = point.study.structure;
    const top = side === 'Top';
    const direction = top ? 1 : -1;
    const color = top ? HIGH_COLOR : LOW_COLOR;
    const { yScale, plotTop, plotBottom, plotLeft, xPastScale } = geometry;
    const x = point.x;
    // Keep the marker at the break week, clear of the incoming price segment.
    const level = yScale(price);
    const nearby = geometry.pastPoints
        .filter((p) => p.x <= x && x - p.x < 5)
        .map((p) => yScale(p.close));
    const edge = top ? Math.min(level, ...nearby) : Math.max(level, ...nearby);
    const y = clamp(edge - direction * 7, plotTop + 4, plotBottom - 4);
    ctx.save();
    if (hit?.side === 'past' && hit.date === point.d) {
        ctx.strokeStyle = color;
        ctx.lineWidth = 1;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(Math.max(plotLeft, xPastScale(dMs)), yScale(price));
        ctx.lineTo(x, yScale(price));
        ctx.lineTo(x, yScale(point.close));
        ctx.stroke();
        ctx.setLineDash([]);
    }
    ctx.fillStyle = color;
    ctx.strokeStyle = '#05070d';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, y + direction * 3);
    ctx.lineTo(x - 3.5, y - direction * 2.5);
    ctx.lineTo(x + 3.5, y - direction * 2.5);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.restore();
    return { x, y, radius: 4 };
}

function rsiColor(value, neutral) {
    if (value >= 70) {
        return HIGH_COLOR;
    }
    return value <= 30 ? LOW_COLOR : neutral;
}

function diamond(ctx, x, y, radius) {
    ctx.beginPath();
    ctx.moveTo(x, y - radius);
    ctx.lineTo(x + radius, y);
    ctx.lineTo(x, y + radius);
    ctx.lineTo(x - radius, y);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
}

function paintNine(ctx, geometry, point, direction, weekly, daily, placed) {
    const { yScale, plotTop, plotBottom, pastPoints } = geometry;
    const radius = weekly ? (daily ? 4.3 : 3) : 2.6;
    const stroke = direction > 0 ? HIGH_COLOR : LOW_COLOR;
    const y = yScale(point.close);
    let cy = y - direction * 7;
    if (point.daily) {
        // Reserve room for the diamond on steep sections without shifting its date.
        for (const p of pastPoints) {
            const dx = Math.abs(point.x - p.x);
            if (dx <= radius + 1) {
                const edge = yScale(p.close) - direction * (radius + 2.6 - dx);
                cy = direction > 0 ? Math.min(cy, edge) : Math.max(cy, edge);
            }
        }
        for (const other of placed) {
            const gap = radius + other.radius + 2 - Math.abs(point.x - other.x);
            if (gap > 0 && Math.abs(cy - other.y) < gap) {
                cy = other.y - direction * gap;
            }
        }
    }
    cy = clamp(cy, plotTop + radius + 1, plotBottom - radius - 1);
    placed.push({ x: point.x, y: cy, radius });
    if (point.daily && Math.abs(cy - y) > 9) {
        ctx.strokeStyle = colorWithAlpha(stroke, 0.55);
        ctx.lineWidth = 0.7;
        ctx.beginPath();
        ctx.moveTo(point.x, y);
        ctx.lineTo(point.x, cy);
        ctx.stroke();
    }
    ctx.lineWidth = weekly ? 1.25 : 0.6;
    ctx.strokeStyle = weekly ? stroke : '#05070d';
    ctx.fillStyle = weekly ? '#05070d' : stroke;
    diamond(ctx, point.x, cy, radius);
    if (daily && weekly) {
        ctx.fillStyle = stroke;
        ctx.strokeStyle = '#05070d';
        ctx.lineWidth = 0.4;
        diamond(ctx, point.x, cy, 1.95);
    }
}

function paintSetups(ctx, geometry, placed) {
    for (const point of geometry.pastPoints) {
        const week = point.study?.setup;
        const day = point.study?.daySetup;
        if (week) {
            paintNine(ctx, geometry, point, week, true, day === week, placed);
        }
    }
    for (const point of geometry.pastPoints) {
        const study = point.study;
        if (study?.daySetup && !study.provisional && study.daySetup !== study.setup) {
            paintNine(ctx, geometry, point, study.daySetup, false, true, placed);
        }
    }
}

function paintDivergences(ctx, geometry, hit) {
    const { pastPoints, xPastScale, yScale, plotLeft, plotTop, plotHeight, xToday } = geometry;
    const through = hit?.side === 'past' ? hit.x : xToday;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plotLeft, plotTop, xToday - plotLeft, plotHeight);
    ctx.clip();
    for (const point of pastPoints) {
        const signal = point.study?.divergence;
        if (!signal || point.x > through) {
            continue;
        }
        const { from, to, side } = signal;
        ctx.strokeStyle = side === 'Bearish' ? HIGH_COLOR : LOW_COLOR;
        ctx.lineWidth = hit?.date === point.d ? 2 : 1.4;
        ctx.setLineDash([4, 2]);
        ctx.beginPath();
        ctx.moveTo(xPastScale(from.dMs), yScale(from.price));
        ctx.lineTo(xPastScale(to.dMs), yScale(to.price));
        ctx.stroke();

        // The ring is on the confirmation close, two weeks after the second pivot.
        ctx.setLineDash([]);
        ctx.beginPath();
        ctx.arc(point.x, yScale(point.close), 3, 0, Math.PI * 2);
        ctx.stroke();
    }
    ctx.restore();
}

function paintMomentum(ctx, geometry, colors, cue, hit) {
    const { pastPoints, yScale, plotBottom, plotTop } = geometry;
    ctx.save();
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    for (let i = 1; i < pastPoints.length; i++) {
        const point = pastPoints[i];
        const prior = pastPoints[i - 1];
        const rsi = point.study?.rsi;
        const y = yScale(point.close);
        if (Number.isFinite(rsi) && (rsi >= 70 || rsi <= 30)) {
            ctx.lineWidth = 2;
            ctx.strokeStyle = rsiColor(rsi, colors.line);
            ctx.beginPath();
            ctx.moveTo(prior.x, yScale(prior.close));
            ctx.lineTo(point.x, y);
            ctx.stroke();
        }
    }
    const comparison = cue?.comparison;
    if (comparison && comparison.gap !== 0) {
        const segment = pastPoints.filter(
            (pt) => pt.study && pt.dMs >= comparison.start && pt.dMs <= comparison.through
        );
        const color = comparison.gap < 0 ? colors.gold || '#f0b90b' : colors.greenDeep || '#81c995';
        strokeSeriesPath(ctx, segment, (pt) => pt.close, yScale, plotTop, plotBottom, color, 2.2);
    }
    paintDivergences(ctx, geometry, hit);
    const placed = [];
    for (const point of pastPoints) {
        if (point.study?.structure) {
            placed.push(paintStructure(ctx, geometry, point, hit));
        }
    }
    paintSetups(ctx, geometry, placed);
    ctx.restore();
}

function paintTodayAndHistory(ctx, geometry, colors, cue, hit) {
    const { xToday, plotLeft, plotTop, plotBottom, pastPoints, todayPrice, yScale } = geometry;
    if (geometry.includesToday) {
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
        if (geometry.includesToday && isFinitePositive(todayPrice)) {
            ctx.lineTo(xToday, clamp(yScale(todayPrice), plotTop, plotBottom));
        }
        ctx.stroke();
        ctx.restore();
    }

    paintMomentum(ctx, geometry, colors, cue, hit);
    if (geometry.includesToday && isFinitePositive(todayPrice)) {
        ctx.save();
        ctx.fillStyle = colors.current || '#ffffff';
        ctx.beginPath();
        ctx.arc(xToday, clamp(yScale(todayPrice), plotTop, plotBottom), 3, 0, Math.PI * 2);
        ctx.fill();
        const tail = pastPoints[pastPoints.length - 1]?.study;
        if (tail?.provisional && tail.daySetup) {
            ctx.strokeStyle = tail.daySetup > 0 ? HIGH_COLOR : LOW_COLOR;
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            ctx.arc(xToday, clamp(yScale(todayPrice), plotTop, plotBottom), 5, 0, Math.PI * 2);
            ctx.stroke();
        }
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

// Reserve the actual quote's row before packing the four valuation labels around it.
function packThresholds(items, geometry, height) {
    const { plotTop, plotBottom, yScale, todayPrice } = geometry;
    const center = yScale(todayPrice);
    const gap = height / 2 + 2;
    const above = items.filter((item) => item.targetY < center).length;
    const space = (count) => count * (height + 2) + height / 2;
    if (
        !isFinitePositive(todayPrice) ||
        center - plotTop < space(above) ||
        plotBottom - center < space(items.length - above)
    ) {
        return { rows: packColumnPillY(items, plotTop, plotBottom, height), separate: true };
    }
    return {
        rows: [
            ...packColumnPillY(items.slice(0, above), plotTop, center - gap, height),
            ...packColumnPillY(items.slice(above), center + gap, plotBottom, height),
        ],
        separate: false,
    };
}

function drawPricePill(ctx, text, boxLeft, centerY, textWidth, fontSize, font, color) {
    const bgPadding = 4;
    const boxWidth = textWidth + bgPadding * 2;
    const boxHeight = fontSize + bgPadding * 2;
    const boxTop = centerY - boxHeight / 2;

    ctx.fillStyle = CHART_LABEL_BACKGROUND;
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
    ctx.fillText(text, boxLeft + bgPadding, centeredLabelY(centerY, ctx.measureText(text)));
}

function thresholdLabels(ctx, geometry, colors, height) {
    const { bandToday, yScale } = geometry;
    if (!bandToday || !geometry.showForwardLabels) {
        return { rows: [], separate: false };
    }
    const items = [
        [bandToday.sell, colors.red || '#ea4335'],
        [bandToday.fair, colors.gold || '#f0b90b'],
        [bandToday.buy, colors.green || '#34a853'],
        [bandToday.strongBuy, colors.greenDeep || '#81c995'],
    ]
        .filter(
            ([value]) => isFinitePositive(value) && value >= geometry.yMin && value <= geometry.yMax
        )
        .map(([value, color]) => {
            const label = formatEdgePrice(value);
            return {
                label,
                color,
                textWidth: ctx.measureText(label).width,
                targetY: yScale(value),
            };
        });
    return packThresholds(items, geometry, height);
}

function paintTodayPriceTags(ctx, geometry, colors, cue, drawnBounds) {
    if (!getShowChartLabels()) {
        return;
    }
    if (!geometry.includesToday) {
        const last = geometry.pastPoints[geometry.pastPoints.length - 1];
        if (last) {
            drawEndValue(
                ctx,
                last.x,
                geometry.yScale(last.close),
                last.close,
                colors.line || '#c9d1d9',
                isMobileLayout(),
                geometry.padding,
                geometry.plotWidth,
                geometry.plotHeight,
                formatEdgePrice,
                true
            );
        } else {
            paintWatchLevels(ctx, geometry, drawnBounds, [], isMobileLayout());
        }
        return;
    }
    const { bandToday, todayPrice, yScale, plotLeft, plotRight, plotTop, plotBottom, xToday } =
        geometry;
    if (!bandToday && !isFinitePositive(todayPrice)) {
        return;
    }
    const isMobile = isMobileLayout();
    const fontSize = isMobile ? 9 : CHART_FONT_SIZE;
    const font = `${fontSize}px ${getMonoFontFamily()}`;
    const bgPadding = 4;
    const pillHeight = fontSize + bgPadding * 2;

    ctx.save();
    ctx.font = font;

    const todayBounds = [];
    const { rows, separate: separateQuote } = thresholdLabels(ctx, geometry, colors, pillHeight);
    for (const item of rows) {
        const pillWidth = item.textWidth + bgPadding * 2;
        const boxLeft = Math.min(xToday + 6, plotRight - pillWidth - 2);
        todayBounds.push({ right: boxLeft + pillWidth, y: item.y });
        drawPricePill(ctx, item.label, boxLeft, item.y, item.textWidth, fontSize, font, item.color);
    }
    if (isFinitePositive(todayPrice)) {
        const label = formatEdgePrice(todayPrice);
        const textWidth = ctx.measureText(label).width;
        const pillWidth = textWidth + bgPadding * 2;
        const minY = plotTop + pillHeight / 2;
        const maxY = Math.max(minY, plotBottom - pillHeight / 2);
        const centerY = clamp(yScale(todayPrice), minY, maxY);
        const space = plotRight - xToday - pillWidth - 10;
        const span = cue && cue.portion !== 1 ? clamp(space - 36, 19, 28) : 0;
        const offset = cue ? span + 8 : 6;
        const quoteX = separateQuote ? xToday - pillWidth - offset : xToday + offset;
        const boxLeft = clamp(quoteX, plotLeft + 2, plotRight - pillWidth - 2);
        if (cue) {
            paintSchedule(
                ctx,
                separateQuote ? xToday - span : xToday,
                centerY,
                span,
                cue.portion,
                colors
            );
        }
        todayBounds.push({ right: boxLeft + pillWidth, y: centerY });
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

    paintWatchLevels(ctx, geometry, drawnBounds, todayBounds, isMobile);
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
    const date = parseLocalDate(dateStr);
    if (date) {
        return formatCrosshairDateLabel(date.getTime()) || dateStr;
    }
    return dateStr || '';
}

function formatPeRefPosition(close, peRef) {
    const medStr = formatCompactPriceValue(peRef.median);
    if (!isFinitePositive(close)) {
        return `P50 ${medStr}`;
    }
    if (close < peRef.p25) {
        return `<P25 · P50 ${medStr}`;
    }
    if (close <= peRef.median) {
        return `P25–50 · P50 ${medStr}`;
    }
    if (close <= peRef.p75) {
        return `P50–75 · P50 ${medStr}`;
    }
    return `>P75 · P50 ${medStr}`;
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
            series.push({
                key,
                label,
                color,
                group: 'Valuation',
                formatted: formatEdgePrice(value),
            });
        }
    }
}

function formatChannelPrices(prices, width = Infinity) {
    const labels = prices.map(formatEdgePrice);
    const full = labels.join(' / ');
    // Estimate the 12px monospace row without forcing DOM layout on every pointer move.
    // The QSTDD key, dot and gap take 64px. Use formatted lengths to account for currency.
    if (labels.length === 5 && 64 + full.length * 7.2 > width) {
        return [labels[0], labels[2], labels[4]].join(' / ');
    }
    return full;
}

// On small canvases put the channel window and distance in the date line.
// This leaves room for the two aligned price columns without a second row.
function channelReading(channel, width) {
    const suffix = channel.weeks ? ' ' + channel.weeks + 'W' : '';
    const offset = channel.position;
    const distance = Number.isFinite(offset)
        ? (offset > 0 ? '+' : '') + offset.toFixed(2) + 'σ'
        : '';
    if (width < 500) {
        return {
            suffix: '',
            prefix: '',
            header: suffix ? ' · QSTDD' + suffix + (distance ? ' ' + distance : '') : '',
        };
    }
    return { suffix, prefix: distance ? distance + ' · ' : '', header: '' };
}

function appendTechnicalReadings(series, crosshairHit, lineColor, colors, width, reading) {
    const study = crosshairHit.study;
    if (study?.structure) {
        const { side, price } = study.structure;
        series.push({
            key: 'structure',
            label: side,
            color: side === 'Top' ? HIGH_COLOR : LOW_COLOR,
            formatted: (side === 'Top' ? '↓ ' : '↑ ') + formatPriceValue(price),
        });
    }
    if (study?.divergence) {
        const { from, to, side } = study.divergence;
        series.push({
            key: 'divergence',
            label: width < 500 ? side.slice(0, 4) + ' div 1W' : side + ' div · 1W',
            color: side === 'Bearish' ? HIGH_COLOR : LOW_COLOR,
            formatted:
                'RSI ' + from.rsi.toFixed(1) + (width < 500 ? '→' : ' → ') + to.rsi.toFixed(1),
        });
    }
    const channel = crosshairHit.channel;
    if (channel) {
        // The panel has 42px less space than the plot. A second column needs about 120px.
        const { suffix, prefix } = reading;
        const columnWidth =
            width - 42 - (crosshairHit.bands ? 120 : 0) - (suffix.length + prefix.length) * 7.2;
        series.push({
            key: 'log',
            label: 'QSTDD' + suffix,
            color: colors.blue || '#64b5f6',
            formatted:
                prefix +
                formatChannelPrices(
                    channel.levels.map((level) => level.end),
                    columnWidth
                ),
        });
    }
    if (study?.bands) {
        const { lower, mean, upper } = study.bands;
        series.push({
            key: 'bands',
            label: 'BB 20W',
            color: lineColor,
            formatted: formatChannelPrices([lower, mean, upper]),
        });
    }
    if (Number.isFinite(study?.rsi)) {
        series.push({
            key: 'rsi',
            label: study.daily ? 'RSI 14D' : 'RSI 14',
            color: rsiColor(study.rsi, lineColor),
            formatted: study.rsi.toFixed(1),
        });
    }
    appendSetupReadings(series, study);
}

function appendSetupReadings(series, study) {
    if (study?.daySetup) {
        series.push({
            key: 'daySetup',
            label: study.provisional ? '9? · 1D' : 'Setup 9 · 1D',
            color: study.daySetup > 0 ? HIGH_COLOR : LOW_COLOR,
            formatted: study.daySetup > 0 ? 'Up' : 'Down',
        });
    }
    if (study?.setup) {
        series.push({
            key: 'setup',
            label: 'Setup 9 · 1W',
            color: study.setup > 0 ? HIGH_COLOR : LOW_COLOR,
            formatted: study.setup > 0 ? 'Up' : 'Down',
        });
    }
}

function buildPastCrosshairSnapshot(crosshairHit, geometry, symbol, colors) {
    const lineColor = colors.line || '#c9d1d9';
    const zoneColorKey = ZONE_COLOR_KEYS[crosshairHit.zoneLabel] || 'muted';
    const zoneColor = colors[zoneColorKey] || colors.muted || '#8b949e';
    const technical = [];
    const reading = channelReading(crosshairHit.channel || {}, geometry.width);
    appendTechnicalReadings(technical, crosshairHit, lineColor, colors, geometry.width, reading);
    const series = [
        {
            key: 'price',
            label: symbol,
            group: 'Technical',
            color: lineColor,
            formatted: formatPriceValue(crosshairHit.close),
        },
        ...technical.map((reading) => ({ ...reading, group: 'Technical' })),
    ];
    if (crosshairHit.bands) {
        series.push({
            key: 'zone',
            label: 'Zone',
            group: 'Valuation',
            color: zoneColor,
            formatted: crosshairHit.zoneLabel,
        });
        if (crosshairHit.bands.source) {
            series.push({
                key: 'method',
                label: REPLAY_LABELS[crosshairHit.bands.source],
                group: 'Valuation',
                color: lineColor,
                formatted: crosshairHit.bands.d,
            });
        }
        appendBandCrosshairSeries(series, crosshairHit.bands, colors);
    }
    if (crosshairHit.peRef) {
        series.push({
            key: 'peRef',
            label: 'Hist P/E',
            group: 'Valuation',
            color: colors.muted || '#8b949e',
            formatted: formatPeRefPosition(crosshairHit.close, crosshairHit.peRef),
        });
    }
    return {
        dateLabel:
            resolvePastDateLabel(crosshairHit.date) +
            (crosshairHit.study?.provisional ? ' · Live' : '') +
            reading.header,
        chartKey: 'valuation',
        series,
    };
}

function buildFutureCrosshairSnapshot(crosshairHit, colors) {
    const dateLabel = crosshairHit.date
        ? resolvePastDateLabel(crosshairHit.date)
        : `+${crosshairHit.yearsAhead.toFixed(1)}Y`;
    const futureLabel = dateLabel + (crosshairHit.hasDividends ? ' · TR' : '');
    const series = [];
    const specs = [
        ['bull', 'Bull', colors.line || '#c9d1d9', crosshairHit.bullValue],
        ['base', 'Base', colors.blue || '#64b5f6', crosshairHit.baseValue],
        ['bear', 'Bear', colors.line || '#c9d1d9', crosshairHit.bearValue],
    ];
    for (const [key, label, color, value] of specs) {
        if (isFinitePositive(value)) {
            series.push({
                key,
                label,
                color,
                group: 'Scenarios',
                formatted: formatPriceValue(value),
            });
        }
    }
    if (crosshairHit.bands) {
        appendBandCrosshairSeries(series, crosshairHit.bands, colors);
    } else if (isFinitePositive(crosshairHit.buyEntryValue)) {
        series.push({
            key: 'buy',
            label: 'Buy',
            group: 'Valuation',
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

export function decisionRangeSummary(geometry) {
    if (!geometry) {
        return 'No data in selected range';
    }
    const start = new Date(geometry.minPastMs).toISOString().slice(0, 10);
    const end = new Date(geometry.maxFutureMs).toISOString().slice(0, 10);
    const last = geometry.pastPoints[geometry.pastPoints.length - 1];
    const fields = [start + ' to ' + end];
    if (last) {
        const prefix = last.study?.provisional ? 'Live ' : last.daily ? '' : 'Week of ';
        fields.push(prefix + last.d + ' ' + formatPriceValue(last.close));
    }
    if (geometry.scenarioRays.length) {
        const values = geometry.scenarioRays.map(
            (ray) => ray.name + ' ' + formatPriceValue(ray.endValue)
        );
        fields.push(
            (geometry.hasDividends ? 'Projected total return · ' : 'Projected ') +
                values.join(' / ')
        );
    }
    return fields.join(' · ');
}

function selectedStudyLabel(hit) {
    if (hit?.side !== 'past') {
        return '';
    }
    const rsi = hit.study?.rsi;
    const signal = hit.study?.divergence;
    return (
        (Number.isFinite(rsi) ? '. Selected RSI ' + rsi.toFixed(1) : '') +
        (signal ? '. Weekly ' + divergenceLabel(signal) : '') +
        (hit.channel
            ? '. QSTDD ' +
              hit.channel.weeks +
              'w' +
              (Number.isFinite(hit.channel.position)
                  ? ' ' + hit.channel.position.toFixed(2) + 'σ'
                  : '')
            : '')
    );
}

function replayDescription(geometry, hit) {
    return (
        (geometry.replayRows.length ? '. Reconstructed estimates before recorded valuations' : '') +
        (hit?.bands?.source
            ? '. Replay ' +
              REPLAY_LABELS[hit.bands.source] +
              ' ' +
              hit.bands.d +
              ', fair ' +
              formatPriceValue(hit.bands.fair)
            : '')
    );
}

function buildChartAriaLabel(config, decision, metrics, geometry, hit) {
    const symbol = config?.symbol || '';
    const selected = selectedStudyLabel(hit) + replayDescription(geometry, hit);
    if (geometry.dateRange) {
        return symbol + ' decision chart, ' + decisionRangeSummary(geometry) + selected;
    }
    const verdict = decision?.verdictDisplay || decision?.verdictLabel || 'HOLD';
    const priceStr = formatPriceValue(geometry.todayPrice);
    const buyVal = geometry.bandToday ? formatPriceValue(geometry.bandToday.buy) : 'n/a';
    const meanStr = Number.isFinite(metrics?.expectedCagr)
        ? `${(metrics.expectedCagr * 100).toFixed(1)}%`
        : 'n/a';
    const trig = decision?.nextTrigger
        ? `${decision.nextTrigger.label} ${formatPriceValue(decision.nextTrigger.price)}`
        : 'n/a';
    const study = hit?.side === 'past' ? '' : studyDescription(geometry.latest, formatPriceValue);
    const windowSummary =
        geometry.horizonMode === '1y' ? '. ' + decisionRangeSummary(geometry) : '';
    return (
        `${symbol} decision chart: ${verdict}, price ${priceStr}, Buy boundary ${buyVal}, trigger ${trig}, Mean-wealth CAGR ${meanStr}` +
        windowSummary +
        (study ? '. ' + study : '') +
        selected
    );
}

function paperLabel(payload, geometry) {
    return geometry.includesToday &&
        geometry.showForwardLabels &&
        geometry.priceBasisVerified &&
        getShowChartLabels()
        ? timingCue(payload.paper, payload.config?.symbol, payload.decision)
        : null;
}

function paintEmptyRange(ctx, canvas, rect, colors, payload) {
    if (payload.history === PENDING_HISTORY) {
        canvas.setAttribute('aria-label', payload.config.symbol + ' decision chart');
        return;
    }
    const message = decisionRangeSummary(null);
    ctx.fillStyle = colors.muted || '#8b949e';
    ctx.font = CHART_FONT_FAMILY;
    ctx.textAlign = 'center';
    ctx.fillText(message, rect.width / 2, rect.height / 2);
    canvas.setAttribute('aria-label', message);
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
        if (payload.dateRange) {
            paintEmptyRange(ctx, canvas, rect, colors, payload);
        }
        return null;
    }

    paintZoneBands(ctx, geometry, colors);
    paintRibbon(ctx, geometry, colors);
    paintLogChannel(ctx, geometry, colors, crosshairHit);
    paintAxesAndGrid(ctx, geometry, colors);
    paintStatusNotice(ctx, geometry, colors);
    const drawnBounds = geometry.futureYears > 0 ? paintCurvesAndRays(ctx, geometry, colors) : [];
    const cue = paperLabel(payload, geometry);
    paintTodayAndHistory(ctx, geometry, colors, cue, crosshairHit);
    paintTodayPriceTags(ctx, geometry, colors, cue, drawnBounds);
    paintCrosshair(ctx, geometry, crosshairHit, colors);

    if (typeof canvas.setAttribute === 'function') {
        canvas.setAttribute(
            'aria-label',
            buildChartAriaLabel(
                payload.config,
                payload.decision,
                payload.metrics,
                geometry,
                crosshairHit
            ) + (cue ? '. ' + cue.description : '')
        );
    }
    return geometry;
}

function buildPayloadKey(args, rect) {
    const payload = args?.payload;
    const range = payload?.dateRange;
    const config = payload?.config;
    return [
        config?.priceAsOf,
        config?.refreshTick,
        payload?.history === PENDING_HISTORY,
        range?.from,
        range?.to,
        config?.symbol,
        payload?.horizonMode,
        rect?.width,
        rect?.height,
    ].join('|');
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
    let pinchStartDistance = null;
    let pinchHandled = false;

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
        const key = buildPayloadKey(args, canvas.getBoundingClientRect());
        if (key !== lastPayloadKey && hit === activeHit) {
            hit = null;
            activeHit = null;
        }
        lastGeometry = renderDecisionChart(canvas, args.payload, args.colors || {}, hit);
        lastPayloadKey = key;
        return args;
    };
    const syncGeometry = () => {
        const args = getArgs();
        const rect = canvas.getBoundingClientRect();
        const payloadKey = buildPayloadKey(args, rect);
        if (!lastGeometry || payloadKey !== lastPayloadKey) {
            redraw(null);
            lastPayloadKey = payloadKey;
        }
        return lastGeometry;
    };
    const getPinchDistance = (touches) =>
        Math.hypot(
            touches[0].clientX - touches[1].clientX,
            touches[0].clientY - touches[1].clientY
        );
    const onPointerMove = (event) => {
        if (
            rafId !== null ||
            pinchStartDistance !== null ||
            event?.pointerType === 'touch' ||
            isMobileLayout()
        ) {
            return;
        }
        const clientX = event?.clientX;
        let flushed = false;
        rafId = requestAnimationFrame(() => {
            flushed = true;
            rafId = null;
            if (isMobileLayout()) {
                return;
            }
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
        if (pinchStartDistance !== null) {
            return;
        }
        if (rafId !== null && typeof cancelAnimationFrame === 'function') {
            cancelAnimationFrame(rafId);
            rafId = null;
        }
        if (activeHit) {
            activeHit = null;
            redraw(null);
            updateCrosshairUI(null, null);
        }
    };

    const onTouchStart = (event) => {
        onPointerLeave();
        const touches = event?.touches;
        if (!touches || touches.length < 2 || (!syncGeometry() && !getArgs()?.payload?.dateRange)) {
            return;
        }
        const distance = getPinchDistance(touches);
        if (!(distance > 0)) {
            return;
        }
        pinchStartDistance = distance;
        pinchHandled = false;
        preventTouchDefault(event);
    };

    const onTouchMove = (event) => {
        const touches = event?.touches;
        if (pinchStartDistance === null || !touches || touches.length < 2) {
            return;
        }
        const distance = getPinchDistance(touches);
        if (!(distance > 0)) {
            return;
        }
        preventTouchDefault(event);
        if (pinchHandled) {
            return;
        }
        const args = getArgs();
        const current = args?.payload?.dateRange ? null : args?.payload?.horizonMode || '2y';
        const nextHorizon = pinchHorizon(current, distance / pinchStartDistance);
        if (!nextHorizon) {
            return;
        }
        pinchHandled = true;
        if (current === nextHorizon) {
            return;
        }
        if (typeof args?.onHorizonChange === 'function') {
            args.onHorizonChange(nextHorizon);
            lastPayloadKey = buildPayloadKey(getArgs(), canvas.getBoundingClientRect());
            redraw(null);
        }
    };

    const onTouchEnd = (event) => {
        if (pinchStartDistance === null) {
            return;
        }
        preventTouchDefault(event);
        if ((event.touches || []).length < 2) {
            pinchStartDistance = null;
            pinchHandled = false;
        }
    };

    const onTouchCancel = (event) => {
        if (pinchStartDistance === null) {
            return;
        }
        preventTouchDefault(event);
        pinchStartDistance = null;
        pinchHandled = false;
    };

    const onLabelsChanged = () => {
        redraw(activeHit);
    };

    const refreshHit = () => {
        if (activeHit) {
            onPointerMove({ clientX: activeHit.x + canvas.getBoundingClientRect().left });
        }
    };
    canvas.addEventListener('decisionDataChanged', refreshHit);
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
            if (activeHit && isMobileLayout()) {
                onPointerLeave();
                return;
            }
            redraw(activeHit);
        });
        resizeObserver.observe(canvas);
    }

    const detach = () => {
        if (rafId !== null && typeof cancelAnimationFrame === 'function') {
            cancelAnimationFrame(rafId);
            rafId = null;
        }
        pinchStartDistance = null;
        pinchHandled = false;
        canvas.removeEventListener('decisionDataChanged', refreshHit);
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
