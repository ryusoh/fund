/* global getComputedStyle */
import {
    DEFAULT_RISK_FREE_RATE,
    buildBoardSnapshot,
    buildDecisionSnapshot,
    computeMetrics,
    evaluateTickerDecision,
    getEffectivePrice,
    getEffectiveVolatility,
} from './decision.js';
import { watchQuotes } from './decisionRefresh.js';
import { fetchPaperTiming, timingCue } from './decisionTiming.js';
import {
    attachDecisionChartInteractions,
    decisionRangeSummary,
    renderDecisionChart,
    technicalSummary,
} from './decisionChart.js';
import { fetchBenchmarkQuotes as fetchMarketQuotes } from '../../services/dataService.js';
import { fetchRealTimeData } from '../../transactions/realtimeData.js';
import { isLocalhost } from '../../utils/host.js';
import { readRateSnapshot, rateComparison } from '../../utils/valuationRates.js';
import { logger } from '../../utils/logger.js';
import {
    convertValueToCurrency,
    formatCurrency as formatInSelectedCurrency,
    formatCurrencyCompact as formatCompactInSelectedCurrency,
} from '../../transactions/utils.js';
import { selectMobileHorizon } from '../../transactions/chart/mobileTimeline.js';
import { getSelectedCurrency, whenTransactionDataReady } from '../../transactions/state.js';

let paneRoot = null;
let decisionBoardEl = null;
let decisionChartCanvas = null;
let decisionChartWrap = null;
let decisionChartLegend = null;
let decisionChartNote = null;
let detachChartInteractions = null;
let paperExpiryTimer = null;
let stopQuotes = null;
let lastQuoteCheck = 0;

const state = {
    configs: [],
    paper: null,
    activeSymbol: 'PORT',
    activeSection: 'board',
    horizonMode: '2y',
    dateRange: null,
    eventFlags: null,
    riskPolicy: null,
    portfolioTotalValue: 0,
    lastNowMs: null,
    nextDeadline: 0,
};

const DATA_CACHE_BUST = Date.now().toString();
const LATEST_FX_DATE = '9999-12-31';

const ANALYSIS_SECTIONS = ['board', 'ticker'];

const PANE_MARKUP = `
    <div class="analysis-stage" tabindex="0">
        <div class="output-grid">
            <section data-analysis-section="board" class="decision-board-section">
                <div
                    class="decision-board"
                    id="decisionBoard"
                    role="table"
                    aria-label="Portfolio decision board"
                ></div>
            </section>
            <section
                data-analysis-section="ticker"
                class="decision-ticker-section is-hidden"
            >
                <div class="decision-chart-wrap" id="decisionChartWrap">
                    <canvas
                        id="decisionChartCanvas"
                        class="pane-canvas"
                        role="img"
                        aria-label="Price history, weekly technicals and forward valuation"
                    ></canvas>
                </div>
                <div
                    class="decision-chart-legend sr-only"
                    id="decisionChartLegend"
                    aria-label="Decision chart legend"
                ></div>
                <div
                    class="decision-note is-hidden"
                    id="decisionChartNote"
                    role="note"
                    aria-label="Ticker decision summary"
                ></div>
            </section>
        </div>
    </div>
`;

const PANE_CHART_COLORS = {
    grid: 'rgba(255, 255, 255, 0.08)',
    divider: 'rgba(255, 255, 255, 0.25)',
    frameBorder: 'rgba(128, 128, 128, 0.5)',
    line: '#c9d1d9',
    current: '#ffffff',
    muted: '#8b949e',
    gold: '#f0b90b',
    green: '#34a853',
    greenDeep: '#81c995',
    greenFill: 'rgba(29, 92, 46, 0.36)',
    greenDeepFill: 'rgba(29, 92, 46, 0.50)',
    fairFill: 'rgba(13, 18, 30, 0.26)',
    goldFill: 'rgba(132, 102, 6, 0.34)',
    redFill: 'rgba(129, 37, 29, 0.46)',
    scenarioFill: 'rgba(13, 59, 102, 0.40)',
    red: '#ea4335',
    blue: '#64b5f6',
};

const TOKEN_PROPERTIES = {
    line: '--text-color',
    muted: '--muted-text',
    gold: '--primary-color',
    green: '--green-color',
    red: '--red-color',
    blue: '--blue-color',
};

function darkenHexToRgba(hex, factor, alpha) {
    if (typeof hex !== 'string') {
        return null;
    }
    const hexMatch = hex.trim().match(/^#([0-9a-f]{6})$/i);
    if (!hexMatch) {
        return null;
    }
    const clampByte = (val) => Math.min(255, Math.max(0, Math.round(val)));
    const r = clampByte(parseInt(hexMatch[1].slice(0, 2), 16) * factor);
    const g = clampByte(parseInt(hexMatch[1].slice(2, 4), 16) * factor);
    const b = clampByte(parseInt(hexMatch[1].slice(4, 6), 16) * factor);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function syncPaneChartColors() {
    if (!paneRoot || typeof getComputedStyle !== 'function') {
        return;
    }
    const computed = getComputedStyle(paneRoot);
    Object.entries(TOKEN_PROPERTIES).forEach(([key, prop]) => {
        const value = computed.getPropertyValue(prop).trim();
        if (value) {
            PANE_CHART_COLORS[key] = value;
        }
    });
    const fillSpecs = [
        ['greenFill', PANE_CHART_COLORS.green, 0.55, 0.36],
        ['greenDeepFill', PANE_CHART_COLORS.green, 0.55, 0.5],
        ['goldFill', PANE_CHART_COLORS.gold, 0.55, 0.34],
        ['redFill', PANE_CHART_COLORS.red, 0.55, 0.46],
    ];
    for (let i = 0; i < fillSpecs.length; i++) {
        const [key, hex, factor, alpha] = fillSpecs[i];
        const rgba = darkenHexToRgba(hex, factor, alpha);
        if (rgba) {
            PANE_CHART_COLORS[key] = rgba;
        }
    }
}

export async function fetchJson(path) {
    const url = new URL(path, window.location.href);
    url.searchParams.set('v', DATA_CACHE_BUST);
    const response = await fetch(url.toString(), { cache: 'no-store' });
    if (!response.ok) {
        throw new Error(`Failed to load ${path}`);
    }
    return response.json();
}

function formatCompactCurrency(value) {
    if (!Number.isFinite(value)) {
        return 'n/a';
    }
    return formatCompactInSelectedCurrency(
        convertValueToCurrency(value, LATEST_FX_DATE, getSelectedCurrency())
    );
}

function formatSnapshotPrice(usdValue) {
    if (!Number.isFinite(usdValue)) {
        return 'n/a';
    }
    const converted = convertValueToCurrency(usdValue, LATEST_FX_DATE, getSelectedCurrency());
    if (Math.abs(converted) >= 100) {
        return formatCompactInSelectedCurrency(Math.round(converted));
    }
    return formatInSelectedCurrency(converted);
}

function formatSignedPercent(value, decimals = 1) {
    if (!Number.isFinite(value)) {
        return 'n/a';
    }
    const pct = value * 100;
    const sign = pct >= 0 ? '+' : '';
    return `${sign}${pct.toFixed(decimals)}%`;
}

function formatPlainPercent(value, decimals = 1) {
    if (!Number.isFinite(value)) {
        return 'n/a';
    }
    return `${(value * 100).toFixed(decimals)}%`;
}

function toFiniteNumber(value) {
    if (value === null || value === undefined || value === '' || typeof value === 'boolean') {
        return null;
    }
    const num = Number(value);
    return Number.isFinite(num) ? num : null;
}

function normalizeMarketConfig(market) {
    const norm = market ? { ...market } : {};
    Object.keys(norm).forEach((key) => {
        const num = toFiniteNumber(norm[key]);
        if (num !== null) {
            norm[key] = num;
        }
    });
    return norm;
}

function normalizeRiskConfig(risk) {
    const norm = risk ? { ...risk } : {};
    const vol = toFiniteNumber(norm.volatility);
    norm.volatility = vol !== null ? vol : null;
    return norm;
}

function normalizeBenchmark(benchmark) {
    if (benchmark && typeof benchmark === 'object') {
        return {
            type: benchmark.type || 'annualReturn',
            name: benchmark.name || 'Benchmark',
            value: toFiniteNumber(benchmark.value) ?? 0.065,
        };
    }
    return {
        type: 'annualReturn',
        name: 'Benchmark',
        value: toFiniteNumber(benchmark) ?? 0.065,
    };
}

function normalizeModelConfig(model) {
    const norm = model ? { ...model } : {};
    norm.version = norm.version || '1.0.0';
    const prefs = norm.preferences ? { ...norm.preferences } : {};
    prefs.horizon = toFiniteNumber(prefs.horizon) ?? 5;
    prefs.kellyScale = toFiniteNumber(prefs.kellyScale) ?? 0.5;
    prefs.targetCagr = toFiniteNumber(prefs.targetCagr) ?? 0.12;
    prefs.riskFreeRate = toFiniteNumber(prefs.riskFreeRate) ?? DEFAULT_RISK_FREE_RATE;
    if (prefs.dilutionRate !== undefined && prefs.dilutionRate !== null) {
        prefs.dilutionRate = toFiniteNumber(prefs.dilutionRate);
    }
    if (prefs.cashHaircut !== undefined && prefs.cashHaircut !== null) {
        prefs.cashHaircut = toFiniteNumber(prefs.cashHaircut);
    }
    prefs.benchmark = normalizeBenchmark(prefs.benchmark);
    const overrides = prefs.overrides ? { ...prefs.overrides } : {};
    ['price', 'eps', 'volatility'].forEach((key) => {
        const num = toFiniteNumber(overrides[key]);
        if (num !== null) {
            overrides[key] = num;
        } else {
            delete overrides[key];
        }
    });
    prefs.overrides = overrides;
    norm.preferences = prefs;
    return norm;
}

function normalizeConfig(raw, holdingDetails = {}) {
    const shares = toFiniteNumber(holdingDetails.shares ?? raw.position?.shares ?? raw.shares);
    const position = raw.position ? { ...raw.position } : {};
    if (shares !== null) {
        position.shares = shares;
    }
    position.constraints = position.constraints || { minWeight: 0, maxWeight: 0.3 };

    const config = {
        ...raw,
        symbol: raw.symbol || holdingDetails.symbol || '',
        name: raw.name || raw.symbol || '',
        meta: raw.meta ? { ...raw.meta } : {},
        market: normalizeMarketConfig(raw.market),
        risk: normalizeRiskConfig(raw.risk),
        model: normalizeModelConfig(raw.model),
        position,
        scenarios: Array.isArray(raw.scenarios) ? raw.scenarios.map((s) => ({ ...s })) : [],
    };
    const price = getEffectivePrice(config);
    config.marketValue = (Number(position.shares) || 0) * price;
    config.weight = 0;
    return config;
}

function unavailableHistory(symbol) {
    return {
        symbol,
        prices: [],
        eps: [],
        priceBasis: 'unavailable',
        priceBasisVerified: false,
        epsPointInTimeCertified: false,
    };
}

// Portfolio prices can be static fallbacks and the portfolio date is a session label.
// Only the worker's /quotes response pairs a live price with its own observation time.
function priceObservations(config, realTimeData, live) {
    if (!config.refresh) {
        return {
            marketUpdatedAt: config.market.marketDataUpdatedAt || null,
            rtPrice: toFiniteNumber(realTimeData?.prices?.[config.symbol]),
            asOf: realTimeData?.date,
        };
    }
    const marketUpdatedAt = config.refresh.lastSuccess?.quote;
    const ms = live?.marketTime * 1000;
    const eligible = Date.parse(marketUpdatedAt) < ms && ms <= Date.now();
    return {
        marketUpdatedAt,
        rtPrice: eligible ? toFiniteNumber(live.price) : null,
        asOf: eligible ? new Date(ms).toISOString() : null,
    };
}

function resolvePriceSourceAndApplyLive(config, realTimeData, live) {
    const prefs = config.model.preferences || {};
    const overrides = prefs.overrides || {};
    const hasPriceOverride = toFiniteNumber(overrides.price) !== null;
    const { marketUpdatedAt, rtPrice, asOf } = priceObservations(config, realTimeData, live);

    if (hasPriceOverride) {
        config.priceSource = 'override';
        config.priceAsOf = overrides.priceAsOf || config.meta.asOf || null;
        return;
    }

    if (rtPrice !== null && rtPrice > 0) {
        config.market.price = rtPrice;
        const host =
            typeof window !== 'undefined' && window.location ? window.location.hostname || '' : '';
        const local = typeof window === 'undefined' || isLocalhost(host);
        config.priceSource = local ? 'static_fund_data' : 'realtime_feed';
        config.priceAsOf = asOf || marketUpdatedAt;
        return;
    }

    config.priceSource = 'config_snapshot';
    config.priceAsOf = marketUpdatedAt || config.meta.asOf || null;
}

function buildCompositionWeightMap(realTimeData) {
    const map = new Map();
    const list = Array.isArray(realTimeData?.composition) ? realTimeData.composition : [];
    for (let i = 0; i < list.length; i++) {
        const item = list[i];
        const sym = item?.ticker ? String(item.ticker).toUpperCase() : '';
        const pct = toFiniteNumber(item?.percent);
        if (sym && pct !== null) {
            map.set(sym, pct / 100);
        }
    }
    return map;
}

function resolveNormalizedWeight(cfg, realTimeData, compWeightMap, fallbackTotalValue) {
    if (compWeightMap.has(cfg.symbol)) {
        return compWeightMap.get(cfg.symbol);
    }
    const balance = toFiniteNumber(realTimeData?.balance);
    const usdWeight = toFiniteNumber(realTimeData?.tickerWeights?.[cfg.symbol]);
    if (balance !== null && balance > 0 && usdWeight !== null) {
        return usdWeight / balance;
    }
    return fallbackTotalValue > 0 ? cfg.marketValue / fallbackTotalValue : 0;
}

function groupFlagsBySymbol(eventFlags) {
    const map = new Map();
    const flags = Array.isArray(eventFlags?.flags) ? eventFlags.flags : [];
    for (let i = 0; i < flags.length; i++) {
        const flag = flags[i];
        const sym = flag?.ticker ? String(flag.ticker).toUpperCase() : '';
        if (!sym) {
            continue;
        }
        if (!map.has(sym)) {
            map.set(sym, []);
        }
        map.get(sym).push(flag);
    }
    return map;
}

function setPaperPlan(plan) {
    state.paper = plan;
    clearTimeout(paperExpiryTimer);
    const remaining = Date.parse(plan?.expires) - Date.now();
    if (!(remaining > 0)) {
        return;
    }
    paperExpiryTimer = setTimeout(() => {
        state.paper = null;
        if (state.activeSection === 'ticker') {
            const current = getActiveAnalysisConfig();
            if (current && !current.decision?.gate1Broken) {
                renderTickerDecision(current);
            }
        }
    }, remaining);
}

/**
 * @returns {Promise<void>}
 */
async function buildConfigs() {
    const paper = fetchPaperTiming();
    /** @type {[import('@js/types/data-contracts').AnalysisIndexPayload, import('@js/types/data-contracts').HoldingsDetailsPayload, import('@js/types/data-contracts').EventFlagsPayload | null, import('@js/types/data-contracts').RiskPolicyPayload | null, any]} */
    const [analysisIndex, holdingsData, eventFlags, riskPolicy, realTimeData] = await Promise.all([
        fetchJson('../data/analysis/index.json'),
        fetchJson('../data/holdings_details.json'),
        fetchJson('../data/analysis/event_flags.json').catch(() => null),
        fetchJson('../data/analysis/risk_policy.json').catch(() => null),
        fetchRealTimeData().catch(() => null),
    ]);

    const entries = Array.isArray(analysisIndex?.tickers) ? analysisIndex.tickers : [];
    const liveQuotes = fetchMarketQuotes(entries.map((entry) => entry.symbol)).catch(() => null);
    const loaded = await Promise.all(
        entries.map(async (entry) => {
            try {
                const histPath =
                    entry.historyPath || `../data/analysis/${entry.symbol}.history.json`;
                const [raw, history, forecast] = await Promise.all([
                    fetchJson(entry.path),
                    fetchJson(histPath).catch(() => unavailableHistory(entry.symbol)),
                    entry.symbol === 'MRVL'
                        ? fetchJson('../data/analysis/events/MRVL.json').catch(() => null)
                        : undefined,
                ]);
                const config = normalizeConfig(
                    { ...raw, symbol: raw.symbol || entry.symbol, name: raw.name || entry.name },
                    holdingsData[entry.symbol] || {}
                );
                config.symbol = String(entry.symbol).toUpperCase();
                config.name = raw.name || entry.name || config.symbol;
                config.history = history;
                if (forecast !== undefined) {
                    config.eventForecast = forecast;
                }
                resolvePriceSourceAndApplyLive(
                    config,
                    realTimeData,
                    (await liveQuotes)?.[config.symbol]
                );
                config.marketValue =
                    (Number(config.position?.shares) || 0) * getEffectivePrice(config);
                return config;
            } catch (error) {
                logger.warn('Analysis lab load failed:', error);
                return null;
            }
        })
    );

    lastQuoteCheck = Date.now();
    const validConfigs = loaded.filter(Boolean);
    const fallbackTotalValue = validConfigs.reduce((sum, cfg) => sum + cfg.marketValue, 0);
    const rtBalance = toFiniteNumber(realTimeData?.balance);
    state.portfolioTotalValue =
        rtBalance !== null && rtBalance > 0 ? rtBalance : fallbackTotalValue;

    const compWeightMap = buildCompositionWeightMap(realTimeData);
    validConfigs.forEach((cfg) => {
        cfg.weight = resolveNormalizedWeight(cfg, realTimeData, compWeightMap, fallbackTotalValue);
    });
    setPaperPlan(await paper);
    state.configs = validConfigs;
    state.eventFlags = eventFlags;
    state.riskPolicy = riskPolicy;
    state.nextDeadline = 0;
    revalidateDecisions();
}

// Reprice the loaded universe together when an input expires, including after a suspended tab resumes.
function revalidateDecisions() {
    const nowMs = Date.now();
    if (state.lastNowMs <= nowMs && nowMs < state.nextDeadline) {
        return;
    }
    const flags = groupFlagsBySymbol(state.eventFlags);
    state.lastNowMs = nowMs;
    state.nextDeadline = Infinity;
    for (const cfg of state.configs) {
        cfg.metrics = computeMetrics(cfg);
        cfg.decision = evaluateTickerDecision(cfg, cfg.metrics, {
            currentWeight: cfg.weight,
            eventFlags: flags.get(cfg.symbol) || [],
            flagsGeneratedAt: state.eventFlags?.generatedAt || null,
            nowMs,
        });
        if (cfg.refresh) {
            const { observedAt, sizingUntil, valuationUntil } = cfg.refresh;
            for (const stamp of [observedAt, sizingUntil, valuationUntil]) {
                const deadline = Date.parse(stamp);
                if (deadline > nowMs) {
                    state.nextDeadline = Math.min(state.nextDeadline, deadline);
                }
            }
        }
    }
}

function showRateComparison(config) {
    return (
        config.derived?.rateSensitivity &&
        !config.decision.gate1Broken &&
        !config.metrics?.eventHold &&
        (!config.refresh || Number.isFinite(config.metrics?.scaledKelly))
    );
}

function buildPaneDom(rootEl) {
    const wrapper = document.createElement('div');
    wrapper.className = 'lab-container';
    // Static markup only — no interpolated data.
    // eslint-disable-next-line no-restricted-syntax -- static module-constant HTML template
    wrapper.innerHTML = PANE_MARKUP;
    rootEl.appendChild(wrapper);
}

function resolvePaneElements(rootEl) {
    paneRoot = rootEl;
    syncPaneChartColors();
    decisionBoardEl = rootEl.querySelector('#decisionBoard');
    decisionChartCanvas = rootEl.querySelector('#decisionChartCanvas');
    decisionChartWrap = rootEl.querySelector('#decisionChartWrap');
    decisionChartLegend = rootEl.querySelector('#decisionChartLegend');
    decisionChartNote = rootEl.querySelector('#decisionChartNote');
}

function makeEl(tag, className, textContent = null) {
    const el = document.createElement(tag);
    if (className) {
        el.className = className;
    }
    if (textContent !== null && textContent !== undefined) {
        el.textContent = textContent;
    }
    return el;
}

function createValuationSpark(decision, price) {
    const wrap = makeEl('div', 'val-spark');
    const bands = decision?.bands;
    const triggerPct = decision?.triggerDistancePct;
    const trigLabel = Number.isFinite(triggerPct) ? formatSignedPercent(triggerPct) : 'n/a';

    if (!bands || !(price > 0) || decision.gate1Broken) {
        const naEl = makeEl('span', 'val-spark-na', 'n/a');
        naEl.title = 'Valuation bands suppressed';
        wrap.appendChild(naEl);
        return wrap;
    }

    const lo = bands.strongBuy * 0.85;
    const hi = bands.sell * 1.15;
    const span = Math.log(hi) - Math.log(lo);
    const pos = span > 0 ? Math.min(1, Math.max(0, (Math.log(price) - Math.log(lo)) / span)) : 0.5;
    const track = makeEl('span', 'val-spark-track');
    const dot = makeEl('span', `val-spark-dot tone-${decision.verdictTone || 'muted'}`);
    dot.style.left = `${(pos * 100).toFixed(1)}%`;
    track.appendChild(dot);

    wrap.append(track, makeEl('span', 'val-spark-pct', trigLabel));
    return wrap;
}

function createMiniSizingBullet(decision) {
    const wrap = makeEl('div', 'mini-bullet');
    if (decision.kellyUnavailable) {
        wrap.appendChild(makeEl('span', 'mini-bullet-na', 'Kelly n/a'));
        return wrap;
    }
    const wMax = Number.isFinite(decision.maxWeight) ? decision.maxWeight : 0.3;
    const wCurr = decision.currentWeight || 0;
    const wRec = decision.targetWeight ?? 0;
    const scaleMax = Math.max(wMax * 1.25, wCurr * 1.15, 0.1);

    const track = makeEl('span', 'mini-bullet-track');
    const fill = makeEl('span', `mini-bullet-fill tone-${decision.verdictTone || 'muted'}`);
    fill.style.width = `${Math.min(100, (wCurr / scaleMax) * 100).toFixed(1)}%`;
    const tick = makeEl('span', 'mini-bullet-tick');
    tick.style.left = `${Math.min(100, (wRec / scaleMax) * 100).toFixed(1)}%`;
    track.append(fill, tick);

    const text = `${formatPlainPercent(wCurr, 0)}→${formatPlainPercent(wRec, 0)}`;
    wrap.append(track, makeEl('span', 'mini-bullet-text', text));
    return wrap;
}

const BOARD_VERDICT_LABELS = {
    HOLD_AT_CAP: 'HOLD',
    HOLD_AT_TARGET: 'HOLD',
    HOLD: 'HOLD',
    HOLD_RICH: 'HOLD',
    HOLD_DATA: 'HOLD',
    WATCH: 'WATCH',
    WATCH_DATA: 'WATCH',
    PASS: 'PASS',
    SELL_TRIM: 'SELL',
    AVOID: 'AVOID',
    AVOID_BROKEN: 'AVOID',
    EXIT_BROKEN: 'EXIT',
};

function formatBoardVerdict(decision) {
    const code = decision?.verdictCode;
    if (code && BOARD_VERDICT_LABELS[code]) {
        return BOARD_VERDICT_LABELS[code];
    }
    if (code === 'TRIM_RICH') {
        const wRich = decision.richTargetWeight ?? decision.targetWeight;
        const delta = Number.isFinite(wRich) ? wRich - (decision.currentWeight || 0) : null;
        return Number.isFinite(delta) ? formatSignedPercent(delta) : 'TRIM';
    }
    if (
        code === 'STRONG_BUY_INITIATE' ||
        code === 'BUY_INITIATE' ||
        code === 'STRONG_BUY_ADD' ||
        code === 'ADD' ||
        code === 'TRIM_TO_CAP' ||
        code === 'TRIM_OVER_KELLY'
    ) {
        if (Number.isFinite(decision.weightDelta)) {
            return formatSignedPercent(decision.weightDelta);
        }
    }
    return decision?.verdictDisplay || decision?.verdictLabel || 'HOLD';
}

function renderDecisionBoard() {
    revalidateDecisions();
    const board = buildBoardSnapshot(
        state.configs.map((cfg) => ({ symbol: cfg.symbol, config: cfg, decision: cfg.decision })),
        {
            flagsGeneratedAt: state.eventFlags?.generatedAt || null,
            nowMs: state.lastNowMs,
            riskPolicy: state.riskPolicy,
        }
    );
    if (!decisionBoardEl) {
        return board;
    }

    decisionBoardEl.replaceChildren();
    const header = makeEl('div', 'board-row board-header');
    header.setAttribute('role', 'row');
    ['TICKER', 'VERDICT', 'VALUATION', 'MEAN', 'SIZING', 'PROBS / FLAGS'].forEach((title) => {
        const cell = makeEl('span', 'board-cell', title);
        cell.setAttribute('role', 'columnheader');
        header.appendChild(cell);
    });
    decisionBoardEl.appendChild(header);

    board.rows.forEach(({ symbol, config, decision }) => {
        const rowEl = makeEl('div', 'board-row');
        rowEl.setAttribute('role', 'row');

        const symCell = makeEl('span', 'board-cell board-ticker', symbol);
        const verdictCell = makeEl(
            'span',
            `board-cell board-verdict tone-${decision.verdictTone}`,
            formatBoardVerdict(decision)
        );
        if (decision.verdictDisplay) {
            verdictCell.title = decision.verdictDisplay;
        }
        const sparkCell = makeEl('span', 'board-cell board-val-cell');
        if (showRateComparison(config)) {
            sparkCell.title = rateComparison(readRateSnapshot(config.derived));
        }
        sparkCell.appendChild(createValuationSpark(decision, config.metrics?.price));
        const meanCell = makeEl(
            'span',
            'board-cell board-mean',
            formatPlainPercent(config.metrics?.expectedCagr)
        );
        const sizeCell = makeEl('span', 'board-cell board-size-cell');
        if (config.metrics?.eventHold) {
            sizeCell.appendChild(makeEl('span', 'mini-bullet-na', 'Research hold'));
            sizeCell.title = config.metrics.eventHold;
        } else {
            sizeCell.appendChild(createMiniSizingBullet(decision));
        }

        const probsCell = makeEl('span', 'board-cell board-probs');
        const confText = decision.confidencePct !== null ? ` · c${decision.confidencePct}%` : '';
        probsCell.appendChild(makeEl('span', null, `${decision.scenarioSplit}${confText}`));
        if (decision.hasTickerFlag) {
            probsCell.appendChild(makeEl('span', 'flag-badge', ' ⚑'));
        }

        [symCell, verdictCell, sparkCell, meanCell, sizeCell, probsCell].forEach((c) => {
            c.setAttribute('role', 'cell');
            rowEl.appendChild(c);
        });
        decisionBoardEl.appendChild(rowEl);
    });

    return board;
}

function currentChartPayload() {
    revalidateDecisions();
    const config = state.configs.find((c) => c.symbol === state.activeSymbol);
    if (!config) {
        return null;
    }
    return {
        config,
        history: config.history || unavailableHistory(config.symbol),
        decision: config.decision,
        metrics: config.metrics,
        paper: state.paper,
        horizonMode: state.horizonMode,
        dateRange: state.dateRange,
    };
}

function renderDecisionNote(noteEl, snapshot, fallbackSymbol) {
    const text = String(snapshot?.text || '').trim();
    const [headline, ...rest] = text.split('\n');
    noteEl.replaceChildren(
        makeEl('div', 'decision-note-headline', headline || `${fallbackSymbol} THESIS BROKEN`),
        makeEl('div', 'decision-note-body', rest.join('\n'))
    );
}

function renderDecisionLegend(legendEl, colors) {
    if (!legendEl) {
        return;
    }
    const items = [
        { label: 'Current', color: colors.current || '#ffffff' },
        { label: 'Sell', color: colors.red || '#ea4335' },
        { label: 'Rich', color: colors.gold || '#f0b90b' },
        { label: 'Buy', color: colors.green || '#34a853' },
        { label: 'Deep', color: colors.greenDeep || '#81c995' },
    ];
    legendEl.replaceChildren(
        ...items.map(({ label, color }) => {
            const item = makeEl('div', 'legend-item');
            const swatch = makeEl('span', 'legend-swatch');
            swatch.style.background = 'none';
            swatch.style.backgroundColor = color;
            item.append(swatch, makeEl('span', null, label));
            return item;
        })
    );
}

function renderTickerDecision(config, snapshot) {
    revalidateDecisions();
    if (!config) {
        return;
    }
    // A broken thesis has no forward valuation to draw; the pane shows the same
    // summary text the terminal prints instead of an empty corridor chart.
    const thesisBroken = Boolean(config.decision?.gate1Broken);
    if (decisionChartWrap) {
        decisionChartWrap.classList.toggle('is-hidden', thesisBroken);
    }
    if (decisionChartLegend) {
        if (!thesisBroken) {
            renderDecisionLegend(decisionChartLegend, PANE_CHART_COLORS);
        }
        decisionChartLegend.classList.toggle('is-hidden', thesisBroken);
    }
    if (decisionChartNote) {
        if (thesisBroken) {
            renderDecisionNote(decisionChartNote, snapshot, config.symbol);
        }
        decisionChartNote.classList.toggle('is-hidden', !thesisBroken);
    }
    if (thesisBroken || !decisionChartCanvas) {
        return;
    }
    const geometry = renderDecisionChart(
        decisionChartCanvas,
        {
            config,
            history: config.history || unavailableHistory(config.symbol),
            decision: config.decision,
            metrics: config.metrics,
            paper: state.paper,
            horizonMode: state.horizonMode,
            dateRange: state.dateRange,
        },
        PANE_CHART_COLORS
    );
    if (state.dateRange && snapshot) {
        snapshot.text = decisionRangeSummary(geometry);
    }
    if (!detachChartInteractions) {
        detachChartInteractions = attachDecisionChartInteractions(decisionChartCanvas, () => ({
            payload: currentChartPayload(),
            colors: PANE_CHART_COLORS,
            onHorizonChange: (horizonMode) => {
                state.horizonMode = horizonMode;
                state.dateRange = null;
                selectMobileHorizon(horizonMode);
            },
        }));
    }
}

function toggleSectionVisibility(target) {
    const resolved = ANALYSIS_SECTIONS.includes(target) ? target : 'board';
    state.activeSection = resolved;
    if (!paneRoot) {
        return;
    }
    paneRoot.querySelectorAll('[data-analysis-section]').forEach((section) => {
        section.classList.toggle('is-hidden', section.dataset.analysisSection !== resolved);
    });
}

export function checkPaneViewportFit() {
    if (!paneRoot) {
        return null;
    }
    const stage = paneRoot.querySelector('.analysis-stage');
    if (!stage) {
        return null;
    }
    const client = stage.clientHeight;
    const scroll = stage.scrollHeight;
    if (client === 0 || scroll === 0) {
        return null;
    }
    const overflow = scroll - client;
    if (overflow > 1) {
        logger.warn(
            `Analysis pane layout: '${state.activeSection}' section is ${overflow}px ` +
                `taller than the stage viewport (${scroll}px > ${client}px).`
        );
        return { section: state.activeSection, overflow };
    }
    return { section: state.activeSection, overflow: 0 };
}

export function showDecisionBoard() {
    stopQuotes?.();
    state.activeSymbol = 'PORT';
    toggleSectionVisibility('board');
    const board = renderDecisionBoard();
    checkPaneViewportFit();
    return board;
}

function buildConfigSnapshot(config) {
    revalidateDecisions();
    const delta = config.decision?.weightDelta;
    const deltaUsd =
        !config.decision?.kellyUnavailable &&
        state.portfolioTotalValue > 0 &&
        Number.isFinite(delta)
            ? delta * state.portfolioTotalValue
            : null;
    const deltaUsdFormatted =
        deltaUsd !== null
            ? `${deltaUsd >= 0 ? '+' : '-'}${formatCompactCurrency(Math.abs(deltaUsd))}`
            : null;
    const snapshot = buildDecisionSnapshot(config, config.decision, config.metrics, {
        deltaUsdFormatted,
        formatPrice: formatSnapshotPrice,
    });
    const technical = technicalSummary(config);
    if (technical) {
        snapshot.text += '\n' + technical;
    }
    const timing =
        config.history?.priceBasisVerified &&
        timingCue(state.paper, config.symbol, config.decision);
    if (timing) {
        snapshot.text += '\n' + timing.description;
    }
    if (showRateComparison(config)) {
        snapshot.text += '\n' + rateComparison(readRateSnapshot(config.derived));
    }
    return snapshot;
}

export function getTickerDecisionSnapshot(symbol) {
    const norm = String(symbol || '')
        .trim()
        .toUpperCase();
    const config = state.configs.find((cfg) => cfg.symbol === norm);
    if (!config) {
        return null;
    }
    return buildConfigSnapshot(config);
}

async function refreshDaily(config) {
    const stamp = Date.now();
    const due = Date.parse(config.history?.daily?.closeAt);
    if ((Number.isFinite(due) && stamp < due + 3600000) || stamp < config.nextHistoryCheck) {
        return null;
    }
    config.nextHistoryCheck = stamp + 15 * 60000;
    const updated = await fetchJson('../data/analysis/' + config.symbol + '.history.json').catch(
        () => null
    );
    const published = Date.parse(updated?.asOf);
    const current = Date.parse(config.history?.asOf);
    if (
        updated?.symbol === config.symbol &&
        updated.priceBasis === 'rawClose' &&
        updated.priceBasisVerified &&
        Array.isArray(updated.daily?.bars) &&
        updated.daily.bars.length > 0 &&
        Date.parse(updated.daily.closeAt) > (Number.isFinite(due) ? due : 0) &&
        (!Number.isFinite(current) || published >= current) &&
        published <= Date.now()
    ) {
        return updated;
    }
    return null;
}

function resumeTickerQuotes(config) {
    stopQuotes?.();
    if (!paneRoot || isLocalhost(window.location.hostname) || config.decision?.gate1Broken) {
        return;
    }
    const symbols = state.configs.map((c) => c.symbol);
    const load = async () => {
        const [quotes, portfolio, history] = await Promise.all([
            fetchMarketQuotes(symbols),
            fetchRealTimeData().catch(() => null),
            refreshDaily(config),
        ]);
        return { quotes, portfolio, history };
    };
    stopQuotes = watchQuotes(
        paneRoot,
        lastQuoteCheck,
        load,
        (result) => {
            if (result?.history) {
                config.history = result.history;
            }
            if (result?.quotes) {
                lastQuoteCheck = Date.now();
                applyQuotes(result.quotes, result.portfolio);
            }
            config.refreshTick = Date.now();
            state.nextDeadline = 0;
            renderTickerDecision(config);
            decisionChartCanvas?.dispatchEvent(new CustomEvent('decisionDataChanged'));
        },
        config
    );
}

// The portfolio endpoint omits unpriced holdings from composition. Do not
// replace a coherent sizing basis with the surviving subset of a partial feed.
function applyPortfolio(portfolio) {
    if (!Number.isFinite(portfolio?.balance) || portfolio.balance <= 0 || !portfolio.holdings) {
        return;
    }
    const weights = buildCompositionWeightMap(portfolio);
    const shares = new Map();
    let total = 0;
    for (const [symbol, holding] of Object.entries(portfolio.holdings)) {
        const quantity = toFiniteNumber(holding?.shares);
        if (quantity === null || quantity < 0) {
            return;
        }
        if (quantity > 0) {
            const weight = weights.get(symbol);
            if (!(weight > 0)) {
                return;
            }
            total += weight;
            shares.set(symbol, quantity);
        }
    }
    if (weights.size !== shares.size || Math.abs(total - 1) > 1e-6) {
        return;
    }
    state.portfolioTotalValue = portfolio.balance;
    for (const cfg of state.configs) {
        cfg.weight = weights.get(cfg.symbol) ?? 0;
        cfg.position.shares = shares.get(cfg.symbol) ?? 0;
    }
}

function applyQuotes(quotes, portfolio) {
    applyPortfolio(portfolio);
    for (const cfg of state.configs) {
        const live = quotes[cfg.symbol];
        const at = live?.marketTime * 1000;
        if (
            cfg.priceSource !== 'override' &&
            Number.isFinite(live?.price) &&
            live.price > 0 &&
            Number.isFinite(at) &&
            at <= Date.now() &&
            at > Date.parse(cfg.priceAsOf)
        ) {
            cfg.market.price = live.price;
            cfg.priceSource = 'realtime_feed';
            cfg.priceAsOf = new Date(at).toISOString();
        }
        cfg.marketValue = (Number(cfg.position?.shares) || 0) * getEffectivePrice(cfg);
    }
}

export function showTickerDecision(symbol, { horizonMode = '2y', dateRange = null } = {}) {
    const norm = String(symbol || '')
        .trim()
        .toUpperCase();
    const config = state.configs.find((cfg) => cfg.symbol === norm);
    if (!config) {
        return null;
    }
    state.activeSymbol = config.symbol;
    state.dateRange = dateRange;
    state.horizonMode = horizonMode === 'full' || horizonMode === '1y' ? horizonMode : '2y';
    toggleSectionVisibility('ticker');
    const snapshot = buildConfigSnapshot(config);
    renderTickerDecision(config, snapshot);
    resumeTickerQuotes(config);
    checkPaneViewportFit();
    return snapshot;
}

export function getAnalysisSymbols() {
    return state.configs.map((cfg) => cfg.symbol);
}

/**
 * Mobile carousel order: held positions first, then watchlist tickers,
 * preserving the analysis index order inside each group. Gate 1 (thesis broken)
 * tickers are left out — they have no forward valuation to chart and their
 * summary is a desktop/terminal surface.
 */
export function getValuationSymbols() {
    const held = [];
    const watchlist = [];
    for (const cfg of state.configs) {
        if (cfg?.decision?.gate1Broken) {
            continue;
        }
        const shares = toFiniteNumber(cfg?.position?.shares);
        (shares !== null && shares > 0 ? held : watchlist).push(cfg.symbol);
    }
    return [...held, ...watchlist];
}

export function getActiveAnalysisConfig() {
    revalidateDecisions();
    if (state.activeSection === 'board') {
        return null;
    }
    return state.configs.find((cfg) => cfg.symbol === state.activeSymbol) || null;
}

export function getActiveAnalysisHorizonMode() {
    return state.horizonMode;
}

export async function initAnalysisPane(rootEl, { autoLoad = true } = {}) {
    stopQuotes?.();
    if (detachChartInteractions) {
        detachChartInteractions();
        detachChartInteractions = null;
    }
    buildPaneDom(rootEl);
    resolvePaneElements(rootEl);
    toggleSectionVisibility('board');
    if (!autoLoad) {
        return;
    }
    try {
        if (decisionBoardEl) {
            decisionBoardEl.replaceChildren(makeEl('div', 'pane-empty', 'Loading analysis data…'));
        }
        await buildConfigs();
        showDecisionBoard();
    } catch (err) {
        logger.error('Analysis init failed:', err);
        if (decisionBoardEl) {
            decisionBoardEl.replaceChildren(
                makeEl('div', 'pane-empty pane-empty--error', `Error: ${err.message}`)
            );
        }
    }
}

if (typeof document !== 'undefined') {
    document.addEventListener('currencyChangedGlobal', async (event) => {
        const detail = /** @type {CustomEvent} */ (event)?.detail;
        if (!paneRoot || !detail?.currency) {
            return;
        }
        await whenTransactionDataReady();
        if (state.activeSection === 'ticker') {
            const config = state.configs.find((cfg) => cfg.symbol === state.activeSymbol);
            if (config) {
                renderTickerDecision(config);
            }
        } else {
            renderDecisionBoard();
        }
    });
}

export const __analysisLabTesting = {
    state,
    normalizeConfig,
    computeMetrics,
    getEffectiveVolatility,
    renderDecisionBoard,
    renderTickerDecision,
    formatBoardVerdict,
    syncPaneChartColors,
    checkPaneViewportFit,
    PANE_CHART_COLORS,
};
