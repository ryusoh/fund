import {
    computeIsoCagrBands,
    computeMetrics,
    computeScenarioOutcome,
    computeResidualVolatility,
    evaluateTickerDecision,
    getLatestJournalEntry,
    buildDecisionSnapshot,
    buildBoardSnapshot,
    solveGh7Kelly,
    solveBrbKelly,
    computeBrbDrawdownBound,
} from '../../../../js/pages/analysis/decision.js';

const SNAPSHOT_NOW_MS = Date.parse('2026-11-20T18:00:00Z');
const FLAGS_GENERATED_AT = '2026-10-23T14:12:37.136441+00:00';
const SNAPSHOT_FLAGS = [
    {
        ticker: 'AEHR',
        kind: 'filing',
        form: '8-K',
        date: '2026-10-20',
    },
    {
        ticker: 'AEHR',
        kind: 'review-date',
        date: '2026-11-03',
    },
];

// Fully self-contained 2026-11-20 snapshot bases so live data/analysis/*.json
// updates never break frozen unit-test assertions.
const SNAPSHOT_BASE_CONFIGS = {
    GOOG: {
        symbol: 'GOOG',
        name: 'Alphabet',
        market: { price: 274.99, eps: 19.15, dividendYield: 0.32 },
        risk: { volatility: 0.33 },
        position: { constraints: { maxWeight: 0.25 } },
        model: {
            preferences: {
                horizon: 10,
                benchmark: { type: 'annualReturn', value: 0.065, name: 'SP500' },
                targetCagr: 0.12,
                kellyScale: 0.5,
                overrides: {},
            },
        },
        belief_state: {
            thesis_intact_probability: 0.85,
            confidence: 0.8,
            probability: 0.5,
        },
        scenarios: [
            { prob: 0.2, growth: { epsCagr: 0.14 }, valuation: { exitPe: 25.0 } },
            { prob: 0.6, growth: { epsCagr: 0.08 }, valuation: { exitPe: 20.0 } },
            { prob: 0.2, growth: { epsCagr: 0.02 }, valuation: { exitPe: 15.0 } },
        ],
        predictions: [
            {
                id: 'goog-cloud-margin-fy25',
                registered_date: '2026-10-01',
                outcome_available_date: '2026-11-01',
                claim: 'Google Cloud reports annual operating margin > 12% in FY2025/2026',
                target_date: '2026-11-15',
                probability: 0.8,
                resolved: true,
                outcome: true,
                resolved_date: '2026-11-17',
            },
        ],
        decision_journal: [{ date: '2026-10-29', action: 'HOLD', review_date: '2026-11-30' }],
    },
    ANET: {
        symbol: 'ANET',
        name: 'Arista Networks',
        market: { price: 170.99, eps: 3.73, dividendYield: 0 },
        risk: { volatility: 0.58 },
        position: { constraints: { maxWeight: 0.25 } },
        model: {
            preferences: {
                horizon: 5,
                benchmark: { type: 'annualReturn', value: 0.065, name: 'SP500' },
                targetCagr: 0.12,
                kellyScale: 0.5,
                overrides: {},
            },
        },
        belief_state: {
            thesis_intact_probability: 0.8,
            confidence: 0.75,
            probability: 0.35,
        },
        scenarios: [
            { prob: 0.35, growth: { epsCagr: 0.28 }, valuation: { exitPe: 38.0 } },
            { prob: 0.5, growth: { epsCagr: 0.18 }, valuation: { exitPe: 28.0 } },
            { prob: 0.15, growth: { epsCagr: 0.08 }, valuation: { exitPe: 20.0 } },
        ],
        predictions: [],
        decision_journal: [{ date: '2026-10-29', action: 'HOLD', review_date: '2026-12-31' }],
    },
    PDD: {
        symbol: 'PDD',
        name: 'PDD Holdings',
        market: { price: 85.56, eps: 9.07, dividendYield: 0 },
        risk: { volatility: 0.35 },
        position: { constraints: { maxWeight: 0.15 } },
        model: {
            preferences: {
                horizon: 5,
                benchmark: { type: 'annualReturn', value: 0.065, name: 'SP500' },
                targetCagr: 0.12,
                kellyScale: 0.5,
                overrides: {},
            },
        },
        belief_state: {
            thesis_intact_probability: 0.55,
            confidence: 0.65,
            probability: 0.5,
        },
        scenarios: [
            { prob: 0.15, growth: { epsCagr: 0.14 }, valuation: { exitPe: 14.0 } },
            { prob: 0.5, growth: { epsCagr: 0.07 }, valuation: { exitPe: 10.5 } },
            { prob: 0.35, growth: { epsCagr: -0.02 }, valuation: { exitPe: 7.0 } },
        ],
        predictions: [],
        decision_journal: [{ date: '2026-10-29', action: 'HOLD', review_date: '2026-12-31' }],
    },
    VT: {
        symbol: 'VT',
        name: 'Vanguard Total World Index Fund',
        market: { price: 144.96, eps: 8.0197, pe: 18.0755, dividendYield: 1.56 },
        risk: { volatility: 0.15 },
        position: { constraints: { maxWeight: 0.3 } },
        model: {
            preferences: {
                horizon: 5,
                benchmark: { type: 'annualReturn', value: 0.05, name: 'SP500' },
                targetCagr: 0.08,
                kellyScale: 0.5,
                overrides: {},
            },
        },
        belief_state: {
            thesis_intact_probability: 0.95,
            confidence: 0.9,
            probability: 0.5,
        },
        scenarios: [
            { prob: 0.2, growth: { epsCagr: 0.08 }, valuation: { exitPe: 25.0 } },
            { prob: 0.6, growth: { epsCagr: 0.05 }, valuation: { exitPe: 20.0 } },
            { prob: 0.2, growth: { epsCagr: 0.02 }, valuation: { exitPe: 15.0 } },
        ],
        predictions: [],
        decision_journal: [{ date: '2026-11-23', action: 'HOLD', review_date: '2026-12-31' }],
    },
    AEHR: {
        symbol: 'AEHR',
        name: 'Aehr Test Systems',
        market: { price: 40.92, eps: -0.23, dividendYield: 0 },
        risk: { volatility: 1.31 },
        position: { constraints: { maxWeight: 0.05 } },
        model: {
            preferences: {
                horizon: 5,
                benchmark: { type: 'annualReturn', value: 0.065, name: 'SP500' },
                targetCagr: 0.12,
                kellyScale: 0.5,
                overrides: { eps: 0.895 },
            },
        },
        belief_state: {
            thesis_intact_probability: 0.6,
            confidence: 0.6,
            probability: 0.5,
        },
        scenarios: [
            { prob: 0.25, growth: { epsCagr: 0.35 }, valuation: { exitPe: 45.0 } },
            { prob: 0.5, growth: { epsCagr: 0.2 }, valuation: { exitPe: 30.0 } },
            { prob: 0.25, growth: { epsCagr: 0.05 }, valuation: { exitPe: 20.0 } },
        ],
        predictions: [],
        decision_journal: [{ date: '2026-10-29', action: 'WATCH', review_date: '2026-11-03' }],
    },
    CBRS: {
        symbol: 'CBRS',
        name: 'Cerebras Systems',
        market: { price: 91.25, eps: -5.17, dividendYield: 0 },
        risk: { volatility: 1.13 },
        position: { constraints: { maxWeight: 0 } },
        model: {
            preferences: {
                horizon: 5,
                benchmark: { type: 'annualReturn', value: 0.065, name: 'SP500' },
                targetCagr: 0.12,
                kellyScale: 0.5,
                overrides: {},
            },
        },
        belief_state: {
            thesis_intact_probability: 0.05,
            confidence: 0.9,
            probability: 0.01,
        },
        scenarios: [
            { prob: 0.25, growth: { epsCagr: 0.52 }, valuation: { exitPe: 40.0 } },
            { prob: 0.4, growth: { epsCagr: 0.27 }, valuation: { exitPe: 30.0 } },
            { prob: 0.35, growth: { epsCagr: -0.1 }, valuation: { exitPe: 18.0 } },
        ],
        predictions: [],
        decision_journal: [{ date: '2026-11-23', action: 'CLOSE_LONG', review_date: '2027-03-31' }],
    },
};

function cloneFixtureConfig(symbol) {
    return JSON.parse(JSON.stringify(SNAPSHOT_BASE_CONFIGS[symbol]));
}

function buildSnapshotConfig(symbol, overrides = {}) {
    const cfg = cloneFixtureConfig(symbol);
    return {
        ...cfg,
        market: {
            ...cfg.market,
            marketDataUpdatedAt: '2026-11-20T16:22:57Z',
            ...(overrides.market || {}),
        },
        risk: {
            ...cfg.risk,
            ...(overrides.risk || {}),
        },
        model: {
            ...cfg.model,
            preferences: {
                ...cfg.model.preferences,
                ...(overrides.preferences || {}),
            },
        },
        belief_state: {
            ...cfg.belief_state,
            ...(overrides.belief_state || {}),
        },
        scenarios: overrides.scenarios || cfg.scenarios,
        decision_journal: overrides.decision_journal || cfg.decision_journal,
    };
}

function makeSnapshotPortfolio() {
    return {
        GOOG: {
            config: buildSnapshotConfig('GOOG', {
                market: { price: 274.99, eps: 19.15, dividendYield: 0.32 },
                risk: { volatility: 0.33 },
                preferences: { horizon: 10, overrides: {} },
                scenarios: [
                    { prob: 0.2, growth: { epsCagr: 0.14 }, valuation: { exitPe: 25.0 } },
                    { prob: 0.6, growth: { epsCagr: 0.08 }, valuation: { exitPe: 20.0 } },
                    { prob: 0.2, growth: { epsCagr: 0.02 }, valuation: { exitPe: 15.0 } },
                ],
                decision_journal: [{ date: '2026-10-29', review_date: '2026-11-30' }],
            }),
            weight: 0.1967,
        },
        ANET: {
            config: buildSnapshotConfig('ANET', {
                market: { price: 170.99, eps: 3.73, dividendYield: 0 },
                risk: { volatility: 0.58 },
                preferences: { horizon: 5, overrides: {} },
                scenarios: [
                    { prob: 0.35, growth: { epsCagr: 0.28 }, valuation: { exitPe: 38.0 } },
                    { prob: 0.5, growth: { epsCagr: 0.18 }, valuation: { exitPe: 28.0 } },
                    { prob: 0.15, growth: { epsCagr: 0.08 }, valuation: { exitPe: 20.0 } },
                ],
            }),
            weight: 0.3136,
        },
        PDD: {
            config: buildSnapshotConfig('PDD', {
                market: { price: 85.56, eps: 9.07, dividendYield: 0 },
                risk: { volatility: 0.35 },
                preferences: { horizon: 5, overrides: {} },
                scenarios: [
                    { prob: 0.15, growth: { epsCagr: 0.14 }, valuation: { exitPe: 14.0 } },
                    { prob: 0.5, growth: { epsCagr: 0.07 }, valuation: { exitPe: 10.5 } },
                    { prob: 0.35, growth: { epsCagr: -0.02 }, valuation: { exitPe: 7.0 } },
                ],
            }),
            weight: 0.2036,
        },
        VT: {
            config: buildSnapshotConfig('VT', {
                market: { price: 144.96, eps: 8.0197, pe: 18.0755, dividendYield: 1.56 },
                risk: { volatility: 0.15 },
                preferences: { horizon: 5, overrides: {} },
                scenarios: [
                    { prob: 0.2, growth: { epsCagr: 0.08 }, valuation: { exitPe: 25.0 } },
                    { prob: 0.6, growth: { epsCagr: 0.05 }, valuation: { exitPe: 20.0 } },
                    { prob: 0.2, growth: { epsCagr: 0.02 }, valuation: { exitPe: 15.0 } },
                ],
            }),
            weight: 0.2861,
        },
        AEHR: {
            config: buildSnapshotConfig('AEHR', {
                market: { price: 40.92, eps: -0.23, dividendYield: 0 },
                risk: { volatility: 1.31 },
                preferences: { horizon: 5, overrides: { eps: 0.895 } },
                scenarios: [
                    { prob: 0.25, growth: { epsCagr: 0.35 }, valuation: { exitPe: 45.0 } },
                    { prob: 0.5, growth: { epsCagr: 0.2 }, valuation: { exitPe: 30.0 } },
                    { prob: 0.25, growth: { epsCagr: 0.05 }, valuation: { exitPe: 20.0 } },
                ],
            }),
            weight: 0,
        },
        CBRS: {
            config: buildSnapshotConfig('CBRS', {
                market: { price: 91.25, eps: -5.17, dividendYield: 0 },
                risk: { volatility: 1.13 },
                preferences: { horizon: 5, overrides: {} },
                scenarios: [
                    { prob: 0.25, growth: { epsCagr: 0.52 }, valuation: { exitPe: 40.0 } },
                    { prob: 0.4, growth: { epsCagr: 0.27 }, valuation: { exitPe: 30.0 } },
                    { prob: 0.35, growth: { epsCagr: -0.1 }, valuation: { exitPe: 18.0 } },
                ],
            }),
            weight: 0,
        },
    };
}

describe('decision engine (WO3)', () => {
    it('reports a scenario floor when no independent shock can match lower total risk', () => {
        const config = buildSnapshotConfig('GOOG', { risk: { volatility: 0.001 } });
        const metrics = computeMetrics(config);
        expect(metrics.scenarioVolatility).toBeGreaterThan(metrics.volatility);
        expect(metrics.residualVolatility).toBe(0);
        const decision = evaluateTickerDecision(config, metrics, {
            nowMs: Date.parse('2026-11-20T20:00:00Z'),
        });
        expect(decision.tickerWarnings).toContain('SCENARIO VOL FLOOR');
    });

    it('evaluates all six snapshot verdicts, directional triggers, and boundary proximity', () => {
        const portfolio = makeSnapshotPortfolio();
        const decisions = {};
        const rows = [];

        Object.entries(portfolio).forEach(([symbol, { config, weight }]) => {
            const metrics = computeMetrics(config);
            const decision = evaluateTickerDecision(
                config,
                metrics,
                /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                    currentWeight: weight,
                    eventFlags: SNAPSHOT_FLAGS,
                    flagsGeneratedAt: FLAGS_GENERATED_AT,
                    nowMs: SNAPSHOT_NOW_MS,
                })
            );
            decisions[symbol] = { config, metrics, decision };
            rows.push({
                symbol,
                decision,
                snapshot: buildDecisionSnapshot(config, decision, metrics),
            });
        });

        // GOOG: ADD (+5.3% to cap), Fair > $306.x (+11.4%), Rev 2026-11-30
        expect(decisions.GOOG.decision.verdictLabel).toBe('ADD');
        expect(decisions.GOOG.decision.zone).toBe('BUY');
        expect(decisions.GOOG.decision.targetWeight).toBeCloseTo(0.25, 4);
        expect(decisions.GOOG.decision.nextTrigger.label).toBe('Fair >');
        expect(decisions.GOOG.decision.nextTrigger.price).toBeCloseTo(306.2, 0);
        expect(decisions.GOOG.decision.nearBoundary).toBe(false);
        expect(decisions.GOOG.decision.reviewDate).toBe('2026-11-30');
        expect(decisions.GOOG.decision.hasTickerFlag).toBe(false);
        expect(decisions.GOOG.decision.flagsStale).toBe(true);

        // ANET: TRIM · OVER KELLY, alone near boundary (<2% from Fair)
        expect(decisions.ANET.decision.verdictLabel).toBe('TRIM · OVER KELLY');
        expect(decisions.ANET.decision.zone).toBe('BUY');
        expect(decisions.ANET.decision.nextTrigger.label).toBe('Fair >');
        expect(decisions.ANET.decision.nearBoundary).toBe(true);
        expect(decisions.ANET.decision.targetWeight).toBeCloseTo(0.115753, 5);

        // PDD: TRIM · OVER KELLY, selects directional Buy < $70.103 despite Fair ~$90.174 being closer
        expect(decisions.PDD.decision.verdictLabel).toBe('TRIM · OVER KELLY');
        expect(decisions.PDD.decision.zone).toBe('FAIR');
        expect(decisions.PDD.decision.nextTrigger.label).toBe('Buy <');
        expect(decisions.PDD.decision.nextTrigger.price).toBeCloseTo(70.103, 2);
        expect(decisions.PDD.decision.nearBoundary).toBe(false);

        // VT: HOLD · AT TARGET (28.6% vs 30.0% within 3.0% deadband)
        expect(decisions.VT.decision.verdictLabel).toBe('HOLD · AT TARGET');
        expect(decisions.VT.decision.zone).toBe('BUY');
        expect(decisions.VT.decision.nearBoundary).toBe(false);

        // AEHR: BUY · INITIATE (not Deep Value) with overdue 2026-11-03 review flag
        expect(decisions.AEHR.decision.verdictLabel).toBe('BUY · INITIATE');
        expect(decisions.AEHR.decision.zone).toBe('BUY');
        expect(decisions.AEHR.decision.targetWeight).toBeCloseTo(0.027063, 5);
        expect(decisions.AEHR.decision.hasTickerFlag).toBe(true);
        expect(decisions.AEHR.decision.activeEventFlags.map((f) => f.kind)).toEqual([
            'review-date',
        ]);

        // CBRS: AVOID · THESIS BROKEN (both non-positive EPS and thesis_intact_probability < 0.15), nextTrigger null
        expect(decisions.CBRS.decision.verdictLabel).toBe('AVOID · THESIS BROKEN');
        expect(decisions.CBRS.decision.gate1Broken).toBe(true);
        expect(decisions.CBRS.decision.gate1Reasons).toContain('thesis-intact-low');

        const cbrsSnap = buildDecisionSnapshot(
            decisions.CBRS.config,
            decisions.CBRS.decision,
            decisions.CBRS.metrics
        );
        expect(cbrsSnap.text).toContain('Gate 1 THESIS BROKEN');
        expect(cbrsSnap.text).toContain('thesis-intact-low');
        expect(decisions.CBRS.decision.nextTrigger).toBeNull();
        expect(decisions.CBRS.decision.bands).toBeNull();

        // Snapshot text uses compact Mean; Board labels residual target cash and global flagsStale
        const googSnap = buildDecisionSnapshot(
            decisions.GOOG.config,
            decisions.GOOG.decision,
            decisions.GOOG.metrics
        );
        expect(googSnap.text).toContain('Mean ');
        expect(googSnap.text).toContain('Scenarios (');
        expect(googSnap.text).toContain('Sizing: ');
        expect(googSnap.text).not.toContain('Expected CAGR');
        expect(googSnap.brierScore).toBeCloseTo(0.04, 4);
        expect(googSnap.resolvedPredictions).toBe(1);
        expect(googSnap.text).toContain('Brier 0.040 (n=1 · low-N)');
        const repeated = {
            ...decisions.GOOG.config.predictions[0],
            independenceGroup: 'same-quarter',
        };
        const grouped = buildDecisionSnapshot(
            { ...decisions.GOOG.config, predictions: Array(6).fill(repeated) },
            decisions.GOOG.decision,
            decisions.GOOG.metrics
        );
        expect(grouped.text).toContain('Brier 0.040 (groups=1 / forecasts=6 · low-N)');

        const noPredSnap = buildDecisionSnapshot(
            { ...decisions.GOOG.config, predictions: [] },
            decisions.GOOG.decision,
            decisions.GOOG.metrics
        );
        expect(noPredSnap.brierScore).toBeNull();
        expect(noPredSnap.resolvedPredictions).toBe(0);
        expect(noPredSnap.text).not.toContain('Brier ');

        const lowNSnap = buildDecisionSnapshot(
            {
                ...decisions.GOOG.config,
                predictions: [
                    {
                        id: 'p1',
                        probability: 0.75,
                        registered_date: '2026-10-01',
                        outcome_available_date: '2026-11-01',
                        resolved_date: '2026-11-02',
                        resolved: true,
                        outcome: false,
                    },
                    {
                        id: 'p2',
                        probability: 0.4,
                        registered_date: '2026-10-01',
                        outcome_available_date: '2026-11-01',
                        resolved_date: '2026-11-02',
                        resolved: true,
                        outcome: false,
                    },
                    {
                        id: 'p3',
                        probability: 0.7,
                        registered_date: '2026-10-01',
                        outcome_available_date: '2026-11-01',
                        resolved_date: '2026-11-02',
                        resolved: true,
                        outcome: true,
                    },
                    { id: 'p4', probability: 0.9, resolved: false, outcome: null },
                ],
            },
            decisions.GOOG.decision,
            decisions.GOOG.metrics
        );
        expect(lowNSnap.brierScore).toBeCloseTo(0.2708, 4);
        expect(lowNSnap.resolvedPredictions).toBe(3);
        expect(lowNSnap.text).toContain('Brier 0.271 (n=3 · low-N)');

        const calibratedSnap = buildDecisionSnapshot(
            {
                ...decisions.GOOG.config,
                predictions: [
                    {
                        id: 'p1',
                        probability: 0.8,
                        registered_date: '2026-10-01',
                        outcome_available_date: '2026-11-01',
                        resolved_date: '2026-11-02',
                        resolved: true,
                        outcome: true,
                    },
                    {
                        id: 'p2',
                        probability: 0.8,
                        registered_date: '2026-10-01',
                        outcome_available_date: '2026-11-01',
                        resolved_date: '2026-11-02',
                        resolved: true,
                        outcome: true,
                    },
                    {
                        id: 'p3',
                        probability: 0.2,
                        registered_date: '2026-10-01',
                        outcome_available_date: '2026-11-01',
                        resolved_date: '2026-11-02',
                        resolved: true,
                        outcome: false,
                    },
                    {
                        id: 'p4',
                        probability: 0.2,
                        registered_date: '2026-10-01',
                        outcome_available_date: '2026-11-01',
                        resolved_date: '2026-11-02',
                        resolved: true,
                        outcome: false,
                    },
                    {
                        id: 'p5',
                        probability: 0.9,
                        registered_date: '2026-10-01',
                        outcome_available_date: '2026-11-01',
                        resolved_date: '2026-11-02',
                        resolved: true,
                        outcome: true,
                    },
                ],
            },
            decisions.GOOG.decision,
            decisions.GOOG.metrics
        );
        expect(calibratedSnap.resolvedPredictions).toBe(5);
        expect(calibratedSnap.text).toContain('Brier 0.034 (n=5)');
        expect(calibratedSnap.text).not.toContain('low-N');

        const noArtSnap = buildDecisionSnapshot(
            {
                ...decisions.GOOG.config,
                decision_journal: [{ date: '2026-12-01', action: 'HOLD' }],
            },
            decisions.GOOG.decision,
            decisions.GOOG.metrics
        );
        expect(noArtSnap.latestArtifactPath).toBeNull();
        expect(noArtSnap.text).not.toContain('Ref: ');

        const plainMarket = { ...decisions.GOOG.config.market };
        delete plainMarket.fcfConversion;
        delete plainMarket.netShareChange3y;
        delete plainMarket.consensusEpsCagr2y;
        delete plainMarket.historicalMultiples;
        const artSnap = buildDecisionSnapshot(
            {
                ...decisions.GOOG.config,
                market: plainMarket,
                decision_journal: [
                    {
                        date: '2026-11-04',
                        action: 'HOLD',
                        artifact_path: 'docs/research/tickers/anet-q3-2026-deep-research.md',
                    },
                    { date: '2026-12-02', action: 'HOLD' },
                ],
            },
            decisions.GOOG.decision,
            decisions.GOOG.metrics
        );
        expect(artSnap.latestArtifactPath).toBe(
            'docs/research/tickers/anet-q3-2026-deep-research.md'
        );
        expect(artSnap.text.split('\n').pop()).toBe(
            'Ref: docs/research/tickers/anet-q3-2026-deep-research.md'
        );
        expect(artSnap.qualitySummary).toBeNull();
        expect(artSnap.text).not.toContain('Quality: ');

        const qualSnap = buildDecisionSnapshot(
            {
                ...decisions.GOOG.config,
                model: {
                    ...decisions.GOOG.config.model,
                    preferences: {
                        ...decisions.GOOG.config.model.preferences,
                        preferredMetric: 'pfcf',
                    },
                },
                market: {
                    ...decisions.GOOG.config.market,
                    fcfConversion: 0.92,
                    netShareChange3y: -0.014,
                    consensusEpsCagr2y: 0.165,
                    historicalMultiples: { peMedian: 24.5, peP25: 20.1, peP75: 28.4 },
                },
                decision_journal: [
                    {
                        date: '2026-12-01',
                        action: 'HOLD',
                        artifact_path: 'docs/research/tickers/goog-test.md',
                    },
                ],
            },
            decisions.GOOG.decision,
            decisions.GOOG.metrics
        );
        expect(qualSnap.qualitySummary).toContain('FCF/NI 92%');
        expect(qualSnap.qualitySummary).toContain('Net Shares -1.4%/yr');
        expect(qualSnap.qualitySummary).toContain('Hist P/E med 24.5x (p25–p75 20.1–28.4x)');
        expect(qualSnap.qualitySummary).toContain('Street Fwd +16.5%');
        expect(qualSnap.qualitySummary).toContain('Metric PFCF');
        expect(qualSnap.text).toContain('Quality: FCF/NI 92%');
        expect(qualSnap.text.split('\n').pop()).toBe('Ref: docs/research/tickers/goog-test.md');

        const board = buildBoardSnapshot(rows, {
            flagsGeneratedAt: FLAGS_GENERATED_AT,
            nowMs: SNAPSHOT_NOW_MS,
        });
        expect(board.flagsStale).toBe(true);
        expect(board.thesisProbUnmigrated).toBe(false);
        expect(board.warnings).toContain('FLAGS STALE');
        expect(board.warnings).not.toContain('THESIS PROB UNMIGRATED');
        expect(board.residualTargetCashLabel).toBe('Residual Target Cash');
        expect(board.totalCurrentWeight).toBeCloseTo(1.0, 3);
        expect(board.residualTargetCash).toBeCloseTo(1 - board.totalRecommendedWeight, 6);
        // Ranked by portfolio weight descending (with equal-weight ties broken by targetWeight / priority)
        const weights = board.rows.map((r) => r.decision.currentWeight);
        for (let i = 1; i < weights.length; i++) {
            expect(weights[i]).toBeLessThanOrEqual(weights[i - 1]);
        }
        expect(board.rows[0].symbol).toBe('ANET');
        expect(board.rows[board.rows.length - 1].decision.currentWeight).toBe(0);
    });

    it('formats Kelly scale label dynamically when kellyScale != 0.5', () => {
        const { config, weight } = makeSnapshotPortfolio().GOOG;
        const metrics = computeMetrics(config);
        const decision = evaluateTickerDecision(
            config,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; nowMs?: number; }} */ ({
                currentWeight: weight,
                eventFlags: SNAPSHOT_FLAGS,
                flagsGeneratedAt: FLAGS_GENERATED_AT,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        const snapScaled = buildDecisionSnapshot(config, decision, {
            ...metrics,
            kellyScale: 0.35,
            fullKelly: 0.54,
            scaledKelly: 0.189,
        });
        expect(snapScaled.text).toContain('0.35×K 19%');
        expect(snapScaled.text).not.toContain('½K');

        const snapCapped = buildDecisionSnapshot(config, decision, {
            ...metrics,
            kellyScale: 0.35,
            fullKelly: 1.0,
            scaledKelly: 0.35,
        });
        expect(snapCapped.text).toContain('0.35×K ≥35% (cap)');

        const snapHalf = buildDecisionSnapshot(config, decision, {
            ...metrics,
            kellyScale: 0.5,
            fullKelly: 1.0,
            scaledKelly: 0.5,
        });
        expect(snapHalf.text).toContain('½K ≥50% (cap)');
    });

    it('downgrades Deep Value to BUY when synthetic price clears strongBuy but Geo < targetCagr', () => {
        const aehrAtDeepPrice = buildSnapshotConfig('AEHR', {
            market: { price: 38.0, eps: -0.23, dividendYield: 0 },
            risk: { volatility: 1.31 },
            preferences: { overrides: { eps: 0.895 } },
            scenarios: [
                { prob: 0.25, growth: { epsCagr: 0.35 }, valuation: { exitPe: 45.0 } },
                { prob: 0.5, growth: { epsCagr: 0.2 }, valuation: { exitPe: 30.0 } },
                { prob: 0.25, growth: { epsCagr: 0.05 }, valuation: { exitPe: 20.0 } },
            ],
        });
        const metrics = computeMetrics(aehrAtDeepPrice);
        const bands = computeIsoCagrBands(
            metrics.expectedTerminalTotalValue,
            metrics.horizon,
            /** @type {{ riskFreeRate?: number; }} */ ({
                targetCagr: metrics.targetCagr,
                benchmark: metrics.benchmark,
                riskFreeRate: metrics.riskFreeRate,
            }),
            0
        );
        expect(38.0).toBeLessThanOrEqual(bands.strongBuy);
        expect(metrics.geometricCagr).toBeLessThan(metrics.targetCagr);

        const decision = evaluateTickerDecision(
            aehrAtDeepPrice,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        expect(decision.zone).toBe('BUY');
        expect(decision.verdictLabel).toBe('BUY · INITIATE');
    });

    it('returns expected terminal total value across all four bands when t === T', () => {
        const bands = computeIsoCagrBands(
            500,
            5,
            /** @type {{ riskFreeRate?: number; }} */ ({ targetCagr: 0.12, benchmark: 0.065 }),
            5
        );
        expect(bands).toEqual({
            strongBuy: 500,
            buy: 500,
            fair: 500,
            sell: 500,
        });
        expect(
            computeIsoCagrBands(
                500,
                5,
                /** @type {{ riskFreeRate?: number; }} */ ({ targetCagr: 0.12, benchmark: 0.065 }),
                5.1
            )
        ).toBeNull();
        expect(
            computeIsoCagrBands(
                500,
                5,
                /** @type {{ riskFreeRate?: number; }} */ ({ targetCagr: 0.12, benchmark: 0.065 }),
                -0.1
            )
        ).toBeNull();
    });

    it('saturates all-winning GH-7 Kelly at cap without empty-min errors', () => {
        const solved = solveGh7Kelly(
            [
                { prob: 0.5, ret: 0.25 },
                { prob: 0.5, ret: 0.15 },
            ],
            0,
            0.04,
            1.0
        );
        expect(solved).toBe(1.0);
    });

    it('handles missing or negative volatility without treating Kelly as zero', () => {
        const missingVolConfig = buildSnapshotConfig('GOOG', {
            market: { price: 274.99, eps: 19.15, dividendYield: 0.32 },
            risk: { volatility: null },
        });
        const metrics = computeMetrics(missingVolConfig);
        expect(metrics.fullKelly).toBeNull();
        expect(metrics.scaledKelly).toBeNull();

        const heldDecision = evaluateTickerDecision(
            missingVolConfig,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        expect(heldDecision.kellyUnavailable).toBe(true);
        expect(heldDecision.targetWeight).toBeNull();
        expect(heldDecision.weightDelta).toBeNull();
        expect(heldDecision.verdictLabel).toBe('HOLD · DATA');
        expect(heldDecision.tickerWarnings).toContain('KELLY UNAVAILABLE');

        const watchDecision = evaluateTickerDecision(
            missingVolConfig,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        expect(watchDecision.verdictLabel).toBe('WATCH · DATA');
    });

    it('activates filing flags through day 30 and deactivates on day 31, and checks overdue reviews', () => {
        const aehr = buildSnapshotConfig('AEHR', {
            market: { price: 40.92, eps: -0.23, marketDataUpdatedAt: '2026-11-19T12:00:00Z' },
        });
        const metrics = computeMetrics(aehr);

        const day30 = evaluateTickerDecision(
            aehr,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0,
                eventFlags: SNAPSHOT_FLAGS,
                flagsGeneratedAt: FLAGS_GENERATED_AT,
                nowMs: Date.parse('2026-11-19T18:00:00Z'),
            })
        );
        expect(day30.activeEventFlags.map((f) => f.kind)).toEqual(['filing', 'review-date']);

        const day31 = evaluateTickerDecision(
            aehr,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0,
                eventFlags: SNAPSHOT_FLAGS,
                flagsGeneratedAt: FLAGS_GENERATED_AT,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        expect(day31.activeEventFlags.map((f) => f.kind)).toEqual(['review-date']);
    });

    it('detects overdue unresolved predictions from target and legacy due dates', () => {
        const cfg = buildSnapshotConfig('GOOG', {
            market: { price: 274.99, eps: 19.15, marketDataUpdatedAt: '2026-11-20T12:00:00Z' },
        });
        cfg.predictions = [
            {
                id: 'resolved',
                resolved: true,
                resolved_date: '2026-11-01',
                review_date: '2026-11-01',
            },
            { id: 'target', resolved: false, target_date: '2026-11-01' },
            { id: 'overdue', resolved: false, dueDate: '2026-11-10' },
        ];
        const decision = evaluateTickerDecision(
            cfg,
            computeMetrics(cfg),
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        expect(decision.overduePredictions.map((p) => p.id)).toEqual(['target', 'overdue']);
        expect(decision.tickerWarnings).toContain('2 PRED OVERDUE');
    });

    it('sorts decision_journal ascending by ISO date to resolve latest entry', () => {
        const journal = [
            { date: '2026-10-29', review_date: '2026-11-30' },
            { date: '2026-12-14', review_date: '2027-02-15' },
            { date: '2026-09-29', review_date: '2026-12-15' },
        ];
        const latest = getLatestJournalEntry(journal);
        expect(latest.date).toBe('2026-12-14');
        expect(latest.review_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);

        const outOfOrder = [
            { date: '2026-10-29', review_date: '2026-11-30' },
            { date: '2026-09-29', review_date: '2026-12-15' },
            { date: '2026-11-23', review_date: '2026-11-30' },
        ];
        expect(getLatestJournalEntry(outOfOrder)).toEqual({
            date: '2026-11-23',
            review_date: '2026-11-30',
        });
    });

    it('keeps Gate 1 probability test disabled and flags unmigrated board when thesis_intact_probability is omitted even if legacy probability=0.01', () => {
        const legacyOnlyCfg = buildSnapshotConfig('GOOG', {
            market: { price: 274.99, eps: 19.15 },
            belief_state: { probability: 0.01, confidence: 0.8 },
        });
        delete legacyOnlyCfg.belief_state.thesis_intact_probability;
        const metrics = computeMetrics(legacyOnlyCfg);

        const legacyOnly = evaluateTickerDecision(
            legacyOnlyCfg,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        expect(legacyOnly.gate1Broken).toBe(false);
        expect(legacyOnly.hasThesisIntactProbability).toBe(false);

        const unmigratedBoard = buildBoardSnapshot([{ symbol: 'GOOG', decision: legacyOnly }]);
        expect(unmigratedBoard.thesisProbUnmigrated).toBe(true);
        expect(unmigratedBoard.warnings).toContain('THESIS PROB UNMIGRATED');

        const migratedBroken = evaluateTickerDecision(
            {
                ...legacyOnlyCfg,
                belief_state: { ...legacyOnlyCfg.belief_state, thesis_intact_probability: 0.14 },
            },
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        expect(migratedBroken.gate1Broken).toBe(true);
        expect(migratedBroken.gate1Reasons).toContain('thesis-intact-low');
        expect(migratedBroken.verdictLabel).toBe('EXIT · THESIS BROKEN');

        const migratedBoard = buildBoardSnapshot([{ symbol: 'GOOG', decision: migratedBroken }]);
        expect(migratedBoard.thesisProbUnmigrated).toBe(false);
    });

    it('ignores derived.fairValueRange when effective eps is non-positive', () => {
        const cfg = buildSnapshotConfig('AEHR', {
            preferences: { overrides: {} },
            market: { price: 40.92, eps: -0.23 },
        });
        cfg.derived = { fairValueRange: [45, 50] };
        const metrics = computeMetrics(cfg);
        expect(metrics.expectedMultiple).toBeNull();
        const decision = evaluateTickerDecision(
            cfg,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0,
                nowMs: SNAPSHOT_NOW_MS,
            })
        );
        expect(decision.gate1Broken).toBe(true);
        expect(decision.gate1Reasons).toContain('non-positive-eps');
    });

    it('computes Busseti-Ryu-Boyd drawdown-constrained Kelly and probability bound', () => {
        const returns = [
            { prob: 0.6, ret: 0.25 },
            { prob: 0.4, ret: -0.15 },
        ];
        const fk = solveGh7Kelly(returns, 0.2, 0.04, 1);
        const brb = solveBrbKelly(returns, 0.2, {
            riskFreeRate: 0.04,
            cap: 1,
            maxDrawdown: 0.2,
            drawdownTolerance: 0.05,
        });
        expect(fk).toBeGreaterThan(0.6);
        expect(brb).toBeGreaterThan(0);
        expect(brb).toBeLessThan(fk);

        const bound = computeBrbDrawdownBound(returns, 0.2, brb, {
            riskFreeRate: 0.04,
            maxDrawdown: 0.2,
        });
        expect(bound).toBeCloseTo(0.05, 3);

        // Missing volatility fails closed to null on computeMetrics
        const novolCfg = buildSnapshotConfig('GOOG', {
            preferences: { overrides: {} },
        });
        novolCfg.risk = {};
        delete novolCfg.market.volatility;
        const novolMetrics = computeMetrics(novolCfg);
        expect(novolMetrics.brbKelly).toBeNull();
        expect(novolMetrics.brbDrawdownBound).toBeNull();

        // High-fullKelly VT config binds under tight BRB drawdown preference
        const vtCfg = buildSnapshotConfig('VT', {
            market: { price: 144.96, eps: 8.0197, pe: 18.0755, dividendYield: 1.56 },
            risk: { volatility: 0.16 },
            preferences: { overrides: {}, maxDrawdown: 0.3, drawdownTolerance: 0.05 },
        });
        const vtMetrics = computeMetrics(vtCfg);
        expect(vtMetrics.fullKelly).toBeCloseTo(1.0, 4);
        expect(vtMetrics.brbKelly).toBeLessThan(vtMetrics.fullKelly);
        expect(vtMetrics.brbDrawdownBound).toBeGreaterThanOrEqual(0);
        expect(vtMetrics.brbDrawdownBound).toBeLessThanOrEqual(1);

        // Zero risk-free rate with GH-7 shocks: raw BRB must match excessOnly
        const zeroRfReturns = [
            { prob: 0.5, ret: 0 },
            { prob: 0.5, ret: 1 },
        ];
        const rawZeroRf = solveBrbKelly(zeroRfReturns, 0.5, {
            riskFreeRate: 0,
            cap: 1,
            maxDrawdown: 0.5,
            drawdownTolerance: 0.25,
            excessOnly: false,
        });
        const excZeroRf = solveBrbKelly(zeroRfReturns, 0.5, {
            riskFreeRate: 0,
            cap: 1,
            maxDrawdown: 0.5,
            drawdownTolerance: 0.25,
            excessOnly: true,
        });
        expect(rawZeroRf).toBeGreaterThan(0.7);
        expect(rawZeroRf).toBeCloseTo(excZeroRf, 9);

        // An infeasible raw bound has no solution. A flat return has no drawdown.
        expect(
            solveBrbKelly(
                [
                    { prob: 0.5, ret: 0.2 },
                    { prob: 0.5, ret: -0.1 },
                ],
                0.2,
                { riskFreeRate: -0.02, excessOnly: false }
            )
        ).toBeNull();
        expect(
            computeBrbDrawdownBound([{ prob: 1, ret: 0 }], 0, 1, {
                riskFreeRate: 0,
                maxDrawdown: 0.5,
            })
        ).toBe(0);
    });

    it('decomposes residual volatility, applies 2-stage/dilution/net-cash math, enforces Geo>=bench BUY guard, and aggregates cluster summary', () => {
        const states = [
            { prob: 0.5, ret: 0.25 },
            { prob: 0.5, ret: -0.05 },
        ];
        expect(computeResidualVolatility(0.25, states)).toBeCloseTo(
            0.2 / Math.sqrt((1.25 ** 2 + 0.95 ** 2) / 2),
            10
        );
        expect(computeResidualVolatility(0.1, states)).toBe(0);
        expect(computeResidualVolatility(null, states)).toBeNull();
        expect(computeResidualVolatility(51, states)).toBeNull();
        expect(solveGh7Kelly(states, 50)).toBeNull();
        expect(solveGh7Kelly([{ prob: 1, ret: 0 }], 0.5, 0)).toBe(0);

        // Optional 2-stage + dilution + netCashPerShare adjustments
        const adjCfg = {
            symbol: 'ADJ',
            model: {
                preferences: {
                    horizon: 5,
                    kellyScale: 0.5,
                    riskFreeRate: 0.04,
                    dilutionRate: 0.02,
                    cashHaircut: 0.5,
                },
            },
            market: { price: 80, eps: 5, dividendYield: 0, netCashPerShare: 20 },
            risk: { volatility: 0.25 },
            scenarios: [
                {
                    id: 'bull',
                    name: 'Bull',
                    prob: 0.25,
                    growth: { epsCagr: 0.1, nearTermCagr: 0.25, nearTermYears: 2 },
                    valuation: { exitPe: 20 },
                },
                {
                    id: 'base',
                    name: 'Base',
                    prob: 0.5,
                    growth: { epsCagr: 0.08, nearTermCagr: 0.15, nearTermYears: 2 },
                    valuation: { exitPe: 15 },
                },
                {
                    id: 'bear',
                    name: 'Bear',
                    prob: 0.25,
                    growth: { epsCagr: -0.05 },
                    valuation: { exitPe: 10 },
                },
            ],
        };
        const mAdj = computeMetrics(adjCfg);
        expect(mAdj.residualVolatility).toBeLessThan(0.25);
        const expectedBullEps = (5 * 1.25 ** 2 * 1.1 ** 3) / 1.02 ** 5;
        expect(mAdj.outcomes[0].terminalEps).toBeCloseTo(expectedBullEps, 6);
        expect(mAdj.outcomes[0].terminalPrice).toBeCloseTo(expectedBullEps * 20 + 20 * 0.5, 6);

        // Geo < benchmark downgrades BUY -> FAIR even when price <= bands.buy
        const lottoCfg = {
            symbol: 'LOTTO',
            model: { preferences: { horizon: 5, kellyScale: 0.5, targetCagr: 0.12 } },
            market: { price: 85, eps: 5, dividendYield: 0 },
            risk: { volatility: 0.4 },
            belief_state: { thesis_intact_probability: 0.8 },
            position: { shares: 0, constraints: { minWeight: 0, maxWeight: 0.2 } },
            scenarios: [
                {
                    id: 'bull',
                    name: 'Bull',
                    prob: 0.5,
                    growth: { epsCagr: 0.35 },
                    valuation: { exitPe: 30 },
                },
                {
                    id: 'bear',
                    name: 'Bear',
                    prob: 0.5,
                    growth: { epsCagr: -0.35 },
                    valuation: { exitPe: 5 },
                },
            ],
        };
        const lottoMetrics = computeMetrics(lottoCfg);
        expect(lottoMetrics.expectedCagr).toBeGreaterThan(0.12);
        expect(lottoMetrics.geometricCagr).toBeLessThan(0.065);
        const lottoDecision = evaluateTickerDecision(lottoCfg, lottoMetrics, {
            currentWeight: 0,
            nowMs: SNAPSHOT_NOW_MS,
        });
        expect(lottoDecision.zone).toBe('FAIR');

        // Cluster summary in buildBoardSnapshot
        const board = buildBoardSnapshot(
            [
                {
                    symbol: 'NVDA',
                    decision: { currentWeight: 0.35, targetWeight: 0.2, sortPriority: 1 },
                },
                {
                    symbol: 'ANET',
                    decision: { currentWeight: 0.3, targetWeight: 0.25, sortPriority: 2 },
                },
            ],
            {
                riskPolicy: {
                    thematicClusters: [
                        {
                            id: 'ai_capex',
                            label: 'AI Hyperscaler Capex',
                            tickers: ['NVDA', 'ANET'],
                            warn: 0.6,
                            critical: 0.75,
                        },
                    ],
                },
            }
        );
        expect(board.clusterSummary).toHaveLength(1);
        expect(board.clusterSummary[0].currentWeight).toBeCloseTo(0.65, 6);
        expect(board.clusterSummary[0].warned).toBe(true);
        expect(board.warnings.some((w) => w.includes('AI Hyperscaler Capex'))).toBe(true);
    });

    it('fails closed on missing scenario exitPe/epsCagr and respects zero eps override', () => {
        const missingPeCfg = buildSnapshotConfig('GOOG', {
            scenarios: [{ id: 'base', name: 'Base', prob: 1, growth: { epsCagr: 0.1 } }],
        });
        expect(computeMetrics(missingPeCfg).expectedCagr).toBeNull();

        const missingCagrCfg = buildSnapshotConfig('GOOG', {
            scenarios: [{ id: 'base', name: 'Base', prob: 1, valuation: { exitPe: 20 } }],
        });
        expect(computeMetrics(missingCagrCfg).expectedCagr).toBeNull();

        const zeroOverrideCfg = buildSnapshotConfig('GOOG', {
            preferences: { overrides: { eps: 0 } },
        });
        expect(computeMetrics(zeroOverrideCfg).expectedCagr).toBeNull();
        const decision = evaluateTickerDecision(zeroOverrideCfg, computeMetrics(zeroOverrideCfg), {
            currentWeight: 0,
            nowMs: SNAPSHOT_NOW_MS,
        });
        expect(decision.gate1Broken).toBe(true);
        expect(decision.gate1Reasons).toContain('non-positive-eps');
    });
});

it('withholds new exposure on stale marks and excludes unregistered outcomes', () => {
    const cfg = buildSnapshotConfig('GOOG', { market: { price: 10, eps: 10 } });
    cfg.predictions = [{ id: 'old', resolved: true, outcome: true, probability: 0.9 }];
    const metrics = computeMetrics(cfg);
    const dec = evaluateTickerDecision(cfg, metrics, { nowMs: Date.parse('2027-01-31') });
    expect(dec.marketStale).toBe(true);
    expect(dec.targetWeight).toBeNull();
    expect(buildDecisionSnapshot(cfg, dec, metrics).text).not.toContain('Brier ');
});

it('prices dated exit cash separately from operating EPS and replaces the market credit', () => {
    const outcome = (eps, exitCashPerShare) =>
        computeMetrics({
            market: { price: 30, eps, netCashPerShare: 100 },
            model: { preferences: { horizon: 4.5, cashHaircut: 0.5 } },
            scenarios: [
                {
                    id: 'base',
                    prob: 1,
                    growth: { epsCagr: 0 },
                    valuation: { exitPe: 12, exitCashPerShare },
                },
            ],
        }).outcomes[0];
    expect(outcome(1, 5).terminalPrice).toBe(17);
    expect(outcome(2, 5).terminalPrice).toBe(29);
    expect(outcome(2, 6).terminalPrice).toBe(30);
    expect(outcome(2, 0).terminalPrice).toBe(24);
    expect(outcome(2, NaN).terminalPrice).toBeNull();
});

test('an event hold without a forecast cannot fall back to ordinary scenarios', () => {
    const refresh = {
        observedAt: '2026-11-20T12:00:00Z',
        sizingUntil: '2026-11-21T18:00:00Z',
        valuationUntil: '2026-11-21T18:00:00Z',
        eventHold: false,
    };
    const clock = jest.spyOn(Date, 'now').mockReturnValue(SNAPSHOT_NOW_MS);
    try {
        const cfg = { ...SNAPSHOT_BASE_CONFIGS.GOOG, refresh };
        expect(computeMetrics(cfg).expectedMultiple).toEqual(expect.any(Number));
        refresh.eventHold = true;
        const held = computeMetrics(cfg);
        expect(held.expectedMultiple).toBeNull();
        expect(held.expectedCagr).toBeNull();
        expect(held.scaledKelly).toBeNull();
        expect(held.brbKelly).toBeNull();
        expect(held.brbDrawdownBound).toBeNull();
        expect(held.eventHold).toBe('Event forecast unavailable');
    } finally {
        clock.mockRestore();
    }
});

test('independent refresh deadlines suspend sizing before valuation', () => {
    const refresh = {
        observedAt: '2026-11-20T12:00:00Z',
        sizingUntil: '2026-11-20T18:00:00Z',
        valuationUntil: '2026-11-21T18:00:00Z',
    };
    const clock = jest.spyOn(Date, 'now').mockReturnValue(SNAPSHOT_NOW_MS);
    try {
        const cfg = { ...SNAPSHOT_BASE_CONFIGS.GOOG, refresh };
        expect(computeMetrics(cfg).expectedCagr).toEqual(expect.any(Number));
        expect(computeMetrics(cfg).scaledKelly).toBeNull();
        const held = computeMetrics({ ...cfg, refresh: { ...refresh, eventHold: true } });
        expect(held.expectedCagr).toBeNull();
        expect(held.brbKelly).toBeNull();
        clock.mockReturnValue(Date.parse(refresh.valuationUntil));
        expect(computeMetrics(cfg).expectedCagr).toBeNull();
        expect(computeMetrics(cfg).scaledKelly).toBeNull();
    } finally {
        clock.mockRestore();
    }
});

test('dated operating forecast separates mean hurdle and geometric trigger and enforces hold', () => {
    const config = {
        symbol: 'TEST',
        model: {
            preferences: {
                horizon: 4.5,
                targetCagr: 0.12,
                overrides: { epsBasis: 'taxedOperating' },
                researchHold: 'Await collections',
            },
        },
        market: { eps: 1, price: 13.33, marketDataUpdatedAt: '2026-11-20' },
        risk: { volatility: 0.35 },
        scenarios: [56.06, 21.45, 0.89].map((exitPe, i) => ({
            id: ['bull', 'base', 'bear'][i],
            prob: [0.2, 0.5, 0.3][i],
            growth: { epsCagr: 0 },
            valuation: { exitPe },
        })),
    };
    const evaluate = () =>
        evaluateTickerDecision(config, computeMetrics(config), { nowMs: SNAPSHOT_NOW_MS });
    const decision = evaluate();
    expect(decision.zone).toBe('FAIR');
    expect(decision.nextTrigger?.price).toBeCloseTo(7.54, 2);
    expect(computeMetrics(config).entryPriceForTarget).toBeCloseTo(13.33, 2);
    expect(buildDecisionSnapshot(config, decision, computeMetrics(config)).text).toContain(
        'Await collections'
    );
    config.market.price = 7.53;
    expect(evaluate()).toMatchObject({ zone: 'BUY', targetWeight: null, kellyUnavailable: true });
    expect(evaluate().verdictLabel).toBe('WATCH · RESEARCH');
    expect(computeMetrics(config).scaledKelly).toBeGreaterThan(0);
    const snapshot = buildDecisionSnapshot(config, evaluate(), computeMetrics(config)).text;
    expect(snapshot).toContain('Mean hurdle $13.33');
    expect(snapshot).toContain('Review at $7.54');
    config.market.price = 7.54;
    expect(evaluate().zone).toBe('FAIR');
    config.market.price = 7.53;
    config.market.eps = 2;
    const doubled = buildDecisionSnapshot(config, evaluate(), computeMetrics(config));
    expect(doubled.text).toContain('Review at $15.07');
    config.market.eps = 1;
    config.model.preferences.researchHold = '';
    expect(evaluate().verdictCode).toBe('BUY_INITIATE');
});

it('locates the upper feasible BRB fraction when cash alone violates the bound', () => {
    const states = [
        { prob: 0.5, ret: 0.5 },
        { prob: 0.5, ret: -0.2 },
    ];
    const options = { riskFreeRate: -0.01 };
    const result = solveBrbKelly(states, 0, options);
    expect(result).toBeCloseTo(0.21450394840382747, 10);
    expect(computeBrbDrawdownBound(states, 0, result, options)).toBeCloseTo(0.05, 10);
    expect(solveBrbKelly(states, 0, { ...options, cap: 0.15 })).toBe(0.15);
    expect(solveBrbKelly(states, 0, { ...options, cap: 0.05 })).toBeNull();
    expect(solveBrbKelly([{ prob: 1, ret: -0.1 }], 0, options)).toBeNull();
    expect(solveBrbKelly([{ prob: 1, ret: -0.1 }], 0, { ...options, excessOnly: true })).toBe(0);
});

it('withholds actions on conflicting scenario values and keeps derived prices on agreement', () => {
    const base = { prob: 1, growth: { epsCagr: 0 }, valuation: { exitPe: 20 } };
    const config = {
        model: { preferences: { horizon: 1 } },
        market: { price: 100, eps: 4, marketDataUpdatedAt: '2026-11-20' },
        risk: { volatility: 0 },
    };
    const options = { nowMs: SNAPSHOT_NOW_MS, currentWeight: 0.1 };
    for (const extra of [
        { multiple: 1.5 },
        { precomputedMultiple: 0.8, precomputedCagr: 0.5 },
        { scenarioCagr: 0.5 },
    ]) {
        const cfg = { ...config, scenarios: [{ ...base, ...extra }] };
        const m = computeMetrics(cfg);
        expect(m.expectedCagr).toBeNull();
        expect(m.fullKelly).toBeNull();
        expect(evaluateTickerDecision(cfg, m, options)).toMatchObject({
            verdictCode: 'HOLD_DATA',
            targetWeight: null,
            nextTrigger: null,
        });
    }
    for (const extra of [{}, { multiple: 0.8, precomputedCagr: -0.2 }]) {
        const cfg = { ...config, scenarios: [{ ...base, ...extra }] };
        const m = computeMetrics(cfg);
        expect(m.outcomes[0].terminalPrice).toBe(80);
        expect(m.expectedCagr).toBeCloseTo(-0.2, 12);
        expect(evaluateTickerDecision(cfg, m, options)).toMatchObject({
            verdictLabel: 'SELL / TRIM',
            targetWeight: 0,
        });
    }
});

it('validates the CAGR of a standalone precomputed outcome against its horizon', () => {
    const inputs = { price: 100, eps: 4, horizon: 2 };
    const base = { prob: 1, precomputedMultiple: 1.21 };
    expect(computeScenarioOutcome(base, inputs).totalReturnCagr).toBeCloseTo(0.1, 12);
    expect(
        computeScenarioOutcome({ ...base, scenarioCagr: 0.21 }, inputs).totalReturnCagr
    ).toBeNull();
});
