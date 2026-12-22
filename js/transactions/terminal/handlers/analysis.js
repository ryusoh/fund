/* global getComputedStyle */
import { setAnalysisAutocompleteSymbols } from '../autocomplete.js';
import { VALUATION_HORIZON_FLAG_MAP, VALUATION_HORIZON_FLAGS } from '../constants.js';
import { updateCrosshairUI } from '../../chart/interaction.js';
import { showOnlyTerminalPane } from '../../paneVisibility.js';

let labModulePromise = null;
let paneInitialized = false;

function loadLabModule() {
    if (!labModulePromise) {
        labModulePromise = import('@pages/analysis/lab.js');
    }
    return labModulePromise;
}

const USAGE_LINE = `Usage: plot valuation | plot valuation <TICKER> [${VALUATION_HORIZON_FLAGS.join('|')}] (alias: p val)`;

function parseHorizonFlag(flag) {
    return flag && Object.prototype.hasOwnProperty.call(VALUATION_HORIZON_FLAG_MAP, flag)
        ? VALUATION_HORIZON_FLAG_MAP[flag]
        : null;
}

function resolveHorizonMode(lab, flag, isPaneVisible) {
    const explicit = parseHorizonFlag(flag);
    if (explicit) {
        return explicit;
    }
    if (isPaneVisible && typeof lab.getActiveAnalysisHorizonMode === 'function') {
        return lab.getActiveAnalysisHorizonMode() === 'full' ? 'full' : '2y';
    }
    return '2y';
}

async function initPane(lab) {
    const section = document.getElementById('analysisSection');
    if (!section) {
        return null;
    }
    if (!paneInitialized) {
        paneInitialized = true;
        await lab.initAnalysisPane(section);
    }
    setAnalysisAutocompleteSymbols(lab.getAnalysisSymbols());
    return section;
}

async function openAnalysisPane(lab) {
    const section = await initPane(lab);
    if (!section) {
        return null;
    }
    return showOnlyTerminalPane('analysis');
}

/**
 * Load the valuation lab without revealing the pane. Mobile calls this once
 * after boot so the swipe carousel can append one entry per ticker without a
 * first-swipe fetch stall. Returns the carousel order (held positions first,
 * then watchlist) and is empty when the index cannot be loaded.
 */
export async function prewarmAnalysis() {
    const lab = await loadLabModule();
    const section = await initPane(lab);
    if (!section) {
        return [];
    }
    return lab.getValuationSymbols();
}

/**
 * Per-ticker Decision Chart for the mobile carousel: reveals the pane and
 * renders the chart without printing a terminal snapshot. Returns the snapshot,
 * or null when the pane or symbol is unavailable.
 * @param {string} symbol
 * @param {{ horizonMode?: '2y' | 'full' }} [options]
 */
export async function openTickerValuation(symbol, { horizonMode } = {}) {
    const lab = await loadLabModule();
    const wasVisible = Boolean(getVisibleAnalysisSection());
    const section = await openAnalysisPane(lab);
    if (!section) {
        return null;
    }
    const explicitHorizon = horizonMode === 'full' || horizonMode === '2y' ? horizonMode : null;
    const resolvedHorizon = explicitHorizon || resolveHorizonMode(lab, '', wasVisible);
    return lab.showTickerDecision(symbol, { horizonMode: resolvedHorizon });
}

function formatBoardPercent(value) {
    return Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : 'n/a';
}

function formatBoardValuation(decision) {
    const zone = decision?.zone || 'n/a';
    const trigger = decision?.nextTrigger;
    if (!trigger || !Number.isFinite(trigger.price)) {
        return zone;
    }
    const distance = Number.isFinite(trigger.distancePct)
        ? ` (${trigger.distancePct >= 0 ? '+' : ''}${(trigger.distancePct * 100).toFixed(1)}%)`
        : '';
    return `${zone} · ${trigger.label} $${trigger.price.toFixed(1)}${distance}`;
}

function formatBoardSizing(decision) {
    const current = formatBoardPercent(decision?.currentWeight);
    if (decision?.kellyUnavailable) {
        return `${current} · Kelly n/a`;
    }
    return `${current}→${formatBoardPercent(decision?.targetWeight)}`;
}

function formatBoardProbabilities(decision) {
    const confidence = Number.isFinite(decision?.confidencePct)
        ? ` · c${Math.round(decision.confidencePct)}%`
        : '';
    const flag = decision?.hasTickerFlag ? ' ⚑' : '';
    return `${decision?.scenarioSplit || 'n/a'}${confidence}${flag}`;
}

const BOARD_HEADERS = ['TICKER', 'VERDICT', 'VALUATION', 'MEAN', 'SIZING', 'PROBS / FLAGS'];
const BOARD_BORDER_CHARS = BOARD_HEADERS.length * 3 + 1;
const DEFAULT_BOARD_CHARS = 100;

function measureTerminalBoardChars() {
    const output = document.getElementById('terminalOutput');
    if (!output) {
        return DEFAULT_BOARD_CHARS;
    }
    const probe = document.createElement('pre');
    probe.textContent = '0'.repeat(100);
    probe.style.cssText = 'position:absolute;visibility:hidden;margin:0;padding:0;white-space:pre;';
    output.appendChild(probe);
    const probeWidth = probe.getBoundingClientRect().width;
    probe.remove();
    if (!(probeWidth > 0)) {
        return DEFAULT_BOARD_CHARS;
    }
    const style = getComputedStyle(output);
    const horizontalPadding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
    const availablePx = output.clientWidth - horizontalPadding;
    const charWidth = probeWidth / 100;
    return Math.max(BOARD_BORDER_CHARS + 1, Math.floor(availablePx / charWidth) - 1);
}

function fitBoardColumnWidths(rows, maxChars) {
    const widths = BOARD_HEADERS.map((header, column) =>
        Math.max(header.length, ...rows.map((row) => row.cells[column].length))
    );
    while (widths.reduce((sum, width) => sum + width, 0) + BOARD_BORDER_CHARS > maxChars) {
        let widest = -1;
        for (let column = 0; column < widths.length; column++) {
            if (
                widths[column] > BOARD_HEADERS[column].length &&
                (widest < 0 || widths[column] > widths[widest])
            ) {
                widest = column;
            }
        }
        if (widest < 0) {
            break;
        }
        widths[widest]--;
    }
    return widths;
}

function wrapBoardCell(text, width) {
    const lines = [];
    let remaining = text;
    while (remaining.length > width) {
        const breakAt = remaining.lastIndexOf(' ', width);
        const splitAt = breakAt > 0 ? breakAt : width;
        lines.push(remaining.slice(0, splitAt));
        remaining = remaining.slice(splitAt).trimStart();
    }
    lines.push(remaining);
    return lines;
}

function formatAsciiBoardRow(cells, widths) {
    const wrapped = cells.map((cell, column) => wrapBoardCell(cell, widths[column]));
    const height = Math.max(...wrapped.map((cell) => cell.length));
    const lines = [];
    for (let line = 0; line < height; line++) {
        const cellsForLine = wrapped.map((cell, column) =>
            (cell[line] || '').padEnd(widths[column])
        );
        lines.push(`| ${cellsForLine.join(' | ')} |`);
    }
    return lines;
}

function formatBoardMessage(board) {
    if (!board || !Array.isArray(board.rows) || board.rows.length === 0) {
        return `No valuation tickers loaded.\n${USAGE_LINE}`;
    }
    const rows = board.rows.map((row) => {
        const decision = row.decision || {};
        const warnings = Array.isArray(decision.tickerWarnings) ? decision.tickerWarnings : [];
        return {
            symbol: row.symbol,
            cells: [
                row.symbol,
                decision.verdictLabel || decision.verdictDisplay || 'HOLD',
                formatBoardValuation(decision),
                formatBoardPercent(row.config?.metrics?.expectedCagr),
                formatBoardSizing(decision),
                formatBoardProbabilities(decision),
            ],
            warnings,
        };
    });
    const widths = fitBoardColumnWidths(rows, measureTerminalBoardChars());
    const border = `+${widths.map((width) => '-'.repeat(width + 2)).join('+')}+`;
    const lines = [border, ...formatAsciiBoardRow(BOARD_HEADERS, widths), border];
    rows.forEach((row) => {
        lines.push(...formatAsciiBoardRow(row.cells, widths));
    });
    lines.push(border);
    rows.forEach((row) => {
        if (row.warnings.length > 0) {
            lines.push(`Flags ${row.symbol}: ${row.warnings.join(' · ')}`);
        }
    });
    const wCurrPct = formatBoardPercent(board.totalCurrentWeight);
    const wRecPct = formatBoardPercent(board.totalRecommendedWeight);
    const cashPct = formatBoardPercent(board.residualTargetCash);
    lines.push(`Σw_curr ${wCurrPct} · Σw_rec ${wRecPct} · Residual Target Cash ${cashPct}`);
    if (Array.isArray(board.warnings) && board.warnings.length > 0) {
        lines.push(`Warnings: ${board.warnings.join(' · ')}`);
    }
    lines.push(USAGE_LINE);
    return lines.join('\n');
}

function getVisibleAnalysisSection() {
    if (!paneInitialized) {
        return null;
    }
    const section = document.getElementById('analysisSection');
    return section && !section.classList.contains('is-hidden') ? section : null;
}

async function handleBoardSubcommand(lab, appendMessage) {
    const section = await initPane(lab);
    if (!section) {
        appendMessage('Valuation pane is not available on this page.');
        return;
    }
    const board = lab.showDecisionBoard();
    section.classList.add('is-hidden');
    updateCrosshairUI(null, null);
    appendMessage(formatBoardMessage(board));
}

async function handleTickerSubcommand(lab, rawSymbol, flag, appendMessage) {
    const symbol = rawSymbol.toUpperCase();
    const visibleSection = getVisibleAnalysisSection();
    const horizonMode = resolveHorizonMode(lab, flag, Boolean(visibleSection));
    const activeCfg = visibleSection ? lab.getActiveAnalysisConfig() : null;
    const activeHorizon =
        typeof lab.getActiveAnalysisHorizonMode === 'function'
            ? lab.getActiveAnalysisHorizonMode()
            : '2y';
    if (visibleSection && activeCfg?.symbol === symbol && activeHorizon === horizonMode) {
        visibleSection.classList.add('is-hidden');
        updateCrosshairUI(null, null);
        appendMessage(`Hidden ${symbol} valuation chart.`);
        return;
    }

    const section = await initPane(lab);
    if (!section) {
        appendMessage('Valuation pane is not available on this page.');
        return;
    }

    // Gate 1 (thesis broken) tickers have no forward valuation to chart;
    // behave like a `stats` command and print only the summary text.
    const preview =
        typeof lab.getTickerDecisionSnapshot === 'function'
            ? lab.getTickerDecisionSnapshot(symbol)
            : null;
    if (preview?.gate1Broken) {
        appendMessage(preview.text);
        return;
    }

    if (!(await openAnalysisPane(lab))) {
        appendMessage('Valuation pane is not available on this page.');
        return;
    }

    const snapshot = lab.showTickerDecision(symbol, { horizonMode });
    if (snapshot) {
        appendMessage(snapshot.text);
        return;
    }

    const available = lab.getAnalysisSymbols().join(', ');
    appendMessage(
        `Unknown valuation symbol: ${rawSymbol}\nAvailable symbols: ${available}\n${USAGE_LINE}`
    );
}

export async function handleActiveValuationShortcut(cmdLower, args, { appendMessage }) {
    const visibleSection = getVisibleAnalysisSection();
    if (!visibleSection || !cmdLower) {
        return false;
    }

    const lab = await loadLabModule();
    const shortcutHorizon = parseHorizonFlag(cmdLower);
    if (shortcutHorizon && args.length === 0) {
        const activeCfg = lab.getActiveAnalysisConfig();
        if (!activeCfg?.symbol) {
            return false;
        }
        const snapshot = lab.showTickerDecision(activeCfg.symbol, {
            horizonMode: shortcutHorizon,
        });
        if (snapshot) {
            appendMessage(snapshot.text);
        }
        return true;
    }

    const upper = cmdLower.toUpperCase();
    if (!lab.getAnalysisSymbols().includes(upper)) {
        return false;
    }
    const flag = args[0] ? String(args[0]).trim().toLowerCase() : '';
    if (flag && !parseHorizonFlag(flag)) {
        appendMessage(`Unknown valuation option: ${args[0]}\n${USAGE_LINE}`);
        return true;
    }
    await handleTickerSubcommand(lab, upper, flag, appendMessage);
    return true;
}

export async function handleAnalysisCommand(args, { appendMessage }) {
    const first = args[0] ? String(args[0]).trim() : '';
    const flag = args[1] ? String(args[1]).trim().toLowerCase() : '';
    if (first && flag && !parseHorizonFlag(flag)) {
        appendMessage(`Unknown valuation option: ${args[1]}\n${USAGE_LINE}`);
        return;
    }

    const lab = await loadLabModule();
    if (!first) {
        await handleBoardSubcommand(lab, appendMessage);
        return;
    }

    await handleTickerSubcommand(lab, first, flag, appendMessage);
}
