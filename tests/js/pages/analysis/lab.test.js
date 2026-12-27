const FIXTURE_INDEX = {
    tickers: [
        {
            symbol: 'AEHR',
            name: 'Aehr Test Systems',
            path: '../data/analysis/AEHR.json',
            historyPath: '../data/analysis/AEHR.history.json',
        },
        {
            symbol: 'ANET',
            name: 'Arista Networks',
            path: '../data/analysis/ANET.json',
            historyPath: '../data/analysis/ANET.history.json',
        },
        {
            symbol: 'CBRS',
            name: 'Cerebras Systems',
            path: '../data/analysis/CBRS.json',
            historyPath: '../data/analysis/CBRS.history.json',
        },
        {
            symbol: 'GOOG',
            name: 'Alphabet',
            path: '../data/analysis/GOOG.json',
            historyPath: '../data/analysis/GOOG.history.json',
        },
        {
            symbol: 'PDD',
            name: 'Pinduoduo',
            path: '../data/analysis/PDD.json',
            historyPath: '../data/analysis/PDD.history.json',
        },
        {
            symbol: 'VT',
            name: 'Vanguard Total World Index Fund',
            path: '../data/analysis/VT.json',
            historyPath: '../data/analysis/VT.history.json',
        },
    ],
};

const FIXTURE_HOLDINGS = {
    VT: { shares: '2601.000', average_price: '95.650000' },
    ANET: { shares: '2418.3604', average_price: '62.500000' },
    GOOG: { shares: '943.303', average_price: '197.850000' },
    PDD: { shares: '3138.4802', average_price: '106.477936' },
};

const FIXTURE_FLAGS = {
    generatedAt: '2026-11-24T19:00:00.000Z',
    flags: [],
};

function makeFixtureConfig({
    symbol,
    name,
    price,
    eps,
    dividendYield = 0,
    volatility,
    horizon = 5,
    benchmark = 0.065,
    targetCagr = 0.12,
    kellyScale = 0.5,
    overrides = {},
    shares = 0,
    maxWeight = 0.3,
    scenarios,
    thesisIntactProbability = 0.7,
}) {
    return {
        symbol,
        name,
        meta: {
            schemaVersion: '1.1.0',
            asOf: '2026-11-24T19:00:00.000Z',
            timezone: 'UTC',
            source: 'test-fixture',
        },
        model: {
            version: '1.0.0',
            engine: {
                type: 'fermat-pascal-kelly',
                useMonteCarlo: false,
                paths: 10000,
                useBayesianUpdate: false,
            },
            preferences: {
                horizon,
                benchmark: { type: 'annualReturn', value: benchmark, name: 'SP500' },
                kellyScale,
                targetCagr,
                overrides,
            },
        },
        market: {
            price,
            eps,
            dividendYield,
            currency: 'USD',
            marketDataUpdatedAt: '2026-11-24T19:00:00.000Z',
        },
        risk: {
            volatility,
            estimateSource: 'historical',
            correlations: null,
        },
        position: {
            shares,
            constraints: { minWeight: 0, maxWeight },
        },
        scenarios,
        derived: {
            fundamental: { fair: 250, cagr: 0.074, kelly: 0.015 },
            marketAdjusted: { fair: 249, cagr: 0.073, kelly: 0.01 },
            rateSensitivity: {
                rates: {
                    date: new Date().toISOString().slice(0, 10),
                    ten: 0.05,
                    cash: 0.04,
                    twenty: 0.054,
                },
                maxAgeDays: 4,
                priceDate: new Date().toISOString().slice(0, 10),
                price: 235,
            },
        },
        belief_state: {
            probability: 0.5,
            confidence: 0.75,
            thesis_intact_probability: thesisIntactProbability,
        },
    };
}

const FIXTURE_CONFIGS = {
    AEHR: makeFixtureConfig({
        symbol: 'AEHR',
        name: 'Aehr Test Systems',
        price: 49.0,
        eps: -0.23,
        volatility: 1.33,
        overrides: { eps: 0.895 },
        shares: 0,
        maxWeight: 0.05,
        thesisIntactProbability: 0.6,
        scenarios: [
            {
                id: 'bull',
                name: 'Bull',
                prob: 0.25,
                growth: { epsCagr: 0.35 },
                valuation: { exitPe: 45 },
            },
            {
                id: 'base',
                name: 'Base',
                prob: 0.5,
                growth: { epsCagr: 0.2 },
                valuation: { exitPe: 30 },
            },
            {
                id: 'bear',
                name: 'Bear',
                prob: 0.25,
                growth: { epsCagr: 0.05 },
                valuation: { exitPe: 20 },
            },
        ],
    }),
    ANET: makeFixtureConfig({
        symbol: 'ANET',
        name: 'Arista Networks',
        price: 159.7373,
        eps: 3.73,
        volatility: 0.5907,
        shares: 2418.3604,
        maxWeight: 0.3,
        scenarios: [
            {
                id: 'bull',
                name: 'Bull',
                prob: 0.35,
                growth: { epsCagr: 0.28 },
                valuation: { exitPe: 38 },
            },
            {
                id: 'base',
                name: 'Base',
                prob: 0.5,
                growth: { epsCagr: 0.18 },
                valuation: { exitPe: 28 },
            },
            {
                id: 'bear',
                name: 'Bear',
                prob: 0.15,
                growth: { epsCagr: 0.08 },
                valuation: { exitPe: 20 },
            },
        ],
    }),
    CBRS: makeFixtureConfig({
        symbol: 'CBRS',
        name: 'Cerebras Systems',
        price: 87.43,
        eps: -5.17,
        volatility: 1.1602,
        shares: 0,
        maxWeight: 0.05,
        thesisIntactProbability: 0.05,
        scenarios: [
            {
                id: 'bull',
                name: 'RETIRED – Bull',
                prob: 0.25,
                growth: { epsCagr: 0.52 },
                valuation: { exitPe: 40 },
            },
            {
                id: 'base',
                name: 'RETIRED – Base',
                prob: 0.4,
                growth: { epsCagr: 0.27 },
                valuation: { exitPe: 30 },
            },
            {
                id: 'bear',
                name: 'RETIRED – Bear',
                prob: 0.35,
                growth: { epsCagr: 0.05 },
                valuation: { exitPe: 15 },
            },
        ],
    }),
    GOOG: makeFixtureConfig({
        symbol: 'GOOG',
        name: 'Alphabet',
        price: 268.15,
        eps: 19.15,
        dividendYield: 0.32,
        volatility: 0.3297,
        horizon: 10,
        shares: 943.303,
        maxWeight: 0.25,
        scenarios: [
            {
                id: 'bull',
                name: 'Bull',
                prob: 0.2,
                growth: { epsCagr: 0.14 },
                valuation: { exitPe: 25 },
            },
            {
                id: 'base',
                name: 'Base',
                prob: 0.6,
                growth: { epsCagr: 0.08 },
                valuation: { exitPe: 20 },
            },
            {
                id: 'bear',
                name: 'Bear',
                prob: 0.2,
                growth: { epsCagr: 0.02 },
                valuation: { exitPe: 15 },
            },
        ],
    }),
    PDD: makeFixtureConfig({
        symbol: 'PDD',
        name: 'Pinduoduo',
        price: 87.75,
        eps: 9.07,
        volatility: 0.3492,
        shares: 3138.4802,
        maxWeight: 0.25,
        scenarios: [
            {
                id: 'bull',
                name: 'Bull',
                prob: 0.15,
                growth: { epsCagr: 0.14 },
                valuation: { exitPe: 14 },
            },
            {
                id: 'base',
                name: 'Base',
                prob: 0.5,
                growth: { epsCagr: 0.07 },
                valuation: { exitPe: 10.5 },
            },
            {
                id: 'bear',
                name: 'Bear',
                prob: 0.35,
                growth: { epsCagr: -0.02 },
                valuation: { exitPe: 7 },
            },
        ],
    }),
    VT: makeFixtureConfig({
        symbol: 'VT',
        name: 'Vanguard Total World Index Fund',
        price: 146.635,
        eps: 8.0197,
        dividendYield: 1.56,
        volatility: 0.1587,
        horizon: 5,
        benchmark: 0.05,
        targetCagr: 0.08,
        shares: 2601.0,
        maxWeight: 0.3,
        scenarios: [
            {
                id: 'bull',
                name: 'Bull',
                prob: 0.2,
                growth: { epsCagr: 0.08 },
                valuation: { exitPe: 25 },
            },
            {
                id: 'base',
                name: 'Base',
                prob: 0.6,
                growth: { epsCagr: 0.05 },
                valuation: { exitPe: 20 },
            },
            {
                id: 'bear',
                name: 'Bear',
                prob: 0.2,
                growth: { epsCagr: 0.02 },
                valuation: { exitPe: 15 },
            },
        ],
    }),
};

function makeFixtureHistory(symbol, endPrice) {
    const dates = [
        '2025-12-01',
        '2026-02-02',
        '2026-04-06',
        '2026-06-01',
        '2026-08-03',
        '2026-10-05',
        '2026-11-23',
    ];
    return {
        symbol,
        asOf: '2026-11-24T19:00:00.000Z',
        priceBasis: 'rawClose',
        priceBasisVerified: true,
        epsPointInTimeCertified: false,
        prices: dates.map((d, i) => ({
            d,
            c: Number((endPrice * (0.85 + (0.15 * i) / (dates.length - 1))).toFixed(2)),
        })),
    };
}

function cloneJson(value) {
    return JSON.parse(JSON.stringify(value));
}

const mockCtx = {
    setTransform: jest.fn(),
    clearRect: jest.fn(),
    save: jest.fn(),
    restore: jest.fn(),
    beginPath: jest.fn(),
    closePath: jest.fn(),
    moveTo: jest.fn(),
    lineTo: jest.fn(),
    arc: jest.fn(),
    fill: jest.fn(),
    stroke: jest.fn(),
    fillRect: jest.fn(),
    rect: jest.fn(),
    clip: jest.fn(),
    roundRect: jest.fn(),
    setLineDash: jest.fn(),
    fillText: jest.fn(),
    measureText: jest.fn((t) => ({ width: String(t).length * 6 })),
};

describe('analysis lab 2-view controller (WO5)', () => {
    let lab;
    let mockFetchRealTimeData;
    let mockWhenReady;
    let mockSelectedCurrency;

    async function setupLab({
        realTimeData = null,
        hostname = 'localhost',
        eventTicker = false,
        guarded = false,
        deadlines = {},
        quotes = null,
        histories = {},
        paper = null,
        hidden = false,
        initialSymbol = '',
    } = {}) {
        jest.resetModules();
        mockSelectedCurrency = 'USD';
        mockFetchRealTimeData = jest.fn(async () => realTimeData);
        jest.doMock('../../../../js/services/dataService.js', () => ({
            fetchBenchmarkQuotes: jest.fn(async () => quotes),
        }));
        mockWhenReady = jest.fn(async () => {});

        jest.doMock('../../../../js/transactions/realtimeData.js', () => ({
            fetchRealTimeData: mockFetchRealTimeData,
        }));
        jest.doMock('../../../../js/transactions/state.js', () => ({
            getSelectedCurrency: () => mockSelectedCurrency,
            getShowChartLabels: () => true,
            setChartDateRange: jest.fn(),
            whenTransactionDataReady: mockWhenReady,
        }));
        jest.doMock('../../../../js/transactions/utils.js', () => ({
            convertValueToCurrency: (v) => (mockSelectedCurrency === 'CNY' ? v * 7 : v),
            formatCurrency: (v) =>
                mockSelectedCurrency === 'CNY'
                    ? `¥${Number(v).toFixed(2)}`
                    : `$${Number(v).toFixed(2)}`,
            formatCurrencyCompact: (v) =>
                mockSelectedCurrency === 'CNY'
                    ? `¥${Math.round(v)}`
                    : v >= 1000
                      ? `$${(v / 1000).toFixed(1)}k`
                      : `$${Math.round(v)}`,
        }));
        jest.doMock('../../../../js/utils/host.js', () => ({
            isLocalhost: () => hostname === 'localhost' || hostname === '127.0.0.1',
        }));

        const indexPayload = cloneJson(FIXTURE_INDEX);
        const holdingsPayload = cloneJson(FIXTURE_HOLDINGS);
        const flagsPayload = cloneJson(FIXTURE_FLAGS);

        const scenarios = ['bear', 'base', 'bull'].map((id, i) => ({
            id,
            name: id,
            prob: [0.25, 0.5, 0.25][i],
            growth: { nearTermYears: 2, nearTermCagr: 0.1, epsCagr: 0.1 },
            valuation: { exitPe: 15 },
        }));
        const eventCfg = makeFixtureConfig({
            symbol: 'MRVL',
            name: 'Test',
            price: 100,
            eps: 3,
            dividendYield: 5,
            volatility: 0.5,
            scenarios,
        });
        if (eventTicker) {
            indexPayload.tickers.push({ symbol: 'MRVL', path: '../data/analysis/MRVL.json' });
        }
        const eventData = {
            symbol: 'MRVL',
            eps: 3,
            asOf: '2026-11-25',
            reviewBy: '2027-02-01',
            distribution: { date: '2027-01-08', amount: 0.06 },
            closeProbability: 0.75,
            anchors: Object.fromEntries(scenarios.map((x) => [x.id, [x.prob, 0.1, 0.1, 15]])),
            exits: {
                5: {
                    elapsedYears: 5.1,
                    outcomes: ['open', 'close'].flatMap((branch, j) =>
                        scenarios.map((x, i) => ({
                            branch,
                            case: x.id,
                            prob: (j ? [0.15, 0.375, 0.225] : [0.1, 0.125, 0.025])[i],
                            value: [100, 200, 400][i] - j * 20,
                        }))
                    ),
                },
            },
        };
        global.fetch = /** @type {any} */ (
            jest.fn(async (urlStr) => {
                const url = String(urlStr);
                if (url === '/__fund/timing') {
                    return { ok: true, json: async () => paper };
                }
                if (url.includes('index.json')) {
                    return { ok: true, json: async () => cloneJson(indexPayload) };
                }
                if (url.includes('holdings_details.json')) {
                    return { ok: true, json: async () => cloneJson(holdingsPayload) };
                }
                if (url.includes('event_flags.json')) {
                    return { ok: true, json: async () => cloneJson(flagsPayload) };
                }
                if (url.includes('/events/MRVL.json')) {
                    return { ok: true, json: async () => eventData };
                }
                for (const entry of indexPayload.tickers) {
                    const sym = entry.symbol;
                    const cfg = sym === 'MRVL' ? eventCfg : FIXTURE_CONFIGS[sym];
                    if (url.includes(`${sym}.history.json`)) {
                        return {
                            ok: true,
                            json: async () =>
                                histories[sym] || makeFixtureHistory(sym, cfg.market.price),
                        };
                    }
                    if (url.includes(`${sym}.json`)) {
                        const data = cloneJson(cfg);
                        if (guarded) {
                            data.refresh = {
                                lastSuccess: { quote: '2026-11-23T21:00:00Z' },
                                ...deadlines,
                            };
                        }
                        return { ok: true, json: async () => data };
                    }
                }
                return { ok: false, status: 404 };
            })
        );

        HTMLCanvasElement.prototype.getContext = /** @type {any} */ (jest.fn(() => mockCtx));
        HTMLCanvasElement.prototype.getBoundingClientRect = /** @type {any} */ (
            jest.fn(() => ({
                left: 0,
                top: 0,
                width: 672,
                height: 192,
            }))
        );

        document.body.innerHTML = '<section id="analysisSection" class="analysis-pane"></section>';
        lab = await import('../../../../js/pages/analysis/lab.js');
        const root = document.getElementById('analysisSection');
        if (hidden) {
            root.classList.add('is-hidden');
            const { loadDecisionData } =
                await import('../../../../js/pages/analysis/decisionData.js');
            await lab.initAnalysisPane(root, { data: await loadDecisionData(initialSymbol) });
        } else {
            await lab.initAnalysisPane(root);
        }
        return { lab, root };
    }

    afterEach(() => {
        jest.clearAllMocks();
        document.body.innerHTML = '';
    });

    function historyRequests() {
        return jest
            .mocked(global.fetch)
            .mock.calls.map(([url]) => new URL(String(url), window.location.href).pathname)
            .filter((path) => path.endsWith('.history.json'));
    }

    it('builds a complete text board without rendering hidden rows or reading histories', async () => {
        const { root } = await setupLab({ hidden: true });
        expect(lab.showDecisionBoard().rows).toHaveLength(6);
        expect(root.querySelectorAll('.board-row')).toHaveLength(0);
        expect(await lab.prepareTickerDecision('CBRS')).toMatchObject({ gate1Broken: true });
        expect(await lab.prepareTickerDecision('UNKNOWN')).toBeNull();
        expect(historyRequests()).toEqual([]);
        await Promise.all([lab.prepareTickerDecision('GOOG'), lab.prepareTickerDecision('GOOG')]);
        await lab.prepareTickerDecision('GOOG');
        expect(historyRequests()).toEqual(['/data/analysis/GOOG.history.json']);
        expect(
            lab.__analysisLabTesting.state.configs.find((c) => c.symbol === 'GOOG').history
                .priceBasisVerified
        ).toBe(true);
    });

    it('paints the requested valuation while its history is in flight, then fills it in once', async () => {
        let finish = () => {};
        const history = new Promise((resolve) => {
            finish = () => resolve(makeFixtureHistory('GOOG', 300));
        });
        const { root } = await setupLab({ hidden: true, histories: { GOOG: history } });
        lab.showDecisionBoard();
        const warming = lab.prepareTickerDecision('GOOG');
        root.classList.remove('is-hidden');
        const canvas = root.querySelector('canvas');
        const snapshot = lab.showTickerDecision('GOOG');
        expect(snapshot.text).toContain('GOOG');
        expect(canvas.getAttribute('aria-label')).toContain('GOOG decision chart');
        expect(canvas.getAttribute('aria-label')).not.toContain('Loading');
        expect(mockCtx.stroke).toHaveBeenCalled();
        expect(
            mockCtx.fillText.mock.calls.some(([text]) => /UNVERIFIED|Loading/.test(String(text)))
        ).toBe(false);
        expect(historyRequests()).toEqual(['/data/analysis/GOOG.history.json']);
        finish();
        await warming;
        const complete = await snapshot.historyReady;
        expect(complete.text).toEqual(lab.getTickerDecisionSnapshot('GOOG').text);
        expect(canvas.getAttribute('aria-label')).not.toContain('Loading');
        expect(lab.showTickerDecision('GOOG').historyReady).toBeUndefined();
        expect(historyRequests()).toHaveLength(1);
    });

    it('keeps only the latest chart when an earlier ticker or horizon finishes loading', async () => {
        const { root } = await setupLab({ hidden: true });
        root.classList.remove('is-hidden');
        const goog = lab.showTickerDecision('GOOG');
        const first = lab.showTickerDecision('ANET');
        const latest = lab.showTickerDecision('ANET', { horizonMode: 'full' });
        await expect(goog.historyReady).resolves.toBeNull();
        await expect(first.historyReady).resolves.toBeNull();
        await expect(latest.historyReady).resolves.toMatchObject({ symbol: 'ANET' });
        expect(root.querySelector('canvas').getAttribute('aria-label')).toContain('ANET');
        expect(lab.getActiveAnalysisHorizonMode()).toBe('full');
        expect(historyRequests()).toHaveLength(2);
    });

    it('never repaints a hidden chart after clear or a pane switch', async () => {
        const { root } = await setupLab({ hidden: true });
        root.classList.remove('is-hidden');
        const snapshot = lab.showTickerDecision('GOOG');
        root.classList.add('is-hidden');
        mockCtx.clearRect.mockClear();
        await expect(snapshot.historyReady).resolves.toBeNull();
        expect(mockCtx.clearRect).not.toHaveBeenCalled();
    });

    it('distinguishes a pending historical filter from an empty range', async () => {
        const { root } = await setupLab({ hidden: true });
        root.classList.remove('is-hidden');
        const snapshot = lab.showTickerDecision('GOOG', {
            dateRange: { from: '2026-01-01', to: '2026-06-30' },
        });
        expect(snapshot.text).toBe('');
        const canvas = root.querySelector('canvas');
        expect(canvas.getAttribute('aria-label')).toBe('GOOG decision chart');
        expect(
            mockCtx.fillText.mock.calls.some(([text]) => /No data|Loading/.test(String(text)))
        ).toBe(false);
        const complete = await snapshot.historyReady;
        expect(complete.text).toContain('2026-06-01');
        expect(canvas.getAttribute('aria-label')).toContain(complete.text);
    });

    it('starts the requested history and configs before portfolio data settles', async () => {
        let finish = () => {};
        const realTimeData = new Promise((resolve) => {
            finish = () => resolve({ balance: 100, tickerWeights: { GOOG: 35 } });
        });
        const loading = setupLab({ hidden: true, initialSymbol: 'GOOG', realTimeData });
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(historyRequests()).toEqual(['/data/analysis/GOOG.history.json']);
        expect(global.fetch).toHaveBeenCalledWith(
            expect.stringContaining('/GOOG.json'),
            expect.anything()
        );
        finish();
        await loading;
        await lab.prepareTickerDecision('GOOG');
        expect(historyRequests()).toHaveLength(1);
        expect(
            lab.__analysisLabTesting.state.configs.find((c) => c.symbol === 'GOOG').weight
        ).toBeCloseTo(0.35);
    });

    it.each(['offline', 'null'])(
        'retains the unverified fallback for %s history',
        async (failure) => {
            const { root } = await setupLab({ hidden: true });
            root.classList.remove('is-hidden');
            if (failure === 'offline') {
                jest.mocked(global.fetch).mockRejectedValueOnce(new Error('offline'));
            } else {
                jest.mocked(global.fetch).mockResolvedValueOnce(
                    /** @type {Response} */ ({ ok: true, json: async () => null })
                );
            }
            const result = await lab.showTickerDecision('ANET').historyReady;
            expect(result.text).not.toContain('Weekly');
            expect(
                mockCtx.fillText.mock.calls.some(([text]) =>
                    String(text).includes('PRICE BASIS UNVERIFIED')
                )
            ).toBe(true);
            expect(lab.getActiveAnalysisConfig().history).toMatchObject({
                priceBasisVerified: false,
                priceBasis: 'unavailable',
                prices: [],
            });
        }
    );

    it('puts paper details in the summary and retires the marker at the cutoff', async () => {
        jest.useFakeTimers();
        try {
            const start = Date.parse('2026-11-24T12:00:00Z');
            jest.setSystemTime(start);
            const paper = {
                entry: '2026-11-24',
                expires: new Date(start + 5000).toISOString(),
                cues: { GOOG: { kind: 'full', sector: 'ETF', gap: 3 } },
            };
            const { root } = await setupLab({ paper });
            const cfg = lab.__analysisLabTesting.state.configs.find((c) => c.symbol === 'GOOG');
            Object.assign(cfg.decision, { verdictCode: 'ADD', kellyUnavailable: false });
            const summary = lab.showTickerDecision('GOOG');
            expect(summary.text).toContain('Paper · Full order on Nov 24');
            const canvas = root.querySelector('canvas');
            expect(canvas.getAttribute('aria-label')).toContain('led ETF');
            const legendClasses = root.querySelector('#decisionChartLegend').classList;
            expect(legendClasses.contains('sr-only')).toBe(true);
            expect(legendClasses.contains('chart-legend')).toBe(false);
            jest.advanceTimersByTime(5001);
            expect(canvas.getAttribute('aria-label')).not.toContain('Paper ·');
            expect(lab.getTickerDecisionSnapshot('GOOG').text).not.toContain('Paper ·');
        } finally {
            jest.useRealTimers();
        }
    });

    it('prices six acquisition paths behind the standard three cases and holds sizing', async () => {
        const { root } = await setupLab({ eventTicker: true });
        const cfg = lab.__analysisLabTesting.state.configs.find((c) => c.symbol === 'MRVL');
        const m = cfg.metrics;
        expect(m.outcomes.map((o) => o.id)).toEqual(['bull', 'base', 'bear']);
        expect(m.horizon).toBe(5.1);
        expect(m.expectedTerminalTotalValue).toBeCloseTo(210, 8);
        expect(m.expectedCagr).toBeCloseTo(2.1 ** (1 / 5.1) - 1, 8);
        expect(m.entryPriceForTarget).toBeCloseTo(210 / 1.12 ** 5.1, 8);
        expect(m.geometricCagr).toBeLessThan(m.expectedCagr);
        expect(m.kellyReturns).toHaveLength(6);
        expect(m.scaledKelly).toBeNull();
        expect(cfg.decision.targetWeight).toBeNull();
        expect(root.textContent).toContain('Research hold');
        expect(cfg.decision.scenarioSplit).toBe('25/50/25');
        const { computeMetrics, buildDecisionSnapshot } =
            await import('../../../../js/pages/analysis/decision.js');
        const snapshot = buildDecisionSnapshot(cfg, cfg.decision, m);
        expect(snapshot.text).toContain('Base 50% $185');
        expect(snapshot.text).not.toMatch(/Standalone|Close base/);
        const chart = await import('../../../../js/pages/analysis/decisionChart.js');
        const payload = {
            config: cfg,
            history: cfg.history,
            decision: cfg.decision,
            metrics: m,
            horizonMode: 'full',
            width: 672,
            height: 192,
        };
        const geo = chart.buildDecisionChartGeometry(payload);
        expect(geo.scenarioRays).toHaveLength(3);
        const hit = chart.resolveCrosshairHit(geo.plotRight, geo);
        expect(hit.bullValue).toBeCloseTo(382, 8);
        expect(hit.baseValue).toBeCloseTo(185, 8);
        expect(hit.bearValue).toBeCloseTo(88, 8);
        expect(hit.bands.fair).toBeCloseTo(210, 8);
        expect(
            chart
                .buildValuationCrosshairSnapshot(hit, geo, cfg)
                .series.slice(0, 3)
                .map((row) => row.label)
        ).toEqual(['Bull', 'Base', 'Bear']);
        const zoom = chart.buildDecisionChartGeometry({ ...payload, horizonMode: '2y' });
        expect(zoom.scenarioRays).toHaveLength(3);
        expect(
            zoom.scenarioRays.reduce((ev, ray) => ev + ray.prob * ray.terminalTotalValue, 0)
        ).toBeCloseTo(m.expectedTerminalTotalValue, 8);
        const jan = computeMetrics({ ...cfg, priceAsOf: '2027-01-08' });
        expect(jan.horizon).toBeCloseTo(5.1 - 44 / 365.2425, 9);
        expect(jan.expectedTerminalTotalValue).toBeCloseTo(209.94, 9);
        expect(jan.outcomes[1].terminalTotalValue).toBeCloseTo(184.94, 9);
        cfg.market.price = 200;
        expect(computeMetrics(cfg).expectedMultiple).toBeCloseTo(1.05);
    });

    it('uses event probabilities over the original ticker split and hides unavailable forecasts', async () => {
        await setupLab({ eventTicker: true });
        const { computeMetrics, evaluateTickerDecision } =
            await import('../../../../js/pages/analysis/decision.js');
        const cfg = lab.__analysisLabTesting.state.configs.find((c) => c.symbol === 'MRVL');
        const clock = { nowMs: Date.parse('2026-11-25') };
        const original = cloneJson(cfg);
        original.eventForecast.originalAnchors = {};
        for (const scenario of original.scenarios) {
            scenario.prob = scenario.id === 'base' ? 0.6 : 0.2;
            original.eventForecast.originalAnchors[scenario.id] = [scenario.prob, 0.1, 0.1, 15];
        }
        const current = evaluateTickerDecision(original, computeMetrics(original), clock);
        expect(current.scenarioSplit).toBe('25/50/25');
        expect(current.bands).toEqual(cfg.decision.bands);

        for (const change of [
            (x) => {
                x.eventForecast.closeProbability = 0.6;
            },
            (x) => {
                x.eventForecast.distribution = null;
            },
            (x) => {
                x.eventForecast = null;
            },
            (x) => {
                x.eventForecast.exits[5].outcomes.pop();
            },
            (x) => {
                x.scenarios[1].prob = 0.6;
            },
            (x) => {
                x.eventForecast.exits[5].outcomes[0].value = -1;
            },
            (x) => {
                x.eventForecast.exits[5].outcomes[0].branch = 'close';
            },
            (x) => {
                x.priceAsOf = '2027-03-01';
            },
        ]) {
            const bad = cloneJson(cfg);
            change(bad);
            const metrics = computeMetrics(bad);
            expect(metrics.expectedCagr).toBeNull();
            expect(metrics.outcomes).toEqual([]);
            expect(evaluateTickerDecision(bad, metrics, clock).scenarioSplit).toBe('No forecast');
        }
    });

    it('renders sorted 6-row Decision Board + residual target cash footer and returns null active config on board', async () => {
        const clock = jest.spyOn(Date, 'now').mockReturnValue(Date.parse('2026-11-25T00:00:00Z'));
        const { root } = await setupLab();
        clock.mockRestore();
        expect(lab.getActiveAnalysisConfig()).toBeNull();
        expect(lab.getAnalysisSymbols()).toEqual(['AEHR', 'ANET', 'CBRS', 'GOOG', 'PDD', 'VT']);
        // Carousel order: positions first (index order), watchlist after, and
        // Gate 1 (thesis broken) tickers excluded.
        expect(lab.getValuationSymbols()).toEqual(['ANET', 'GOOG', 'PDD', 'VT', 'AEHR']);

        const rows = Array.from(root.querySelectorAll('.decision-board .board-row')).slice(1);
        expect(rows).toHaveLength(6);
        const weightsInOrder = rows.map(
            (r) =>
                lab.__analysisLabTesting.state.configs.find(
                    (c) => c.symbol === r.querySelector('.board-ticker').textContent
                ).weight
        );
        for (let i = 1; i < weightsInOrder.length; i++) {
            expect(weightsInOrder[i]).toBeLessThanOrEqual(weightsInOrder[i - 1]);
        }

        const rowBySym = Object.fromEntries(
            rows.map((r) => [r.querySelector('.board-ticker').textContent, r])
        );
        const verdictBySym = Object.fromEntries(
            Object.entries(rowBySym).map(([sym, r]) => [
                sym,
                r.querySelector('.board-verdict').textContent,
            ])
        );
        expect(verdictBySym.CBRS).toBe('AVOID');
        expect(rowBySym.CBRS.querySelector('.val-spark-na').textContent).toBe('n/a');
        expect(verdictBySym.VT).toBe('HOLD');
        expect(verdictBySym.AEHR).toBe('WATCH');
        expect(verdictBySym.GOOG).toMatch(/^\+\d+\.\d%$/);
        expect(verdictBySym.ANET).toMatch(/^-\d+\.\d%$/);
        expect(verdictBySym.PDD).toMatch(/^-\d+\.\d%$/);

        const { formatBoardVerdict } = lab.__analysisLabTesting;
        expect(
            formatBoardVerdict({
                verdictCode: 'TRIM_RICH',
                currentWeight: 0.2,
                targetWeight: 0.25,
                richTargetWeight: 0.12,
            })
        ).toBe('-8.0%');
        expect(formatBoardVerdict({ verdictCode: 'BUY_INITIATE', weightDelta: 0.1 })).toBe(
            '+10.0%'
        );
        expect(formatBoardVerdict({ verdictCode: 'EXIT_BROKEN' })).toBe('EXIT');
        expect(formatBoardVerdict({ verdictCode: 'SELL_TRIM' })).toBe('SELL');
        expect(formatBoardVerdict({ verdictCode: 'PASS' })).toBe('PASS');

        expect(root.querySelector('#boardBudgetFooter')).toBeNull();
        expect(root.querySelector('.board-budget-footer')).toBeNull();
    });

    it('switches to 3-layer ticker Decision Chart and supports 2y/full horizon switching', async () => {
        const { root } = await setupLab();
        const snap2y = lab.showTickerDecision('goog', { horizonMode: '2y' });
        expect(snap2y.symbol).toBe('GOOG');
        expect(snap2y.text).toContain('Mean ');
        expect(snap2y.text).toContain('Fair $250.00 → $249.00');
        expect(snap2y.text).toContain('Scaled Kelly before caps 1.50% → 1.00%');
        expect(snap2y.text).toContain('$235.00 on');
        expect(snap2y.text).toContain('Scenarios');
        expect(snap2y.text).toContain('Sizing:');
        expect(lab.getActiveAnalysisConfig().symbol).toBe('GOOG');

        const boardSection = root.querySelector('[data-analysis-section="board"]');
        const tickerSection = root.querySelector('[data-analysis-section="ticker"]');
        expect(boardSection.classList.contains('is-hidden')).toBe(true);
        expect(tickerSection.classList.contains('is-hidden')).toBe(false);

        expect(root.querySelector('#paneContext')).toBeNull();
        expect(root.querySelector('.pane-context')).toBeNull();
        expect(root.querySelector('#verdictStrip')).toBeNull();
        expect(root.querySelector('#riskFooter')).toBeNull();
        expect(root.querySelector('#sizingBullet')).toBeNull();
        const labels2y = mockCtx.fillText.mock.calls.map((c) => String(c[0]));
        const years2y = labels2y.filter((t) => /^\d{4}$/.test(t)).map(Number);
        expect(labels2y).not.toContain('+2Y');
        expect(years2y.length).toBeGreaterThanOrEqual(1);

        mockCtx.fillText.mockClear();
        lab.showTickerDecision('GOOG', { horizonMode: 'full' });
        expect(lab.__analysisLabTesting.state.horizonMode).toBe('full');
        const labelsFull = mockCtx.fillText.mock.calls.map((c) => String(c[0]));
        const yearsFull = labelsFull.filter((t) => /^\d{4}$/.test(t)).map(Number);
        expect(labelsFull).not.toContain('+10Y');
        expect(Math.max(...yearsFull)).toBeGreaterThan(Math.max(...years2y));

        expect(lab.showTickerDecision('UNKNOWN')).toBeNull();
    });

    it.each([false, true])(
        'keeps the snapshot scoped to its dates when a pinch exits the filter (pending %s)',
        async (pending) => {
            const { root } = await setupLab({ hidden: pending });
            root.classList.remove('is-hidden');
            const dateRange = { from: '2026-04-01', to: '2026-06-30' };
            const snapshot = lab.showTickerDecision('GOOG', { dateRange });
            if (!pending) {
                expect(snapshot.text).toContain('Week of 2026-06-01');
            }
            expect(snapshot.text).not.toContain('Mean');
            const canvas = root.querySelector('#decisionChartCanvas');
            for (const [type, distance] of [
                ['touchstart', 200],
                ['touchmove', 90],
                ['touchend', 0],
            ]) {
                const event = /** @type {any} */ (new Event(String(type), { cancelable: true }));
                event.touches = distance
                    ? [
                          { clientX: 0, clientY: 0 },
                          { clientX: distance, clientY: 0 },
                      ]
                    : [];
                canvas.dispatchEvent(event);
            }
            expect(lab.__analysisLabTesting.state.dateRange).toBeNull();
            expect(lab.getActiveAnalysisHorizonMode()).toBe('full');
            if (pending) {
                await expect(snapshot.historyReady).resolves.toBeNull();
                expect(canvas.getAttribute('aria-label')).toContain('Mean-wealth CAGR');
                expect(canvas.getAttribute('aria-label')).not.toContain('Loading');
            }
            expect(
                require('../../../../js/transactions/state.js').setChartDateRange
            ).toHaveBeenCalledWith({ from: null, to: null }, { preset: true });
        }
    );

    it('switches and preserves the discrete valuation horizon through canvas gestures', async () => {
        const { root } = await setupLab();
        lab.showTickerDecision('GOOG');
        const { setChartDateRange } = require('../../../../js/transactions/state.js');
        const canvas = root.querySelector('#decisionChartCanvas');
        const dispatchPinch = (type, touches) => {
            const event = /** @type {any} */ (new Event(type, { cancelable: true }));
            event.touches = touches;
            canvas.dispatchEvent(event);
        };
        const inward = [
            { clientX: 100, clientY: 100 },
            { clientX: 200, clientY: 100 },
        ];
        const outward = [
            { clientX: 50, clientY: 100 },
            { clientX: 250, clientY: 100 },
        ];

        expect(lab.__analysisLabTesting.state.horizonMode).toBe('2y');
        dispatchPinch('touchstart', outward);
        dispatchPinch('touchmove', inward);
        dispatchPinch('touchend', []);
        expect(lab.__analysisLabTesting.state.horizonMode).toBe('full');
        expect(setChartDateRange).toHaveBeenLastCalledWith(
            { from: null, to: null },
            { preset: true }
        );

        lab.showTickerDecision('ANET', { horizonMode: lab.getActiveAnalysisHorizonMode() });
        expect(lab.__analysisLabTesting.state.horizonMode).toBe('full');

        dispatchPinch('touchstart', inward);
        dispatchPinch('touchmove', outward);
        dispatchPinch('touchend', []);
        expect(lab.__analysisLabTesting.state.horizonMode).toBe('2y');
        const { INITIAL_CHART_DATE_RANGE } = require('../../../../js/config.js');
        expect(setChartDateRange).toHaveBeenLastCalledWith(INITIAL_CHART_DATE_RANGE, {
            preset: true,
        });

        dispatchPinch('touchstart', inward);
        dispatchPinch('touchmove', outward);
        dispatchPinch('touchend', []);
        expect(lab.getActiveAnalysisHorizonMode()).toBe('1y');
        expect(setChartDateRange).toHaveBeenLastCalledWith(
            { from: `${new Date().getFullYear()}-01-01`, to: null },
            { preset: true }
        );
        lab.showTickerDecision('GOOG', { horizonMode: lab.getActiveAnalysisHorizonMode() });
        expect(lab.getActiveAnalysisHorizonMode()).toBe('1y');
        dispatchPinch('touchstart', outward);
        dispatchPinch('touchmove', inward);
        dispatchPinch('touchend', []);
        expect(lab.getActiveAnalysisHorizonMode()).toBe('2y');
        expect(setChartDateRange).toHaveBeenLastCalledWith(INITIAL_CHART_DATE_RANGE, {
            preset: true,
        });
    });

    it('shows the summary text instead of a chart for a Gate 1 ticker, and restores the chart after', async () => {
        const { root } = await setupLab();
        const note = root.querySelector('#decisionChartNote');
        const wrap = root.querySelector('#decisionChartWrap');

        const brokenSnap = lab.getTickerDecisionSnapshot('cbrs');
        expect(brokenSnap.gate1Broken).toBe(true);
        expect(brokenSnap.text).toContain('Gate 1 THESIS BROKEN');
        expect(lab.getActiveAnalysisConfig()).toBeNull();
        expect(lab.getTickerDecisionSnapshot('UNKNOWN')).toBeNull();

        const broken = lab.showTickerDecision('CBRS');
        const legend = root.querySelector('#decisionChartLegend');
        expect(broken.text).toContain('Gate 1 THESIS BROKEN');
        expect(wrap.classList.contains('is-hidden')).toBe(true);
        expect(legend.classList.contains('is-hidden')).toBe(true);
        expect(note.classList.contains('is-hidden')).toBe(false);
        expect(note.textContent).toContain('Gate 1 THESIS BROKEN');

        lab.showTickerDecision('GOOG');
        expect(note.classList.contains('is-hidden')).toBe(true);
        expect(wrap.classList.contains('is-hidden')).toBe(false);
        expect(legend.classList.contains('is-hidden')).toBe(false);
        const legendItems = [...legend.querySelectorAll('.legend-item')];
        expect(legendItems.map((el) => el.textContent.trim())).toEqual([
            'Current',
            'Sell',
            'Rich',
            'Buy',
            'Deep',
        ]);
        expect(legendItems.every((el) => !el.hasAttribute('data-series'))).toBe(true);
        const boardSnap = lab.showDecisionBoard();
        expect(boardSnap.rows).toHaveLength(6);
        expect(lab.getActiveAnalysisConfig()).toBeNull();
    });

    it('uses normalized composition fractions and divides USD tickerWeights by balance instead of using raw USD values', async () => {
        await setupLab({
            hostname: 'fund.example.com',
            realTimeData: {
                date: '2026-11-23',
                balance: 1_000_000,
                composition: [{ ticker: 'GOOG', value: 250_000, percent: 25 }],
                // Deliberately omit ANET from composition to test tickerWeights / balance fallback
                tickerWeights: {
                    GOOG: 250_000,
                    ANET: 300_000,
                    PDD: 200_000,
                    VT: 250_000,
                },
                prices: {
                    GOOG: 280.0,
                    ANET: 175.0,
                    PDD: 88.0,
                    VT: 146.0,
                },
            },
        });

        const configs = lab.__analysisLabTesting.state.configs;
        const goog = configs.find((c) => c.symbol === 'GOOG');
        const anet = configs.find((c) => c.symbol === 'ANET');
        expect(goog.weight).toBeCloseTo(0.25, 6);
        // Must be 300_000 / 1_000_000 = 0.30, NEVER raw 300_000!
        expect(anet.weight).toBeCloseTo(0.3, 6);
        expect(anet.market.price).toBe(175.0);
        expect(anet.priceSource).toBe('realtime_feed');
    });

    it('expires cached sizing and then valuation across terminal and board reads', async () => {
        const start = Date.now();
        const clock = jest.spyOn(Date, 'now').mockReturnValue(start);
        try {
            await setupLab({
                guarded: true,
                deadlines: {
                    observedAt: new Date(start - 1000).toISOString(),
                    sizingUntil: new Date(start + 1000).toISOString(),
                    valuationUntil: new Date(start + 2000).toISOString(),
                },
            });
            const original = lab.getTickerDecisionSnapshot('GOOG');
            expect(original.meanCagr).toEqual(expect.any(Number));
            expect(original.text).toContain('Scaled Kelly before caps');
            clock.mockReturnValue(start + 1000);
            const unsized = lab.getTickerDecisionSnapshot('GOOG');
            expect(unsized.meanCagr).toEqual(original.meanCagr);
            expect(unsized.text).not.toContain('Scaled Kelly before caps');
            expect(unsized.targetWeight).toBeNull();
            clock.mockReturnValue(start + 2000);
            const expired = lab.showTickerDecision('GOOG');
            expect(expired.meanCagr).toBeNull();
            expect(expired.text).toContain('Valuation inputs need review');
            expect(lab.getActiveAnalysisConfig().metrics.expectedCagr).toBeNull();
            const anet = lab.showDecisionBoard().rows.find((row) => row.symbol === 'ANET');
            expect(anet.config.metrics.expectedCagr).toBeNull();
        } finally {
            clock.mockRestore();
        }
    });

    it.each(['weekly', 'daily'])(
        'rolls %s history to verified daily prices at a bounded interval',
        async (source) => {
            jest.useFakeTimers();
            try {
                jest.setSystemTime(Date.parse('2026-11-24T22:00Z'));
                const previous = {
                    ...makeFixtureHistory('GOOG', 300),
                    daily:
                        source === 'weekly'
                            ? undefined
                            : { closeAt: '2026-11-24T21:00Z', bars: [{ d: '2026-11-23', c: 300 }] },
                };
                const histories = { GOOG: previous };
                await setupLab({ hostname: 'fund.example.com', guarded: true, histories });
                lab.showTickerDecision('GOOG');
                const cfg = lab.getActiveAnalysisConfig();
                histories.GOOG = {
                    ...previous,
                    priceBasisVerified: false,
                    daily: { closeAt: '2026-11-25T21:00Z', bars: [{ d: '2026-11-24', c: 305 }] },
                };
                await jest.advanceTimersByTimeAsync(60000);
                expect(cfg.history).toEqual(previous);
                histories.GOOG = {
                    ...previous,
                    asOf: '2026-11-20T22:15Z',
                    daily: { closeAt: '2026-11-23T21:00Z', bars: [{ d: '2026-11-20', c: 300 }] },
                };
                await jest.advanceTimersByTimeAsync(15 * 60000);
                expect(cfg.history).toEqual(previous);
                histories.GOOG = {
                    ...previous,
                    asOf: '2026-11-24T22:01Z',
                    daily: { closeAt: '2026-11-25T21:00Z', bars: [{ d: '2026-11-24', c: 305 }] },
                };
                await jest.advanceTimersByTimeAsync(14 * 60000);
                expect(cfg.history).toEqual(previous);
                await jest.advanceTimersByTimeAsync(60000);
                expect(cfg.history).toEqual(histories.GOOG);
                lab.showDecisionBoard();
            } finally {
                jest.useRealTimers();
            }
        }
    );

    it('refreshes live quotes without refetching a pending history', async () => {
        jest.useFakeTimers();
        try {
            jest.setSystemTime(Date.parse('2026-11-24T15:00Z'));
            let finish = () => {};
            const history = new Promise((resolve) => {
                finish = () => resolve(makeFixtureHistory('GOOG', 300));
            });
            const quotes = { GOOG: { price: 300, marketTime: Date.now() / 1000 } };
            const { root } = await setupLab({
                hostname: 'fund.example.com',
                guarded: true,
                hidden: true,
                histories: { GOOG: history },
                quotes,
            });
            root.classList.remove('is-hidden');
            const snapshot = lab.showTickerDecision('GOOG');
            quotes.GOOG = { price: 320, marketTime: Date.now() / 1000 + 41 };
            await jest.advanceTimersByTimeAsync(60000);
            expect(lab.getActiveAnalysisConfig().market.price).toBe(320);
            expect(historyRequests()).toEqual(['/data/analysis/GOOG.history.json']);
            finish();
            await snapshot.historyReady;
            expect(lab.getActiveAnalysisConfig().market.price).toBe(320);
            lab.showDecisionBoard();
        } finally {
            jest.useRealTimers();
        }
    });

    it('updates a visible decision price and portfolio weights without accepting old or future ticks', async () => {
        jest.useFakeTimers();
        try {
            jest.setSystemTime(Date.parse('2026-11-24T15:00Z'));
            const quotes = { GOOG: { price: 300, marketTime: Date.now() / 1000 } };
            await setupLab({
                hostname: 'fund.example.com',
                guarded: true,
                quotes,
                realTimeData: { balance: 3000, composition: [{ ticker: 'GOOG', percent: 10 }] },
            });
            lab.showTickerDecision('GOOG');
            const cfg = lab.getActiveAnalysisConfig();
            expect(cfg.market.price).toBe(300);
            quotes.GOOG = { price: 320, marketTime: Date.now() / 1000 + 41 };
            mockFetchRealTimeData.mockResolvedValue({
                balance: 3300,
                holdings: { GOOG: { shares: '1.25' }, ANET: { shares: '2' } },
                composition: [
                    { ticker: 'GOOG', percent: 12 },
                    { ticker: 'ANET', percent: 88 },
                ],
            });
            await jest.advanceTimersByTimeAsync(60000);
            expect(cfg.market.price).toBe(320);
            expect(cfg.metrics.price).toBe(320);
            expect(cfg.weight).toBeCloseTo(0.12);
            expect(cfg.position.shares).toBe(1.25);
            expect(cfg.marketValue).toBeCloseTo(400);
            // A partial feed must not change the portfolio basis.
            mockFetchRealTimeData.mockResolvedValue({
                balance: 2904,
                holdings: { GOOG: { shares: '1.25' }, ANET: { shares: '2' } },
                composition: [{ ticker: 'ANET', percent: 100 }],
            });
            await jest.advanceTimersByTimeAsync(60000);
            expect(cfg.weight).toBeCloseTo(0.12);
            expect(lab.__analysisLabTesting.state.portfolioTotalValue).toBe(3300);
            // A complete replacement after a sale must clear the position.
            mockFetchRealTimeData.mockResolvedValue({
                balance: 2904,
                holdings: { ANET: { shares: '2' } },
                composition: [{ ticker: 'ANET', percent: 100 }],
            });
            await jest.advanceTimersByTimeAsync(60000);
            expect(cfg.weight).toBe(0);
            expect(cfg.marketValue).toBe(0);
            expect(cfg.position.shares).toBe(0);
            expect(lab.__analysisLabTesting.state.portfolioTotalValue).toBe(2904);
            for (const offset of [-185, 120]) {
                quotes.GOOG = { price: 4, marketTime: Date.now() / 1000 + offset };
                await jest.advanceTimersByTimeAsync(60000);
                expect(cfg.market.price).toBe(320);
            }
            lab.showDecisionBoard();
            const count = mockFetchRealTimeData.mock.calls.length;
            await jest.advanceTimersByTimeAsync(120000);
            expect(mockFetchRealTimeData).toHaveBeenCalledTimes(count);
        } finally {
            jest.useRealTimers();
        }
    });

    it('uses the same-day live observation and keeps older or static marks out', async () => {
        await setupLab({
            guarded: true,
            hostname: 'fund.example.com',
            realTimeData: { date: '2026-11-23', prices: { GOOG: 99, ANET: 1, VT: 1, PDD: 1 } },
            quotes: {
                GOOG: { price: 300, marketTime: Date.parse('2026-11-23T21:02:00Z') / 1000 },
                ANET: { price: 2, marketTime: Date.parse('2026-11-23T20:00:00Z') / 1000 },
                PDD: { price: 3, marketTime: Date.now() / 1000 + 86400 },
            },
        });
        const get = (symbol) =>
            lab.__analysisLabTesting.state.configs.find((c) => c.symbol === symbol);
        expect(get('GOOG').market.price).toBe(300);
        expect(get('GOOG').priceAsOf).toBe('2026-11-23T21:02:00.000Z');
        expect(get('GOOG').priceSource).toBe('realtime_feed');
        for (const symbol of ['ANET', 'VT', 'PDD']) {
            expect(get(symbol).priceSource).toBe('config_snapshot');
            expect(get(symbol).market.price).toBe(FIXTURE_CONFIGS[symbol].market.price);
        }
    });

    it('keeps a verified session price when a fund mark is older', async () => {
        await setupLab({
            guarded: true,
            realTimeData: { date: '2026-11-22', prices: { GOOG: 1 } },
        });
        const goog = lab.__analysisLabTesting.state.configs.find((c) => c.symbol === 'GOOG');
        expect(goog.priceSource).toBe('config_snapshot');
        expect(goog.market.price).toBe(FIXTURE_CONFIGS.GOOG.market.price);
        expect(goog.priceAsOf).toBe('2026-11-23T21:00:00Z');
    });

    it('falls back to holdings_details weights and distinguishes localhost static_fund_data', async () => {
        await setupLab({
            hostname: 'localhost',
            realTimeData: {
                date: '2026-11-23',
                balance: 1_000_000,
                composition: [],
                tickerWeights: {},
                prices: { GOOG: 270.0 },
            },
        });
        const goog = lab.__analysisLabTesting.state.configs.find((c) => c.symbol === 'GOOG');
        expect(goog.priceSource).toBe('static_fund_data');
        expect(goog.weight).toBeGreaterThan(0);
        expect(goog.weight).toBeLessThan(1);
    });

    it('gates currencyChangedGlobal re-rendering on whenTransactionDataReady and updates both views', async () => {
        await setupLab();
        lab.showTickerDecision('GOOG');
        mockSelectedCurrency = 'CNY';

        document.dispatchEvent(
            new CustomEvent('currencyChangedGlobal', { detail: { currency: 'CNY' } })
        );
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(mockWhenReady).toHaveBeenCalled();
        expect(lab.showTickerDecision('GOOG').text).toContain('¥');
        expect(mockCtx.fillText.mock.calls.some((c) => String(c[0]).includes('¥'))).toBe(true);
    });

    it('guards normalizeConfig against null values and reports checkPaneViewportFit overflow', async () => {
        const { root } = await setupLab();
        const { normalizeConfig, checkPaneViewportFit, computeMetrics } = lab.__analysisLabTesting;

        const norm = normalizeConfig({
            symbol: 'X',
            market: { price: 100, eps: -2, pe: null, dividendYield: 1.5 },
            risk: { volatility: null },
            scenarios: [
                {
                    id: 'base',
                    name: 'Base',
                    prob: 1,
                    growth: { epsCagr: 0.1 },
                    valuation: { exitPe: 20 },
                },
            ],
        });
        expect(norm.market.pe).toBeNull();
        expect(norm.risk.volatility).toBeNull();
        expect(computeMetrics(norm).expectedMultiple).toBeNull();

        const stage = root.querySelector('.analysis-stage');
        Object.defineProperty(stage, 'clientHeight', { configurable: true, value: 300 });
        Object.defineProperty(stage, 'scrollHeight', { configurable: true, value: 300 });
        expect(checkPaneViewportFit()).toEqual({ section: 'board', overflow: 0 });

        Object.defineProperty(stage, 'scrollHeight', { configurable: true, value: 340 });
        expect(checkPaneViewportFit()).toEqual({ section: 'board', overflow: 40 });
    });

    it('derives darkened semantic fill tokens in syncPaneChartColors from CSS custom properties', async () => {
        const { root } = await setupLab();
        const { syncPaneChartColors, PANE_CHART_COLORS } = lab.__analysisLabTesting;

        root.style.setProperty('--green-color', '#34a853');
        root.style.setProperty('--primary-color', '#f0b90b');
        root.style.setProperty('--red-color', '#ea4335');
        syncPaneChartColors();

        expect(PANE_CHART_COLORS.greenFill).toBe('rgba(29, 92, 46, 0.36)');
        expect(PANE_CHART_COLORS.greenDeepFill).toBe('rgba(29, 92, 46, 0.5)');
        expect(PANE_CHART_COLORS.goldFill).toBe('rgba(132, 102, 6, 0.34)');
        expect(PANE_CHART_COLORS.redFill).toBe('rgba(129, 37, 29, 0.46)');
    });

    it('treats maxWeight === 0 literally in mini sizing bullet instead of falling back to 0.3', async () => {
        const { root } = await setupLab();
        const { state, renderDecisionBoard } = lab.__analysisLabTesting;
        const cbrs = state.configs.find((cfg) => cfg.symbol === 'CBRS');
        cbrs.decision = {
            ...cbrs.decision,
            kellyUnavailable: false,
            maxWeight: 0,
            currentWeight: 0.05,
            targetWeight: 0,
        };

        renderDecisionBoard();

        const rows = Array.from(root.querySelectorAll('.decision-board .board-row')).slice(1);
        const cbrsRow = rows.find(
            (row) => row.querySelector('.board-ticker')?.textContent === 'CBRS'
        );
        expect(cbrsRow).toBeDefined();
        const fill = /** @type {HTMLElement | null} */ (cbrsRow.querySelector('.mini-bullet-fill'));
        expect(fill).not.toBeNull();
        expect(fill.style.width).toBe('50%');
    });
});
