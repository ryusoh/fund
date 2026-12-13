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
 *   node scripts/check_chart_mobile.mjs [--port N] [--only performance,beta]
 *                                       [--require-data] [--measure]
 *   make chart-mobile-check
 *   make chart-mobile-check ARGS="--require-data"
 */
import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const VIEWPORT = { width: 390, height: 844 };
const DEVICE_SCALE_FACTOR = 3;

function parseArgs(argv) {
    const opts = { port: 8126, only: null, measure: false, requireData: false };
    for (let i = 0; i < argv.length; i += 1) {
        const [flag, inline] = argv[i].split(/=(.*)/s);
        if (flag === '--measure') {
            opts.measure = true;
        } else if (flag === '--require-data') {
            opts.requireData = true;
        } else if (flag === '--port') {
            opts.port = Number(inline ?? argv[++i]);
        } else if (flag === '--only') {
            opts.only = String(inline ?? argv[++i])
                .split(',')
                .map((name) => name.trim())
                .filter(Boolean);
        }
    }
    if (!Number.isFinite(opts.port)) {
        throw new Error('--port must be a number');
    }
    return opts;
}

function startDevServer(port) {
    let stderr = '';
    const server = spawn('python3', ['scripts/dev_server.py', String(port)], {
        cwd: repoRoot,
        stdio: ['ignore', 'ignore', 'pipe'],
    });
    server.stderr.on('data', (chunk) => {
        stderr += chunk.toString();
    });
    server.on('exit', (code) => {
        if (code) {
            console.error(`[dev server exited ${code}] ${stderr.trim()}`);
        }
    });
    return server;
}

async function waitForServer(base, timeoutMs = 15000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
        try {
            const res = await fetch(base);
            if (res.ok || res.status === 404) {
                return;
            }
        } catch {
            /* not up yet */
        }
        await sleep(200);
    }
    throw new Error(`dev server did not come up at ${base}`);
}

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

/** Dispatch the touch swipe that advances the mobile chart carousel. */
async function swipeLeft(page) {
    const cdp = await page.context().newCDPSession(page);
    try {
        const y = Math.round(VIEWPORT.height * 0.5);
        const startX = Math.round(VIEWPORT.width * 0.87);
        const endX = Math.round(VIEWPORT.width * 0.15);
        const steps = 6;
        await cdp.send('Input.dispatchTouchEvent', {
            type: 'touchStart',
            touchPoints: [{ x: startX, y, id: 1 }],
        });
        for (let i = 1; i <= steps; i += 1) {
            await cdp.send('Input.dispatchTouchEvent', {
                type: 'touchMove',
                touchPoints: [{ x: startX + ((endX - startX) * i) / steps, y, id: 1 }],
            });
            await sleep(16);
        }
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    } finally {
        await cdp.detach();
    }
}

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

async function main() {
    const opts = parseArgs(process.argv.slice(2));
    const base = `http://localhost:${opts.port}`;
    const server = startDevServer(opts.port);
    let browser;
    let failures = 0;
    let skipped = 0;
    let checked = 0;
    try {
        await waitForServer(base);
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

        const cdp = await page.context().newCDPSession(page);
        await cdp.send('Performance.enable');

        let previousChart = null;
        // 19 charts in `mobileControls.js` order; one sample per chart, with a
        // swipe between samples.
        for (let index = 0; index < 19; index += 1) {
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
            await sleep(150);

            const chart = await readActiveChart(page);
            if (opts.only && !opts.only.includes(chart)) {
                previousChart = chart;
                continue;
            }
            checked += 1;
            const state = await readChartState(page);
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
    const skippedNote = skipped > 0 ? `, ${skipped} skipped (no data fixture)` : '';
    console.log(`\nmobile chart check: ${checked} chart(s) clean${skippedNote}`);
}

main().catch((error) => {
    console.error(error.message || error);
    process.exit(1);
});
