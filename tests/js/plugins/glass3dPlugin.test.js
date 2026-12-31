import { glass3dPlugin } from '@plugins/glass3dPlugin.js';

function createMockCtx() {
    const gradient = () => ({ addColorStop: jest.fn() });
    return {
        save: jest.fn(),
        restore: jest.fn(),
        beginPath: jest.fn(),
        closePath: jest.fn(),
        moveTo: jest.fn(),
        lineTo: jest.fn(),
        arc: jest.fn(),
        ellipse: jest.fn(),
        fill: jest.fn(),
        stroke: jest.fn(),
        translate: jest.fn(),
        scale: jest.fn(),
        clip: jest.fn(),
        fillRect: jest.fn(),
        createRadialGradient: jest.fn(gradient),
        createLinearGradient: jest.fn(gradient),
        filter: '',
        fillStyle: '',
        strokeStyle: '',
        lineWidth: 0,
        globalCompositeOperation: '',
    };
}

function createArc({ x, y, innerRadius, outerRadius, startAngle, endAngle }) {
    return {
        getProps: jest.fn(() => ({ x, y, innerRadius, outerRadius, startAngle, endAngle })),
    };
}

describe('glass3dPlugin', () => {
    let ctx;
    let chart;
    let arcs;

    beforeEach(() => {
        ctx = createMockCtx();
        arcs = [
            createArc({
                x: 120,
                y: 110,
                innerRadius: 50,
                outerRadius: 95,
                startAngle: 0,
                endAngle: Math.PI / 2,
            }),
            createArc({
                x: 120,
                y: 110,
                innerRadius: 50,
                outerRadius: 95,
                startAngle: Math.PI / 2,
                endAngle: Math.PI,
            }),
        ];
        chart = {
            ctx,
            glassPointerTarget: { x: 0.3, y: -0.2 },
            getDatasetMeta: jest.fn(() => ({ data: arcs })),
            chartArea: { top: 0, bottom: 200, left: 0, right: 200 },
        };
        jest.spyOn(global.performance, 'now').mockReturnValue(1000);
        window.pieChartGlassEffect = {
            threeD: /** @type {{ enabled?: boolean; seamOffsetRad?: number; }} */ ({
                depth: { desktop: 18, mobile: 10 },
                reflection: { speed: 0.08, width: 0.25, intensity: 0.3 },
                parallax: { maxOffsetPx: 6, damping: 0.2 },
            }),
        };
    });

    afterEach(() => {
        glass3dPlugin.afterDestroy(chart);
        jest.restoreAllMocks();
    });

    it('should render side walls, shadow, and rim highlight without throwing', () => {
        expect(() =>
            glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, { sideOpacity: { top: 0.6 } })
        ).not.toThrow();
        expect(ctx.beginPath).toHaveBeenCalled();
        expect(ctx.createLinearGradient).toHaveBeenCalled();
    });

    it('should render highlights and reflections after dataset draw', () => {
        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});
        expect(() => glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, {})).not.toThrow();
        expect(ctx.ellipse).toHaveBeenCalled();
    });

    it('should early-exit when disabled', () => {
        const disabledCtx = createMockCtx();
        const disabledChart = {
            ctx: disabledCtx,
            getDatasetMeta: jest.fn(() => ({ data: arcs })),
        };
        glass3dPlugin.beforeDatasetsDraw(disabledChart, { meta: {} }, { enabled: false });
        expect(disabledCtx.beginPath).not.toHaveBeenCalled();
    });

    it('should handle missing dataset meta gracefully', () => {
        const emptyChart = {
            ctx,
            getDatasetMeta: jest.fn(() => null),
        };
        expect(() => glass3dPlugin.beforeDatasetsDraw(emptyChart, { meta: {} }, {})).not.toThrow();
        expect(() => glass3dPlugin.afterDatasetsDraw(emptyChart, { meta: {} }, {})).not.toThrow();
    });

    it('should handle doughnut inner hole rendering', () => {
        const doughnutChart = {
            ctx,
            getDatasetMeta: jest.fn(() => ({ data: arcs })),
            config: { type: 'doughnut' },
        };
        glass3dPlugin.beforeDatasetsDraw(doughnutChart, { meta: {} }, {});
        expect(() =>
            glass3dPlugin.afterDatasetsDraw(doughnutChart, { meta: {} }, {})
        ).not.toThrow();
        // Additional coverage for drawing hole geometry
        expect(ctx.fill).toHaveBeenCalled();
        glass3dPlugin.afterDestroy(doughnutChart);
    });

    it('should render contact-hardening shadow with two passes (sharp + soft)', () => {
        // Track all filter values set during beforeDatasetsDraw
        const filterValues = [];
        let currentFilter = '';
        Object.defineProperty(ctx, 'filter', {
            get() {
                return currentFilter;
            },
            set(v) {
                currentFilter = v;
                if (typeof v === 'string' && v.includes('blur')) {
                    filterValues.push(v);
                }
            },
            configurable: true,
        });
        const origFill = ctx.fill;
        ctx.fill = jest.fn((...args) => origFill(...args));

        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});

        // Shadow should produce two blur passes: a sharp contact shadow and a soft ambient shadow
        expect(filterValues.length).toBeGreaterThanOrEqual(2);

        // Extract blur pixel values
        const blurPixels = filterValues.map((f) => {
            const m = f.match(/blur\((\d+(?:\.\d+)?)px\)/);
            return m ? parseFloat(m[1]) : 0;
        });

        // There should be at least one small blur (contact) and one large blur (ambient)
        const minBlur = Math.min(...blurPixels);
        const maxBlur = Math.max(...blurPixels);
        expect(maxBlur).toBeGreaterThan(minBlur);
        expect(minBlur).toBeLessThan(20); // contact shadow should be tight
        expect(maxBlur).toBeGreaterThanOrEqual(20); // ambient shadow should be soft
    });

    it('should apply Beer-Lambert gradient overlay on each arc slice', () => {
        // Track linear gradients created during afterDatasetsDraw
        const gradientsCreated = [];
        const gradientStub = () => {
            const stops = [];
            const g = {
                addColorStop: jest.fn((offset, color) => stops.push({ offset, color })),
                _stops: stops,
            };
            gradientsCreated.push(g);
            return g;
        };
        ctx.createLinearGradient = jest.fn(gradientStub);
        ctx.createRadialGradient = jest.fn(gradientStub);

        // beforeDatasetsDraw must run first to init state
        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});

        // Reset tracking after beforeDatasetsDraw
        gradientsCreated.length = 0;
        ctx.createLinearGradient.mockClear();

        glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, {});

        // Should create at least one linear gradient per arc slice for Beer-Lambert overlay
        // We have 2 arcs, so expect at least 2 linear gradients used for the overlay
        const linearGradientCalls = ctx.createLinearGradient.mock.calls;
        expect(linearGradientCalls.length).toBeGreaterThanOrEqual(2);

        // Each Beer-Lambert gradient should have stops that include both
        // a lighter (white/transparent) and darker (black/transparent) stop
        const beerLambertGradients = gradientsCreated.filter(
            (g) =>
                g._stops.length >= 2 &&
                g._stops.some((s) => s.color.includes('255, 255, 255')) &&
                g._stops.some((s) => s.color.includes('0, 0, 0'))
        );
        expect(beerLambertGradients.length).toBeGreaterThanOrEqual(2);
    });

    it('should render chromatic dispersion with 3 color-channel rim passes', () => {
        // Track radial gradients and their color stops created during beforeDatasetsDraw
        const radialGradients = [];
        ctx.createRadialGradient = jest.fn((...args) => {
            const stops = [];
            const g = {
                addColorStop: jest.fn((offset, color) => stops.push({ offset, color })),
                _stops: stops,
                _args: args,
            };
            radialGradients.push(g);
            return g;
        });

        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});

        // Find gradients for each spectral channel:
        // sky-blue (outer), electric blue core, lavender (inner)
        const warmGradients = radialGradients.filter((g) =>
            g._stops.some((s) => /rgba?\(70,\s*205,\s*255/.test(s.color))
        );
        const coreGradients = radialGradients.filter((g) =>
            g._stops.some((s) => /rgba?\(80,\s*185,\s*255/.test(s.color))
        );
        const coolGradients = radialGradients.filter((g) =>
            g._stops.some((s) => /rgba?\(90,\s*140,\s*255/.test(s.color))
        );

        // Each spectral channel should have at least one gradient pass
        expect(warmGradients.length).toBeGreaterThanOrEqual(1);
        expect(coreGradients.length).toBeGreaterThanOrEqual(1);
        expect(coolGradients.length).toBeGreaterThanOrEqual(1);

        // The radii should differ between channels (offset creates dispersion)
        // Compare the outer radius arg (index 5) of the warm vs cool gradient
        const redOuterR = warmGradients[0]._args[5];
        const blueOuterR = coolGradients[0]._args[5];
        expect(redOuterR).not.toBe(blueOuterR);
    });

    it('should render a caustic light ring inside the shadow boundary', () => {
        // Count how many blur filter passes drawShadow produces (contact + ambient + caustic)
        const filterValues = [];
        let currentFilter = '';
        Object.defineProperty(ctx, 'filter', {
            get() {
                return currentFilter;
            },
            set(v) {
                currentFilter = v;
                if (typeof v === 'string' && v.includes('blur')) {
                    filterValues.push(v);
                }
            },
            configurable: true,
        });

        // Track radial gradients to find the caustic one
        const radialGradients = [];
        ctx.createRadialGradient = jest.fn((...args) => {
            const stops = [];
            const g = {
                addColorStop: jest.fn((offset, color) => stops.push({ offset, color })),
                _stops: stops,
                _args: args,
            };
            radialGradients.push(g);
            return g;
        });

        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});

        // Should have 3 blur passes: contact shadow, ambient shadow, caustic ring
        expect(filterValues.length).toBeGreaterThanOrEqual(3);

        // The caustic gradient should use a bright color (not pure black)
        // with a ring shape: transparent center, bright band, transparent outer
        const causticGradients = radialGradients.filter((g) => {
            const hasBrightStop = g._stops.some(
                (s) =>
                    s.offset > 0.2 &&
                    s.offset < 0.95 &&
                    /rgba?\(\d+,\s*\d+,\s*255/.test(s.color) &&
                    !s.color.endsWith(', 0)')
            );
            // Must also have a transparent inner region (ring, not filled disc)
            const hasHollowCenter = g._stops.some(
                (s) => s.offset <= 0.5 && s.color.includes(', 0)')
            );
            return hasBrightStop && hasHollowCenter;
        });

        expect(causticGradients.length).toBeGreaterThanOrEqual(1);
    });

    it('should apply Fresnel angle-dependent highlight per arc segment', () => {
        // Track globalAlpha values set during afterDatasetsDraw
        const alphaValues = [];
        let currentAlpha = 1;
        Object.defineProperty(ctx, 'globalAlpha', {
            get() {
                return currentAlpha;
            },
            set(v) {
                currentAlpha = v;
                if (v > 0 && v < 1) {
                    alphaValues.push(v);
                }
            },
            configurable: true,
        });

        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});
        alphaValues.length = 0;

        glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, {});

        // Fresnel highlight should set different alpha values for different arcs
        // (at least 2 arcs in our test setup, each getting a unique Fresnel reflectance)
        expect(alphaValues.length).toBeGreaterThanOrEqual(2);

        // The alpha values should NOT all be the same — Fresnel varies by angle
        const unique = new Set(alphaValues.map((v) => v.toFixed(4)));
        expect(unique.size).toBeGreaterThan(1);
    });

    it('should apply atmospheric back-edge fade on the doughnut face', () => {
        // Track linear gradients created during afterDatasetsDraw
        const linearGradients = [];
        ctx.createLinearGradient = jest.fn((...args) => {
            const stops = [];
            const g = {
                addColorStop: jest.fn((offset, color) => stops.push({ offset, color })),
                _stops: stops,
                _args: args,
            };
            linearGradients.push(g);
            return g;
        });

        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});
        linearGradients.length = 0;
        ctx.createLinearGradient.mockClear();

        glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, {});

        // Find a top-to-bottom gradient where y1 < y2 (top to bottom),
        // with a transparent top and dark bottom stop
        const atmosphericGradients = linearGradients.filter((g) => {
            const [, y1, , y2] = g._args;
            if (y2 <= y1) {
                return false;
            }
            const hasTransparentTop = g._stops.some(
                (s) => s.offset <= 0.1 && s.color.includes('0)')
            );
            const hasDarkBottom = g._stops.some(
                (s) =>
                    s.offset >= 0.8 && /rgba?\(0,\s*0,\s*0/.test(s.color) && !s.color.includes('0)')
            );
            return hasTransparentTop && hasDarkBottom;
        });

        expect(atmosphericGradients.length).toBeGreaterThanOrEqual(1);

        // Should clip to the donut ring (clip() must be called)
        expect(ctx.clip).toHaveBeenCalled();
    });

    it('should render electric trails with alpha taper (fade-in/out)', () => {
        // Track globalAlpha values and lineWidth values during afterDatasetsDraw
        const alphaValues = [];
        const lineWidths = [];
        let currentAlpha = 1;
        Object.defineProperty(ctx, 'globalAlpha', {
            get() {
                return currentAlpha;
            },
            set(v) {
                currentAlpha = v;
                if (v > 0 && v < 1) {
                    alphaValues.push(v);
                }
            },
            configurable: true,
        });
        let currentLineWidth = 0;
        Object.defineProperty(ctx, 'lineWidth', {
            get() {
                return currentLineWidth;
            },
            set(v) {
                currentLineWidth = v;
                if (v > 0) {
                    lineWidths.push(v);
                }
            },
            configurable: true,
        });

        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});
        alphaValues.length = 0;
        lineWidths.length = 0;

        glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, {});

        // Sub-segments should produce many varying alpha values (fade-in/out)
        // 3 arcs × 16 segments = 48 alpha sets, plus Fresnel adds more
        expect(alphaValues.length).toBeGreaterThanOrEqual(20);

        // Alpha values should vary (not all the same) — confirming taper
        const uniqueAlphas = new Set(alphaValues.map((v) => v.toFixed(3)));
        expect(uniqueAlphas.size).toBeGreaterThan(3);

        // Line widths should also vary (thickness taper)
        const uniqueWidths = new Set(lineWidths.map((v) => v.toFixed(3)));
        expect(uniqueWidths.size).toBeGreaterThan(3);
    });

    it('should modulate electric trail brightness by Fresnel grazing angle', () => {
        // Fresnel predicts glancing angles reflect more light → brighter trail segments
        // We capture globalAlpha as a proxy for Fresnel boost (it scales with the effect)
        const alphaValues = [];
        let currentAlpha = 1;
        Object.defineProperty(ctx, 'globalAlpha', {
            get() {
                return currentAlpha;
            },
            set(v) {
                currentAlpha = v;
                if (v > 0 && v < 1) {
                    alphaValues.push(v);
                }
            },
            configurable: true,
        });

        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});
        alphaValues.length = 0;

        glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, {});

        // Trail segments should produce varying alpha values because Fresnel
        // modulates brightness based on the segment's angular position on the torus
        expect(alphaValues.length).toBeGreaterThanOrEqual(10);
        const uniqueAlphas = new Set(alphaValues.map((v) => v.toFixed(3)));
        expect(uniqueAlphas.size).toBeGreaterThan(3);
    });

    it('should parse hex colors correctly for top highlights', () => {
        arcs[0].options = { backgroundColor: '#ff0000' };
        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});
        expect(() => glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, {})).not.toThrow();
    });

    it('should render reflection with Gaussian beam passes and Fresnel blue tint', () => {
        // Track alpha values during afterDatasetsDraw (where drawReflection lives)
        const alphaValues = [];
        let currentAlpha = 1;
        Object.defineProperty(ctx, 'globalAlpha', {
            get() {
                return currentAlpha;
            },
            set(v) {
                currentAlpha = v;
                alphaValues.push(v);
            },
            configurable: true,
        });

        // Track gradients to find blue-tinted Fresnel pass
        const linearGradients = [];
        ctx.createLinearGradient = jest.fn((...args) => {
            const stops = [];
            const g = {
                addColorStop: jest.fn((offset, color) => stops.push({ offset, color })),
                _stops: stops,
                _args: args,
            };
            linearGradients.push(g);
            return g;
        });

        // beforeDatasetsDraw must run first to init state
        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, {});

        // Reset tracking before afterDatasetsDraw
        alphaValues.length = 0;
        linearGradients.length = 0;
        ctx.stroke = jest.fn();

        glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, {});

        // Gaussian beam structure: bloom + core + Fresnel edge = 3 stroke passes
        expect(ctx.stroke.mock.calls.length).toBeGreaterThanOrEqual(3);

        // Each pass has a different alpha (bloom dimmer, core brighter, Fresnel mid)
        const subUnitAlphas = alphaValues.filter((v) => v > 0 && v < 1);
        const uniqueAlphas = new Set(subUnitAlphas.map((v) => v.toFixed(3)));
        expect(uniqueAlphas.size).toBeGreaterThanOrEqual(2);

        // Fresnel edge pass should produce a gradient with blue > red (blue-shifted)
        const blueTintedGradients = linearGradients.filter((g) =>
            g._stops.some((s) => {
                const m = s.color.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
                return m && parseInt(m[3]) > parseInt(m[1]);
            })
        );
        expect(blueTintedGradients.length).toBeGreaterThanOrEqual(1);
    });

    it('should handle edge cases in electric trails (wrap-around reflection, low alpha skipping, default fallbacks)', () => {
        // Trigger default fallbacks by providing minimal config
        const minimalChart = {
            ctx,
            chartArea: { top: 0, bottom: 100, left: 0, right: 100 },
            getDatasetMeta: () => ({
                data: [
                    createArc({
                        x: 50,
                        y: 50,
                        startAngle: 0,
                        endAngle: Math.PI,
                        innerRadius: 5,
                        outerRadius: 10,
                    }),
                ],
            }),
            config: {
                options: {
                    plugins: {
                        glass3d: {
                            enabled: true,
                            // Omitting electric, reflection, fresnel entirely to test ?? fallbacks
                            electric: {},
                            reflection: {},
                            fresnel: {},
                        },
                    },
                },
            },
        };

        // Inject a state with a phase that forces reflStart + reflWidth to wrap around 2π.
        // reflWidth defaults to 0.2, which is 0.2 * 2π = 0.4π.
        // If phase = 0.9, reflStart = 1.8π. 1.8π + 0.4π = 2.2π > 2π.
        glass3dPlugin.beforeDatasetsDraw(
            minimalChart,
            { meta: {} },
            minimalChart.config.options.plugins.glass3d
        );
        const state = minimalChart.$glass3d;
        state.phase = 0.9;

        // Force alpha to be < 0.005 so the 'continue' paths in drawGhostTrailSegments / drawMainTrailSegments are hit.
        // The easiest way is to mock Math.pow to return 0 for the comet fade envelope calculations,
        // which forces cometFade = 0 and consequently alpha = 0.
        const originalPow = Math.pow;
        jest.spyOn(Math, 'pow').mockImplementation((base, exp) => {
            // Check if this is the comet fade calculation (exp 0.6, 0.5, 0.4)
            if (exp === 0.6 || exp === 0.5 || exp === 0.4) {
                return 0; // Forces cometFade to 0
            }
            return originalPow(base, exp);
        });

        // This call should not throw and should internally hit the 'continue' lines
        // and the reflection band wrap-around logic.
        expect(() =>
            glass3dPlugin.afterDatasetsDraw(
                minimalChart,
                { meta: {} },
                minimalChart.config.options.plugins.glass3d
            )
        ).not.toThrow();

        jest.mocked(Math.pow).mockRestore();
        glass3dPlugin.afterDestroy(minimalChart);
    });

    it('should handle edge cases in electric trails (wrap-around reflection, low alpha skipping, default fallbacks)', () => {
        // Trigger default fallbacks by providing minimal config
        const minimalChart = {
            ctx,
            chartArea: { top: 0, bottom: 100, left: 0, right: 100 },
            getDatasetMeta: () => ({
                data: [
                    createArc({
                        x: 50,
                        y: 50,
                        startAngle: 0,
                        endAngle: Math.PI,
                        innerRadius: 5,
                        outerRadius: 10,
                    }),
                ],
            }),
            config: {
                options: {
                    plugins: {
                        glass3d: {
                            enabled: true,
                            // Omitting electric, reflection, fresnel entirely to test ?? fallbacks
                            electric: {},
                            reflection: {},
                            fresnel: {},
                        },
                    },
                },
            },
            draw: jest.fn(),
        };

        glass3dPlugin.beforeDatasetsDraw(
            minimalChart,
            { meta: {} },
            minimalChart.config.options.plugins.glass3d
        );

        const state = minimalChart.$glass3d;
        // Inject a state with a phase that forces reflStart + reflWidth to wrap around 2π.
        state.phase = 0.9;

        // Force alpha to be < 0.005 so the 'continue' paths in drawGhostTrailSegments / drawMainTrailSegments are hit.
        const originalPow = Math.pow;
        jest.spyOn(Math, 'pow').mockImplementation((base, exp) => {
            if (exp === 0.6 || exp === 0.5 || exp === 0.4) {
                return 0; // Forces cometFade to 0
            }
            return originalPow(base, exp);
        });

        // This call should not throw and should internally hit the 'continue' lines
        // and the reflection band wrap-around logic.
        expect(() =>
            glass3dPlugin.afterDatasetsDraw(
                minimalChart,
                { meta: {} },
                minimalChart.config.options.plugins.glass3d
            )
        ).not.toThrow();

        jest.mocked(Math.pow).mockRestore();
        glass3dPlugin.afterDestroy(minimalChart);
    });
});

describe('afterDestroy hook', () => {
    it('should cancel animation frame if it exists', () => {
        const chart = {
            $glass3d: {
                animationFrame: 12345,
            },
        };
        const cancelSpy = jest.spyOn(window, 'cancelAnimationFrame');

        glass3dPlugin.afterDestroy(chart);

        expect(cancelSpy).toHaveBeenCalledWith(12345);
        expect(chart.$glass3d.animationFrame).toBeNull();
        cancelSpy.mockRestore();
    });

    it('should not throw if chart.$glass3d is missing', () => {
        const chart = {};
        expect(() => glass3dPlugin.afterDestroy(chart)).not.toThrow();
    });
});

describe('long-running stability guards', () => {
    it('parks idle draws, wakes once on activity or tab return, and unbinds on destroy', () => {
        const frames = [];
        const raf = jest.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
            frames.push(cb);
            return frames.length;
        });
        const cancel = jest.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {});
        const hidden = jest.spyOn(document, 'hidden', 'get').mockReturnValue(false);
        const now = jest.spyOn(window.performance, 'now').mockReturnValue(100);
        const arc = createArc({
            x: 50,
            y: 50,
            innerRadius: 10,
            outerRadius: 25,
            startAngle: 0,
            endAngle: Math.PI,
        });
        const chart = {
            ctx: createMockCtx(),
            getDatasetMeta: () => ({ data: [arc] }),
            draw: jest.fn(),
        };
        try {
            glass3dPlugin.beforeDatasetsDraw(chart, {}, {});
            frames[0](200);
            expect(chart.draw).toHaveBeenCalledTimes(1);
            frames[1](30100);
            expect(chart.draw).toHaveBeenCalledTimes(1);
            expect(chart.$glass3d.paused).toBe(true);
            // Scheduled data refreshes still draw without restarting the idle loop.
            glass3dPlugin.beforeDatasetsDraw(chart, {}, {});
            expect(raf).toHaveBeenCalledTimes(2);
            now.mockReturnValue(40000);
            window.dispatchEvent(new Event('pointermove'));
            window.dispatchEvent(new Event('keydown'));
            expect(raf).toHaveBeenCalledTimes(3);
            frames[2](40010);
            expect(chart.draw).toHaveBeenCalledTimes(2);
            hidden.mockReturnValue(true);
            document.dispatchEvent(new Event('visibilitychange'));
            expect(cancel).toHaveBeenCalledWith(4);
            hidden.mockReturnValue(false);
            document.dispatchEvent(new Event('visibilitychange'));
            expect(chart.$glass3d.paused).toBe(false);
            expect(raf).toHaveBeenCalledTimes(5);
            glass3dPlugin.afterDestroy(chart);
            window.dispatchEvent(new Event('pointerdown'));
            document.dispatchEvent(new Event('visibilitychange'));
            expect(raf).toHaveBeenCalledTimes(5);
        } finally {
            jest.restoreAllMocks();
        }
    });

    it('keeps ctx.save and ctx.restore balanced when Fresnel alpha drops below threshold', () => {
        const ctx = createMockCtx();
        const arcs = [
            createArc({
                x: 120,
                y: 110,
                innerRadius: 50,
                outerRadius: 95,
                startAngle: 0,
                endAngle: Math.PI / 2,
            }),
        ];
        const chart = {
            ctx,
            glassPointerTarget: { x: 0, y: 0 },
            getDatasetMeta: jest.fn(() => ({ data: arcs })),
            draw: jest.fn(),
        };
        const options = { fresnel: { intensity: 0.01, baseReflectance: 0.01 } };

        glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, options);
        ctx.save.mockClear();
        ctx.restore.mockClear();

        glass3dPlugin.afterDatasetsDraw(chart, { meta: {} }, options);

        expect(ctx.save.mock.calls.length).toBe(ctx.restore.mock.calls.length);
        glass3dPlugin.afterDestroy(chart);
    });

    it('skips draw and resets lastTime while document is hidden and clamps wake delta', () => {
        const rafCallbacks = [];
        const origRaf = window.requestAnimationFrame;
        const origCancel = window.cancelAnimationFrame;
        window.requestAnimationFrame = jest.fn((cb) => {
            rafCallbacks.push(cb);
            return rafCallbacks.length;
        });
        window.cancelAnimationFrame = jest.fn();

        let nowMs = 1000;
        const perfSpy = jest.spyOn(globalThis.performance, 'now').mockImplementation(() => nowMs);

        const ctx = createMockCtx();
        const arcs = [
            createArc({
                x: 120,
                y: 110,
                innerRadius: 50,
                outerRadius: 95,
                startAngle: 0,
                endAngle: Math.PI / 2,
            }),
        ];
        const chart = {
            ctx,
            glassPointerTarget: { x: 0, y: 0 },
            getDatasetMeta: jest.fn(() => ({ data: arcs })),
            draw: jest.fn(),
        };

        const hiddenDescriptor = Object.getOwnPropertyDescriptor(document, 'hidden');
        try {
            glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, { reflection: { speed: 1 } });
            expect(chart.$glass3d.lastTime).toBe(1000);

            Object.defineProperty(document, 'hidden', { configurable: true, value: true });
            rafCallbacks.shift()();
            expect(chart.draw).not.toHaveBeenCalled();
            expect(chart.$glass3d.lastTime).toBeNull();

            // Waking after a long pause clamps delta to <= 0.1s
            Object.defineProperty(document, 'hidden', { configurable: true, value: false });
            nowMs = 2000;
            glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, { reflection: { speed: 1 } });
            nowMs = 602000; // +600s sleep
            glass3dPlugin.beforeDatasetsDraw(chart, { meta: {} }, { reflection: { speed: 1 } });
            expect(chart.$glass3d.continuousPhase).toBeCloseTo(0.1, 5);
        } finally {
            glass3dPlugin.afterDestroy(chart);
            perfSpy.mockRestore();
            if (hiddenDescriptor) {
                Object.defineProperty(document, 'hidden', hiddenDescriptor);
            } else {
                Reflect.deleteProperty(document, 'hidden');
            }
            window.requestAnimationFrame = origRaf;
            window.cancelAnimationFrame = origCancel;
        }
    });
});
