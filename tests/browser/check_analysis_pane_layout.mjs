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
import { startDevServer } from '../../scripts/browser/browser_runtime.mjs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const VIEWPORT = { width: 1280, height: 580 };
const portIndex = process.argv.indexOf('--port');
const port = portIndex < 0 ? 0 : Number(process.argv[portIndex + 1]);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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
            channel: { weeks: 104, position: 1.73, levels: levels.map((end) => ({ end })) },
            study: {
                bands: { lower: levels[0], mean: levels[2], upper: levels[4] },
                rsi: 45,
                divergence: { side: 'Bearish', from: { rsi: 79.2 }, to: { rsi: 71.5 } },
                ...(fractional && { structure: { side: 'Top', price: 99 }, setup: 1, daySetup: 1 }),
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

// Match the lab against the published universe so a dropped config cannot
// silently shorten the layout gate. A broken thesis takes the text-only path.
async function decisionCases(page) {
    return page.evaluate(async () => {
        const lab = await import('/js/pages/analysis/lab.js');
        window.__layoutDecision = () => ({
            symbol: lab.getActiveAnalysisConfig()?.symbol,
            horizon: lab.getActiveAnalysisHorizonMode(),
        });
        const response = await fetch('/data/analysis/index.json');
        if (!response.ok) throw new Error('Analysis index unavailable');
        const index = await response.json();
        const symbols = index.tickers.map(({ symbol }) => symbol.toUpperCase());
        const loaded = lab.getAnalysisSymbols();
        if (
            !symbols.length ||
            symbols.length !== loaded.length ||
            new Set(symbols).size !== symbols.length ||
            symbols.some((symbol) => !loaded.includes(symbol))
        ) {
            throw new Error('Loaded ' + loaded.join(',') + ' vs published ' + symbols.join(','));
        }
        const charts = [];
        const summaries = [];
        for (const symbol of symbols) {
            const snapshot = lab.getTickerDecisionSnapshot(symbol);
            if (snapshot?.symbol !== symbol || typeof snapshot.gate1Broken !== 'boolean') {
                throw new Error(`Missing decision for ${symbol}`);
            }
            (snapshot.gate1Broken ? summaries : charts).push(symbol);
        }
        if (!charts.length || !summaries.length) {
            throw new Error('Layout checks need both a chart and a Gate 1 summary');
        }
        return { charts, summaries };
    });
}

async function main() {
    const { server, base } = await startDevServer(repoRoot, port);
    let browser;
    try {
        browser = await chromium.launch({ args: [] });
        const page = await browser.newPage({ viewport: VIEWPORT });
        const pageErrors = [];
        page.on('pageerror', (err) => pageErrors.push(err.message));
        await page.goto(`${base}/terminal/`, { waitUntil: 'domcontentloaded' });
        await page.waitForSelector('#terminalInput', { timeout: 15000 });

        const results = [];
        const visit = async (symbol, horizon, cmd) => {
            const label = `${symbol}-${horizon}`;
            const expectedSection = 'ticker';
            await runCommand(page, cmd);
            // Gate 1 tickers render a text summary instead of a chart; the
            // view is ready when either one is painted/visible.
            await page.waitForFunction(
                ({ symbol, horizon }) => {
                    const current = window.__layoutDecision();
                    if (current.symbol !== symbol || current.horizon !== horizon) return false;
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
                { symbol, horizon },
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

        const { charts, summaries } = await decisionCases(page);
        // Gate 1 (thesis broken) tickers behave like `stats` commands: print
        // summary text to #terminalOutput without revealing #analysisSection.
        for (const symbol of summaries) {
            const messages = page
                .locator('#terminalOutput pre')
                .filter({ hasText: 'Gate 1 THESIS BROKEN' });
            const previous = await messages.count();
            await runCommand(page, `p dec ${symbol.toLowerCase()}`);
            const message = messages.nth(previous);
            await message.waitFor({ state: 'attached', timeout: 15000 });
            if (!(await message.textContent()).includes(symbol)) {
                throw new Error(`Wrong Gate 1 summary for ${symbol}`);
            }
            if (!(await page.locator('#analysisSection').isHidden())) {
                throw new Error(`Expected a text summary without a chart for ${symbol}`);
            }
        }

        const anchor = charts.includes('GOOG') ? 'GOOG' : charts[0];
        await visit(anchor, '2y', `plot decision ${anchor.toLowerCase()}`);
        await visit(anchor, 'full', `plot decision ${anchor.toLowerCase()} all`);
        for (const symbol of charts) {
            if (symbol !== anchor) {
                await visit(symbol, '2y', `p dec ${symbol.toLowerCase()} default`);
            }
        }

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
        if (pageErrors.length) {
            throw new Error(`Analysis page errors: ${pageErrors.join('; ')}`);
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
