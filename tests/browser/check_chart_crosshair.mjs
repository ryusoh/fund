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
 *   3. a chart that is render-free at rest also starts zero chart renders while
 *      hovering — the hover repainted only the overlay;
 *   4. no page errors / console errors while the chart is open.
 *
 * Glow halos animate on the same overlay layer, so no chart should re-render at
 * rest; assertion 3 still measures idle renders from the chart's own behaviour
 * (rather than a hardcoded list) so a future per-frame renderer fails the gate
 * instead of silently passing. Rendering is counted as full-canvas `clearRect`
 * calls on `#runningAmountCanvas`, which is deterministic; comparing bitmap
 * hashes is not, because rasterization lands on its own schedule.
 *
 * Charts whose data fixture is absent from the checkout are reported as SKIP,
 * not PASS or FAIL: the stacked-area family reads `data/output/figures/*.json`,
 * which is gitignored pipeline output, so a fresh CI clone renders those charts
 * empty. The gate names the 404ed URL, and `--require-data` turns a SKIP into a
 * failure for runs that do have the fixtures.
 *
 * Usage:
 *   node tests/browser/check_chart_crosshair.mjs [--port N] [--only balance,pe]
 *                                          [--measure] [--require-data]
 *   make chart-crosshair-check
 *   make chart-crosshair-check ARGS="--require-data"   # fixtures present
 *
 * `--measure` additionally prints, per chart, the crosshair render cost: canvas
 * 2D ops per animation frame and the CDP main-thread `TaskDuration` share while
 * hovering compared with idle. Those numbers are informational (not asserted),
 * because a headless, software-rasterized browser is not the user's GPU path.
 *
 */
import { parseArgs, requireCoverage } from './chart_options.mjs';
import { chromium } from 'playwright';
import { startDevServer } from '../../scripts/browser/browser_runtime.mjs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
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

// Terminal commands use spaces and "balance". Mobile exposes state keys.
function chartKey(command) {
    return command === 'balance' ? 'contribution' : command.replace(' abs', 'Abs');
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
        window.__crosshairCheck = { frames: 0, ops: 0, chartRenders: 0, fetchFailures: [] };
        const state = window.__crosshairCheck;

        // Record failed requests with their URL: a 404 tells "this checkout has
        // no data fixture" apart from "the crosshair layer regressed".
        const originalFetch = window.fetch.bind(window);
        window.fetch = async (input, init) => {
            const response = await originalFetch(input, init);
            if (!response.ok) {
                const url =
                    typeof input === 'string' ? input : (input && input.url) || String(input);
                state.fetchFailures.push({ url, status: response.status });
            }
            return response;
        };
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
async function hover(page, x = 0.55) {
    return page.evaluate((fraction) => {
        const canvas = document.querySelector('#runningAmountCanvas');
        const box = canvas.getBoundingClientRect();
        canvas.dispatchEvent(
            new PointerEvent('pointermove', {
                clientX: box.left + box.width * fraction,
                clientY: box.top + box.height * 0.4,
                pointerType: 'mouse',
                bubbles: true,
            })
        );
    }, x);
}

// A tooltip left over from a previous plot can make a single hover look healthy.
// Exercise leave and re-entry to require a fresh response from this chart.
async function checkHoverCycle(page, command, failures) {
    await page.evaluate(() => {
        const canvas = document.querySelector('#runningAmountCanvas');
        canvas.dispatchEvent(new PointerEvent('pointerleave', { pointerType: 'mouse' }));
    });
    const hidden = await page
        .waitForFunction(
            () => {
                const panel = document.getElementById('terminalCrosshairOverlay');
                return panel && !panel.classList.contains('terminal-crosshair-active');
            },
            undefined,
            { timeout: 4000 }
        )
        .catch((error) => {
            if (error.name !== 'TimeoutError') throw error;
            return null;
        });
    if (!hidden) {
        failures.push('crosshair stayed active after pointer leave');
        return;
    }
    await hover(page, 0.35);
    try {
        await page.waitForFunction(
            () => {
                const active = document.querySelector(
                    '#terminalCrosshairOverlay.terminal-crosshair-active'
                );
                return active && active.querySelector('.terminal-crosshair-row');
            },
            undefined,
            { timeout: 4000 }
        );
    } catch (error) {
        if (error.name !== 'TimeoutError') throw error;
        failures.push('crosshair did not reactivate after pointer return');
        return;
    }
    const returned = await readState(page);
    if (returned.activeChart !== chartKey(command) || !returned.chartPixels) {
        failures.push('pointer return changed or cleared the underlying chart');
    }
    if (!returned.paintedPixels || !returned.aligned) {
        failures.push('pointer return did not repaint the aligned overlay');
    }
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
    return page.evaluate(async () => {
        const { transactionState } = await import('/js/transactions/state.js');
        const base = document.querySelector('#runningAmountCanvas');
        const overlay = document.querySelector('#runningAmountOverlay');
        if (!base || !overlay) {
            return { error: 'chart canvas or overlay layer missing' };
        }
        const countAlpha = (context, width, height) => {
            const pixels = context.getImageData(0, 0, width, height).data;
            let painted = 0;
            for (let i = 3; i < pixels.length; i += 4) {
                if (pixels[i] !== 0) {
                    painted += 1;
                }
            }
            return painted;
        };
        const overlayCtx = overlay.getContext('2d');
        const paintedPixels = countAlpha(overlayCtx, overlay.width, overlay.height);
        // A chart canvas with no painted pixels never rendered: whatever the
        // reason (missing data fixture, empty dataset), there is no crosshair to
        // check, which is a different outcome from "the layer did not paint".
        const chartPixels = countAlpha(base.getContext('2d'), base.width, base.height);
        const baseBox = base.getBoundingClientRect();
        const overlayBox = overlay.getBoundingClientRect();
        const overlayStyle = getComputedStyle(overlay);
        const tooltip = document.getElementById('terminalCrosshairOverlay');
        return {
            activeChart: transactionState.activeChart,
            paintedPixels,
            chartPixels,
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

async function checkChart(page, command, cdp, { measure, requireData }) {
    const failures = [];
    const errors = [];
    await page.evaluate(() => {
        window.__crosshairCheck.fetchFailures = [];
    });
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

    // 1. A chart that keeps re-rendering while idle is repainting the chart
    //    bitmap per frame (today: only a regression would do that); a chart that
    //    is render-free at rest must stay render-free through a hover. Counting
    //    renders (not bitmap hashes) keeps this deterministic: rasterization
    //    lands on its own schedule, the render call does not.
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

    // Read the failed-request log before deciding the outcome: it names the
    // fixture behind a blank chart.
    const fetchFailures = await page.evaluate(() => window.__crosshairCheck.fetchFailures);
    const dataFailures = fetchFailures.filter((failure) => failure.url.includes('/data/'));
    const loadErrors = errors.filter((message) => message.includes('Failed to load resource'));
    const seriousErrors = errors.filter((message) => !message.includes('Failed to load resource'));

    // A chart canvas with no painted pixels never rendered. Whatever the cause
    // (missing data fixture, empty dataset) there is no crosshair to check, so
    // report SKIP with the fixture when it is known. A JS error still fails:
    // that is the "plot broke before drawing" case the gate exists for.
    const expected = chartKey(command);
    if (!after.error && after.activeChart !== expected) {
        failures.push(`expected ${expected}, got ${after.activeChart}`);
    }
    const chartBlank = !after.error && after.chartPixels === 0;
    if (chartBlank && !failures.length && seriousErrors.length === 0 && !requireData) {
        const missing = [...new Set(dataFailures.map((f) => `${f.url} (${f.status})`))];
        const reason = missing.length
            ? `missing fixture: ${missing.join(', ')}`
            : 'chart rendered empty (no data for this checkout)';
        page.off('pageerror', onPageError);
        page.off('console', onConsoleError);
        await runTerminalCommand(page, `plot ${command}`);
        await sleep(400);
        return { skipped: true, reason };
    }

    if (after.error) {
        failures.push(after.error);
    } else {
        if (chartBlank) {
            failures.push('chart canvas painted no pixels');
        }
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

    if (!failures.length) {
        await checkHoverCycle(page, command, failures);
    }
    for (const message of seriousErrors) {
        failures.push(`page error: ${message}`);
    }
    for (const message of loadErrors) {
        if (!failures.length && (after.paintedPixels > 0 || after.rows > 0)) {
            // The chart and its crosshair rendered; a failed resource did not
            // affect the layer under test.
            continue;
        }
        failures.push(`page error: ${message}`);
    }

    page.off('pageerror', onPageError);
    page.off('console', onConsoleError);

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
    const opts = parseArgs(process.argv.slice(2), CHARTS);
    const commands = opts.only ?? CHARTS;
    const { server, base } = await startDevServer(repoRoot, opts.port);
    let browser;
    let failures = 0;
    let skipped = 0;
    const exercised = new Set();
    try {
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
            const outcome = await checkChart(page, command, cdp, opts);
            if (outcome.skipped) {
                skipped += 1;
                console.log(`SKIP plot ${command} — ${outcome.reason}`);
                continue;
            }
            const { result, failures: chartFailures } = outcome;
            if (!chartFailures.length) exercised.add(command);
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
    requireCoverage(opts.only, exercised);
    const skippedNote = skipped > 0 ? `, ${skipped} skipped (no data fixture)` : '';
    console.log(
        `\nchart crosshair check: ${commands.length - skipped} chart(s) clean${skippedNote}`
    );
}

main().catch((error) => {
    console.error(error.message || error);
    process.exit(1);
});
