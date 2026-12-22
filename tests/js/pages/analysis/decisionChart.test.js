import fs from 'fs';
import path from 'path';
import {
    CHART_FONT_SIZE,
    DEFAULT_CHART_PADDING,
    attachDecisionChartInteractions,
    buildDecisionChartGeometry,
    buildValuationCrosshairSnapshot,
    computeLogTicks,
    renderDecisionChart,
    resolveCrosshairHit,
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
        strokeStyle: '#000',
        fillStyle: '#000',
        lineWidth: 1,
        setTransform: jest.fn((...args) => ops.push(['setTransform', ...args])),
        clearRect: jest.fn(),
        save: jest.fn(() => {
            stateStack.push({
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
        roundRect: jest.fn((...args) => ops.push(['roundRect', ...args])),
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
    it('selects all three modes and preserves geometric continuity at TODAY with PDD cache EPS', () => {
        const pdd = loadJson('data/analysis/PDD.json');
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
    });

    it('handles full horizon scale break, valid t=T samples, log-ratio symmetry, and yMax_full >= terminalBullTotalValue', () => {
        const goog = loadJson('data/analysis/GOOG.json');
        const googHistory = loadJson('data/analysis/GOOG.history.json');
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
        const rawGoog = loadJson('data/analysis/GOOG.json');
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
        const goog = loadJson('data/analysis/GOOG.json');
        const history = loadJson('data/analysis/GOOG.history.json');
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
        const goog = loadJson('data/analysis/GOOG.json');
        const history = loadJson('data/analysis/GOOG.history.json');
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

        const untrackedPastHit = resolveCrosshairHit(geo.plotLeft + 25, geo);
        const untrackedPastSnap = buildValuationCrosshairSnapshot(untrackedPastHit, geo, goog, {});
        expect(untrackedPastSnap.chartKey).toBe('valuation');
        const expectedUntrackedLabels = untrackedPastHit.peRef
            ? ['GOOG', 'Zone', 'Hist P/E']
            : ['GOOG', 'Zone'];
        expect(untrackedPastSnap.series.map((s) => s.label)).toEqual(expectedUntrackedLabels);

        const trackedPastHit = resolveCrosshairHit(geo.xToday - 15, geo);
        const trackedPastSnap = buildValuationCrosshairSnapshot(trackedPastHit, geo, goog, {});
        expect(trackedPastSnap.series.map((s) => s.label)).toEqual([
            'GOOG',
            'Zone',
            'Sell',
            'Rich',
            'Buy',
            'Deep',
        ]);

        const futureHit = resolveCrosshairHit(geo.xToday + 40, geo);
        const futureSnap = buildValuationCrosshairSnapshot(futureHit, geo, goog, {});
        expect(futureSnap.dateLabel).toContain('Y');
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
            detach();
        } finally {
            setCrosshairExternalUpdate(null);
            global.requestAnimationFrame = origRaf;
        }
    });

    it('harmonizes past zone seams, attenuated future dashed bands, white-alpha TODAY divider, and gradients', () => {
        const goog = loadJson('data/analysis/GOOG.json');
        const history = loadJson('data/analysis/GOOG.history.json');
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

        // Past valuation zone boundaries are stroked as solid 1px semi-transparent seams
        const pastZoneBorders = fallbackCanvas.strokeCalls.filter(
            (c) =>
                c.lineWidth === 1 &&
                c.dash.length === 0 &&
                typeof c.strokeStyle === 'string' &&
                c.strokeStyle.includes('0.48)')
        );
        expect(pastZoneBorders.length).toBe(4);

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
        const gradCanvas = makeStubCanvas(672, 226, { withGradients: true });
        renderDecisionChart(gradCanvas, { config: goog, history, decision, metrics }, {});
        expect(gradCanvas.ctx.createLinearGradient).toHaveBeenCalledTimes(3);
        const gradStrokes = gradCanvas.strokeCalls.filter(
            (c) => c.lineWidth === 1.5 && c.strokeStyle?.type === 'linearGradient'
        );
        expect(gradStrokes.length).toBe(2);
    });

    it('clamps past valuation band fills flush to plotLeft and xToday when weekly prices start after minPastMs', () => {
        const goog = loadJson('data/analysis/GOOG.json');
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
        expect(pastBandFills.length).toBe(5);
    });

    it('uses true PIT valuationHistory without fabricating untracked history or clobbering on EPS basis mismatch', () => {
        const goog = loadJson('data/analysis/GOOG.json');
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
        expect(alignedPastFills.length).toBe(5);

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

    it('renders muted peReferenceHistory strictly on untracked dates without altering Y-domain', () => {
        const goog = loadJson('data/analysis/GOOG.json');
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
        expect(mutedFill).toBeDefined();
        expect(mutedFill.maxX).toBeLessThan(
            geoWithRef.xPastScale(Date.parse('2025-11-14T00:00:00Z'))
        );

        const dottedPeEdges = canvas.strokeCalls.filter(
            (c) => c.dash.length === 2 && c.dash[0] === 2 && c.dash[1] === 3
        );
        expect(dottedPeEdges.length).toBe(2);
        const dashedPeMedian = canvas.strokeCalls.filter(
            (c) => c.dash.length === 2 && c.dash[0] === 4 && c.dash[1] === 3
        );
        expect(dashedPeMedian.length).toBe(1);
        const trackedSeam = canvas.strokeCalls.find(
            (c) => c.dash.length === 2 && c.dash[0] === 2 && c.dash[1] === 4
        );
        expect(trackedSeam).toBeDefined();

        const untrackedHit = resolveCrosshairHit(geoWithRef.pastPoints[0].x, geoWithRef);
        const untrackedSnap = buildValuationCrosshairSnapshot(untrackedHit, geoWithRef, goog, {});
        expect(untrackedSnap.series.map((s) => s.label)).toEqual(['GOOG', 'Zone', 'Hist P/E']);
        expect(untrackedSnap.series[2].formatted).toContain('Med–P75');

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
        const goog = loadJson('data/analysis/GOOG.json');
        const history = loadJson('data/analysis/GOOG.history.json');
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

        const leftBandTexts = drawnTextOps.filter(
            (op) => op[2] > geo.plotLeft && op[2] < geo.xToday && String(op[1]).startsWith('$')
        );
        expect(leftBandTexts.length).toBe(4);
        const sortedLeftY = leftBandTexts.map((op) => op[3]).sort((a, b) => a - b);
        for (let i = 1; i < sortedLeftY.length; i++) {
            expect(sortedLeftY[i] - sortedLeftY[i - 1]).toBeGreaterThanOrEqual(CHART_FONT_SIZE + 8);
        }

        const currentPriceTexts = drawnTextOps.filter(
            (op) => op[2] >= geo.xToday && op[2] < geo.xToday + 30 && String(op[1]).startsWith('$')
        );
        expect(currentPriceTexts.length).toBe(1);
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
                op[2] > tightGeo.plotLeft &&
                op[2] < tightGeo.xToday &&
                String(op[1]).startsWith('$')
        );
        expect(tightBandOps.length).toBe(4);
        const tightY = tightBandOps.map((op) => op[3]).sort((a, b) => a - b);
        for (let i = 1; i < tightY.length; i++) {
            expect(tightY[i] - tightY[i - 1]).toBeGreaterThanOrEqual(CHART_FONT_SIZE + 8);
        }
    });

    it('renders calendar year-based x-axis ticks consistent with other terminal charts', () => {
        const goog = loadJson('data/analysis/GOOG.json');
        const history = loadJson('data/analysis/GOOG.history.json');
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

    it('zooms around the viewport transform, clamps panning, and preserves crosshair time inversion', () => {
        const goog = loadJson('data/analysis/GOOG.json');
        const history = loadJson('data/analysis/GOOG.history.json');
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(goog, metrics, { nowMs: NOW_MS });
        const baseArgs = {
            config: goog,
            history,
            decision,
            metrics,
            horizonMode: '2y',
            width: 672,
            height: 226,
        };
        const base = buildDecisionChartGeometry(baseArgs);
        const zoomed = buildDecisionChartGeometry({
            ...baseArgs,
            viewport: { scale: 2, offsetRatio: -0.25 },
        });
        const sampleTime = Date.parse('2026-05-20T00:00:00Z');
        const expectedX =
            base.plotLeft +
            (base.xPastScale(sampleTime) - base.plotLeft) * 2 -
            base.plotWidth * 0.25;

        expect(zoomed.xPastScale(sampleTime)).toBeCloseTo(expectedX, 6);
        expect(zoomed.minPastMs).toBeGreaterThan(base.minPastMs);
        expect(zoomed.maxFutureMs).toBeLessThan(base.maxFutureMs);
        expect(zoomed.futureCurves[0].t).toBe(0);
        expect(zoomed.futureCurves[zoomed.futureCurves.length - 1].t).toBeLessThan(2);

        const pointerX = zoomed.xToday + (zoomed.plotRight - zoomed.xToday) * 0.5;
        const hit = resolveCrosshairHit(pointerX, zoomed);
        expect(hit.side).toBe('future');
        expect(hit.yearsAhead).toBeCloseTo(zoomed.invertXFuture(pointerX), 6);

        const pastOnly = buildDecisionChartGeometry({
            ...baseArgs,
            viewport: { scale: 2, offsetRatio: 99 },
        });
        expect(pastOnly.viewport.offsetRatio).toBe(0);
        expect(pastOnly.xToday).toBe(pastOnly.plotRight);
        expect(pastOnly.maxFutureMs).toBe(pastOnly.todayMs);
        expect(pastOnly.futureCurves).toEqual([]);
        expect(pastOnly.scenarioRays).toEqual([]);

        const futureOnlyCanvas = makeStubCanvas(672, 226);
        const futureOnly = renderDecisionChart(futureOnlyCanvas, {
            ...baseArgs,
            viewport: { scale: 2, offsetRatio: -99 },
        });
        expect(futureOnly.viewport.offsetRatio).toBe(-1);
        expect(futureOnly.xToday).toBe(futureOnly.plotLeft);
        expect(futureOnly.minPastMs).toBe(futureOnly.todayMs);
        expect(futureOnly.pastPoints).toEqual([]);
        expect(futureOnly.futureCurves.length).toBeGreaterThan(0);
        expect(futureOnlyCanvas.ctx.clip).toHaveBeenCalled();
    });

    it('handles continuous valuation pinch and horizontal pan without hijacking default single-touch gestures', () => {
        const goog = loadJson('data/analysis/GOOG.json');
        const history = loadJson('data/analysis/GOOG.history.json');
        const metrics = computeMetrics(goog);
        const decision = evaluateTickerDecision(goog, metrics, { nowMs: NOW_MS });
        const canvas = makeStubCanvas(672, 226);
        let activeViewport = { scale: 1, offsetRatio: 0 };
        const onViewportChange = jest.fn((next) => {
            activeViewport = next;
        });
        const origRaf = global.requestAnimationFrame;
        global.requestAnimationFrame = (cb) => {
            cb(0);
            return 1;
        };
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

        try {
            const detach = attachDecisionChartInteractions(canvas, () => ({
                payload: {
                    config: goog,
                    history,
                    decision,
                    metrics,
                    horizonMode: '2y',
                    viewport: activeViewport,
                },
                colors: {},
                onViewportChange,
            }));
            expect(
                emitTouch('touchstart', [
                    { clientX: 100, clientY: 100 },
                    { clientX: 200, clientY: 100 },
                ])
            ).toBe(true);
            expect(
                emitTouch('touchmove', [
                    { clientX: 50, clientY: 100 },
                    { clientX: 250, clientY: 100 },
                ])
            ).toBe(true);
            expect(activeViewport.scale).toBe(2);
            expect(onViewportChange).toHaveBeenLastCalledWith(activeViewport);

            emitTouch('touchend', []);
            emitTouch('touchstart', [{ clientX: 400, clientY: 100 }]);
            const offsetBeforePan = activeViewport.offsetRatio;
            expect(emitTouch('touchmove', [{ clientX: 350, clientY: 102 }])).toBe(true);
            expect(activeViewport.scale).toBe(2);
            expect(activeViewport.offsetRatio).toBeLessThan(offsetBeforePan);
            emitTouch('touchend', []);

            activeViewport = { scale: 1, offsetRatio: 0 };
            expect(emitTouch('touchstart', [{ clientX: 300, clientY: 100 }])).toBe(false);
            expect(emitTouch('touchmove', [{ clientX: 200, clientY: 100 }])).toBe(false);
            detach();
            expect(canvas.listeners.get('touchstart').size).toBe(0);
            expect(canvas.listeners.get('touchmove').size).toBe(0);
            expect(canvas.listeners.get('touchend').size).toBe(0);
            expect(canvas.listeners.get('touchcancel').size).toBe(0);
        } finally {
            global.requestAnimationFrame = origRaf;
        }
    });

    it('hides dark-box end labels and price pills when showChartLabels is false and redraws on chartLabelsChanged', () => {
        const goog = loadJson('data/analysis/GOOG.json');
        const history = loadJson('data/analysis/GOOG.history.json');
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
