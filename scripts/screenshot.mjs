/**
 * Headless screenshot tool for visual verification of the static frontend.
 *
 * Renders a page in Playwright's bundled Chromium (so Chromium-only effects like
 * the SVG backdrop-filter "liquid glass" actually paint) and writes a PNG. It
 * starts a throwaway dev server, waits for it, shoots, and tears everything down,
 * so a single command is self-contained.
 *
 * Usage:
 *   node scripts/screenshot.mjs [URL_PATH] [--out FILE] [--port N]
 *                               [--width N] [--height N] [--wait MS] [--full]
 *                               [--keys "TEXT"]... [--settle MS]
 *                               [--el SELECTOR] [--probe SELECTOR]...
 *                               [--into SELECTOR] [--gl swiftshader|plain]
 *                               [--swipe N] [--shot "KEYS|SELECTOR|OUT"]...
 *   make screenshot URL=/terminal/
 *   # Reveal panes hidden until a terminal command runs (table -> `transaction`,
 *   # chart -> `plot balance`, both -> `reset`), then shoot:
 *   make screenshot URL=/terminal/ ARGS='--keys transaction'
 *   # Drive several terminal commands in sequence and shoot just the pane
 *   # (the workflow used for analysis-pane development):
 *   make screenshot URL=/terminal/ ARGS='--keys analysis --keys "analysis ANET"
 *       --settle 1500 --el "#analysisSection" --probe "#analysisSection" --wait 1800'
 *   # Capture multiple states in a single Chromium + dev-server session
 *   # (ideal for side-by-side comparisons like `plot composition` vs `plot valuation`):
 *   node scripts/screenshot.mjs /terminal/ --settle 1200 --wait 1000 \
 *       --shot "plot composition|#runningAmountSection|screenshots/ref-composition.png" \
 *       --shot "plot valuation goog|#analysisSection|screenshots/valuation-goog-after.png"
 *
 * --keys is repeatable: each command is dispatched into the terminal input and
 * executed in order, with --settle MS (default 1000) between them. Dispatch is
 * programmatic, so it also works on mobile layouts where #terminalInput is
 * hidden (below 768px) — the chart is revealed by the existing mobile path. --shot is repeatable: each
 * "KEYS|SELECTOR|OUT" spec optionally executes KEYS (if non-empty) and captures
 * SELECTOR (or --el / full viewport if empty) to OUT inside one session.
 * --el crops the shot to a single element (e.g. '#analysisSection'). --probe is
 * repeatable and prints one JSON line per selector to stderr with objective state
 * for verification: found/visible edges (left/top/right/bottom) and dimensions,
 * whether the element scrolls internally, and how many buttons it holds — so a
 * render, an alignment, or a gutter can be checked without eyeballing the PNG.
 * Probes are read after the settle delay, so their numbers match the PNG.
 *
 * --click/--eval run after an initial --wait so they act on data-loaded DOM;
 * --keys runs immediately (terminal commands wait for data themselves).
 * --swipe N drives the mobile chart carousel before setup/shot (touch events,
 * ~320ms per swipe), so a valuation entry can be reached with
 * `--width 390 --height 844 --swipe 19 --probe "#analysisSection"`.
 *
 * Pages with an entrance fade-in (e.g. /calendar/) can out-race the default
 * 1200ms wait and shoot blank — pass a longer wait such as `--wait 2500`. Any page
 * console errors / uncaught exceptions are printed to stderr to disambiguate a
 * genuinely-broken page from one that just needs more wait.
 *
 * Side effects: spawns `scripts/dev_server.py` on --port, writes a PNG under
 * screenshots/ (gitignored). Exits non-zero on navigation/render failure.
 *
 * --gl selects the GPU backend: `swiftshader` (default) software-renders WebGL
 * so Chromium-only effects (liquid glass) paint in headless CI; on a dev
 * machine where SwiftShader sporadically wedges page loads (observed on macOS),
 * `--gl plain` skips those flags — WebGL effects won't paint, but DOM/CSS
 * panes still verify fine.
 */
import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');

export function parseShotSpec(spec) {
    if (typeof spec !== 'string') {
        throw new Error(`--shot must be "KEYS|SELECTOR|OUT" (with non-empty OUT), got: ${spec}`);
    }
    const parts = spec.split('|');
    if (parts.length !== 3) {
        throw new Error(`--shot must be "KEYS|SELECTOR|OUT" (with non-empty OUT), got: ${spec}`);
    }
    const keys = parts[0].trim();
    const el = parts[1].trim() || null;
    const out = parts[2].trim();
    if (!out) {
        throw new Error(`--shot must be "KEYS|SELECTOR|OUT" (with non-empty OUT), got: ${spec}`);
    }
    return { keys, el, out };
}

const VALUE_FLAG_HANDLERS = {
    '--out': (opts, value) => {
        opts.out = value;
    },
    '--port': (opts, value) => {
        opts.port = Number(value);
    },
    '--width': (opts, value) => {
        opts.width = Number(value);
    },
    '--height': (opts, value) => {
        opts.height = Number(value);
    },
    '--wait': (opts, value) => {
        opts.wait = Number(value);
    },
    '--keys': (opts, value) => {
        opts.cmd.push(value);
    },
    '--settle': (opts, value) => {
        opts.settle = Number(value);
    },
    '--el': (opts, value) => {
        opts.el = value;
    },
    '--swipe': (opts, value) => {
        opts.swipe = Number(value);
    },
    '--probe': (opts, value) => {
        opts.probe.push(value);
    },
    '--into': (opts, value) => {
        opts.into = value;
    },
    '--click': (opts, value) => {
        opts.click = value;
    },
    '--eval': (opts, value) => {
        opts.eval = value;
    },
    '--gl': (opts, value) => {
        opts.gl = value;
    },
    '--shot': (opts, value) => {
        opts.shots.push(parseShotSpec(value));
    },
};

function takeFlagValue(argv, index, inline, name) {
    if (inline !== undefined && inline !== '') {
        return [inline, index];
    }
    if (index + 1 >= argv.length) {
        throw new Error(`missing value for ${name}`);
    }
    return [argv[index + 1], index + 1];
}

export function parseArgs(argv) {
    const opts = {
        url: '/',
        port: 8123,
        width: 1440,
        height: 900,
        wait: 1200,
        full: false,
        cmd: [],
        settle: 1000,
        el: null,
        probe: [],
        into: '#terminalInput',
        click: null,
        eval: null,
        gl: 'swiftshader',
        shots: [],
        swipe: 0,
    };
    const positional = [];
    for (let i = 0; i < argv.length; i++) {
        // Support both "--flag value" and "--flag=value".
        const [flag, inline] = argv[i].split(/=(.*)/s);
        if (flag === '--full') {
            opts.full = true;
            continue;
        }
        const handler = VALUE_FLAG_HANDLERS[flag];
        if (handler) {
            const [value, nextIndex] = takeFlagValue(argv, i, inline, flag);
            handler(opts, value);
            i = nextIndex;
        } else {
            positional.push(argv[i]);
        }
    }
    if (positional[0]) {
        opts.url = positional[0];
    }
    if (opts.gl !== 'swiftshader' && opts.gl !== 'plain') {
        throw new Error(`--gl must be swiftshader|plain, got: ${opts.gl}`);
    }
    return opts;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForServer(base, diedFn, timeoutMs = 15000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
        if (diedFn && diedFn()) {
            throw new Error('dev server process exited before becoming ready');
        }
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

async function runTerminalCommand(page, cmdText, intoSelector, settleMs) {
    await page.evaluate(
        ({ cmd, selector }) => {
            const input = document.querySelector(selector);
            if (input) {
                input.value = cmd;
                input.dispatchEvent(new Event('input', { bubbles: true }));
                input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
            }
        },
        { cmd: cmdText, selector: intoSelector }
    );
    await sleep(settleMs);
}

async function runProbes(page, probes) {
    // Objective probes: print element state as JSON to stderr so a render can
    // be verified without eyeballing the PNG (stdout stays PNG-path only).
    for (const selector of probes) {
        const probe = await page.evaluate((sel) => {
            const el = document.querySelector(sel);
            if (!el) {
                return { selector: sel, found: false };
            }
            const box = el.getBoundingClientRect();
            const round = (value) => Math.round(value * 10) / 10;
            return {
                selector: sel,
                found: true,
                visible: box.width > 0 && box.height > 0,
                left: round(box.left),
                top: round(box.top),
                right: round(box.right),
                bottom: round(box.bottom),
                width: round(box.width),
                height: round(box.height),
                scrollable: el.scrollHeight > el.clientHeight + 1,
                buttons: el.querySelectorAll('button').length,
            };
        }, selector);
        console.error(`[probe] ${JSON.stringify(probe)}`);
    }
}

async function captureTarget(page, selector, outPath, fullPage) {
    mkdirSync(dirname(outPath), { recursive: true });
    if (selector) {
        const element = await page.$(selector);
        if (!element) {
            throw new Error(`element not found for --el: ${selector}`);
        }
        await element.screenshot({ path: outPath });
    } else {
        await page.screenshot({ path: outPath, fullPage });
    }
    console.log(outPath);
}

function startDevServer(port) {
    // Capture server stderr so a spawn failure (e.g. the port already taken by
    // a leftover dev server from a crashed run) fails fast with the real
    // reason instead of muting into a goto timeout against the wrong server.
    let serverErr = '';
    let serverExited = false;
    const server = spawn('python3', ['scripts/dev_server.py', String(port)], {
        cwd: repoRoot,
        stdio: ['ignore', 'ignore', 'pipe'],
    });
    server.stderr.on('data', (chunk) => {
        serverErr += chunk.toString();
    });
    server.on('exit', (code) => {
        if (code !== null && code !== 0 && !serverExited) {
            serverExited = true;
            console.error(
                `[dev server exited ${code}] ${serverErr.trim() || '(no output)'} — ` +
                    'the port is likely held by a leftover dev server; kill it or pass --port'
            );
        }
    });
    return { server, isExited: () => serverExited };
}

/** Drag the mobile chart carousel left N times (touch, not the terminal). */
async function swipeCarousel(page, count) {
    if (!(count > 0)) {
        return;
    }
    const cdp = await page.context().newCDPSession(page);
    try {
        const viewport = page.viewportSize();
        const y = Math.round(viewport.height * 0.5);
        const startX = Math.round(viewport.width * 0.87);
        const endX = Math.round(viewport.width * 0.15);
        for (let index = 0; index < count; index += 1) {
            await cdp.send('Input.dispatchTouchEvent', {
                type: 'touchStart',
                touchPoints: [{ x: startX, y, id: 1 }],
            });
            for (let step = 1; step <= 6; step += 1) {
                await cdp.send('Input.dispatchTouchEvent', {
                    type: 'touchMove',
                    touchPoints: [{ x: startX + ((endX - startX) * step) / 6, y, id: 1 }],
                });
                await sleep(16);
            }
            await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
            await sleep(320);
        }
    } finally {
        await cdp.detach();
    }
}

async function runSetupSteps(page, opts) {
    const hasTerminalCommands =
        opts.cmd.length > 0 || opts.shots.some((shot) => shot.keys.length > 0);
    if (hasTerminalCommands) {
        // Attached, not visible: mobile layouts hide #terminalInput, and commands
        // are dispatched programmatically so they work with the terminal hidden.
        await page.waitForSelector(opts.into, { state: 'attached', timeout: 15000 });
    }
    // Each --keys command is executed in order with a settle delay between them.
    for (const cmd of opts.cmd) {
        await runTerminalCommand(page, cmd, opts.into, opts.settle);
    }
    if (opts.eval) {
        await page.evaluate(opts.eval);
    }
    if (opts.click) {
        await page.locator(opts.click).click({ force: true, timeout: 5000 });
    }
}

async function runShotSequence(page, opts, path) {
    if (opts.shots.length === 0) {
        const slug = path.replace(/[^a-z0-9]+/gi, '-').replace(/^-|-$/g, '') || 'root';
        const out = resolve(
            repoRoot,
            opts.out || `screenshots/${slug}-${new Date().toISOString().replace(/[:.]/g, '-')}.png`
        );
        // Let fonts, canvas/WebGL, and the glass animation settle before both the
        // probes and the shot, so probe numbers describe the captured state.
        await sleep(opts.wait);
        await runProbes(page, opts.probe);
        await captureTarget(page, opts.el, out, opts.full);
        return;
    }

    for (let idx = 0; idx < opts.shots.length; idx++) {
        const shot = opts.shots[idx];
        if (shot.keys) {
            await runTerminalCommand(page, shot.keys, opts.into, opts.settle);
        }
        if (idx === 0 || !shot.keys) {
            await sleep(opts.wait);
        }
        await runProbes(page, opts.probe);
        await captureTarget(page, shot.el || opts.el, resolve(repoRoot, shot.out), opts.full);
    }
}

async function main() {
    const opts = parseArgs(process.argv.slice(2));
    const path = opts.url.startsWith('/') ? opts.url : `/${opts.url}`;
    const base = `http://localhost:${opts.port}`;
    const { server, isExited } = startDevServer(opts.port);

    let browser;
    try {
        await waitForServer(base, isExited);
        browser = await chromium.launch({
            // Software GL so WebGL overlays still render in headless. `--gl plain`
            // skips these on machines where SwiftShader wedges page loads.
            args:
                opts.gl === 'plain'
                    ? []
                    : ['--ignore-gpu-blocklist', '--use-gl=angle', '--use-angle=swiftshader'],
        });
        const page = await browser.newPage({
            viewport: { width: opts.width, height: opts.height },
            deviceScaleFactor: 2,
        });
        // Surface runtime failures so a blank/broken screenshot self-diagnoses
        // instead of looking like an empty page (a silent error reads identically
        // to "nothing rendered yet"). Printed to stderr; the PNG path stays the
        // only thing on stdout.
        page.on('console', (msg) => {
            if (msg.type() === 'error') {
                console.error(`[page console.error] ${msg.text()}`);
            }
        });
        page.on('pageerror', (err) => {
            console.error(`[page error] ${err.message}`);
        });
        // domcontentloaded (not networkidle): the terminal page keeps a live
        // data connection open, so networkidle can hang for its full timeout;
        // --wait/--settle cover render settling instead.
        const response = await page.goto(`${base}${path}`, { waitUntil: 'domcontentloaded' });
        if (response && response.status() >= 400) {
            throw new Error(`HTTP ${response.status()} for ${path}`);
        }
        // --click/--eval target elements the page only renders after its data
        // load settles (e.g. the position donut whose click reveals the table);
        // firing before that lands on a chart a later render resets.
        if (opts.click || opts.eval || opts.swipe > 0) {
            await sleep(opts.wait);
        }
        await swipeCarousel(page, opts.swipe);
        await runSetupSteps(page, opts);
        await runShotSequence(page, opts, path);
    } finally {
        if (browser) {
            await browser.close();
        }
        server.kill();
    }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
    main().catch((err) => {
        console.error(err.message || err);
        process.exit(1);
    });
}
