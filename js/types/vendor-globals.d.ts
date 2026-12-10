// Type-only ambient declarations for the third-party libraries this repo loads
// through <script> tags (vendored UMD bundles under js/vendor/: chart.js,
// chartjs-plugin-datalabels, GSAP, d3 v7, cal-heatmap). Never shipped —
// consumed by `tsc --checkJs` only. Each declaration covers exactly the
// surface first-party code uses; values returned by the untyped vendor
// bundles (d3 bound data, fetched rows) stay `any` on purpose. Declared
// with `var` so the globals are also visible as `globalThis.*` properties
// for the jest tests that reach them through `global.*`. See
// docs/frontend/js-typing-strategy.md.

/** Chart.js v4 surface used by the position and allocation charts. */
interface ChartDataset {
    data: unknown;
    backgroundColor?: unknown;
}

interface ChartInstance {
    canvas: HTMLCanvasElement;
    data: {
        labels: unknown;
        datasets: ChartDataset[];
    };
    update(): void;
    destroy(): void;
    getDatasetMeta(index: number): {
        data: { x: number; y: number; innerRadius: number; outerRadius: number }[];
    };
    // Chart.js plugins and chart-specific state attach arbitrary extra
    // properties to the instance at runtime.
    [key: string]: unknown;
}

declare var Chart: {
    new (context: CanvasRenderingContext2D, config: unknown): ChartInstance;
    getChart(canvas: string | HTMLElement): ChartInstance | undefined;
    register(...plugins: unknown[]): void;
};

/** chartjs-plugin-datalabels global, registered with Chart.register(). */
declare var ChartDataLabels: object;

/** GSAP surface used by the terminal zoom animation and magnetic nav. */
interface GsapTimeline {
    to(
        target: Element | null,
        vars: Record<string, unknown>,
        position?: string | number
    ): GsapTimeline;
}

interface GsapGlobal {
    timeline(vars: { onUpdate?: () => void; onComplete?: () => void }): GsapTimeline;
    to(target: Element | null, vars: Record<string, unknown>): void;
    set(target: Element | null, vars: Record<string, unknown>): void;
}

declare var gsap: GsapGlobal;

interface Window {
    gsap: GsapGlobal;
}

/** d3 v7 surface used by the calendar renderers and dataService. */
interface D3Transition {
    duration(milliseconds: number): D3Transition;
    ease(easing: (t: number) => number): D3Transition;
    attr(name: string, value: string | number): D3Transition;
    style(name: string, value: string | number): D3Transition;
    on(name: string, fn: (this: Element) => void): D3Transition;
}

interface D3Selection {
    select(selector: string | Element | null): D3Selection;
    selectAll(selector: string): D3Selection;
    each(fn: (this: Element, datum: any, index: number) => void): D3Selection;
    attr(name: string): string | null;
    attr(name: string, value: string | number): D3Selection;
    // Bound node data is user-supplied and untyped in the vendored bundle.
    datum(): any;
    append(name: string): D3Selection;
    insert(name: string, before: string): D3Selection;
    text(): string;
    text(value: string | number): D3Selection;
    style(name: string): string;
    style(name: string, value: string | number): D3Selection;
    filter(fn: (this: Element) => boolean): D3Selection;
    transition(): D3Transition;
    remove(): D3Selection;
    empty(): boolean;
}

interface D3LinearScale {
    (value: number): string;
    domain(values: number[]): D3LinearScale;
    range(values: string[]): D3LinearScale;
    clamp(flag: boolean): D3LinearScale;
}

interface D3Global {
    select(selector: string | Element | null): D3Selection;
    csv(url: string, init?: unknown): Promise<any[]>;
    json(url: string, init?: unknown): Promise<any>;
    scaleLinear(): D3LinearScale;
    easeCubicInOut: (t: number) => number;
    easeCubicOut: (t: number) => number;
}

declare var d3: D3Global;

/**
 * Cal-Heatmap surface driven through the SvgRenderer adapter
 * (js/pages/calendar/renderers/SvgRenderer.js). Declared as interface + var
 * (not `declare class`) so the binding is visible on `globalThis.*` for the
 * jest tests that eval the vendored bundle and pin it there.
 */
interface CalHeatmap {
    options?: {
        options?: { animationDuration?: number };
        set?(key: string, value: unknown): void;
    };
    paint(config?: Record<string, unknown>): Promise<unknown>;
    next(n?: number): Promise<unknown>;
    previous(n?: number): Promise<unknown>;
    jumpTo(date: unknown, reset?: unknown): Promise<unknown>;
    on(name: string, fn: (...args: any[]) => void): void;
    destroy(): Promise<unknown> | void;
}

declare var CalHeatmap: {
    new (): CalHeatmap;
    prototype: CalHeatmap;
};

/* ------------------------------------------------------------------ *
 * First-party globals assigned on window by app modules.             *
 * ------------------------------------------------------------------ */

/**
 * Network Information API surface read by js/ui/nav_prefetch.js,
 * js/ui/video_warmup.js, and js/plugins/imagePlugin.js. Not part of the
 * standard DOM lib; vendor-prefixed mirrors included.
 */
interface NetworkInformationLike {
    effectiveType?: string;
    saveData?: boolean;
}

interface Navigator {
    connection?: NetworkInformationLike;
    mozConnection?: NetworkInformationLike;
    webkitConnection?: NetworkInformationLike;
}

/** Pie-chart glass config injected by the position page entry. */
interface PieChartGlassEffectConfig {
    enabled?: boolean;
    opacity?: number;
    thresholds?: unknown[];
    threeD?: { enabled?: boolean; seamOffsetRad?: number };
    liquidGlass?: { distortion?: { overlayColors?: unknown } };
    [key: string]: unknown;
}

/** Ambient canvas engine defined by js/ambient/sketch.js. */
interface SketchGlobal {
    create(config: Record<string, unknown>): any;
}

/** CDN fallback loader defined by js/loader/cdnFallback.js. */
interface CdnLoaderGlobal {
    preconnect(origins: unknown[]): void;
    loadScriptSequential(urls: unknown[], attrs?: unknown): void;
    loadCssWithFallback(href: string): void;
}

/**
 * Glass helpers the position page exposes on window only under
 * NODE_ENV === 'test' (js/pages/position/index.js).
 */
interface TestGlassHelpers {
    [key: string]: (...args: any[]) => any;
}

interface Window {
    pieChartGlassEffect?: PieChartGlassEffectConfig;
    cursorInstances?: { cursor?: unknown };
    Sketch?: SketchGlobal;
    AMBIENT_CONFIG?: Record<string, any>;
    CDNLoader?: CdnLoaderGlobal;
    __SW_FORCE_SW_HOSTNAME__?: string;
    __testGlassHelpers?: TestGlassHelpers;
}

declare var Sketch: SketchGlobal;
