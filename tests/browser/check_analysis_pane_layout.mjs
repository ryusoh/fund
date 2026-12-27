/**
 * Deterministic viewport-fit gate for ticker analysis decision charts.
 *
 * Checks the portfolio Decision Board's terminal-text rendering, then drives
 * every tracked ticker's Decision Chart at the minimum desktop viewport
 * (1280×580 — the terminal CSS floors the pane at its 320px design minimum) in
 * headless Chromium and fails if any active chart overflows `.analysis-stage`
 * or fails to render.
 *
 * Usage:
 *   node tests/browser/check_analysis_pane_layout.mjs [--port N]
 *   make analysis-layout-check
 */
import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const VIEWPORT = { width: 1280, height: 580 };
const PORT = Number(process.argv[process.argv.indexOf('--port') + 1]) || 8124;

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

async function runCommand(page, cmd) {
    await page.evaluate((cmdText) => {
        const input = document.querySelector('#terminalInput');
        if (!input) {
            throw new Error('#terminalInput not found');
        }
        input.value = cmdText;
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    }, cmd);
}

async function checkBoardRows(board, width) {
    const dimensions = await board.evaluate(async (pre, viewport) => {
        await document.fonts.ready;
        // Allow the terminal's resize observer to lay out the existing message.
        await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const right = pre.getBoundingClientRect().right;
        const lineHeight = parseFloat(getComputedStyle(pre).lineHeight);
        const lines = pre.textContent.split('\n').filter((line) => /^[+|]/.test(line));
        if (lines.length < 3 || new Set(lines.map((line) => line.length)).size !== 1) {
            throw new Error(`Missing or misaligned decision table at ${viewport}px`);
        }
        let offset = 0;
        for (const line of lines) {
            const range = document.createRange();
            range.setStart(pre.firstChild, offset);
            range.setEnd(pre.firstChild, offset + line.length);
            const rect = range.getBoundingClientRect();
            if (rect.right > right + 1 || rect.height > lineHeight + 1) {
                throw new Error(`Decision row wrapped or overflowed at ${viewport}px: ${line}`);
            }
            offset += line.length + 1;
        }
        return { rows: lines.length, columns: lines[0].length };
    }, width);
    console.log(
        `  decision board at ${width}px: ${dimensions.rows} rows, ${dimensions.columns} columns`
    );
}

async function measureStage(page) {
    return page.evaluate(() => {
        const stage = document.querySelector('.analysis-stage');
        const visible = document.querySelector('[data-analysis-section]:not(.is-hidden)');
        if (!stage) {
            return null;
        }
        const canvas = document.querySelector('#decisionChartCanvas');
        const note = document.querySelector('#decisionChartNote');
        return {
            section: visible ? visible.dataset.analysisSection : null,
            client: stage.clientHeight,
            scroll: stage.scrollHeight,
            canvasWidth: canvas ? canvas.width : 0,
            canvasHeight: canvas ? canvas.height : 0,
            noteVisible: Boolean(note && !note.classList.contains('is-hidden')),
            noteChars: note ? note.textContent.trim().length : 0,
        };
    });
}

// Use stable prices so local data refreshes cannot remove the two-column case.
async function checkCrosshair(page, width, decimals) {
    await page.setViewportSize({ width, height: VIEWPORT.height });
    await page.evaluate(async (fractional) => {
        const { buildValuationCrosshairSnapshot } =
            await import('/js/pages/analysis/decisionChart.js');
        const { updateTerminalCrosshair } = await import('/js/transactions/terminal.js');
        const levels = fractional ? [66.12, 72.34, 78.56, 84.78, 91.23] : [157, 173, 190, 209, 230];
        const hit = {
            side: 'past',
            date: '2026-09-28',
            close: levels[2],
            channel: { levels: levels.map((end) => ({ end })) },
            study: {
                bands: { lower: levels[0], mean: levels[2], upper: levels[4] },
                rsi: 45,
                ...(fractional && { structure: { side: 'Top', price: 99 }, setup: 1 }),
            },
            zoneLabel: 'RICH',
            bands: { strongBuy: levels[0], buy: levels[1], fair: levels[3], sell: levels[4] },
        };
        const canvas = document.querySelector('#decisionChartCanvas');
        const snap = buildValuationCrosshairSnapshot(hit, canvas.getBoundingClientRect(), {
            symbol: 'XYZ',
        });
        updateTerminalCrosshair(snap);
        const panel = document.querySelector('.terminal-crosshair-panel');
        const groups = panel.querySelectorAll('.terminal-crosshair-group');
        const [left, right] = Array.from(groups, (g) => g.getBoundingClientRect());
        const row = panel.querySelector('.terminal-crosshair-row');
        for (const r of panel.querySelectorAll('.terminal-crosshair-row')) {
            if (r.offsetHeight !== row.offsetHeight || r.scrollWidth > r.clientWidth + 1) {
                throw new Error('Wrapped or clipped crosshair reading: ' + r.textContent);
            }
        }
        if (panel.scrollHeight > panel.clientHeight + 1 || panel.offsetTop < 0) {
            throw new Error('Clipped crosshair panel at ' + innerWidth + 'px');
        }
        const paired = left.right <= right.left;
        if (!paired && !fractional) {
            throw new Error('Expected two columns for short prices');
        }
        if (paired && Math.abs(left.bottom - right.bottom) > 1) {
            throw new Error('Crosshair columns must align at the bottom');
        }
        updateTerminalCrosshair(null);
    }, decimals);
}

async function main() {
    const base = `http://localhost:${PORT}`;
    let serverErr = '';
    let serverExited = false;
    const server = spawn('python3', ['scripts/dev/dev_server.py', String(PORT)], {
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

    let browser;
    try {
        await waitForServer(base, () => serverExited);
        browser = await chromium.launch({ args: [] });
        const page = await browser.newPage({ viewport: VIEWPORT });
        page.on('pageerror', (err) => {
            console.error(`[page error] ${err.message}`);
        });
        await page.goto(`${base}/terminal/`, { waitUntil: 'domcontentloaded' });
        await page.waitForSelector('#terminalInput', { timeout: 15000 });

        const results = [];
        const visit = async (label, cmd, expectedSection) => {
            await runCommand(page, cmd);
            // Gate 1 tickers render a text summary instead of a chart; the
            // view is ready when either one is painted/visible.
            await page.waitForFunction(
                () => {
                    const section = document.querySelector(
                        '[data-analysis-section="ticker"]:not(.is-hidden)'
                    );
                    if (!section) {
                        return false;
                    }
                    const canvas = section.querySelector('#decisionChartCanvas');
                    const note = section.querySelector('#decisionChartNote');
                    const canvasShown = Boolean(
                        canvas && !canvas.closest('.is-hidden') && canvas.width > 0
                    );
                    const noteShown = Boolean(
                        note &&
                        !note.classList.contains('is-hidden') &&
                        note.textContent.trim().length > 0
                    );
                    return canvasShown || noteShown;
                },
                undefined,
                { timeout: 15000 }
            );
            await sleep(250);
            const m = await measureStage(page);
            if (!m) {
                throw new Error(`analysis stage not found after '${cmd}'`);
            }
            if (m.section !== expectedSection) {
                throw new Error(
                    `expected section '${expectedSection}' after '${cmd}', got '${m.section}'`
                );
            }
            if (m.noteVisible) {
                if (!(m.noteChars > 0)) {
                    throw new Error(`decision summary is empty after '${cmd}'`);
                }
            } else if (!(m.canvasWidth > 0 && m.canvasHeight > 0)) {
                throw new Error(
                    `decision canvas backing store is empty (${m.canvasWidth}x${m.canvasHeight}) after '${cmd}'`
                );
            }
            const overflow = m.scroll - m.client;
            results.push({ label, cmd, ...m, overflow });
            if (overflow > 1) {
                throw new Error(
                    `viewport-fit violation: '${m.section || label}' is ${overflow}px ` +
                        `taller than the analysis stage (${m.scroll} > ${m.client}) ` +
                        `after '${cmd}'`
                );
            }
        };

        // Gate 1 (thesis broken) tickers behave like `stats` commands: print
        // summary text to #terminalOutput without revealing #analysisSection.
        await runCommand(page, 'p dec cbrs');
        await page.waitForFunction(
            () => {
                const out = document.querySelector('#terminalOutput');
                return Boolean(out && out.textContent.includes('Gate 1 THESIS BROKEN'));
            },
            undefined,
            { timeout: 15000 }
        );
        const cbrsSectionHidden = await page.evaluate(() => {
            const sec = document.querySelector('#analysisSection');
            return Boolean(sec && sec.classList.contains('is-hidden'));
        });
        if (!cbrsSectionHidden) {
            throw new Error("expected #analysisSection to stay hidden after 'p dec cbrs'");
        }

        await runCommand(page, 'plot decision');
        await page.waitForFunction(
            () => {
                const out = document.querySelector('#terminalOutput');
                return Boolean(
                    out &&
                    out.textContent.includes('PROBS / FLAGS') &&
                    out.textContent.includes('Residual Target Cash')
                );
            },
            undefined,
            { timeout: 15000 }
        );
        if (!(await page.locator('#analysisSection').isHidden())) {
            throw new Error("expected #analysisSection to stay hidden after 'plot decision'");
        }
        const board = page
            .locator('#terminalOutput pre')
            .filter({ hasText: 'Residual Target Cash' });
        for (const width of [1920, 1440, 1024, 769, VIEWPORT.width]) {
            await page.setViewportSize({ ...VIEWPORT, width });
            await checkBoardRows(board, width);
        }

        await visit('goog-2y', 'plot decision goog', 'ticker');
        await visit('goog-all', 'plot decision goog all', 'ticker');
        await visit('anet-2y', 'p dec anet', 'ticker');
        await visit('pdd-2y', 'p dec pdd', 'ticker');
        await visit('vt-2y', 'p dec vt', 'ticker');
        await visit('aehr-2y', 'p dec aehr', 'ticker');

        const clients = results.map((r) => r.client);
        const spread = Math.max(...clients) - Math.min(...clients);
        if (spread > 1) {
            throw new Error(
                `analysis stage height varies across views (${Math.min(...clients)}–` +
                    `${Math.max(...clients)}px) — the stage is not constrained by the ` +
                    'pane, so the viewport-fit assertions above were vacuous.'
            );
        }

        for (const width of [1280, 1024, 1023, 769]) {
            await checkCrosshair(page, width, false);
            await checkCrosshair(page, width, true);
        }
        console.log('analysis-pane viewport-fit gate: PASS');
        for (const r of results) {
            console.log(
                `  ${r.label.padEnd(12)} section=${String(r.section).padEnd(8)} ` +
                    `${r.scroll}/${r.client}px (overflow ${r.overflow}) ` +
                    (r.noteVisible
                        ? `note=${r.noteChars} chars`
                        : `canvas=${r.canvasWidth}x${r.canvasHeight}`)
            );
        }
    } finally {
        if (browser) {
            await browser.close();
        }
        server.kill();
    }
}

main().catch((err) => {
    console.error(`analysis-pane viewport-fit gate: FAIL — ${err.message || err}`);
    process.exit(1);
});
