import fs from 'fs';
import path from 'path';
import {
    CHART_FONT_SIZE,
    DEFAULT_CHART_PADDING,
    attachDecisionChartInteractions,
    buildDecisionChartGeometry,
    decisionRangeSummary,
    buildValuationCrosshairSnapshot,
    computeLogTicks,
    renderDecisionChart,
    resolveCrosshairHit,
    technicalSummary,
} from '../../../../js/pages/analysis/decisionChart.js';
import { generateYearBasedTicks } from '../../../../js/transactions/chart/core.js';
import { setCrosshairExternalUpdate } from '../../../../js/transactions/chart/interaction.js';
import { setShowChartLabels } from '../../../../js/transactions/state.js';
import { computeMetrics, evaluateTickerDecision } from '../../../../js/pages/analysis/decision.js';

const ROOT = path.resolve(process.cwd());
const NOW_MS = Date.parse('2026-11-20T18:00:00Z');

function loadJson(relPath) {
    return JSON.parse(fs.readFileSync(path.join(ROOT, relPath), 'utf-8'));
}

function googConfig() {
    return {
        symbol: 'GOOG',
        market: { price: 278, eps: 19.39, dividendYield: 0.32 },
        risk: { volatility: 0.33 },
        position: { constraints: { maxWeight: 0.25 } },
        model: {
            preferences: {
                horizon: 5,
                benchmark: { type: 'annualReturn', value: 0.065 },
                targetCagr: 0.12,
                overrides: { eps: 10.68 },
            },
        },
        scenarios: [
            { id: 'bull', prob: 0.2, growth: { epsCagr: 0.22 }, valuation: { exitPe: 26 } },
            { id: 'base', prob: 0.6, growth: { epsCagr: 0.15 }, valuation: { exitPe: 21 } },
            { id: 'bear', prob: 0.2, growth: { epsCagr: 0.04 }, valuation: { exitPe: 14 } },
        ],
    };
}

function googHistoryFixture() {
    return {
        symbol: 'GOOG',
        priceBasis: 'rawClose',
        priceBasisVerified: true,
        asOf: '2026-11-20',
        prices: Array.from({ length: 105 }, (_, i) => ({
            d: new Date(Date.UTC(2026, 10, 20 - (104 - i) * 7)).toISOString().slice(0, 10),
            c: 170 + i + 8 * Math.sin(i),
        })),
        valuationHistory: [
            { d: '2025-11-14', strongBuy: 155, buy: 192, fair: 248, sell: 279, eps: 10.14 },
            { d: '2026-08-04', strongBuy: 174, buy: 215, fair: 275, sell: 308, eps: 10.68 },
        ],
    };
}

function makeStubCanvas(width = 672, height = 192, { withGradients = false } = {}) {
    const ops = [];
    const strokeCalls = [];
    const fillCalls = [];
    const gradients = [];
    const attrs = {};
    const listeners = new Map();
    let currentDash = [];
    let currentPathXs = [];
    const stateStack = [];
    const ctx = {
        globalAlpha: 1,
        strokeStyle: '#000',
        fillStyle: '#000',
        lineWidth: 1,
        setTransform: jest.fn((...args) => ops.push(['setTransform', ...args])),
        clearRect: jest.fn(),
        save: jest.fn(() => {
            stateStack.push({
                globalAlpha: ctx.globalAlpha,
                dash: [...currentDash],
                strokeStyle: ctx.strokeStyle,
                fillStyle: ctx.fillStyle,
                lineWidth: ctx.lineWidth,
            });
        }),
        restore: jest.fn(() => {
            const prev = stateStack.pop();
            if (prev) {
                currentDash = prev.dash;
                ctx.strokeStyle = prev.strokeStyle;
                ctx.fillStyle = prev.fillStyle;
                ctx.globalAlpha = prev.globalAlpha;
                ctx.lineWidth = prev.lineWidth;
            }
        }),
        beginPath: jest.fn(() => {
            currentPathXs = [];
        }),
        closePath: jest.fn(),
        clip: jest.fn(),
        moveTo: jest.fn((x) => {
            if (Number.isFinite(x)) {
                currentPathXs.push(x);
            }
        }),
        lineTo: jest.fn((x) => {
            if (Number.isFinite(x)) {
                currentPathXs.push(x);
            }
        }),
        arc: jest.fn(),
        fill: jest.fn(() => {
            fillCalls.push({
                globalAlpha: ctx.globalAlpha,
                fillStyle: ctx.fillStyle,
                minX: currentPathXs.length > 0 ? Math.min(...currentPathXs) : null,
                maxX: currentPathXs.length > 0 ? Math.max(...currentPathXs) : null,
            });
        }),
        stroke: jest.fn(() => {
            strokeCalls.push({
                strokeStyle: ctx.strokeStyle,
                lineWidth: ctx.lineWidth,
                dash: [...currentDash],
                xs: [...currentPathXs],
            });
        }),
        fillRect: jest.fn(),
        rect: jest.fn((...args) => ops.push(['rect', ...args])),
        roundRect: jest.fn((...args) => ops.push(['roundRect', ...args, ctx.fillStyle])),
        setLineDash: jest.fn((dash) => {
            currentDash = Array.isArray(dash) ? [...dash] : [];
        }),
        fillText: jest.fn((text, x, y) => ops.push(['fillText', text, x, y])),
        measureText: jest.fn((text) => ({ width: String(text).length * 6 })),
    };
    if (withGradients) {
        ctx.createLinearGradient = jest.fn((x0, y0, x1, y1) => {
            const stops = [];
            const grad = {
                type: 'linearGradient',
                coords: [x0, y0, x1, y1],
                stops,
                addColorStop: jest.fn((offset, color) => stops.push([offset, color])),
            };
            gradients.push(grad);
            return grad;
        });
    }
    return {
        width: 0,
        height: 0,
        ops,
        strokeCalls,
        fillCalls,
        gradients,
        attrs,
        listeners,
        getContext: jest.fn(() => ctx),
        getBoundingClientRect: jest.fn(() => ({ left: 0, top: 0, width, height })),
        setAttribute: jest.fn((k, v) => {
            attrs[k] = v;
        }),
        addEventListener: jest.fn((type, fn) => {
            if (!listeners.has(type)) {
                listeners.set(type, new Set());
            }
            listeners.get(type).add(fn);
        }),
        removeEventListener: jest.fn((type, fn) => {
            listeners.get(type)?.delete(fn);
        }),
        ctx,
    };
}

describe('decisionChart (WO4)', () => {
    it('stops projecting the preserved snapshot at its original quote deadline', () => {
        const deadline = new Date(NOW_MS).toISOString();
        const config = {
            ...googConfig(),
            refresh: {
                observedAt: '2026-11-19T21:00:00Z',
                valuationUntil: deadline,
                sizingUntil: deadline,
            },
        };
        const clock = jest.spyOn(Date, 'now');
        try {
            const curves = (nowMs) => {
                clock.mockReturnValue(nowMs);
                const metrics = computeMetrics(config);
                return buildDecisionChartGeometry({
                    config,
                    history: googHistoryFixture(),
                    metrics,
                    decision: evaluateTickerDecision(config, metrics, { nowMs }),
                    width: 672,
                    height: 226,
                }).futureCurves;
            };
            expect(curves(NOW_MS - 1).length).toBeGreaterThan(0);
            expect(curves(NOW_MS)).toHaveLength(0);
        } finally {
            clock.mockRestore();
        }
    });

    it('shares weekly studies across text and chart views until a source input changes', () => {
        const prices = Array.from({ length: 17 }, (_, i) => ({
            d: new Date(Date.UTC(2026, 6, 3 + i * 7)).toISOString().slice(0, 10),
            c: 100 + i,
        }));
        const history = {
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            prices,
            asOf: '2026-10-24',
        };
        const metrics = { price: 117 };
        const decision = { snapshotDate: '2026-10-24' };
        const config = { symbol: 'XYZ', history, decision, metrics };
        const read = jest.fn(() => 100);
        Object.defineProperty(prices[0], 'c', { get: read });
        expect(technicalSummary(config)).toContain('RSI 100.0');
        const payload = { config, history, decision, metrics, width: 684, height: 350 };
        const first = buildDecisionChartGeometry(payload);
        const expanded = buildDecisionChartGeometry({ ...payload, horizonMode: 'full' });
        expect(expanded.latest).toBe(first.latest);
        expect(read).toHaveBeenCalledTimes(1);
        metrics.price = 120;
        expect(buildDecisionChartGeometry(payload).latest).not.toBe(first.latest);
        decision.snapshotDate = '2026-10-23';
        buildDecisionChartGeometry(payload);
        expect(read).toHaveBeenCalledTimes(3);
        history.asOf = '2026-07-10';
        expect(technicalSummary(config)).toBe('');
        history.priceBasisVerified = false;
        expect(buildDecisionChartGeometry(payload).studyPoints.every((point) => !point.study)).toBe(
            true
        );
    });

    it('selects all three modes and preserves geometric continuity at TODAY with PDD cache EPS', () => {
        // This corridor requires historical and projected EPS on the same basis.
        const pdd = {
            symbol: 'PDD',
            market: { price: 85.56, eps: 10.1340807, dividendYield: 0 },
            model: {
                preferences: {
                    horizon: 5,
                    targetCagr: 0.12,
                    benchmark: { type: 'annualReturn', value: 0.065 },
                    kellyScale: 0.35,
                    overrides: {},
                },
            },
            risk: { volatility: 0.4 },
            position: { constraints: { minWeight: 0, maxWeight: 0.15 } },
            scenarios: [
                { id: 'bull', prob: 0.2, growth: { epsCagr: 0.15 }, valuation: { exitPe: 15 } },
                { id: 'base', prob: 0.5, growth: { epsCagr: 0.1 }, valuation: { exitPe: 12 } },
                { id: 'bear', prob: 0.3, growth: { epsCagr: 0 }, valuation: { exitPe: 8 } },
            ],
        };
        const pddHistory = {
            symbol: 'PDD',
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            epsPointInTimeCertified: false,
            prices: [
                { d: '2025-01-06', c: 95 },
                { d: '2026-01-05', c: 88 },
                { d: '2026-11-16', c: 85.56 },
            ],
            eps: [
                { d: '2025-06-30', v: 9.5 },
                { d: '2026-06-30', v: 10.1340807 },
            ],
        };
        const pddMetrics = computeMetrics(pdd);
        const pddDecision = evaluateTickerDecision(
            pdd,
            pddMetrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );
        const pddGeo = buildDecisionChartGeometry(
            /** @type {{ horizonMode?: string; padding?: { top: number; right: number; bottom: number; left: number; }; }} */ ({
                config: pdd,
                history: pddHistory,
                decision: pddDecision,
                metrics: pddMetrics,
                horizonMode: '2y',
                width: 672,
                height: 192,
            })
        );

        expect(pddGeo.mode).toBe('eps-corridor');
        expect(pddGeo.epsHistAtToday).toBeCloseTo(10.1340807, 6);
        expect(pddGeo.epsPointInTimeCertified).toBe(false);
        expect(pddGeo.unitBreak).toBe('PRICE → TOTAL-RETURN VALUE');
        const lastPast = pddGeo.pastPoints[pddGeo.pastPoints.length - 1];
        expect(lastPast.bands.buy).toBeCloseTo(pddGeo.bandToday.buy, 6);
        expect(lastPast.bands.fair).toBeCloseTo(pddGeo.bandToday.fair, 6);
        expect(pddGeo.splitRatio).toBeCloseTo(0.5, 4);
        expect(pddGeo.hasScaleBreak).toBe(false);

        const vt = loadJson('data/analysis/VT.json');
        const vtHistory = {
            ...loadJson('data/analysis/VT.history.json'),
            valuationHistory: [],
        };
        const vtMetrics = computeMetrics(vt);
        const vtDecision = evaluateTickerDecision(
            vt,
            vtMetrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.28,
                nowMs: NOW_MS,
            })
        );
        const vtGeo = buildDecisionChartGeometry(
            /** @type {{ horizonMode?: string; padding?: { top: number; right: number; bottom: number; left: number; }; }} */ ({
                config: vt,
                history: vtHistory,
                decision: vtDecision,
                metrics: vtMetrics,
                horizonMode: '2y',
                width: 672,
                height: 192,
            })
        );
        expect(vtGeo.mode).toBe('horizontal-bands');
        expect(vtGeo.pastYears).toBe(1);
        expect(vtGeo.splitRatio).toBeCloseTo(1 / 3, 3);
        expect(vtGeo.hasDividends).toBe(true);

        const cbrs = loadJson('data/analysis/CBRS.json');
        const cbrsHistory = loadJson('data/analysis/CBRS.history.json');
        const cbrsMetrics = computeMetrics(cbrs);
        const cbrsDecision = evaluateTickerDecision(
            cbrs,
            cbrsMetrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0,
                nowMs: NOW_MS,
            })
        );
        const cbrsGeo = buildDecisionChartGeometry(
            /** @type {{ horizonMode?: string; padding?: { top: number; right: number; bottom: number; left: number; }; }} */ ({
                config: cbrs,
                history: cbrsHistory,
                decision: cbrsDecision,
                metrics: cbrsMetrics,
                horizonMode: '2y',
                width: 672,
                height: 192,
            })
        );
        // Gate 1 (thesis broken) is a summary fact, not a chart mode. CBRS has no
        // forward valuation left after its scenarios retired, so the chart keeps
        // the past price/band frame and paints the state as a status line.
        expect(cbrsGeo.mode).toBe('horizontal-bands');
        expect(cbrsGeo.futureCurves).toEqual([]);
        expect(cbrsGeo.scenarioRays).toEqual([]);

        const paper = {
            entry: '2026-11-23',
            expires: '2026-11-23T16:00:00-05:00',
            cues: { PDD: { kind: 'split', due: '2026-12-01', sector: 'ETF', gap: -3 } },
        };
        const payload = {
            config: pdd,
            history: pddHistory,
            metrics: pddMetrics,
            decision: {
                ...pddDecision,
                verdictCode: 'ADD',
                gate1Broken: false,
                kellyUnavailable: false,
            },
            paper,
        };
        const clock = jest.spyOn(Date, 'now').mockReturnValue(NOW_MS);
        try {
            const screen = makeStubCanvas();
            const withPaper = renderDecisionChart(screen, payload);
            expect(screen.attrs['aria-label']).toContain('Paper · Half on Nov 23, review on Dec 1');
            const baseline = renderDecisionChart(screen, { ...payload, paper: null });
            expect(screen.attrs['aria-label']).not.toContain('Paper ·');
            expect(withPaper.xToday).toBe(baseline.xToday);
            expect(withPaper.rightLabels).toEqual(baseline.rightLabels);
            renderDecisionChart(screen, {
                ...payload,
                history: { ...pddHistory, priceBasisVerified: false },
            });
            expect(screen.attrs['aria-label']).not.toContain('Paper ·');
        } finally {
            clock.mockRestore();
        }
    });

    it('places Gann levels on the right without changing the price scale or forecasts', () => {
        const d = (weeks) => new Date(NOW_MS + weeks * 7 * 86400000).toISOString().slice(0, 10);
        const closes = [
            105, 104, 103, 102, 101, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117,
            118, 119, 196, 110, 100, 115, 130, 999,
        ];
        const history = {
            prices: closes.map((c, i) => ({ d: d(i - 23), c })),
            priceBasisVerified: true,
            priceBasis: 'rawClose',
        };
        const bands = { strongBuy: 150, buy: 160, fair: 190, sell: 210 };
        const payload = {
            config: { symbol: 'XYZ', market: { price: 130 } },
            decision: { bands, snapshotDate: d(0), verdictCode: 'ADD' },
            metrics: {
                price: 130,
                expectedTerminalTotalValue: 240,
                horizon: 5,
                outcomes: [{ id: 'bear', totalReturnCagr: Math.sqrt(144 / 130) - 1 }],
            },
            history,
        };
        const screen = makeStubCanvas(684, 350);
        const paper = {
            entry: d(1),
            expires: d(2),
            cues: { XYZ: { kind: 'full', sector: 'ETF', gap: 2, start: d(-4), through: d(0) } },
        };
        const clock = jest.spyOn(Date, 'now').mockReturnValue(NOW_MS);
        try {
            const geo = renderDecisionChart(screen, { ...payload, paper });
            const backgrounds = screen.ops
                .filter((op) => op[0] === 'roundRect')
                .map((op) => op.at(-1));
            expect(new Set(backgrounds)).toEqual(new Set(['rgba(0, 0, 0, 0.4)']));
            expect(geo.pastPoints).toHaveLength(24);
            expect(geo.latest.up[0]).toEqual({ anchor: 100, level: 144, turns: 1 });
            expect(screen.attrs['aria-label']).toContain(
                'Gann ↑ 360° $144.00 · 540° $169.00 from $100.00'
            );
            expect(
                screen.ops.some(
                    (op) => op[0] === 'fillText' && op[1] === '$144.00' && op[2] > geo.xToday
                )
            ).toBe(true);
            expect(screen.ops.some((op) => op[1] === '$121.00' && op[2] > geo.xToday)).toBe(true);
            const tags = screen.ops.filter(
                (op) =>
                    op[0] === 'fillText' &&
                    ['$144.00', '$169.00', '$121.00', '$100.00'].includes(op[1])
            );
            expect(tags).toHaveLength(4);
            const guides = screen.strokeCalls.filter((c) => c.dash[0] === 1 && c.dash[1] === 4);
            expect(guides.map((c) => c.xs)).toEqual(tags.map(() => [geo.xToday, geo.plotRight]));
            expect(new Set(tags.map((op) => op[2])).size).toBe(1);
            for (const [, label, x, y] of tags) {
                expect(y).toBeCloseTo(geo.yScale(Number(label.slice(1))));
                expect(screen.ctx.moveTo).toHaveBeenCalledWith(geo.xToday, y);
                expect(screen.ctx.lineTo).toHaveBeenCalledWith(geo.plotRight, y);
                expect(screen.ctx.arc).toHaveBeenCalledWith(
                    x + screen.ctx.measureText(label).width + 8,
                    y,
                    3.6,
                    0,
                    Math.PI * 2
                );
            }
            const halves = screen.ctx.arc.mock.calls.filter((args) => args.length === 6);
            const markerX = tags[0][2] + screen.ctx.measureText(tags[0][1]).width + 8;
            expect(halves).toEqual([
                [markerX, geo.yScale(169), 3.6, -Math.PI / 2, Math.PI / 2, false],
                [markerX, geo.yScale(121), 3.6, -Math.PI / 2, Math.PI / 2, true],
            ]);
            expect(geo.yScale(geo.yMin)).toBeCloseTo(geo.plotBottom);
            expect(geo.yScale(geo.yMax)).toBeCloseTo(geo.plotTop);
            const tint = screen.strokeCalls.find((call) => call.lineWidth === 2.2);
            expect(tint.xs).toEqual(geo.pastPoints.slice(-5).map((point) => point.x));
            const hit = resolveCrosshairHit(geo.pastPoints[13].x, geo);
            expect(buildValuationCrosshairSnapshot(hit, geo, payload.config).series).toContainEqual(
                expect.objectContaining({
                    label: 'Setup 9 · 1W',
                    formatted: 'Up',
                    group: 'Technical',
                })
            );
            const narrow = makeStubCanvas(156, 350);
            const small = renderDecisionChart(narrow, payload);
            expect(small.watchRows).toHaveLength(4);
            for (const { y } of small.watchRows) {
                expect(narrow.ctx.arc).toHaveBeenCalledWith(
                    small.plotRight + 6,
                    y,
                    3.6,
                    0,
                    Math.PI * 2
                );
                expect(narrow.ctx.lineTo).toHaveBeenCalledWith(small.plotRight + 6, y);
            }
            const raw = makeStubCanvas();
            const legacy = renderDecisionChart(raw, {
                ...payload,
                history: { ...history, priceBasisVerified: false },
            });
            expect(legacy.latest).toBeNull();
            expect(legacy.watchRows).toEqual([]);
            expect(raw.attrs['aria-label']).not.toContain('Gann');
            expect(raw.strokeCalls.some((call) => call.lineWidth === 2.2)).toBe(false);
            expect(legacy.yMin).toBe(geo.yMin);
            expect(legacy.yMax).toBe(geo.yMax);
            expect(legacy.futureCurves.map((pt) => pt.bands)).toEqual(
                geo.futureCurves.map((pt) => pt.bands)
            );
            expect(legacy.pastPoints[10].study).toBeUndefined();
        } finally {
            clock.mockRestore();
        }
    });

    describe('calendar filters and visible price scale', () => {
        const payload = {
            config: { symbol: 'XYZ' },
            history: {
                priceBasis: 'rawClose',
                priceBasisVerified: true,
                prices: Array.from({ length: 105 }, (_, i) => ({
                    d: new Date(Date.UTC(2024, 11, 23 + 7 * i)).toISOString().slice(0, 10),
                    c: 106 + i / 2,
                })),
            },
            decision: { snapshotDate: '2026-12-27', verdictLabel: 'CURRENT' },
            metrics: {
                price: 151,
                horizon: 10,
                targetCagr: 0.08,
                benchmark: 0.05,
                riskFreeRate: 0.04,
                expectedTerminalTotalValue: 260.62,
                outcomes: [
                    { id: 'bull', totalReturnCagr: 0.105 },
                    { id: 'base', totalReturnCagr: 0.054 },
                    { id: 'bear', totalReturnCagr: -0.024 },
                ],
            },
        };

        it('shows available daily closes before the default two-year viewport on request', () => {
            const bars = ['2024-09-27', '2024-09-30', '2024-10-01', '2026-12-24'].map((d, i) => ({
                d,
                c: 100 + i,
            }));
            const dailyPayload = {
                ...payload,
                history: {
                    ...payload.history,
                    symbol: 'XYZ',
                    asOf: '2026-12-27',
                    daily: { bars },
                },
            };
            const canvas = makeStubCanvas(640, 340);
            const initial = renderDecisionChart(canvas, dailyPayload);
            expect(initial.pastPoints.map((p) => p.d)).toEqual(['2026-12-24']);
            const historical = renderDecisionChart(canvas, {
                ...dailyPayload,
                dateRange: { from: '2024-07-01', to: '2024-09-30' },
            });
            expect(historical?.pastPoints.map((p) => p.d)).toEqual(['2024-09-27', '2024-09-30']);
            expect(historical.includesToday).toBe(false);
            expect(historical.pastPoints[1].study.bands).toBeNull();
        });

        it('keeps extreme entry hurdles available on hover without compressing the two year price path', () => {
            const canvas = makeStubCanvas(684, 350);
            const geo = renderDecisionChart(canvas, payload);
            expect(geo.bandToday.strongBuy).toBeCloseTo(76.78, 2);
            expect(geo.yMin).toBeGreaterThan(geo.bandToday.strongBuy);
            expect(geo.yMin).toBeLessThan(geo.pastPoints[0].close);
            expect(geo.yMax).toBeGreaterThan(geo.scenarioRays[0].endValue);
            expect(geo.yMax).toBeLessThan(geo.scenarioRays[0].terminalTotalValue);
            expect((geo.yScale(106.5) - geo.yScale(158)) / geo.plotHeight).toBeGreaterThan(0.55);
            expect(resolveCrosshairHit(geo.xToday + 1, geo).bands.strongBuy).toBeCloseTo(
                geo.bandToday.strongBuy,
                0
            );
            expect(canvas.ops.some((op) => op[1] === '$76.78')).toBe(false);
            expect(geo.yTicks.length).toBeGreaterThan(2);
            const full = renderDecisionChart(canvas, { ...payload, horizonMode: 'full' });
            expect(full.yMax).toBeGreaterThan(full.scenarioRays[0].terminalTotalValue);
        });

        it('keeps warm-up weeks, excludes later closes and current signals from historical quarters', () => {
            const canvas = makeStubCanvas(684, 350);
            const dateRange = { from: '2026-07-01', to: '2026-09-30' };
            const geo = renderDecisionChart(canvas, { ...payload, dateRange });
            expect(geo.xToday).toBe(geo.plotRight);
            expect(geo.futureCurves).toEqual([]);
            expect(geo.watchRows).toEqual([]);
            expect(geo.scenarioRays).toEqual([]);
            expect(geo.pastPoints[0].study.bands.mean).toBeGreaterThan(100);
            expect(resolveCrosshairHit(geo.plotLeft, geo).channel.x1).toBeLessThan(geo.plotLeft);
            expect(resolveCrosshairHit(geo.plotRight, geo).date).toBe('2026-09-21');
            expect(canvas.attrs['aria-label']).toContain('2026-07-01 to 2026-09-30');
            expect(canvas.attrs['aria-label']).not.toContain('CURRENT');
            expect(canvas.ops.some((op) => op[1] === 'Jul')).toBe(true);
            expect(canvas.ops.some((op) => op[1] === 'Oct')).toBe(false);
            const moved = renderDecisionChart(canvas, {
                ...payload,
                dateRange,
                metrics: { ...payload.metrics, price: 2000 },
            });
            expect(moved.yMax).toBe(geo.yMax);
            expect(moved.yMin).toBe(geo.yMin);
        });

        it('projects from the snapshot even in a later quarter beyond the default cone', () => {
            const canvas = makeStubCanvas(684, 350);
            const dateRange = { from: '2029-04-01', to: '2029-06-30' };
            const geo = renderDecisionChart(canvas, { ...payload, dateRange });
            expect(geo.xToday).toBe(geo.plotLeft);
            expect(geo.pastPoints).toEqual([]);
            const first = resolveCrosshairHit(geo.plotLeft, geo);
            const last = resolveCrosshairHit(geo.plotRight, geo);
            expect(first.date).toBe(dateRange.from);
            expect(last.date).toBe(dateRange.to);
            expect(first.yearsAhead).toBeGreaterThan(2);
            expect(first.baseValue).toBeCloseTo(151 * 1.054 ** first.yearsAhead);
            expect(first.bands.buy).toBeCloseTo(geo.futureCurves[0].bands.buy);
            expect(last.baseValue).toBeCloseTo(geo.scenarioRays[1].endValue);
            expect(buildValuationCrosshairSnapshot(first, geo, payload.config).dateLabel).toContain(
                'Apr 01, 2029'
            );
            expect(canvas.attrs['aria-label']).toContain('Projected');
            expect(canvas.attrs['aria-label']).not.toContain('Week of');
        });

        it('omits provisional week closes and identifies projected dividend reinvestment', () => {
            const canvas = makeStubCanvas(684, 350);
            const config = { symbol: 'XYZ', market: { dividendYield: 1.6 } };
            const geo = renderDecisionChart(canvas, {
                ...payload,
                config,
                history: { ...payload.history, asOf: '2026-12-24' },
                dateRange: { from: '2026-10-01', to: '2027-04-01' },
            });
            expect(canvas.attrs['aria-label']).toContain('Week of 2026-12-14');
            expect(canvas.attrs['aria-label']).toContain('Projected total return');
            const hit = resolveCrosshairHit(geo.plotRight, geo);
            expect(buildValuationCrosshairSnapshot(hit, geo, config).dateLabel).toBe(
                'Apr 01, 2027 · TR'
            );
        });

        it('clips to the data and model horizon and renders empty dates without stale values', () => {
            const canvas = makeStubCanvas(684, 350);
            const render = (from, to) =>
                renderDecisionChart(canvas, { ...payload, dateRange: { from, to } });
            const both = render('2026-10-01', '2027-03-31');
            expect(both.includesToday).toBe(true);
            expect(both.xTimeScale(both.todayMs)).toBeCloseTo(both.xToday);
            expect(both.futureCurves[0].t).toBe(0);
            expect(render(null, '2025-03-31').minPastMs).toBe(Date.parse('2024-12-23'));
            expect(render('2026-01-01', null).maxFutureMs).toBe(both.todayMs);
            expect(render('2029-01-01', null).futureYears).toBe(10);
            expect(render('2020-01-01', '2020-12-31')).toBeNull();
            expect(render('2026-07-01', '2026-07-02')).toBeNull();
            expect(render('2038-01-01', '2038-12-31')).toBeNull();
            expect(canvas.attrs['aria-label']).toBe('No data in selected range');
        });
    });

    it('fits through the last completed week using history before the one-year viewport', () => {
        const prices = Array.from({ length: 105 }, (_, i) => ({
            d: new Date(Date.UTC(2024, 11, 23 + i * 7)).toISOString().slice(0, 10),
            c: 100 + i,
        }));
        const payload = {
            config: { symbol: 'XYZ', market: { price: 204 } },
            decision: {
                snapshotDate: '2026-12-24',
                bands: { strongBuy: 80, buy: 120, fair: 190, sell: 240 },
            },
            metrics: { price: 204 },
            history: { priceBasis: 'rawClose', priceBasisVerified: true, prices },
        };
        const canvas = makeStubCanvas(684, 350);
        const geo = renderDecisionChart(canvas, payload);
        expect(geo.pastPoints).toHaveLength(52);
        const center = canvas.strokeCalls.find((call) => call.dash[0] === 6);
        expect(center.xs[0]).toBeLessThan(geo.plotLeft);
        expect(center.xs[1]).toBe(geo.pastPoints[50].x);
        const first = resolveCrosshairHit(geo.pastPoints[0].x, geo);
        expect(first.channel.x2).toBe(first.x);
        expect(first.channel.x1).toBeLessThan(geo.plotLeft);
        const partial = resolveCrosshairHit(geo.xToday, geo);
        expect(partial.date).toBe('2026-12-21');
        expect(partial.channel).toBeNull();
        const snap = buildValuationCrosshairSnapshot(partial, geo, payload.config);
        expect(snap.series.map((s) => s.key)).not.toContain('log');
        const last = geo.pastPoints[50];
        const long = resolveCrosshairHit(last.x, geo);
        expect(long.channel.weeks).toBe(104);
        expect(buildValuationCrosshairSnapshot(long, geo, payload.config).series).toContainEqual(
            expect.objectContaining({ key: 'log', label: 'QSTDD 104W' })
        );
        const compact = buildValuationCrosshairSnapshot(long, { width: 400 }, payload.config);
        expect(compact.dateLabel).toMatch(/QSTDD 104W [+-][\d.]+σ$/);
        expect(compact.series.find((row) => row.key === 'log').label).toBe('QSTDD');
        for (const option of [
            { horizonMode: '1y' },
            { dateRange: { from: '2026-01-01', to: '2026-12-24' } },
        ]) {
            const short = renderDecisionChart(canvas, { ...payload, ...option });
            expect(resolveCrosshairHit(short.xPastScale(last.dMs), short).channel.weeks).toBe(52);
        }
    });

    it.each(['Bearish', 'Bullish'])(
        'draws %s weekly divergence only from confirmation on the daily trace',
        (side) => {
            const values = [...new Array(14).fill(100), 120, 110, 100, 110, 125, 117, 115];
            const bars = values.flatMap((v, i) =>
                [false, true].map((weekEnd) => ({
                    d: new Date(NOW_MS + (7 * (i - 20) - (weekEnd ? 0 : 1)) * 86400000)
                        .toISOString()
                        .slice(0, 10),
                    c: weekEnd ? (side === 'Bearish' ? v : 200 - v) : 100,
                    weekEnd,
                }))
            );
            const payload = {
                config: { symbol: 'XYZ', market: { price: 100 } },
                decision: {
                    snapshotDate: '2026-11-20',
                    bands: { strongBuy: 60, buy: 85, fair: 110, sell: 140 },
                },
                metrics: { price: 100 },
                history: {
                    symbol: 'XYZ',
                    asOf: '2026-11-20',
                    priceBasis: 'rawClose',
                    priceBasisVerified: true,
                    daily: { bars },
                },
            };
            const canvas = makeStubCanvas(684, 350);
            const geo = renderDecisionChart(canvas, payload);
            const points = geo.pastPoints;
            const connector = (c) =>
                c.strokeCalls.find(
                    (call) =>
                        call.dash.join() === '4,2' &&
                        call.xs[0] === points[29].x &&
                        call.xs[1] === points[37].x
                );
            expect(connector(canvas)).toBeDefined();
            const hit = resolveCrosshairHit(points[41].x, geo);
            expect(hit.study.divergence.side).toBe(side);
            expect(buildValuationCrosshairSnapshot(hit, geo, payload.config).series).toContainEqual(
                expect.objectContaining({
                    label: side + ' div · 1W',
                    formatted: side === 'Bearish' ? 'RSI 100.0 → 70.2' : 'RSI 0.0 → 29.8',
                })
            );
            const compact = buildValuationCrosshairSnapshot(hit, { width: 400 }, payload.config);
            expect(compact.series.find((row) => row.key === 'divergence').label).toBe(
                side === 'Bearish' ? 'Bear div 1W' : 'Bull div 1W'
            );
            const hover = makeStubCanvas(684, 350);
            renderDecisionChart(hover, payload, {}, hit);
            expect(connector(hover).lineWidth).toBe(2);
            expect(hover.attrs['aria-label']).toContain('Weekly ' + side + ' RSI divergence');
            const before = resolveCrosshairHit(points[40].x, geo);
            expect(before.study.divergence).toBeNull();
            const early = makeStubCanvas(684, 350);
            renderDecisionChart(early, payload, {}, before);
            expect(connector(early)).toBeUndefined();
            expect(early.attrs['aria-label']).not.toContain('divergence');
            const filtered = renderDecisionChart(early, {
                ...payload,
                dateRange: { from: bars[0].d, to: bars[40].d },
            });
            expect(filtered.pastPoints.every((p) => !p.study.divergence)).toBe(true);
        }
    );

    it('keeps the outer rails and trend price when five QSTDD prices would wrap', () => {
        const channel = { levels: [157, 173, 190, 209, 230].map((end) => ({ end })) };
        const bands = { strongBuy: 125, buy: 156, fair: 200, sell: 226 };
        const hit = {
            side: 'past',
            close: 207.35,
            date: '2026-09-28',
            channel,
            study: { bands: { lower: 145, mean: 180, upper: 216 } },
        };
        const read = (width, tracked) =>
            buildValuationCrosshairSnapshot(
                {
                    ...hit,
                    bands: tracked ? bands : null,
                    zoneLabel: tracked ? 'RICH' : 'Untracked',
                },
                { width },
                { symbol: 'XYZ' }
            )
                .series.filter((s) => s.key === 'log' || s.key === 'bands')
                .map((s) => s.formatted);
        const full = ['$157 / $173 / $190 / $209 / $230', '$145 / $180 / $216'];
        const compact = ['$157 / $190 / $230', '$145 / $180 / $216'];
        expect(read(624, true)).toEqual(full);
        expect(read(400, true)).toEqual(compact);
        expect(read(400, false)).toEqual(full);
        expect(read(290, false)).toEqual(compact);
        expect(read(624, true)).toEqual(full);
        expect(channel.levels).toHaveLength(5);
    });

    it.each(['Top', 'Bottom'])(
        'explains a %s on its confirmation week and refits to that week',
        (side) => {
            const flip = side === 'Bottom';
            const values = [
                ...new Array(52).fill(100),
                100,
                110,
                120,
                110,
                100,
                105,
                110,
                120,
                130,
                120,
                110,
                115,
                121,
                105,
                111,
                108,
            ];
            const rows = values.map((price, i) => ({
                d: new Date(NOW_MS + (i - values.length + 1) * 7 * 86400000)
                    .toISOString()
                    .slice(0, 10),
                c: flip ? 210 - price : price,
            }));
            const bands = { strongBuy: 80, buy: 94, fair: 105, sell: 138 };
            const payload = {
                config: { symbol: 'XYZ', market: { price: 100 } },
                decision: { bands, snapshotDate: rows[rows.length - 1].d },
                metrics: { price: 100 },
                history: {
                    priceBasis: 'rawClose',
                    priceBasisVerified: true,
                    prices: rows,
                    valuationHistory: [{ d: rows[0].d, ...bands }],
                },
            };
            const canvas = makeStubCanvas(684, 350);
            const geo = renderDecisionChart(canvas, payload);
            const signal = geo.pastPoints[65];
            const hit = resolveCrosshairHit(signal.x, geo);
            expect(hit.channel.x2).toBe(signal.x);
            expect(hit.channel.x1).toBe(geo.pastPoints[14].x);
            expect(hit.study.structure.side).toBe(side);
            expect(resolveCrosshairHit(geo.pastPoints[50].x, geo).channel).toBeNull();
            const flatHit = resolveCrosshairHit(geo.pastPoints[51].x, geo);
            const flatSnap = buildValuationCrosshairSnapshot(flatHit, geo, payload.config);
            expect(flatSnap.series.find((s) => s.key === 'log').formatted).toMatch(/^\$[\d.]+$/);
            const snap = buildValuationCrosshairSnapshot(hit, geo, payload.config);
            expect(snap.dateLabel).toMatch(/^[A-Z][a-z]{2} \d{2}, 2026$/);
            const logReading = snap.series.find((s) => s.key === 'log');
            expect(logReading.label).toBe('QSTDD 52W');
            expect(logReading.formatted).toMatch(/^[+-][\d.]+σ · \$[\d.]+( \/ \$[\d.]+){4}$/);
            const bollinger = snap.series.find((s) => s.key === 'bands');
            expect(bollinger.formatted).toMatch(/^\$[\d.]+( \/ \$[\d.]+){2}$/);
            expect(snap.series).toContainEqual(
                expect.objectContaining({
                    label: side,
                    formatted: flip ? '↑ $100.00' : '↓ $110.00',
                })
            );
            const hover = makeStubCanvas(684, 350);
            renderDecisionChart(hover, payload, {}, hit);
            expect(hover.attrs['aria-label']).toContain(
                'QSTDD 52w ' + hit.channel.position.toFixed(2) + 'σ'
            );
            const center = hover.strokeCalls.find((c) => c.dash[0] === 6);
            expect(center.xs).toEqual([hit.channel.x1, signal.x]);
            const rails = hover.strokeCalls.filter(
                (call) =>
                    call.xs.length === 2 && call.xs[0] === center.xs[0] && call.xs[1] === signal.x
            );
            expect(rails.map((call) => call.lineWidth)).toEqual([1, 0.8, 1, 0.8, 1]);
            expect(rails.map((call) => call.dash)).toEqual([[], [], [6, 4], [], []]);
            expect(
                hover.strokeCalls.some(
                    (c) =>
                        c.dash[0] === 3 && c.xs[0] === geo.pastPoints[62].x && c.xs[1] === signal.x
                )
            ).toBe(true);
        }
    );

    it('handles full horizon scale break, valid t=T samples, log-ratio symmetry, and yMax_full >= terminalBullTotalValue', () => {
        const goog = googConfig();
        goog.model.preferences.horizon = 10;
        const googHistory = googHistoryFixture();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );
        const geoFull = buildDecisionChartGeometry(
            /** @type {{ horizonMode?: string; padding?: { top: number; right: number; bottom: number; left: number; }; }} */ ({
                config: goog,
                history: googHistory,
                decision,
                metrics,
                horizonMode: 'full',
                width: 672,
                height: 240,
            })
        );

        expect(geoFull.futureYears).toBe(10);
        expect(geoFull.splitRatio).toBeCloseTo(0.3, 6);
        expect(geoFull.hasScaleBreak).toBe(true);

        const lastFuture = geoFull.futureCurves[geoFull.futureCurves.length - 1];
        expect(lastFuture.t).toBe(10);
        expect(lastFuture.bands.buy).toBeCloseTo(metrics.expectedTerminalTotalValue, 4);

        const bullRay = geoFull.scenarioRays.find((r) => r.id.startsWith('bull'));
        expect(geoFull.yMax).toBeGreaterThanOrEqual(bullRay.terminalTotalValue);
        expect(geoFull.rightLabels.every((item) => item.label.startsWith('$'))).toBe(true);
        expect(geoFull.rightLabels.every((item) => !item.label.includes('→'))).toBe(true);

        // Log-ratio symmetry: equal multiplicative factors produce equal pixel intervals
        const p = geoFull.todayPrice;
        const dyUp = geoFull.yScale(p) - geoFull.yScale(p * 2);
        const dyDown = geoFull.yScale(p * 0.5) - geoFull.yScale(p);
        expect(dyUp).toBeCloseTo(dyDown, 6);

        const fullCanvas = makeStubCanvas(672, 240);
        renderDecisionChart(
            fullCanvas,
            { config: goog, history: googHistory, decision, metrics, horizonMode: 'full' },
            {}
        );
        const drawnTexts = fullCanvas.ops
            .filter((op) => op[0] === 'fillText')
            .map((op) => String(op[1]));
        expect(drawnTexts.some((t) => t.includes('compressed'))).toBe(false);
    });

    it('enforces tick collision spacing >= floor(fontSize)', () => {
        const yMin = 50;
        const yMax = 500;
        const plotTop = 16;
        const plotBottom = 170;
        const yScale = (v) =>
            plotBottom -
            ((Math.log(v) - Math.log(yMin)) / (Math.log(yMax) - Math.log(yMin))) *
                (plotBottom - plotTop);
        const ticks = computeLogTicks(yMin, yMax, yScale, {
            fontSize: CHART_FONT_SIZE,
            anchors: [171],
        });
        expect(ticks.length).toBeGreaterThan(2);
        const sortedByY = [...ticks].sort((a, b) => a.y - b.y);
        for (let i = 1; i < sortedByY.length; i++) {
            expect(sortedByY[i].y - sortedByY[i - 1].y).toBeGreaterThanOrEqual(
                Math.floor(CHART_FONT_SIZE)
            );
        }
    });

    it('resolves past vs future crosshair units and discloses legacy/cached caveats', () => {
        const rawGoog = googConfig();
        const goog = {
            ...rawGoog,
            model: {
                ...rawGoog.model,
                preferences: {
                    ...rawGoog.model.preferences,
                    overrides: {},
                },
            },
        };
        const legacyHistory = {
            symbol: 'GOOG',
            priceBasis: 'legacyClose',
            priceBasisVerified: false,
            epsPointInTimeCertified: false,
            prices: [
                { d: '2025-01-06', c: 190 },
                { d: '2026-01-05', c: 250 },
                { d: '2026-11-16', c: 264 },
            ],
            eps: [
                { d: '2025-06-30', v: 15 },
                { d: '2025-12-01', v: -1 },
                { d: '2026-06-30', v: 19.39 },
            ],
        };
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );
        const geo = buildDecisionChartGeometry(
            /** @type {{ horizonMode?: string; padding?: { top: number; right: number; bottom: number; left: number; }; }} */ ({
                config: goog,
                history: legacyHistory,
                decision,
                metrics,
                horizonMode: '2y',
                width: 672,
                height: 192,
            })
        );

        expect(resolveCrosshairHit(geo.plotLeft - 5, geo)).toBeNull();
        expect(resolveCrosshairHit(geo.plotRight + 5, geo)).toBeNull();

        const pastHit = resolveCrosshairHit(geo.plotLeft + 20, geo);
        expect(pastHit.side).toBe('past');
        expect(pastHit.unit).toBe('closePrice');
        expect(geo.pastPoints[1].bands).toBeNull();
        expect(pastHit.priceBasis).toBe('legacyClose');
        expect(pastHit.priceBasisVerified).toBe(false);
        expect(pastHit.epsPointInTimeCertified).toBe(false);
        expect(pastHit.epsCaveat).toContain('not strictly point-in-time');

        const futureHit = resolveCrosshairHit(geo.xToday + 50, geo);
        expect(futureHit.side).toBe('future');
        expect(futureHit.unit).toBe('totalReturnValue');
        expect(futureHit.bullValue).toBeGreaterThan(futureHit.bearValue);
        expect(futureHit.buyEntryValue).toBeGreaterThan(0);

        const canvas = makeStubCanvas(672, 192);
        const rendered = renderDecisionChart(
            canvas,
            { config: goog, history: legacyHistory, decision, metrics, horizonMode: '2y' },
            {},
            futureHit
        );
        expect(rendered).not.toBeNull();
        const drawnTexts = canvas.ops.filter((op) => op[0] === 'fillText').map((op) => op[1]);
        expect(drawnTexts.some((t) => t.includes('PRICE BASIS UNVERIFIED'))).toBe(true);
        expect(drawnTexts.some((t) => t.includes('PRICE → TOTAL-RETURN VALUE'))).toBe(false);
        expect(rendered.rightLabels.every((item) => item.label.startsWith('$'))).toBe(true);
        expect(rendered.rightLabels.every((item) => !item.label.includes('→'))).toBe(true);
        expect(drawnTexts.some((t) => t.includes('→'))).toBe(false);
        expect(canvas.ops.some((op) => op[0] === 'rect' || op[0] === 'roundRect')).toBe(true);
        expect(canvas.attrs['aria-label']).toContain('Mean-wealth CAGR');
    });

    it('bails out cleanly on a 0x0 canvas and avoids duplicate interaction listeners', () => {
        const goog = googConfig();
        const history = googHistoryFixture();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );

        const zeroCanvas = makeStubCanvas(0, 0);
        expect(
            renderDecisionChart(zeroCanvas, { config: goog, history, decision, metrics })
        ).toBeNull();
        expect(zeroCanvas.width).toBe(0);
        expect(zeroCanvas.ctx.clearRect).not.toHaveBeenCalled();

        const liveCanvas = makeStubCanvas(672, 192);
        const getArgs = () => ({
            payload: { config: goog, history, decision, metrics },
            colors: {},
        });
        const detach1 = attachDecisionChartInteractions(liveCanvas, getArgs);
        expect(liveCanvas.listeners.get('pointermove').size).toBe(1);
        const detach2 = attachDecisionChartInteractions(liveCanvas, getArgs);
        expect(liveCanvas.listeners.get('pointermove').size).toBe(1);
        detach1();
        detach2();
        expect(liveCanvas.listeners.get('pointermove').size).toBe(0);
    });

    it('uses unified dashed crosshair, dots, and updates external terminal crosshair overlay on hover/leave', () => {
        const goog = googConfig();
        const history = googHistoryFixture();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );
        const geo = buildDecisionChartGeometry(
            /** @type {{ horizonMode?: string; padding?: { top: number; right: number; bottom: number; left: number; }; }} */ ({
                config: goog,
                history,
                decision,
                metrics,
                horizonMode: '2y',
                width: 672,
                height: 226,
            })
        );

        const untrackedPastHit = {
            ...resolveCrosshairHit(geo.plotLeft + 25, geo),
            study: null,
        };
        const untrackedPastSnap = buildValuationCrosshairSnapshot(untrackedPastHit, geo, goog, {});
        expect(untrackedPastSnap.chartKey).toBe('valuation');
        const expectedUntrackedLabels = untrackedPastHit.peRef ? ['GOOG', 'Hist P/E'] : ['GOOG'];
        expect(untrackedPastSnap.series.map((s) => s.label)).toEqual(expectedUntrackedLabels);

        const hit = resolveCrosshairHit(geo.xToday - 15, geo);
        const trackedPastHit = {
            ...hit,
            study: {
                bands: hit.study.bands,
                rsi: hit.study.rsi,
                structure: { side: 'Top', price: hit.close },
            },
        };
        const trackedPastSnap = buildValuationCrosshairSnapshot(trackedPastHit, geo, goog, {});
        expect(trackedPastSnap.series.map((s) => s.label)).toEqual([
            'GOOG',
            'Top',
            'QSTDD 52W',
            'BB 20W',
            'RSI 14',
            'Zone',
            'Sell',
            'Rich',
            'Buy',
            'Deep',
        ]);

        expect(
            trackedPastSnap.series.filter((s) => s.group === 'Technical').map((s) => s.key)
        ).toEqual(['price', 'structure', 'log', 'bands', 'rsi']);
        expect(
            trackedPastSnap.series.filter((s) => s.group === 'Valuation').map((s) => s.key)
        ).toEqual(['zone', 'sell', 'rich', 'buy', 'deep']);
        const futureHit = resolveCrosshairHit(geo.xToday + 40, geo);
        const futureSnap = buildValuationCrosshairSnapshot(futureHit, geo, goog, {});
        expect(futureSnap.dateLabel).toContain('Y');
        expect([...new Set(futureSnap.series.map((s) => s.group))]).toEqual([
            'Scenarios',
            'Valuation',
        ]);
        expect(futureSnap.series.map((s) => s.label)).toEqual([
            'Bull',
            'Base',
            'Bear',
            'Sell',
            'Rich',
            'Buy',
            'Deep',
        ]);

        const canvas = makeStubCanvas(672, 226);
        renderDecisionChart(canvas, { config: goog, history, decision, metrics }, {}, futureHit);
        expect(canvas.ctx.setLineDash).toHaveBeenCalledWith([4, 4]);
        expect(canvas.ctx.arc).toHaveBeenCalled();
        const drawnTexts = canvas.ops
            .filter((op) => op[0] === 'fillText')
            .map((op) => String(op[1]));
        expect(drawnTexts.some((t) => t.includes('Thesis×EPS') || t.includes('Forward '))).toBe(
            false
        );

        const externalUpdates = [];
        setCrosshairExternalUpdate((snap) => externalUpdates.push(snap));
        const origRaf = global.requestAnimationFrame;
        global.requestAnimationFrame = (cb) => {
            cb(0);
            return 1;
        };
        try {
            const pdd = loadJson('data/analysis/PDD.json');
            const pddHistory = loadJson('data/analysis/PDD.history.json');
            const pddMetrics = computeMetrics(pdd);
            const pddDecision = evaluateTickerDecision(
                pdd,
                pddMetrics,
                /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                    currentWeight: 0.2,
                    nowMs: NOW_MS,
                })
            );
            let activePayload = { config: goog, history, decision, metrics, horizonMode: '2y' };
            const detach = attachDecisionChartInteractions(canvas, () => ({
                payload: activePayload,
                colors: {},
            }));
            const onMove = Array.from(canvas.listeners.get('pointermove'))[0];
            const onLeave = Array.from(canvas.listeners.get('pointerleave'))[0];
            onMove({ clientX: geo.xToday + 40 });
            expect(externalUpdates[externalUpdates.length - 1].chartKey).toBe('valuation');

            activePayload = {
                config: pdd,
                history: pddHistory,
                decision: pddDecision,
                metrics: pddMetrics,
                horizonMode: '2y',
            };
            onMove({ clientX: geo.xToday - 20 });
            const pddSnap = externalUpdates[externalUpdates.length - 1];
            expect(pddSnap.series[0].label).toBe('PDD');
            const pddPastPt = pddHistory.prices.find((p) => p.d >= '2026-08-01');
            expect(
                Number.parseFloat(pddSnap.series[0].formatted.replace(/[^0-9.]/g, ''))
            ).toBeLessThan(200);
            expect(pddPastPt).toBeDefined();

            onLeave();
            expect(externalUpdates[externalUpdates.length - 1]).toBeNull();
            const onTouch = Array.from(canvas.listeners.get('touchstart'))[0];
            const viewport = jest.replaceProperty(window, 'innerWidth', 390);
            try {
                const count = externalUpdates.length;
                onTouch({ touches: [{ clientX: geo.xToday - 20 }] });
                onMove({ pointerType: 'touch', clientX: geo.xToday - 20 });
                onMove({ pointerType: 'mouse', clientX: geo.xToday - 20 });
                viewport.replaceValue(1024);
                onMove({ pointerType: 'touch', clientX: geo.xToday - 20 });
                expect(externalUpdates).toHaveLength(count);
                onMove({ pointerType: 'mouse', clientX: geo.xToday - 20 });
                expect(externalUpdates[externalUpdates.length - 1].chartKey).toBe('valuation');
                onTouch({ touches: [{ clientX: geo.xToday - 20 }] });
                expect(externalUpdates[externalUpdates.length - 1]).toBeNull();
            } finally {
                viewport.restore();
            }
            detach();
        } finally {
            setCrosshairExternalUpdate(null);
            global.requestAnimationFrame = origRaf;
        }
    });

    it('keeps historical zones borderless under the silver technical band', () => {
        const goog = googConfig();
        const history = googHistoryFixture();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );

        // 1. Without createLinearGradient (fallback color path)
        const fallbackCanvas = makeStubCanvas(672, 226, { withGradients: false });
        const fallbackGeo = renderDecisionChart(
            fallbackCanvas,
            { config: goog, history, decision, metrics },
            {}
        );

        // No historical valuation seams. The ribbon stops at the last measured close.
        const pastZoneBorders = fallbackCanvas.strokeCalls.filter(
            (c) =>
                c.lineWidth === 1 &&
                c.dash.length === 0 &&
                typeof c.strokeStyle === 'string' &&
                c.strokeStyle.includes('0.48)')
        );
        expect(pastZoneBorders).toHaveLength(0);
        const ribbon = fallbackCanvas.fillCalls.find((c) => String(c.fillStyle).endsWith('0.12)'));
        expect(ribbon.minX).toBeGreaterThan(fallbackGeo.plotLeft);
        expect(ribbon.maxX).toBeLessThanOrEqual(fallbackGeo.xToday);
        expect(
            fallbackCanvas.fillCalls.filter(
                (c) => c.minX === fallbackGeo.xToday && c.maxX === fallbackGeo.plotRight
            )
        ).toHaveLength(6);

        // Future dashed iso-CAGR curves use attenuated alpha (not opaque #34a853/#f0b90b/#ea4335)
        const futureDashedBands = fallbackCanvas.strokeCalls.filter(
            (c) => c.lineWidth === 1 && c.dash.length === 2 && c.dash[0] === 4 && c.dash[1] === 4
        );
        expect(futureDashedBands.length).toBe(4);
        futureDashedBands.forEach((call) => {
            expect(call.strokeStyle).toContain('0.58)');
        });

        // 4-sided outer plot rectangle border matches composition chart
        const plotWidth = 672 - DEFAULT_CHART_PADDING.left - DEFAULT_CHART_PADDING.right;
        const plotHeight = 226 - DEFAULT_CHART_PADDING.top - DEFAULT_CHART_PADDING.bottom;
        const frameRectOp = fallbackCanvas.ops.find(
            (op) =>
                op[0] === 'rect' &&
                op[1] === DEFAULT_CHART_PADDING.left &&
                op[2] === DEFAULT_CHART_PADDING.top &&
                op[3] === plotWidth &&
                op[4] === plotHeight
        );
        expect(frameRectOp).toBeDefined();
        const frameBorderStroke = fallbackCanvas.strokeCalls.find(
            (c) => c.lineWidth === 1 && c.strokeStyle === 'rgba(128, 128, 128, 0.5)'
        );
        expect(frameBorderStroke).toBeDefined();

        // TODAY vertical divider uses white-alpha with [3, 3] dash
        const todayDivider = fallbackCanvas.strokeCalls.find(
            (c) =>
                c.dash.length === 2 &&
                c.dash[0] === 3 &&
                c.dash[1] === 3 &&
                c.xs.includes(fallbackGeo.xToday)
        );
        expect(todayDivider).toBeDefined();
        expect(todayDivider.strokeStyle).toBe('rgba(255, 255, 255, 0.25)');
        expect(todayDivider.lineWidth).toBe(1);

        // Scenario rays & history fallback strokes
        const baseRayFallback = fallbackCanvas.strokeCalls.find(
            (c) => c.lineWidth === 1.5 && c.strokeStyle === '#64b5f6'
        );
        expect(baseRayFallback).toBeDefined();
        const historyFallback = fallbackCanvas.strokeCalls.find(
            (c) => c.lineWidth === 1.5 && c.strokeStyle === '#c9d1d9'
        );
        expect(historyFallback).toBeDefined();

        // 2. With createLinearGradient (Canvas gradient path)
        const gradCanvas = makeStubCanvas(672, 350, { withGradients: true });
        const geo = renderDecisionChart(
            gradCanvas,
            { config: goog, history, decision, metrics },
            {}
        );
        expect(gradCanvas.ctx.createLinearGradient).toHaveBeenCalledTimes(4);
        const point = geo.pastPoints[60];
        const inspection = resolveCrosshairHit(point.x, geo);
        const inspected = makeStubCanvas(672, 350);
        renderDecisionChart(
            inspected,
            { config: goog, history, decision, metrics },
            {},
            inspection
        );
        for (const canvas of [gradCanvas, inspected]) {
            const labels = canvas.ops.filter((op) => op[0] === 'fillText').map((op) => op[1]);
            expect(labels).not.toContain('30');
            expect(labels).not.toContain('70');
            expect(labels).not.toContain('RSI 14');
            expect(labels).not.toContain(geo.latest.rsi.toFixed(1));
            expect(labels).not.toContain(point.study.rsi.toFixed(1));
        }
        expect(inspected.attrs['aria-label']).toContain(
            'Selected RSI ' + point.study.rsi.toFixed(1)
        );
        expect(buildValuationCrosshairSnapshot(inspection, geo, goog).series).toContainEqual(
            expect.objectContaining({
                group: 'Technical',
                label: 'RSI 14',
                formatted: point.study.rsi.toFixed(1),
            })
        );
        const gradStrokes = gradCanvas.strokeCalls.filter(
            (c) => c.lineWidth === 1.5 && c.strokeStyle?.type === 'linearGradient'
        );
        expect(gradStrokes.length).toBe(2);
    });

    it.each([
        [1, '#ffae91'],
        [-1, '#89d8ff'],
    ])('tints weekly price segments only after RSI warms up (%i)', (direction, color) => {
        const prices = Array.from({ length: 17 }, (_, i) => ({
            d: new Date(Date.UTC(2026, 6, 3 + i * 7)).toISOString().slice(0, 10),
            c: 100 + direction * i,
        }));
        const canvas = makeStubCanvas(684, 350);
        const geo = renderDecisionChart(canvas, {
            config: { symbol: 'XYZ', market: { price: 100 } },
            decision: { snapshotDate: '2026-10-24' },
            metrics: { price: 100 },
            history: { priceBasis: 'rawClose', priceBasisVerified: true, prices },
        });
        const tints = canvas.strokeCalls.filter(
            (call) => call.lineWidth === 2 && call.strokeStyle === color
        );
        expect(tints).toHaveLength(3);
        expect(tints[0].xs).toEqual(geo.pastPoints.slice(13, 15).map((pt) => pt.x));
        expect(geo.yScale(geo.yMin)).toBeCloseTo(geo.plotBottom);
    });

    it.each([
        [1, '#ffae91', 'Up'],
        [-1, '#89d8ff', 'Down'],
    ])(
        'places the weekly %s setup diamond on the matching side of the price',
        (direction, color, label) => {
            const closes = [
                105, 104, 103, 102, 101, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115,
            ];
            const prices = closes.map((c, i) => ({
                d: new Date(Date.UTC(2026, 6, 3 + i * 7)).toISOString().slice(0, 10),
                c: 105 + Number(direction) * (c - 105),
            }));
            const canvas = makeStubCanvas(684, 350);
            const config = { symbol: 'XYZ', market: { price: 105 } };
            const geo = renderDecisionChart(canvas, {
                config,
                decision: { snapshotDate: '2026-10-24' },
                metrics: { price: 105 },
                history: { priceBasis: 'rawClose', priceBasisVerified: true, prices },
            });
            const ninth = geo.pastPoints[13];
            const marker = canvas.strokeCalls.find(
                (call) => call.lineWidth === 1.25 && call.xs.length === 4
            );
            expect(marker.strokeStyle).toBe(color);
            expect(marker.xs[0]).toBe(ninth.x);
            const y = geo.yScale(ninth.close) - Number(direction) * 7;
            expect(canvas.ctx.moveTo).toHaveBeenCalledWith(ninth.x, y - 3);
            const hit = resolveCrosshairHit(ninth.x, geo);
            const snap = buildValuationCrosshairSnapshot(hit, geo, config);
            expect(snap.series).toContainEqual(
                expect.objectContaining({ key: 'setup', color, formatted: label })
            );
        }
    );

    it('draws a single nested mark for a shared completion and keeps calendar filters on real sessions', () => {
        const closes = [
            105, 104, 103, 102, 101, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117,
            118, 119, 120, 121,
        ];
        const bars = closes.map((c, i) => ({
            d: new Date(Date.UTC(2026, 5, 5 + 7 * i)).toISOString().slice(0, 10),
            c,
            weekEnd: true,
        }));
        const history = {
            symbol: 'XYZ',
            asOf: '2026-10-24',
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            prices: [],
            daily: { bars },
        };
        const config = { symbol: 'XYZ', market: { price: 121 } };
        const canvas = makeStubCanvas(800, 360);
        const payload = {
            config,
            history,
            decision: { snapshotDate: '2026-10-24' },
            metrics: { price: 121 },
        };
        const geo = renderDecisionChart(canvas, payload);
        expect(geo.studyPoints).toHaveLength(21);
        const ninth = geo.pastPoints[13];
        expect(ninth.study).toMatchObject({ daySetup: 1, setup: 1 });
        const marker = canvas.strokeCalls.filter((c) => c.lineWidth === 1.25 && c.xs.length === 4);
        expect(marker).toHaveLength(1);
        expect(marker[0].xs[0]).toBe(ninth.x);
        expect(canvas.strokeCalls.some((c) => c.lineWidth === 0.4 && c.xs[0] === ninth.x)).toBe(
            true
        );
        const hit = resolveCrosshairHit(ninth.x, geo);
        const snap = buildValuationCrosshairSnapshot(hit, geo, config);
        expect(snap.series.map((row) => row.label)).toEqual(
            expect.arrayContaining(['Setup 9 · 1D', 'Setup 9 · 1W'])
        );
        const end = geo.pastPoints[20];
        const latest = buildValuationCrosshairSnapshot(
            resolveCrosshairHit(end.x, geo),
            geo,
            config
        );
        expect(latest.series.map((row) => row.label)).toEqual(
            expect.arrayContaining(['RSI 14D', 'BB 20W'])
        );
        const filtered = renderDecisionChart(canvas, {
            ...payload,
            dateRange: { from: bars[8].d, to: bars[13].d },
        });
        expect(filtered.pastPoints.map((p) => p.d)).toEqual(bars.slice(8, 14).map((b) => b.d));
        expect(decisionRangeSummary(filtered)).not.toContain('Week of');
    });

    it('rings a provisional ninth day and retracts it on the next quote', () => {
        const bars = [105, 104, 103, 102, 101, 106, 107, 108, 109, 110, 111, 112, 113].map(
            (c, i) => ({
                d: new Date(Date.UTC(2026, 8, 1 + i)).toISOString().slice(0, 10),
                c,
            })
        );
        const config = {
            symbol: 'XYZ',
            priceAsOf: '2026-09-14T14:59Z',
            priceSource: 'realtime_feed',
        };
        const history = {
            symbol: 'XYZ',
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            asOf: '2026-09-14T08:00Z',
            prices: [],
            daily: { bars, openAt: '2026-09-14T13:30Z', closeAt: '2026-09-14T20:00Z' },
        };
        const clock = jest.spyOn(Date, 'now').mockReturnValue(Date.parse('2026-09-14T15:00Z'));
        try {
            const canvas = makeStubCanvas(672, 340);
            const draw = (price) =>
                renderDecisionChart(canvas, {
                    config,
                    history,
                    decision: { snapshotDate: '2026-09-14' },
                    metrics: { price },
                });
            const geo = draw(114);
            const snapshot = buildValuationCrosshairSnapshot(
                resolveCrosshairHit(geo.xToday, geo),
                geo,
                config
            );
            expect(snapshot.series.map((s) => s.label)).toContain('9? · 1D');
            expect(canvas.ctx.arc).toHaveBeenCalledWith(
                geo.xToday,
                expect.any(Number),
                5,
                0,
                2 * Math.PI
            );
            canvas.ctx.arc.mockClear();
            const update = draw(95);
            expect(update.latest.daily.daySetup).toBe(0);
            const hit = resolveCrosshairHit(update.xToday, update);
            expect(hit.basisLabel).toBe('Live quote');
            expect(hit.unit).toBe('quotePrice');
            expect(buildValuationCrosshairSnapshot(hit, update, config).dateLabel).toContain(
                'Live'
            );
            expect(decisionRangeSummary(update)).toContain('Live');
            clock.mockReturnValue(Date.parse('2026-09-14T15:01Z'));
            const expired = draw(95);
            expect(decisionRangeSummary(expired)).not.toContain('Live');
            expect(resolveCrosshairHit(expired.xToday, expired).basisLabel).toBe('Raw close');
            expect(canvas.ctx.arc).not.toHaveBeenCalledWith(
                geo.xToday,
                expect.any(Number),
                5,
                0,
                2 * Math.PI
            );
            expect(history.daily.bars).toHaveLength(13);
        } finally {
            clock.mockRestore();
        }
    });

    it('draws daily low and high nines without turning daily prices into weekly channel samples', () => {
        const closes = [
            105, 104, 103, 102, 101, 106, 107, 108, 109, 110, 111, 112, 113, 114, 85, 84, 83, 82,
            81, 80, 79, 78, 77, 76,
        ];
        const bars = closes.map((c, i) => ({
            d: new Date(Date.UTC(2026, 8, 1 + i)).toISOString().slice(0, 10),
            c,
        }));
        const history = {
            symbol: 'XYZ',
            asOf: '2026-09-25',
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            prices: [],
            daily: { bars },
        };
        const config = { symbol: 'XYZ', market: { price: 76 } };
        const canvas = makeStubCanvas(672, 340);
        const geo = renderDecisionChart(canvas, {
            config,
            history,
            decision: { snapshotDate: '2026-09-25' },
            metrics: { price: 76 },
        });
        expect(geo.studyPoints).toHaveLength(0);
        expect(geo.pastPoints.filter((p) => p.study.daySetup).map((p) => p.study.daySetup)).toEqual(
            [1, -1]
        );
        expect(
            canvas.strokeCalls.filter((c) => c.lineWidth === 0.6 && c.xs.length === 4)
        ).toHaveLength(2);
    });
    it('leaves sparse history unshaded even when an EPS valuation is available', () => {
        const goog = googConfig();
        const history = {
            symbol: 'GOOG',
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            epsPointInTimeCertified: false,
            prices: [
                { d: '2025-06-02', c: 190 },
                { d: '2026-01-05', c: 250 },
                { d: '2026-11-16', c: 264 },
            ],
            eps: [
                { d: '2025-06-30', v: 15 },
                { d: '2025-12-01', v: -1 },
                { d: '2026-06-30', v: 19.39 },
            ],
        };
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );
        const canvas = makeStubCanvas(672, 226);
        const rendered = renderDecisionChart(
            canvas,
            { config: goog, history, decision, metrics, horizonMode: '2y' },
            {}
        );

        expect(rendered.pastPoints[0].x).toBeGreaterThan(rendered.plotLeft);
        const pastBandFills = canvas.fillCalls.filter(
            (f) => f.minX === rendered.plotLeft && f.maxX === rendered.xToday
        );
        expect(pastBandFills).toHaveLength(0);
    });

    it('uses true PIT valuationHistory without fabricating untracked history or clobbering on EPS basis mismatch', () => {
        const goog = googConfig();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );

        // 1. Basis-mismatch guard: without valuationHistory, GOOG ($10.68 override vs $19.39 GAAP)
        // must refuse eps-corridor and fall back to horizontal-bands.
        const mismatchHistory = {
            symbol: 'GOOG',
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            epsPointInTimeCertified: true,
            prices: [
                { d: '2025-01-06', c: 190 },
                { d: '2026-01-05', c: 250 },
                { d: '2026-11-16', c: 264 },
            ],
            eps: [
                { d: '2025-06-30', v: 10.1 },
                { d: '2026-10-29', v: 19.39 },
            ],
        };
        const mismatchGeo = buildDecisionChartGeometry(
            /** @type {{ horizonMode?: string; padding?: { top: number; right: number; bottom: number; left: number; }; }} */ ({
                config: goog,
                history: mismatchHistory,
                decision,
                metrics,
                horizonMode: '2y',
                width: 672,
                height: 226,
            })
        );
        expect(mismatchGeo.mode).toBe('horizontal-bands');

        // 2. True PIT valuationHistory starting mid-window leaves earlier dates untracked
        // and starts the band fill at firstPitMs (not plotLeft).
        const pitHistory = {
            symbol: 'GOOG',
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            epsPointInTimeCertified: true,
            prices: [
                { d: '2025-01-06', c: 190 },
                { d: '2025-11-10', c: 276 },
                { d: '2025-12-01', c: 310 },
                { d: '2026-11-16', c: 264 },
            ],
            eps: [
                { d: '2025-06-30', v: 10.1 },
                { d: '2026-10-29', v: 19.39 },
            ],
            valuationHistory: [
                { d: '2025-11-14', strongBuy: 155, buy: 192, fair: 248, sell: 279, eps: 10.14 },
                { d: '2026-08-04', strongBuy: 304, buy: 378, fair: 486, sell: 548, eps: 19.94 },
            ],
        };
        const pitCanvas = makeStubCanvas(672, 226);
        const pitGeo = renderDecisionChart(
            pitCanvas,
            { config: goog, history: pitHistory, decision, metrics, horizonMode: '2y' },
            {}
        );
        expect(pitGeo.mode).toBe('pit-valuation');
        expect(pitGeo.valuationPointInTime).toBe(true);
        expect(pitGeo.pastPoints[0].bands).toBeNull();
        expect(pitGeo.pastPoints[1].bands).toBeNull();
        expect(pitGeo.pastPoints[2].bands.buy).toBe(192);
        expect(pitGeo.pastPoints[3].bands.buy).toBe(378);

        const earlyHit = resolveCrosshairHit(pitGeo.pastPoints[0].x, pitGeo);
        expect(earlyHit.zoneLabel).toBe('Untracked');
        expect(earlyHit.epsCaveat).toBeNull();

        const trackedHit = resolveCrosshairHit(pitGeo.pastPoints[2].x, pitGeo);
        expect(trackedHit.zoneLabel).toBe('SELL');

        const clampedLeftPastFills = pitCanvas.fillCalls.filter(
            (f) => f.minX === pitGeo.plotLeft && f.maxX === pitGeo.xToday
        );
        expect(clampedLeftPastFills.length).toBe(0);
        const pitStartX = pitGeo.xPastScale(Date.parse('2025-11-14T00:00:00Z'));
        const alignedPastFills = pitCanvas.fillCalls.filter(
            (f) => Math.abs((f.minX ?? -1) - pitStartX) < 1e-6 && f.maxX === pitGeo.xToday
        );
        expect(alignedPastFills).toHaveLength(5);
        expect(alignedPastFills.every((fill) => fill.globalAlpha === 0.55)).toBe(true);
        expect(
            pitCanvas.fillCalls
                .filter((f) => f.minX === pitGeo.xToday)
                .every((f) => f.globalAlpha === 1)
        ).toBe(true);
        const changeX = pitGeo.xPastScale(Date.parse('2026-08-04T00:00:00Z'));
        expect(pitCanvas.ctx.lineTo).toHaveBeenCalledWith(changeX, pitGeo.yScale(192));
        expect(pitCanvas.ctx.lineTo).toHaveBeenCalledWith(
            pitGeo.xToday,
            Math.max(pitGeo.plotTop, pitGeo.yScale(378))
        );

        // 3. Brand-new ticker (firstPitMs at TODAY) renders zero fake historical band polygons
        const brandNewHistory = {
            ...pitHistory,
            valuationHistory: [
                { d: '2026-11-20', strongBuy: 110, buy: 171, fair: 282, sell: 358, eps: 10.68 },
            ],
        };
        const brandNewCanvas = makeStubCanvas(672, 226);
        const brandNewGeo = renderDecisionChart(
            brandNewCanvas,
            { config: goog, history: brandNewHistory, decision, metrics, horizonMode: '2y' },
            {}
        );
        expect(brandNewGeo.mode).toBe('pit-valuation');
        const anyPastFills = brandNewCanvas.fillCalls.filter(
            (f) => f.maxX !== null && Math.abs(f.maxX - brandNewGeo.xToday) < 1e-6
        );
        expect(anyPastFills.length).toBe(0);
    });

    it('keeps historical P/E available only on hover without altering the Y-domain', () => {
        const goog = googConfig();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );
        const baseHistory = {
            symbol: 'GOOG',
            priceBasis: 'rawClose',
            priceBasisVerified: true,
            epsPointInTimeCertified: true,
            prices: [
                { d: '2025-01-06', c: 190 },
                { d: '2025-06-02', c: 175 },
                { d: '2025-12-01', c: 310 },
                { d: '2026-11-16', c: 264 },
            ],
            eps: [
                { d: '2025-06-30', v: 10.1 },
                { d: '2026-10-29', v: 19.39 },
            ],
            valuationHistory: [
                { d: '2025-11-14', strongBuy: 155, buy: 192, fair: 248, sell: 279, eps: 10.14 },
                { d: '2026-08-04', strongBuy: 304, buy: 378, fair: 486, sell: 548, eps: 19.94 },
            ],
        };
        const geoWithoutRef = buildDecisionChartGeometry(
            /** @type {{ horizonMode?: string; padding?: { top: number; right: number; bottom: number; left: number; }; }} */ ({
                config: goog,
                history: baseHistory,
                decision,
                metrics,
                horizonMode: '2y',
                width: 672,
                height: 226,
            })
        );

        const withRefHistory = {
            ...baseHistory,
            peReferenceHistory: [
                { d: '2025-01-06', p25: 150, median: 180, p75: 220 },
                { d: '2025-06-02', p25: 155, median: 185, p75: 225 },
                // Deliberately extreme post-tracking value to verify both untracked-only clipping & Y-domain immunity
                { d: '2026-01-05', p25: 10, median: 20, p75: 9000 },
            ],
        };
        const canvas = makeStubCanvas(672, 226);
        const geoWithRef = renderDecisionChart(
            canvas,
            { config: goog, history: withRefHistory, decision, metrics, horizonMode: '2y' },
            {}
        );

        expect(geoWithRef.yMin).toBeCloseTo(geoWithoutRef.yMin, 6);
        expect(geoWithRef.yMax).toBeCloseTo(geoWithoutRef.yMax, 6);

        const mutedFill = canvas.fillCalls.find((f) => f.fillStyle === 'rgba(139, 148, 158, 0.10)');
        expect(mutedFill).toBeUndefined();
        const firstTrackedX = geoWithRef.xPastScale(geoWithRef.firstPitMs);
        expect(canvas.fillCalls.some((f) => f.minX !== null && f.minX < firstTrackedX)).toBe(false);

        const untrackedHit = resolveCrosshairHit(geoWithRef.pastPoints[0].x, geoWithRef);
        const untrackedSnap = buildValuationCrosshairSnapshot(untrackedHit, geoWithRef, goog, {});
        expect(untrackedSnap.series.map((s) => s.label)).toEqual(['GOOG', 'Hist P/E']);
        expect(untrackedSnap.series[1].formatted).toContain('P50–75');

        const trackedHit = resolveCrosshairHit(geoWithRef.pastPoints[2].x, geoWithRef);
        const trackedSnap = buildValuationCrosshairSnapshot(trackedHit, geoWithRef, goog, {});
        expect(trackedSnap.series.map((s) => s.label)).toEqual([
            'GOOG',
            'Zone',
            'Sell',
            'Rich',
            'Buy',
            'Deep',
        ]);
    });

    it('renders band and current prices as collision-packed dark pills without bare band labels', () => {
        const goog = googConfig();
        const history = googHistoryFixture();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(
            goog,
            metrics,
            /** @type {{ currentWeight?: number; eventFlags?: any[]; flagsGeneratedAt?: any; }} */ ({
                currentWeight: 0.2,
                nowMs: NOW_MS,
            })
        );

        const canvas = makeStubCanvas(672, 226);
        const geo = renderDecisionChart(
            canvas,
            { config: goog, history, decision, metrics, horizonMode: '2y' },
            {}
        );

        const drawnTextOps = canvas.ops.filter((op) => op[0] === 'fillText');
        const drawnTexts = drawnTextOps.map((op) => String(op[1]));
        expect(drawnTexts).not.toContain('SELL');
        expect(drawnTexts).not.toContain('RICH');
        expect(drawnTexts).not.toContain('BUY');
        expect(drawnTexts).not.toContain('DEEP');

        const centerPrices = drawnTextOps.filter(
            (op) => op[2] >= geo.xToday && op[2] < geo.xToday + 30 && String(op[1]).startsWith('$')
        );
        expect(centerPrices).toHaveLength(5);
        const rows = centerPrices.map((op) => op[3]).sort((a, b) => a - b);
        for (let i = 1; i < rows.length; i++) {
            expect(rows[i] - rows[i - 1]).toBeGreaterThanOrEqual(CHART_FONT_SIZE + 8);
        }
        expect(
            drawnTextOps.some(
                (op) => op[2] > geo.plotLeft && op[2] < geo.xToday && String(op[1]).startsWith('$')
            )
        ).toBe(false);
        const pillBoxes = canvas.ops.filter(
            (op) => op[0] === 'roundRect' && op[2] >= geo.plotTop && op[4] >= CHART_FONT_SIZE + 8
        );
        expect(pillBoxes.length).toBeGreaterThanOrEqual(5);

        // Tightly clustered bands force collision packing while staying inside plotHeight
        const tightCanvas = makeStubCanvas(672, 160);
        const tightDecision = {
            ...decision,
            bands: { strongBuy: 198, buy: 200, fair: 202, sell: 204 },
        };
        const tightGeo = renderDecisionChart(
            tightCanvas,
            { config: goog, history, decision: tightDecision, metrics, horizonMode: '2y' },
            {}
        );
        const tightBandOps = tightCanvas.ops.filter(
            (op) =>
                op[0] === 'fillText' &&
                op[2] > tightGeo.xToday &&
                op[2] < tightGeo.xToday + 30 &&
                String(op[1]).startsWith('$')
        );
        expect(tightBandOps.length).toBe(4);
        expect(
            tightCanvas.ops.some(
                (op) =>
                    op[0] === 'fillText' &&
                    op[2] > tightGeo.plotLeft &&
                    op[2] < tightGeo.xToday &&
                    String(op[1]).startsWith('$')
            )
        ).toBe(true);
        const tightY = tightBandOps.map((op) => op[3]).sort((a, b) => a - b);
        for (let i = 1; i < tightY.length; i++) {
            expect(tightY[i] - tightY[i - 1]).toBeGreaterThanOrEqual(CHART_FONT_SIZE + 8);
        }
    });

    it('renders calendar year-based x-axis ticks consistent with other terminal charts', () => {
        const goog = googConfig();
        const history = googHistoryFixture();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(goog, metrics, { nowMs: NOW_MS });

        const canvas2y = makeStubCanvas(672, 240);
        const geo2y = renderDecisionChart(
            canvas2y,
            { config: goog, history, decision, metrics, horizonMode: '2y' },
            {}
        );
        const xAxisTexts2y = canvas2y.ops
            .filter((op) => op[0] === 'fillText' && op[3] > geo2y.plotBottom)
            .map((op) => String(op[1]));
        const expectedTicks2y = generateYearBasedTicks(geo2y.minPastMs, geo2y.maxFutureMs);
        expect(xAxisTexts2y.length).toBeGreaterThanOrEqual(3);
        expect(xAxisTexts2y).not.toContain('TODAY');
        expect(xAxisTexts2y).not.toContain('-2Y');
        expect(xAxisTexts2y).not.toContain('+2Y');
        expect(
            xAxisTexts2y.every((lbl) => expectedTicks2y.some((t) => String(t.label) === lbl))
        ).toBe(true);

        const fullCanvas = makeStubCanvas(672, 240);
        const geoFull = renderDecisionChart(
            fullCanvas,
            { config: goog, history, decision, metrics, horizonMode: 'full' },
            {}
        );
        const xAxisOpsFull = fullCanvas.ops.filter(
            (op) => op[0] === 'fillText' && op[3] > geoFull.plotBottom
        );
        expect(xAxisOpsFull.length).toBeGreaterThanOrEqual(4);
        for (let i = 1; i < xAxisOpsFull.length; i++) {
            expect(xAxisOpsFull[i][2] - xAxisOpsFull[i - 1][2]).toBeGreaterThanOrEqual(40);
        }
    });

    it.each([
        ['2026-06-15', '2025-06-15', '2027-06-15'],
        ['2024-02-29', '2023-02-28', '2025-02-28'],
        ['2027-12-31', '2026-12-31', '2028-12-31'],
    ])('centers the short window on %s and projects one year', (snapshotDate, start, end) => {
        const canvas = makeStubCanvas(318, 676);
        const geo = renderDecisionChart(canvas, {
            config: { symbol: 'XYZ' },
            decision: { snapshotDate },
            metrics: { price: 100, horizon: 5, outcomes: [{ name: 'Base', totalReturnCagr: 0.1 }] },
            history: {
                prices: [
                    { d: '2022-01-03', c: 60 },
                    { d: start, c: 90 },
                ],
            },
            horizonMode: '1y',
        });
        expect(geo.minPastMs).toBe(Date.parse(start));
        expect(geo.maxFutureMs).toBe(Date.parse(end));
        expect(geo.pastPoints.map((point) => point.d)).toEqual([start]);
        expect(geo.xToday).toBe((geo.plotLeft + geo.plotRight) / 2);
        expect(geo.xTimeScale(geo.minPastMs)).toBe(geo.plotLeft);
        expect(geo.xTimeScale(geo.maxFutureMs)).toBe(geo.plotRight);
        expect(geo.xFutureScale(1)).toBe(geo.plotRight);
        expect(geo.scenarioRays[0].endValue).toBeCloseTo(110);
        expect(geo.horizon).toBe(5);
        expect(canvas.attrs['aria-label']).toContain(`${start} to ${end}`);
    });

    it.each([
        ['1y', 'pinch', 80, '2y', 1],
        ['1y', 'spread', 120, '1y', 0],
        ['1y', 'neutral', 100, '1y', 0],
        ['2y', 'pinch', 80, 'full', 1],
        ['2y', 'spread', 120, '1y', 1],
        ['2y', 'neutral', 100, '2y', 0],
        ['full', 'pinch', 80, 'full', 0],
        ['full', 'spread', 120, '2y', 1],
        ['full', 'neutral', 100, 'full', 0],
    ])(
        '%s + %s gesture at %i%% produces %s with %i horizon callback(s)',
        (initialHorizon, _gesture, endDistance, expectedHorizon, expectedCallbacks) => {
            const goog = googConfig();
            const history = googHistoryFixture();
            const metrics = computeMetrics(goog);
            const decision = evaluateTickerDecision(goog, metrics, { nowMs: NOW_MS });
            const canvas = makeStubCanvas(672, 226);
            let horizonMode = initialHorizon;
            const onHorizonChange = jest.fn((next) => {
                horizonMode = next;
            });
            const emitTouch = (type, touches) => {
                let defaultPrevented = false;
                const event = {
                    touches,
                    preventDefault: () => {
                        defaultPrevented = true;
                    },
                };
                Array.from(canvas.listeners.get(type) || []).forEach((listener) => listener(event));
                return defaultPrevented;
            };
            const points = (distance) => [
                { clientX: 300 - distance / 2, clientY: 100 },
                { clientX: 300 + distance / 2, clientY: 100 },
            ];
            const detach = attachDecisionChartInteractions(canvas, () => ({
                payload: { config: goog, history, decision, metrics, horizonMode },
                colors: {},
                onHorizonChange,
            }));

            expect(emitTouch('touchstart', [{ clientX: 300, clientY: 100 }])).toBe(false);
            expect(emitTouch('touchmove', [{ clientX: 200, clientY: 100 }])).toBe(false);
            expect(emitTouch('touchstart', points(100))).toBe(true);
            expect(emitTouch('touchmove', points(endDistance))).toBe(true);
            expect(emitTouch('touchmove', points(endDistance))).toBe(true);
            expect(emitTouch('touchend', [])).toBe(true);

            expect(horizonMode).toBe(expectedHorizon);
            expect(onHorizonChange).toHaveBeenCalledTimes(expectedCallbacks);

            detach();
            expect(canvas.listeners.get('touchstart').size).toBe(0);
            expect(canvas.listeners.get('touchmove').size).toBe(0);
            expect(canvas.listeners.get('touchend').size).toBe(0);
            expect(canvas.listeners.get('touchcancel').size).toBe(0);
        }
    );

    it('centers price glyphs without moving the current price or its box', () => {
        const canvas = makeStubCanvas(684, 350);
        canvas.ctx.measureText.mockImplementation((text) => ({
            width: String(text).length * 6,
            actualBoundingBoxAscent: 7,
            actualBoundingBoxDescent: 4,
        }));
        const geo = renderDecisionChart(canvas, {
            config: { symbol: 'XYZ', market: { price: 100 } },
            decision: { snapshotDate: '2026-10-24' },
            metrics: { price: 100 },
            history: { prices: [{ d: '2026-10-16', c: 95 }] },
        });
        const box = canvas.ops.find((op) => op[0] === 'roundRect');
        const center = geo.yScale(100);
        expect(box[2] + box[4] / 2).toBeCloseTo(center);
        expect(canvas.ctx.fillText).toHaveBeenCalledWith('$100', box[1] + 4, center + 1.5);
    });

    it('hides dark-box end labels and price pills when showChartLabels is false and redraws on chartLabelsChanged', () => {
        const goog = googConfig();
        const history = googHistoryFixture();
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(goog, metrics, { nowMs: NOW_MS });
        const payload = { config: goog, history, decision, metrics, horizonMode: '2y' };

        try {
            const visibleCanvas = makeStubCanvas(672, 240);
            setShowChartLabels(true);
            renderDecisionChart(visibleCanvas, payload, {});
            const visibleBoxes = visibleCanvas.ops.filter((op) => op[0] === 'roundRect');
            expect(visibleBoxes.length).toBeGreaterThan(0);

            const hiddenCanvas = makeStubCanvas(672, 240);
            setShowChartLabels(false);
            renderDecisionChart(hiddenCanvas, payload, {});
            const hiddenBoxes = hiddenCanvas.ops.filter((op) => op[0] === 'roundRect');
            expect(hiddenBoxes.length).toBe(0);

            const interactiveCanvas = makeStubCanvas(672, 240);
            const detach = attachDecisionChartInteractions(interactiveCanvas, () => ({
                payload,
                colors: {},
            }));
            document.dispatchEvent(
                new CustomEvent('chartLabelsChanged', { detail: { visible: false } })
            );
            expect(interactiveCanvas.ops.filter((op) => op[0] === 'roundRect').length).toBe(0);

            interactiveCanvas.ops.length = 0;
            setShowChartLabels(true);
            document.dispatchEvent(
                new CustomEvent('chartLabelsChanged', { detail: { visible: true } })
            );
            expect(
                interactiveCanvas.ops.filter((op) => op[0] === 'roundRect').length
            ).toBeGreaterThan(0);

            interactiveCanvas.ops.length = 0;
            detach();
            document.dispatchEvent(
                new CustomEvent('chartLabelsChanged', { detail: { visible: false } })
            );
            expect(interactiveCanvas.ops.length).toBe(0);
        } finally {
            setShowChartLabels(true);
        }
    });
});

describe('estimated decision history', () => {
    function payload() {
        const bands = { strongBuy: 65, buy: 80, fair: 99, sell: 110 };
        const dates = [
            '2026-01-07',
            '2026-01-09',
            '2026-01-14',
            '2026-01-21',
            '2026-01-23',
            '2026-01-30',
        ];
        return {
            config: { symbol: 'ABC' },
            decision: { snapshotDate: '2026-01-31', bands },
            metrics: { price: 100, horizon: 5, outcomes: [{ name: 'Base', totalReturnCagr: 0.1 }] },
            history: {
                symbol: 'ABC',
                asOf: '2026-01-31',
                priceBasis: 'rawClose',
                priceBasisVerified: true,
                daily: { bars: dates.map((d) => ({ d, c: 100 })) },
                replay: {
                    symbol: 'ABC',
                    asOf: '2026-01-30',
                    anchor: 100,
                    weeks: [
                        ['2021-05-07', 41],
                        ['2026-01-09', 100],
                    ],
                    rows: [
                        { d: dates[0], source: 'consensus', ...bands },
                        { d: dates[2], source: 'bad', ...bands },
                        { d: dates[3], source: 'thin', ...bands },
                        { d: dates[5], source: 'filed', ...bands },
                    ],
                },
                valuationHistory: [{ d: dates[4], ...bands, fair: 103 }],
            },
        };
    }

    it('labels the dated replay, expires gaps and yields immediately to recorded decisions', () => {
        const item = payload();
        const canvas = makeStubCanvas(672, 300);
        const geometry = renderDecisionChart(canvas, { ...item, horizonMode: 'full' });
        const points = geometry.pastPoints;
        expect(points[0].d).toBe('2021-05-07');
        expect(points.map((p) => p.bands?.fair)).toEqual([
            undefined,
            99,
            99,
            undefined,
            99,
            103,
            103,
        ]);
        expect(geometry.firstPitMs).toBe(Date.parse('2026-01-23'));
        const hit = resolveCrosshairHit(points[2].x, geometry);
        const snap = buildValuationCrosshairSnapshot(hit, geometry, item.config);
        expect(snap.series).toContainEqual(
            expect.objectContaining({ label: 'Street EPS', formatted: '2026-01-07' })
        );
        expect(canvas.attrs['aria-label']).toContain('Reconstructed');
        expect(
            canvas.ops.some((op) => op[0] === 'fillText' && /replay|estimated/i.test(op[1]))
        ).toBe(false);
        expect(geometry.replayRows[1].until).toBe(geometry.firstPitMs);
        expect(geometry.bandToday).toEqual(item.decision.bands);
        const selected = renderDecisionChart(
            canvas,
            { ...item, dateRange: { from: '2026-01-09', to: '2026-01-14' } },
            {},
            hit
        );
        expect(selected.replayRows).toHaveLength(1);
        expect(canvas.attrs['aria-label']).toContain('Replay Street EPS');
    });

    it('keeps the replay separate from PIT and drops unmatched share units or ticker', () => {
        const item = payload();
        item.history.valuationHistory = [];
        const draw = () => renderDecisionChart(makeStubCanvas(), item);
        expect(draw().mode).toBe('replay');
        expect(draw().valuationPointInTime).toBe(false);
        item.history.replay.anchor = 50;
        expect(draw().replayRows).toEqual([]);
        item.history.replay.anchor = 100;
        item.history.replay.symbol = 'XYZ';
        expect(draw().mode).toBe('horizontal-bands');
    });
});
