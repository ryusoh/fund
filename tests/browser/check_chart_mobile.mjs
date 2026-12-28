/**
 * Mobile chart render gate: every terminal chart must paint when reached the
 * way a phone user reaches it — by swiping, not by typing `plot` commands.
 *
 * Below 768px the terminal input is `display:none`; charts switch through
 * `js/pages/terminal/mobileControls.js`, a second activation path that can
 * bypass whatever the `plot` handler does on the way in (notably the lazy
 * `performanceSeries` gate — its five renderers clear the canvas and draw
 * nothing when the series is empty). The desktop crosshair gate cannot see
 * that class of regression, so this one drives the real gesture path.
 *
 * Assertions per chart:
 *   1. the swipe actually changed `transactionState.activeChart`;
 *   2. the chart pane is visible and the canvas has a layout box;
 *   3. the chart canvas painted pixels;
 *   4. no page error / console error while the chart was open.
 *
 * After the 19 plot charts it keeps swiping into the per-ticker valuation tail
 * and asserts that `#analysisSection` is revealed, the plot pane is hidden, the
 * decision canvas painted **in the same CSS box as the plot charts**, Gate 1
 * (thesis broken) tickers are absent, and the order is holdings first then
 * watchlist (computed from `data/analysis/index.json` + `data/holdings_details.json`,
 * not from the app). The final valuation view also exercises real CDP discrete
 * horizon gestures, long-press label toggles at all three horizons, all twelve plot
 * range × prior valuation horizon round trips, immediate external-Balance swipe
 * synchronization, and ordinary swipe navigation.
 * `--only` skips valuation passes.
 *
 * A chart that paints nothing because a `/data/` request 404ed is reported as
 * SKIP (the stacked-area family reads gitignored `data/output/figures/*.json`
 * pipeline output); `--require-data` turns that SKIP into a failure for runs
 * that regenerated the fixtures (`make chart-data-fixtures`).
 *
 * `--measure` additionally prints, per chart, the idle full-canvas render count,
 * overlay-layer repaint rate and CDP main-thread `TaskDuration` share. Those are
 * informational: headless software raster is not a phone GPU, but a glow chart
 * that re-renders the full canvas at animation rate shows up as chartRenders/s.
 *
 * Usage:
 *   node tests/browser/check_chart_mobile.mjs [--port N] [--only performance,beta]
 *                                       [--require-data] [--measure]
 *   make chart-mobile-check
 *   make chart-mobile-check ARGS="--require-data"
 */
import { parseArgs, requireCoverage } from './chart_options.mjs';
import { swipe } from './swipe.mjs';
import { chromium } from 'playwright';
import { startDevServer } from '../../scripts/browser/browser_runtime.mjs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const VIEWPORT = { width: 390, height: 844 };
const DEVICE_SCALE_FACTOR = 3;

// An independent expectation for each step of the mobile carousel. Its
// navigation order differs from the desktop command list.
const MOBILE_CHARTS = [
    'contribution',
    'performance',
    'drawdown',
    'drawdownAbs',
    'composition',
    'compositionAbs',
    'pe',
    'fx',
    'yield',
    'rolling',
    'sectors',
    'sectorsAbs',
    'geography',
    'geographyAbs',
    'marketcap',
    'marketcapAbs',
    'concentration',
    'volatility',
    'beta',
];

/**
 * Installed before page scripts: count full-canvas clears per canvas (one per
 * chart render / overlay repaint) and record failed fetches with their URL, so
 * a blank chart can be traced to its missing fixture.
 */
function instrumentPage() {
    window.__mobileChartCheck = { chartRenders: 0, overlayClears: 0, fetchFailures: [] };
    const state = window.__mobileChartCheck;
    const proto = window.CanvasRenderingContext2D.prototype;
    const original = proto.clearRect;
    proto.clearRect = function (...args) {
        const id = this.canvas && this.canvas.id;
        if (
            id === 'runningAmountCanvas' &&
            args[0] === 0 &&
            args[1] === 0 &&
            args[2] >= 50 &&
            args[3] >= 50
        ) {
            state.chartRenders += 1;
        } else if (id === 'runningAmountOverlay') {
            state.overlayClears += 1;
        }
        return original.apply(this, args);
    };
    const originalFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
        const response = await originalFetch(input, init);
        if (!response.ok) {
            const url = typeof input === 'string' ? input : (input && input.url) || String(input);
            state.fetchFailures.push({ url, status: response.status });
        }
        return response;
    };
}

const swipeLeft = (page) => swipe(page, VIEWPORT, true);
const swipeRight = (page) => swipe(page, VIEWPORT, false);

async function waitForChartRender(page, timeoutMs = 4000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
        const renders = await page.evaluate(() => window.__mobileChartCheck.chartRenders);
        if (renders > 0) {
            return true;
        }
        await sleep(50);
    }
    return false;
}

/** Read the state the assertions need for the chart that is open right now. */
async function readChartState(page) {
    return page.evaluate(() => {
        const base = document.querySelector('#runningAmountCanvas');
        const section = document.getElementById('runningAmountSection');
        if (!base || !section) {
            return { error: 'chart canvas or pane missing' };
        }
        const width = base.width;
        const height = base.height;
        let painted = 0;
        if (width > 0 && height > 0) {
            // Sample every 7th pixel: the gate needs "painted or not", not an
            // exact pixel count, and a full scan of a 2 MP canvas is slow.
            const data = base.getContext('2d').getImageData(0, 0, width, height).data;
            for (let i = 3; i < data.length; i += 4 * 7) {
                if (data[i] !== 0) {
                    painted += 1;
                }
            }
        }
        const box = base.getBoundingClientRect();
        return {
            painted,
            cssWidth: Math.round(box.width),
            cssHeight: Math.round(box.height),
            paneHidden: section.classList.contains('is-hidden'),
        };
    });
}

async function readActiveChart(page) {
    return page.evaluate(async () => {
        const { transactionState } = await import('/js/transactions/state.js');
        return transactionState.activeChart;
    });
}

async function readChartDateRange(page) {
    return page.evaluate(async () => {
        const { transactionState } = await import('/js/transactions/state.js');
        return { ...transactionState.chartDateRange };
    });
}

async function readPlotTimeLayout(page, chartKey) {
    return page.evaluate(async (key) => {
        const { chartLayouts } = await import('/js/transactions/chart/state.js');
        const layout = chartLayouts[key];
        return layout ? { minTime: layout.minTime, maxTime: layout.maxTime } : null;
    }, chartKey);
}

/**
 * Expected valuation order, derived independently of the app: held positions
 * first (index order), then watchlist tickers. Mirrors lab.js `normalizeConfig`,
 * where holdings_details shares win over the analysis config's own position.
 */
async function readExpectedValuationSymbols(base) {
    try {
        const [index, holdings] = await Promise.all([
            fetch(`${base}/data/analysis/index.json`).then((res) => (res.ok ? res.json() : null)),
            fetch(`${base}/data/holdings_details.json`).then((res) => (res.ok ? res.json() : null)),
        ]);
        const entries = Array.isArray(index?.tickers) ? index.tickers : [];
        const held = [];
        const watchlist = [];
        for (const entry of entries) {
            const symbol = String(entry.symbol || '').toUpperCase();
            if (!symbol) {
                continue;
            }
            const config = entry.path
                ? await fetch(`${base}/${String(entry.path).replace(/^\.\.\//, '')}`)
                      .then((res) => (res.ok ? res.json() : null))
                      .catch(() => null)
                : null;
            const shares = holdings?.[symbol]?.shares ?? config?.position?.shares;
            (Number(shares) > 0 ? held : watchlist).push(symbol);
        }
        return [...held, ...watchlist];
    } catch {
        return [];
    }
}

/** Poll the page until the valuation lab has loaded its carousel symbols. */
async function waitForValuationSymbols(page, timeoutMs = 12000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
        const symbols = await page.evaluate(async () => {
            try {
                const lab = await import('/js/pages/analysis/lab.js');
                return lab.getValuationSymbols();
            } catch {
                return [];
            }
        });
        if (Array.isArray(symbols) && symbols.length > 0) {
            return symbols;
        }
        await sleep(200);
    }
    return [];
}

/** State of the valuation pane after a swipe past the plot charts. */
async function readValuationState(page) {
    return page.evaluate(async () => {
        const section = document.getElementById('analysisSection');
        const plot = document.getElementById('runningAmountSection');
        const canvas = document.getElementById('decisionChartCanvas');
        if (!section || !plot || !canvas) {
            return { error: 'valuation pane, plot pane or decision canvas missing' };
        }
        let painted = 0;
        if (canvas.width > 0 && canvas.height > 0) {
            const data = canvas
                .getContext('2d')
                .getImageData(0, 0, canvas.width, canvas.height).data;
            for (let i = 3; i < data.length; i += 4 * 9) {
                if (data[i] !== 0) {
                    painted += 1;
                }
            }
        }
        let active = null;
        let horizon = null;
        let showLabels = null;
        try {
            const lab = await import('/js/pages/analysis/lab.js');
            const { transactionState } = await import('/js/transactions/state.js');
            active = lab.getActiveAnalysisConfig()?.symbol || null;
            horizon = lab.getActiveAnalysisHorizonMode();
            showLabels = transactionState.showChartLabels !== false;
        } catch {
            active = null;
        }
        const note = section.querySelector('#decisionChartNote');
        const box = canvas.getBoundingClientRect();
        return {
            active,
            horizon,
            description: canvas.getAttribute('aria-label'),
            showLabels,
            painted,
            noteVisible: Boolean(note && !note.classList.contains('is-hidden')),
            noteChars: note ? note.textContent.trim().length : 0,
            analysisVisible: !section.classList.contains('is-hidden'),
            plotHidden: plot.classList.contains('is-hidden'),
            canvasWidth: Math.round(box.width),
            canvasHeight: Math.round(box.height),
        };
    });
}

/** Dispatch one real touch gesture through Chromium's input pipeline. */
async function dispatchTouchGesture(page, startPoints, movePoints = null, holdMs = 0) {
    const cdp = await page.context().newCDPSession(page);
    try {
        await cdp.send('Input.dispatchTouchEvent', {
            type: 'touchStart',
            touchPoints: startPoints,
        });
        if (holdMs > 0) {
            await sleep(holdMs);
        }
        if (movePoints) {
            await cdp.send('Input.dispatchTouchEvent', {
                type: 'touchMove',
                touchPoints: movePoints,
            });
        }
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    } finally {
        await cdp.detach();
    }
}

/** Reproduce full -> valuation full -> full without programmatically setting either state. */
async function checkGestureDrivenFullRoundTrip(page, symbol) {
    const failures = [];
    await swipeLeft(page);
    await sleep(500);
    const plotCanvas = await page.locator('#runningAmountCanvas').boundingBox();
    if (!plotCanvas) {
        return ['gesture-only round trip: plot canvas has no layout box'];
    }
    const plotX = plotCanvas.x + plotCanvas.width / 2;
    const plotY = plotCanvas.y + plotCanvas.height / 2;
    const plotPoints = (halfWidth) => [
        { x: plotX - halfWidth, y: plotY, id: 0 },
        { x: plotX + halfWidth, y: plotY, id: 1 },
    ];
    await dispatchTouchGesture(page, plotPoints(50), plotPoints(25));
    await sleep(500);
    const fullRange = await readChartDateRange(page);
    const before = await readPlotTimeLayout(page, 'contribution');
    if (fullRange.from !== null || fullRange.to !== null || !before) {
        failures.push('real plot pinch did not produce the all-time/full rendered state');
    }

    await swipeRight(page);
    await sleep(500);
    const entered = await readValuationState(page);
    if (
        entered.active !== symbol ||
        entered.horizon !== 'full' ||
        (await readChartDateRange(page)).from !== null
    ) {
        failures.push('real swipe from full did not enter the expected valuation state');
    }
    const valuationCanvas = await page.locator('#decisionChartCanvas').boundingBox();
    if (!valuationCanvas) {
        failures.push('gesture-only round trip: valuation canvas has no layout box');
        return failures;
    }
    const valuationX = valuationCanvas.x + valuationCanvas.width / 2;
    const valuationY = valuationCanvas.y + valuationCanvas.height / 2;
    const valuationPoints = (halfWidth) => [
        { x: valuationX - halfWidth, y: valuationY, id: 0 },
        { x: valuationX + halfWidth, y: valuationY, id: 1 },
    ];
    await dispatchTouchGesture(page, valuationPoints(50), valuationPoints(25));
    await sleep(500);
    if ((await readValuationState(page)).horizon !== 'full') {
        failures.push('real valuation pinch did not select full horizon');
    }

    await swipeLeft(page);
    await sleep(500);
    const returnedRange = await readChartDateRange(page);
    const after = await readPlotTimeLayout(page, 'contribution');
    if (returnedRange.from !== null || returnedRange.to !== null) {
        failures.push(`full range reset after valuation: ${JSON.stringify(returnedRange)}`);
    }
    if (!before || !after || before.minTime !== after.minTime || before.maxTime !== after.maxTime) {
        failures.push(
            `rendered full range changed after valuation: ${JSON.stringify({ before, after })}`
        );
    }
    console.log(
        `${failures.length === 0 ? 'PASS' : 'FAIL'} gesture-only full ↔ valuation full ↔ full${
            failures.length ? ` — ${failures.join('; ')}` : ''
        }`
    );
    return failures;
}

/** Externally opened plots must determine the very next swipe, with no settling delay. */
async function checkExternalBalanceImmediateSwipe(page) {
    const failures = [];
    const attempts = 5;
    const activateExternalPlot = async (chart) => {
        await page.evaluate(async (chartKey) => {
            const { setActiveChart } = await import('/js/transactions/state.js');
            const { showOnlyTerminalPane } = await import('/js/transactions/paneVisibility.js');
            setActiveChart(chartKey);
            showOnlyTerminalPane('plot');
        }, chart);
    };

    for (let attempt = 0; attempt < attempts; attempt += 1) {
        // Start each repetition at Beta, then move the internal carousel index
        // to Volatility before an external path opens Balance directly.
        await activateExternalPlot('beta');
        await swipeRight(page);
        await sleep(150);
        if ((await readActiveChart(page)) !== 'volatility') {
            failures.push(`attempt ${attempt + 1}: could not align the carousel to Volatility`);
            continue;
        }

        await activateExternalPlot('contribution');
        await swipeLeft(page);
        await sleep(150);
        const active = await readActiveChart(page);
        if (active !== 'performance') {
            failures.push(
                `attempt ${attempt + 1}: external Balance then immediate left swipe showed ${active}`
            );
        }
    }

    // The valuation pass begins with a left swipe; this external activation also
    // verifies that its touch start synchronizes from Beta before advancing.
    await activateExternalPlot('beta');
    console.log(
        `${failures.length === 0 ? 'PASS' : 'FAIL'} external Balance immediate-swipe resynchronization ${
            attempts - failures.length
        }/${attempts}${failures.length ? ` — ${failures.join('; ')}` : ''}`
    );
    return failures;
}

/** Every plot range × prior valuation horizon gets a real two-way carousel trip. */
async function checkCrossChartStateMatrix(page, symbol) {
    const rangeCases = await page.evaluate(async () => {
        const { INITIAL_CHART_DATE_RANGE } = await import('/js/config.js');
        return [
            { name: 'all-time/full', horizon: 'full', range: { from: null, to: null } },
            { name: 'default', horizon: '2y', range: { ...INITIAL_CHART_DATE_RANGE } },
            {
                name: 'YTD',
                horizon: '1y',
                range: { from: `${new Date().getFullYear()}-01-01`, to: null },
            },
            { name: 'custom', range: { from: '2025-02-03', to: '2025-11-19' } },
        ];
    });
    const failures = [];
    let passed = 0;
    const sameRange = (a, b) =>
        (a?.from || null) === (b?.from || null) && (a?.to || null) === (b?.to || null);

    // This gesture-only reproduction aligns the carousel to Balance. Each
    // setup-assisted matrix iteration below leaves it there as well.
    failures.push(...(await checkGestureDrivenFullRoundTrip(page, symbol)));
    if ((await readActiveChart(page)) !== 'contribution') {
        failures.push('could not align the state matrix to the Balance chart');
    }

    const priorHorizons = ['full', '1y', '2y'];
    for (const { name, range, horizon } of rangeCases) {
        for (const priorHorizon of priorHorizons) {
            const expectedEntryHorizon = horizon || priorHorizon;
            const label = `${name} + prior valuation ${priorHorizon} → valuation ${expectedEntryHorizon}`;
            const caseFailures = [];
            await page.evaluate(
                async ({ ticker, horizonMode, plotRange, preset }) => {
                    const { openTickerValuation } =
                        await import('/js/transactions/terminal/handlers/analysis.js');
                    const { setActiveChart, setChartDateRange } =
                        await import('/js/transactions/state.js');
                    const { updateContextYearFromRange } =
                        await import('/js/transactions/terminal/dateUtils.js');
                    const { showOnlyTerminalPane } =
                        await import('/js/transactions/paneVisibility.js');
                    await openTickerValuation(ticker, { horizonMode });
                    setChartDateRange(plotRange, { preset });
                    updateContextYearFromRange(plotRange);
                    setActiveChart('contribution');
                    showOnlyTerminalPane('plot');
                },
                {
                    ticker: symbol,
                    horizonMode: priorHorizon,
                    plotRange: range,
                    preset: Boolean(horizon),
                }
            );
            await sleep(150);

            await swipeRight(page);
            await sleep(500);
            const entered = await readValuationState(page);
            const rangeDuring = await readChartDateRange(page);
            if (
                entered.active !== symbol ||
                entered.horizon !== expectedEntryHorizon ||
                !entered.analysisVisible ||
                !entered.plotHidden
            ) {
                caseFailures.push(
                    `wrong valuation state after entering: ${JSON.stringify(entered)}`
                );
            }
            if (!sameRange(rangeDuring, range)) {
                caseFailures.push(`plot range changed on entry: ${JSON.stringify(rangeDuring)}`);
            }

            await swipeLeft(page);
            await sleep(500);
            const activeChart = await readActiveChart(page);
            const rangeAfter = await readChartDateRange(page);
            const exited = await readValuationState(page);
            if (activeChart !== 'contribution' || exited.analysisVisible || exited.plotHidden) {
                caseFailures.push('did not return to the Balance plot pane');
            }
            if (!sameRange(rangeAfter, range)) {
                caseFailures.push(`plot range changed on return: ${JSON.stringify(rangeAfter)}`);
            }

            if (caseFailures.length === 0) {
                passed += 1;
            } else {
                failures.push(...caseFailures.map((failure) => `${label}: ${failure}`));
            }
            console.log(
                `${caseFailures.length === 0 ? 'PASS' : 'FAIL'} cross-chart ${label}${
                    caseFailures.length ? ` — ${caseFailures.join('; ')}` : ''
                }`
            );
        }
    }
    return { failures, passed, total: rangeCases.length * priorHorizons.length };
}

/** Spread on the ticker, verify YTD on Balance, then repeat from Balance. */
async function checkShortRoundTrip(page, symbol, neighbor, points, errors) {
    const ytd = await page.evaluate(() => `${new Date().getFullYear()}-01-01`);
    const checkShort = async (ticker) => {
        const view = await readValuationState(page);
        const range = await readChartDateRange(page);
        const dates = view.description?.match(/(\d{4})-(\d\d-\d\d) to (\d{4})-(\d\d-\d\d)/);
        if (
            view.active !== ticker ||
            view.horizon !== '1y' ||
            !view.painted ||
            range.from !== ytd ||
            range.to !== null ||
            !dates ||
            Number(dates[3]) - Number(dates[1]) !== 2 ||
            dates[2] !== dates[4]
        ) {
            errors.push(`expected ±1 year and YTD: ${JSON.stringify({ view, range })}`);
        }
    };
    await dispatchTouchGesture(page, points(50), points(100));
    await checkShort(symbol);
    if (neighbor) {
        await swipeRight(page);
        await sleep(500);
        await checkShort(neighbor);
        await swipeLeft(page);
        await sleep(500);
        await checkShort(symbol);
    }
    for (const visible of [false, true]) {
        await dispatchTouchGesture(page, [points(0)[0]], null, 550);
        if ((await readValuationState(page)).showLabels !== visible) {
            errors.push('long press did not toggle labels at the short horizon');
        }
    }
    await swipeLeft(page);
    await sleep(500);
    const returned = await readPlotTimeLayout(page, 'contribution');
    if (
        (await readActiveChart(page)) !== 'contribution' ||
        (await readChartDateRange(page)).from !== ytd
    ) {
        errors.push('short horizon did not return to Balance at YTD');
    }
    await dispatchTouchGesture(page, points(100), points(50));
    await sleep(500);
    const wider = await readPlotTimeLayout(page, 'contribution');
    await dispatchTouchGesture(page, points(50), points(100));
    await sleep(500);
    const direct = await readPlotTimeLayout(page, 'contribution');
    if (
        !returned ||
        !wider ||
        !direct ||
        wider.minTime >= returned.minTime ||
        returned.minTime !== direct.minTime ||
        returned.maxTime !== direct.maxTime
    ) {
        errors.push(`YTD time axes differ: ${JSON.stringify({ returned, wider, direct })}`);
    }
    await swipeRight(page);
    await sleep(500);
    await checkShort(symbol);
    await dispatchTouchGesture(page, points(100), points(50));
    if ((await readValuationState(page)).horizon !== '2y') {
        errors.push('pinch from the short horizon skipped the default');
    }
}

/** Exercise valuation interactions and state parity after the real carousel pass. */
async function checkValuationTouchParity(page, symbols, errors) {
    const symbol = symbols[symbols.length - 1];
    errors.length = 0;
    const failures = [];
    await page.evaluate(async () => {
        const { setShowChartLabels } = await import('/js/transactions/state.js');
        setShowChartLabels(true);
    });
    const matrix = await checkCrossChartStateMatrix(page, symbol);
    failures.push(...matrix.failures);

    // The matrix finishes on Balance with valuation at 2y; enter through the
    // real carousel so the remaining gesture checks start from a known state.
    await swipeRight(page);
    await sleep(500);
    const initial = await readValuationState(page);
    if (initial.active !== symbol || initial.horizon !== '2y') {
        failures.push('did not enter the expected 2y valuation after the state matrix');
    }
    const canvas = await page.locator('#decisionChartCanvas').boundingBox();
    if (!canvas) {
        console.log('FAIL valuation interaction parity — decision canvas has no layout box');
        return ['decision canvas has no layout box for touch checks'];
    }
    const x = canvas.x + canvas.width / 2;
    const y = canvas.y + canvas.height / 2;
    const points = (halfWidth) => [
        { x: x - halfWidth, y, id: 0 },
        { x: x + halfWidth, y, id: 1 },
    ];

    await dispatchTouchGesture(page, points(100), points(50));
    await sleep(150);
    const full = await readValuationState(page);
    if (full.horizon !== 'full') {
        failures.push('pinch did not switch the decision chart to its full horizon');
    }

    await page.evaluate(async () => {
        const { showOnlyTerminalPane } = await import('/js/transactions/paneVisibility.js');
        showOnlyTerminalPane('plot');
    });
    const plotVisit = await readValuationState(page);
    if (plotVisit.analysisVisible || plotVisit.plotHidden) {
        failures.push('plot-pane transition did not switch visible panes');
    }
    await page.evaluate(async (ticker) => {
        const { openTickerValuation } =
            await import('/js/transactions/terminal/handlers/analysis.js');
        await openTickerValuation(ticker);
    }, symbol);
    await sleep(150);
    const returned = await readValuationState(page);
    if (returned.active !== symbol || returned.horizon !== 'full') {
        failures.push('full horizon did not survive the plot-pane trip');
    }

    await dispatchTouchGesture(page, points(50), points(100));
    await sleep(150);
    const twoYear = await readValuationState(page);
    if (twoYear.horizon !== '2y') {
        failures.push('spread did not switch the decision chart to its 2-year horizon');
    }

    await dispatchTouchGesture(page, [{ x, y, id: 0 }], null, 550);
    const labelsHidden = await readValuationState(page);
    if (labelsHidden.showLabels !== false) {
        failures.push('long press did not hide valuation labels');
    }
    await dispatchTouchGesture(page, [{ x, y, id: 0 }], null, 550);
    const labelsRestored = await readValuationState(page);
    if (labelsRestored.showLabels !== true) {
        failures.push('second long press did not restore valuation labels');
    }

    await checkShortRoundTrip(page, symbol, symbols[symbols.length - 2], points, failures);

    await dispatchTouchGesture(page, points(100), points(50));
    await sleep(150);
    const beforeSwipe = await readValuationState(page);
    if (beforeSwipe.horizon !== 'full') {
        failures.push('second pinch did not restore the full horizon');
    }
    await dispatchTouchGesture(page, [{ x, y, id: 0 }], null, 550);
    const fullLabelsHidden = await readValuationState(page);
    if (fullLabelsHidden.showLabels !== false || fullLabelsHidden.horizon !== 'full') {
        failures.push('long press did not hide labels at full horizon');
    }
    await dispatchTouchGesture(page, [{ x, y, id: 0 }], null, 550);
    const fullLabelsRestored = await readValuationState(page);
    if (fullLabelsRestored.showLabels !== true || fullLabelsRestored.horizon !== 'full') {
        failures.push('second long press did not restore labels at full horizon');
    }

    await swipeLeft(page);
    await sleep(500);
    const swiped = await readValuationState(page);
    const activeChart = await readActiveChart(page);
    if (swiped.analysisVisible || swiped.plotHidden || activeChart !== 'contribution') {
        failures.push('ordinary swipe did not wrap to the first plot chart at full horizon');
    }
    for (const message of errors.filter((text) => !text.includes('Failed to load resource'))) {
        failures.push(`page error: ${message}`);
    }
    const status = failures.length === 0 ? 'PASS' : 'FAIL';
    console.log(
        `${status} valuation interaction parity ${JSON.stringify({
            rangeHorizonRoundTrips: `${matrix.passed}/${matrix.total}`,
            horizons: [full.horizon, returned.horizon, twoYear.horizon, beforeSwipe.horizon],
            longPressLabels: [
                labelsHidden.showLabels,
                labelsRestored.showLabels,
                fullLabelsHidden.showLabels,
                fullLabelsRestored.showLabels,
            ],
            swipeTarget: activeChart,
        })}${failures.length ? ` — ${failures.join('; ')}` : ''}`
    );
    return failures;
}

/** Idle cost of the open chart: full-canvas renders, overlay repaints, CPU share. */
async function measureIdle(page, cdp) {
    const metric = (list, name) => (list.metrics.find((m) => m.name === name) || {}).value || 0;
    await page.evaluate(() => {
        window.__mobileChartCheck.chartRenders = 0;
        window.__mobileChartCheck.overlayClears = 0;
    });
    const before = await cdp.send('Performance.getMetrics');
    const startedAt = Date.now();
    await sleep(1000);
    const elapsed = (Date.now() - startedAt) / 1000;
    const after = await cdp.send('Performance.getMetrics');
    const counts = await page.evaluate(() => ({
        chartRenders: window.__mobileChartCheck.chartRenders,
        overlayClears: window.__mobileChartCheck.overlayClears,
    }));
    const task = metric(after, 'TaskDuration') - metric(before, 'TaskDuration');
    return {
        chartRendersPerS: +(counts.chartRenders / elapsed).toFixed(1),
        overlayPaintsPerS: +(counts.overlayClears / elapsed).toFixed(1),
        taskShare: +((task / elapsed) * 100).toFixed(1),
    };
}

// A later successful long press can hide an earlier spurious label toggle.
// Check each swipe at delivery time as well as the final chart state.
export function gestureFailures(gestures) {
    const issues = [];
    for (const [index, gesture] of gestures.entries()) {
        const { before, after, firstMoveMs, durationMs } = gesture;
        const label = `touch ${index + 1} from ${before.chart ?? 'valuation'}`;
        if (gesture.cancelled) {
            issues.push(`${label} was cancelled`);
        } else if (!after) {
            issues.push(`${label} did not finish`);
        } else if (firstMoveMs !== undefined && before.labels !== after.labels) {
            issues.push(
                `${label} changed labels during movement after ${firstMoveMs}ms ` +
                    `(duration ${durationMs}ms)`
            );
        }
    }
    return issues;
}

async function main() {
    const opts = parseArgs(process.argv.slice(2), MOBILE_CHARTS);
    const { server, base } = await startDevServer(repoRoot, opts.port);
    let browser;
    let failures = 0;
    let skipped = 0;
    const exercised = new Set();
    let checkedValuations = 0;
    try {
        browser = await chromium.launch({ args: ['--ignore-gpu-blocklist'] });
        const page = await browser.newPage({
            viewport: VIEWPORT,
            deviceScaleFactor: DEVICE_SCALE_FACTOR,
            isMobile: true,
            hasTouch: true,
        });
        const errors = [];
        page.on('pageerror', (error) => errors.push(error.message));
        page.on('console', (message) => {
            if (message.type() === 'error') {
                errors.push(message.text());
            }
        });
        await page.addInitScript(instrumentPage);
        await page.goto(`${base}/terminal/`, { waitUntil: 'domcontentloaded' });
        await page.waitForSelector('#terminalInput', { state: 'attached', timeout: 15000 });

        // The mobile page reveals the chart once the boot data settles.
        if (!(await waitForChartRender(page, 12000))) {
            throw new Error('the initial chart never rendered');
        }
        await sleep(400);

        // Observe delivery inside Chromium, including time spent waiting for the first move.
        await page.evaluate(async () => {
            const { transactionState } = await import('/js/transactions/state.js');
            const gestures = (window.__mobileChartCheck.gestures = []);
            const state = () => ({
                chart: transactionState.activeChart,
                labels: transactionState.showChartLabels !== false,
            });
            let current;
            document.addEventListener(
                'touchstart',
                (event) => {
                    if (event.touches.length !== 1) return;
                    current = { start: performance.now(), before: state() };
                    gestures.push(current);
                },
                true
            );
            document.addEventListener(
                'touchmove',
                () => {
                    if (current)
                        current.firstMoveMs ??= Math.round(performance.now() - current.start);
                },
                true
            );
            document.addEventListener('touchcancel', () => {
                if (current) {
                    current.cancelled = true;
                    current.durationMs = Math.round(performance.now() - current.start);
                    current = null;
                }
            });
            document.addEventListener('touchend', (event) => {
                if (!current || event.touches.length) return;
                current.durationMs = Math.round(performance.now() - current.start);
                current.after = state();
                current = null;
            });
        });

        const cdp = await page.context().newCDPSession(page);
        await cdp.send('Performance.enable');

        let previousChart = null;
        // The box the valuation canvases must match on mobile (one chart box for
        // every carousel view; a reintroduced pane max-height shows up here).
        let plotCanvasBox = null;
        // 19 charts in `mobileControls.js` order; one sample per chart, with a
        // swipe between samples.
        for (let index = 0; index < MOBILE_CHARTS.length; index += 1) {
            if (index > 0) {
                await page.evaluate(() => {
                    window.__mobileChartCheck.chartRenders = 0;
                    window.__mobileChartCheck.fetchFailures = [];
                });
                errors.length = 0;
                await swipeLeft(page);
                if (!(await waitForChartRender(page))) {
                    failures += 1;
                    console.log(`FAIL swipe ${index + 1} — no chart render after the swipe`);
                    continue;
                }
            }
            // A render pass only proves the canvas cleared: lazy renderers paint
            // asynchronously once their JSON loads. Poll for painted pixels
            // (bounded) instead of sampling once after a fixed delay.
            const paintDeadline = Date.now() + 4000;
            let state = await readChartState(page);
            while (Date.now() < paintDeadline && !state.error && state.painted === 0) {
                await sleep(100);
                state = await readChartState(page);
            }

            const chart = await readActiveChart(page);
            const expected = MOBILE_CHARTS[index];
            if (chart !== expected) {
                failures += 1;
                console.log(
                    `FAIL carousel position ${index + 1} — expected ${expected}, got ${chart}`
                );
            }
            if (opts.only && !opts.only.includes(chart)) {
                previousChart = chart;
                continue;
            }
            const { fetchFailures } = await page.evaluate(() => ({
                fetchFailures: window.__mobileChartCheck.fetchFailures,
            }));
            const seriousErrors = errors.filter(
                (message) => !message.includes('Failed to load resource')
            );
            const stepFailures = [];

            if (state.error) {
                stepFailures.push(state.error);
            } else {
                if (state.paneHidden) {
                    stepFailures.push('chart pane is hidden');
                }
                if (!(state.cssWidth > 0 && state.cssHeight > 0)) {
                    stepFailures.push(
                        `chart canvas has no layout box (${state.cssWidth}x${state.cssHeight})`
                    );
                }
            }
            if (previousChart !== null && chart === previousChart) {
                stepFailures.push(`swipe did not change the active chart (stuck on ${chart})`);
            }
            previousChart = chart;

            const dataFailures = fetchFailures.filter((failure) => failure.url.includes('/data/'));
            const chartBlank = !state.error && state.painted === 0;
            if (chartBlank && stepFailures.length === 0 && dataFailures.length > 0) {
                if (!opts.requireData) {
                    skipped += 1;
                    const missing = [...new Set(dataFailures.map((f) => `${f.url} (${f.status})`))];
                    console.log(`SKIP chart ${chart} — missing fixture: ${missing.join(', ')}`);
                    continue;
                }
                stepFailures.push(
                    `chart rendered empty; missing fixture: ${dataFailures
                        .map((f) => `${f.url} (${f.status})`)
                        .join(', ')}`
                );
            } else if (chartBlank) {
                stepFailures.push('chart canvas painted no pixels');
            }

            for (const message of seriousErrors) {
                stepFailures.push(`page error: ${message}`);
            }

            if (state.cssWidth > 0 && state.cssHeight > 0) {
                plotCanvasBox = { width: state.cssWidth, height: state.cssHeight };
            }
            exercised.add(chart);
            const result = {
                chart,
                paintedSamples: state.painted,
                canvas: `${state.cssWidth}x${state.cssHeight}`,
            };
            if (opts.measure) {
                Object.assign(result, await measureIdle(page, cdp));
            }
            const status = stepFailures.length === 0 ? 'PASS' : 'FAIL';
            console.log(
                `${status} chart ${chart} ${JSON.stringify(result)}${
                    stepFailures.length ? ` — ${stepFailures.join('; ')}` : ''
                }`
            );
            failures += stepFailures.length;
        }

        if (!opts.only && !skipped) requireCoverage(MOBILE_CHARTS, exercised);

        // --- Per-ticker valuation tail (holdings first, watchlist after) ---
        if (!opts.only) {
            failures += (await checkExternalBalanceImmediateSwipe(page)).length;
            const expectedOrder = await readExpectedValuationSymbols(base);
            const symbols = expectedOrder.length > 0 ? await waitForValuationSymbols(page) : [];
            if (expectedOrder.length === 0) {
                if (opts.requireData)
                    throw new Error('Valuation carousel needs the analysis index');
                console.log('SKIP valuation carousel — analysis index unavailable');
            } else if (symbols.length === 0) {
                failures += 1;
                console.log('FAIL valuation carousel — the app loaded no valuation symbols');
            } else {
                // The app leaves Gate 1 tickers out; what remains must keep the
                // independent holdings-first order (subsequence check).
                const positions = symbols.map((symbol) => expectedOrder.indexOf(symbol));
                const ordered = positions.every(
                    (position, index) =>
                        position >= 0 && (index === 0 || position > positions[index - 1])
                );
                if (!ordered) {
                    failures += 1;
                    console.log(
                        `FAIL valuation carousel order ${JSON.stringify(symbols)} — ` +
                            `expected a subsequence of ${JSON.stringify(expectedOrder)}`
                    );
                }
                for (let i = 0; i < symbols.length; i += 1) {
                    const symbol = symbols[i];
                    errors.length = 0;
                    await swipeLeft(page);
                    const deadline = Date.now() + 5000;
                    let state = await readValuationState(page);
                    const viewReady = (view) => view.painted > 0 && !view.noteVisible;
                    while (
                        Date.now() < deadline &&
                        !state.error &&
                        (!state.analysisVisible ||
                            !state.plotHidden ||
                            state.active !== symbol ||
                            !viewReady(state))
                    ) {
                        await sleep(150);
                        state = await readValuationState(page);
                    }
                    const stepFailures = [];
                    if (state.error) {
                        stepFailures.push(state.error);
                    } else {
                        if (!state.analysisVisible) {
                            stepFailures.push('valuation pane is hidden');
                        }
                        if (!state.plotHidden) {
                            stepFailures.push('plot pane stayed visible');
                        }
                        if (state.active !== symbol) {
                            stepFailures.push(
                                `showed ${state.active || 'nothing'}, expected ${symbol}`
                            );
                        }
                        if (state.noteVisible) {
                            stepFailures.push(
                                'Gate 1 summary note shown — broken ticker leaked into the carousel'
                            );
                        }
                        if (state.painted === 0) {
                            stepFailures.push('decision canvas painted no pixels');
                        }
                        if (!(state.canvasWidth > 0 && state.canvasHeight > 0)) {
                            stepFailures.push(
                                `decision canvas has no layout box (${state.canvasWidth}x${state.canvasHeight})`
                            );
                        } else if (
                            plotCanvasBox &&
                            (Math.abs(state.canvasWidth - plotCanvasBox.width) > 1 ||
                                Math.abs(state.canvasHeight - plotCanvasBox.height) > 1)
                        ) {
                            stepFailures.push(
                                `chart box ${state.canvasWidth}x${state.canvasHeight} deviates from ` +
                                    `the plot chart box ${plotCanvasBox.width}x${plotCanvasBox.height}`
                            );
                        }
                    }
                    for (const message of errors.filter(
                        (text) => !text.includes('Failed to load resource')
                    )) {
                        stepFailures.push(`page error: ${message}`);
                    }
                    const status = stepFailures.length === 0 ? 'PASS' : 'FAIL';
                    const viewShape = {
                        paintedSamples: state.painted,
                        canvas: `${state.canvasWidth}x${state.canvasHeight}`,
                    };
                    console.log(
                        `${status} valuation ${symbol} ${JSON.stringify(viewShape)}${
                            stepFailures.length ? ` — ${stepFailures.join('; ')}` : ''
                        }`
                    );
                    if (stepFailures.length === 0) {
                        checkedValuations += 1;
                    }
                    failures += stepFailures.length;
                }
                const interactionFailures = await checkValuationTouchParity(page, symbols, errors);
                failures += interactionFailures.length;
            }
        }
        const gestures = await page.evaluate(() => window.__mobileChartCheck.gestures);
        for (const issue of gestureFailures(gestures)) {
            failures += 1;
            console.log(`FAIL gesture — ${issue}`);
        }
        if (failures || opts.measure) {
            console.log('Mobile gestures', JSON.stringify(gestures));
        }
    } finally {
        if (browser) {
            await browser.close();
        }
        server.kill();
    }
    if (failures > 0) {
        console.error(`\nmobile chart check: ${failures} failure(s)`);
        process.exit(1);
    }
    requireCoverage(opts.only, exercised);
    const skippedNote = skipped > 0 ? `, ${skipped} skipped (no data fixture)` : '';
    const valuationNote = checkedValuations > 0 ? ` + ${checkedValuations} valuation view(s)` : '';
    console.log(
        `\nmobile chart check: ${exercised.size} chart(s)${valuationNote} clean${skippedNote}`
    );
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
    main().catch((error) => {
        console.error(error.message || error);
        process.exit(1);
    });
