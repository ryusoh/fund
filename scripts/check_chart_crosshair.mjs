/**
 * Deterministic crosshair-layer gate for the terminal canvas charts.
 *
 * Each `plot <chart>` is opened in headless Chromium, a synthetic pointer move
 * is dispatched into the plot area, and the check asserts:
 *
 *   1. `#runningAmountOverlay` exists, sits exactly over `#runningAmountCanvas`,
 *      is `position: absolute` + `pointer-events: none`, and has painted pixels
 *      (the crosshair and hover tip pane landed on the overlay);
 *   2. the DOM crosshair tooltip lists at least one series row and is active;
 *   3. a chart that is render-free at rest (no glow-trail animation) also
 *      starts zero chart renders while hovering — the hover repainted only the
 *      overlay;
 *   4. no page errors / console errors while the chart is open.
 *
 * Charts that animate a glow trail (`drawSeriesGlow()`) re-render the chart
 * canvas continuously by design, so only assertions 1, 2 and 4 apply to them;
 * whether a chart animates is measured from its own idle render count rather
 * than a hardcoded list. Rendering is counted as full-canvas `clearRect` calls
 * on `#runningAmountCanvas`, which is deterministic; comparing bitmap hashes is
 * not, because rasterization lands on its own schedule.
 *
 * Usage:
 *   node scripts/check_chart_crosshair.mjs [--port N] [--only balance,pe]
 *                                          [--measure]
 *   make chart-crosshair-check
 *
 * `--measure` additionally prints, per chart, the crosshair render cost: canvas
 * 2D ops per animation frame and the CDP main-thread `TaskDuration` share while
 * hovering compared with idle. Those numbers are informational (not asserted),
 * because a headless, software-rasterized browser is not the user's GPU path.
 *
 */
import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const CHARTS = [
    'balance',
    'performance',
    'drawdown',
    'drawdown abs',
    'composition',
    'composition abs',
    'sectors',
    'sectors abs',
    'geography',
    'geography abs',
    'marketcap',
    'marketcap abs',
    'concentration',
    'pe',
    'fx',
    'rolling',
    'volatility',
    'yield',
    'beta',
];

function parseArgs(argv) {
    const opts = { port: 8125, only: null, measure: false };
    for (let i = 0; i < argv.length; i += 1) {
        const [flag, inline] = argv[i].split(/=(.*)/s);
        if (flag === '--measure') {
            opts.measure = true;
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

async function runTerminalCommand(page, command) {
    await page.evaluate((value) => {
        const input = document.querySelector('#terminalInput');
        if (!input) {
            throw new Error('#terminalInput not found');
        }
        input.value = value;
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    }, command);
}

/** Instrument the page: count 2D canvas ops per animation frame. */
async function instrument(page) {
    await page.evaluate(() => {
        window.__crosshairCheck = { frames: 0, ops: 0, chartRenders: 0 };
        const state = window.__crosshairCheck;
        const proto = window.CanvasRenderingContext2D.prototype;
        for (const name of [
            'fill',
            'stroke',
            'fillRect',
            'clearRect',
            'drawImage',
            'fillText',
            'createLinearGradient',
            'createRadialGradient',
            'arc',
            'lineTo',
            'moveTo',
            'beginPath',
            'save',
            'restore',
            'clip',
        ]) {
            if (typeof proto[name] !== 'function') {
                continue;
            }
            const original = proto[name];
            proto[name] = function (...args) {
                state.ops += 1;
                // The chart manager clears the whole chart canvas once per
                // render; that is the render counter the gate asserts on.
                if (
                    name === 'clearRect' &&
                    this.canvas &&
                    this.canvas.id === 'runningAmountCanvas' &&
                    args[0] === 0 &&
                    args[1] === 0 &&
                    args[2] >= 50 &&
                    args[3] >= 50
                ) {
                    state.chartRenders += 1;
                }
                return original.apply(this, args);
            };
        }
        const raf = window.requestAnimationFrame.bind(window);
        window.requestAnimationFrame = (callback) =>
            raf((timestamp) => {
                state.frames += 1;
                callback(timestamp);
            });
    });
}

/** Dispatch one pointer move into the plot area (synthetic beats page.mouse.move). */
async function hover(page) {
    return page.evaluate(() => {
        const canvas = document.querySelector('#runningAmountCanvas');
        const box = canvas.getBoundingClientRect();
        canvas.dispatchEvent(
            new PointerEvent('pointermove', {
                clientX: box.left + box.width * 0.55,
                clientY: box.top + box.height * 0.4,
                pointerType: 'mouse',
                bubbles: true,
            })
        );
    });
}

/** Wait until the chart canvas has a layout box, then let the first paint settle. */
async function waitForChartReady(page, timeoutMs = 8000) {
    await page.waitForFunction(
        () => {
            const canvas = document.querySelector('#runningAmountCanvas');
            return Boolean(canvas && canvas.offsetWidth > 0 && canvas.offsetHeight > 0);
        },
        undefined,
        { timeout: timeoutMs }
    );
    await sleep(1200);
}

async function sample(page, hovered) {
    await page.evaluate(() => {
        window.__crosshairCheck.frames = 0;
        window.__crosshairCheck.ops = 0;
    });
    const start = Date.now();
    if (hovered) {
        await hover(page);
    }
    await sleep(1000);
    const elapsed = Date.now() - start;
    const state = await page.evaluate(() => window.__crosshairCheck);
    return {
        frames: state.frames,
        opsPerFrame: Math.round(state.ops / Math.max(1, state.frames)),
        fps: +(state.frames / (elapsed / 1000)).toFixed(1),
    };
}

async function measureHover(page, cdp) {
    const metric = (list, name) => (list.metrics.find((m) => m.name === name) || {}).value || 0;
    const share = async (hovered) => {
        const before = await cdp.send('Performance.getMetrics');
        const start = Date.now();
        if (hovered) {
            await hover(page);
        }
        await sleep(1000);
        const elapsed = Date.now() - start;
        const after = await cdp.send('Performance.getMetrics');
        const task = metric(after, 'TaskDuration') - metric(before, 'TaskDuration');
        return +((task / (elapsed / 1000)) * 100).toFixed(1);
    };
    return { idleTaskShare: await share(false), hoverTaskShare: await share(true) };
}

/** Count chart re-renders over a window (full-canvas clears on the chart canvas). */
async function countChartRenders(page, windowMs) {
    await page.evaluate(() => {
        window.__crosshairCheck.chartRenders = 0;
    });
    await sleep(windowMs);
    return page.evaluate(() => window.__crosshairCheck.chartRenders);
}

/** Snapshot the visual state the assertions read. */
async function readState(page) {
    return page.evaluate(() => {
        const base = document.querySelector('#runningAmountCanvas');
        const overlay = document.querySelector('#runningAmountOverlay');
        if (!base || !overlay) {
            return { error: 'chart canvas or overlay layer missing' };
        }
        const overlayCtx = overlay.getContext('2d');
        const data = overlayCtx.getImageData(0, 0, overlay.width, overlay.height).data;
        let paintedPixels = 0;
        for (let i = 3; i < data.length; i += 4) {
            if (data[i] !== 0) {
                paintedPixels += 1;
            }
        }
        const baseBox = base.getBoundingClientRect();
        const overlayBox = overlay.getBoundingClientRect();
        const overlayStyle = getComputedStyle(overlay);
        const tooltip = document.getElementById('terminalCrosshairOverlay');
        return {
            paintedPixels,
            aligned:
                Math.abs(baseBox.left - overlayBox.left) < 0.5 &&
                Math.abs(baseBox.top - overlayBox.top) < 0.5 &&
                Math.abs(baseBox.width - overlayBox.width) < 0.5 &&
                Math.abs(baseBox.height - overlayBox.height) < 0.5,
            position: overlayStyle.position,
            pointerEvents: overlayStyle.pointerEvents,
            rows: document.querySelectorAll('#terminalCrosshairList .terminal-crosshair-row')
                .length,
            tooltipActive: tooltip
                ? tooltip.classList.contains('terminal-crosshair-active')
                : false,
        };
    });
}

async function checkChart(page, command, cdp, { measure }) {
    const failures = [];
    const errors = [];
    const onPageError = (error) => errors.push(error.message);
    const onConsoleError = (message) => {
        if (message.type() === 'error') {
            errors.push(message.text());
        }
    };
    page.on('pageerror', onPageError);
    page.on('console', onConsoleError);

    await runTerminalCommand(page, `plot ${command}`);
    await waitForChartReady(page);

    // 1. A chart that keeps re-rendering while idle is running its glow-trail
    //    animation and repaints by design; a chart that is render-free at rest
    //    must stay render-free through a hover. Counting renders (not bitmap
    //    hashes) keeps this deterministic: rasterization lands on its own
    //    schedule, the render call does not.
    const idleRenders = await countChartRenders(page, 600);
    const animates = idleRenders > 0;

    await page.evaluate(() => {
        window.__crosshairCheck.chartRenders = 0;
    });
    await hover(page);
    await sleep(350);
    const hoverRenders = await page.evaluate(() => window.__crosshairCheck.chartRenders);
    let after = await readState(page);

    // A slow runner can miss the tooltip transition on the first paint; retry
    // once before reporting it rather than failing on a settle race.
    if (!after.error && (after.rows === 0 || !after.tooltipActive)) {
        await sleep(800);
        await hover(page);
        await sleep(350);
        after = await readState(page);
    }

    if (after.error) {
        failures.push(after.error);
    } else {
        if (!(after.paintedPixels > 0)) {
            failures.push('overlay painted no pixels');
        }
        if (!after.aligned) {
            failures.push('overlay box does not match the chart canvas box');
        }
        if (after.position !== 'absolute') {
            failures.push(`overlay position is ${after.position}, expected absolute`);
        }
        if (after.pointerEvents !== 'none') {
            failures.push(`overlay pointer-events is ${after.pointerEvents}, expected none`);
        }
        if (!(after.rows > 0)) {
            failures.push('crosshair tooltip listed no series rows');
        }
        if (!after.tooltipActive) {
            failures.push('crosshair tooltip never became active');
        }
        if (!animates && hoverRenders > 0) {
            failures.push(`hover re-rendered the chart ${hoverRenders}x (expected overlay only)`);
        }
    }

    page.off('pageerror', onPageError);
    page.off('console', onConsoleError);
    for (const message of errors) {
        failures.push(`page error: ${message}`);
    }

    const result = {
        chart: command,
        animates,
        idleRenders,
        hoverRenders,
        paintedPixels: after.paintedPixels,
        rows: after.rows,
    };
    if (measure) {
        Object.assign(result, await measureHover(page, cdp));
        Object.assign(result, await sample(page, true));
    }

    // Toggle the chart off again before the next one.
    await runTerminalCommand(page, `plot ${command}`);
    await sleep(400);
    return { result, failures };
}

async function main() {
    const opts = parseArgs(process.argv.slice(2));
    const commands = opts.only ?? CHARTS;
    const base = `http://localhost:${opts.port}`;
    const server = startDevServer(opts.port);
    let browser;
    let failures = 0;
    try {
        await waitForServer(base);
        browser = await chromium.launch({ args: ['--ignore-gpu-blocklist'] });
        const page = await browser.newPage({
            viewport: { width: 1440, height: 900 },
            deviceScaleFactor: 2,
        });
        const navigateErrors = [];
        page.on('pageerror', (error) => navigateErrors.push(error.message));
        await page.goto(`${base}/terminal/`, { waitUntil: 'domcontentloaded' });
        await page.waitForSelector('#terminalInput', { timeout: 15000 });
        await sleep(2500);
        await instrument(page);

        const cdp = await page.context().newCDPSession(page);
        for (const command of commands) {
            const { result, failures: chartFailures } = await checkChart(page, command, cdp, opts);
            const status = chartFailures.length === 0 ? 'PASS' : 'FAIL';
            console.log(
                `${status} plot ${command} ${JSON.stringify(result)}${
                    chartFailures.length ? ` — ${chartFailures.join('; ')}` : ''
                }`
            );
            failures += chartFailures.length;
        }
        for (const message of navigateErrors) {
            console.log(`FAIL page load — ${message}`);
            failures += 1;
        }
    } finally {
        if (browser) {
            await browser.close();
        }
        server.kill();
    }
    if (failures > 0) {
        console.error(`\nchart crosshair check: ${failures} failure(s)`);
        process.exit(1);
    }
    console.log(`\nchart crosshair check: ${commands.length} chart(s) clean`);
}

main().catch((error) => {
    console.error(error.message || error);
    process.exit(1);
});
