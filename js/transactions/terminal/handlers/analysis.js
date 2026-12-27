import { INITIAL_CHART_DATE_RANGE } from '../../../config.js';
import { transactionState, setChartDateRange } from '../../state.js';
import {
    formatDateRange,
    parseDateRange,
    parseSimplifiedDateRange,
    updateContextYearFromRange,
} from '../dateUtils.js';
import { setAnalysisAutocompleteSymbols } from '../autocomplete.js';
import { VALUATION_HORIZON_FLAG_MAP, VALUATION_HORIZON_FLAGS } from '../constants.js';
import { updateCrosshairUI } from '../../chart/interaction.js';
import { showOnlyTerminalPane } from '../../paneVisibility.js';
import { DEFAULT_TERMINAL_CHARS, measureTerminalChars } from '../textWrap.js';

let labModulePromise = null;
let paneInitialization = null;

function loadLabModule() {
    if (!labModulePromise) {
        labModulePromise = import('@pages/analysis/lab.js');
    }
    return labModulePromise;
}

const USAGE_LINE = `Usage: plot decision | plot decision <TICKER> [${VALUATION_HORIZON_FLAGS.join('|')}|date] (alias: p dec)`;

function parseHorizonFlag(flag) {
    return flag && Object.prototype.hasOwnProperty.call(VALUATION_HORIZON_FLAG_MAP, flag)
        ? VALUATION_HORIZON_FLAG_MAP[flag]
        : null;
}

// The boot range is the portfolio preset. A ticker has its own default cone.
function selectedRange() {
    const range = transactionState.chartDateRange;
    if ((!range?.from && !range?.to) || transactionState.chartDateRangeIsPreset) {
        return null;
    }
    return range;
}

function parseDecisionDates(option, tokens) {
    const pair = option.split(':');
    const bounded = pair.length === 2 && !['from', 'f', 'to'].includes(pair[0]);
    if (tokens.length === 1 && !bounded) {
        return parseSimplifiedDateRange(option);
    }
    // Calendar-year inputs in the shared long form stop at year + 5. Use
    // equivalent quarter boundaries through the ticker's model horizon.
    const args = bounded ? [pair[0], 'to', pair[1]] : tokens;
    return parseDateRange(
        args.map((token, i) => (/^\d{4}$/.test(token) ? token + (i === 2 ? 'q4' : 'q1') : token))
    );
}

function parseOptions(tokens) {
    if (!tokens.length) {
        return {};
    }
    const option = tokens.join(' ').toLowerCase();
    const horizon = parseHorizonFlag(option);
    if (horizon || ['alltime', 'reset', 'clear'].includes(option)) {
        return { horizonMode: horizon || 'full' };
    }
    // Reject partial numbers before the shared parsers attempt a year prefix.
    const parts = option.split(/[: ]/);
    if (!parts.every((part) => /^(?:from|f|to|\d{4}|(?:\d{4})?q[1-4])$/.test(part))) {
        return null;
    }
    const range = parseDecisionDates(option, tokens);
    return range.from || range.to ? { range } : null;
}

function showFilteredTicker(lab, symbol, options, appendMessage, preserveHorizon = true) {
    const range = options.horizonMode ? null : options.range || selectedRange();
    const horizonMode =
        options.horizonMode || (preserveHorizon ? lab.getActiveAnalysisHorizonMode() : '2y');
    const snapshot = lab.showTickerDecision(symbol, {
        horizonMode,
        ...(range && { dateRange: range }),
    });
    if (!snapshot) {
        return false;
    }
    if (options.range || options.horizonMode) {
        const next =
            range || (horizonMode === 'full' ? { from: null, to: null } : INITIAL_CHART_DATE_RANGE);
        setChartDateRange(next);
        updateContextYearFromRange(next);
    }
    updateCrosshairUI(null, null);
    appendMessage(
        range ? `${symbol} · ${formatDateRange(range)}\n${snapshot.text}` : snapshot.text
    );
    return true;
}

async function initPane(lab) {
    const section = document.getElementById('analysisSection');
    if (!section) {
        return null;
    }
    if (!paneInitialization) {
        paneInitialization = lab.initAnalysisPane(section);
    }
    await paneInitialization;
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
    const section = await openAnalysisPane(lab);
    if (!section) {
        return null;
    }
    const explicitHorizon = horizonMode === 'full' || horizonMode === '2y' ? horizonMode : null;
    const preservedHorizon = lab.getActiveAnalysisHorizonMode() === 'full' ? 'full' : '2y';
    const resolvedHorizon = explicitHorizon || preservedHorizon;
    const range = selectedRange();
    return lab.showTickerDecision(symbol, {
        horizonMode: resolvedHorizon,
        ...(range && { dateRange: range }),
    });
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

function measureTerminalBoardChars() {
    return measureTerminalChars({
        fallback: DEFAULT_TERMINAL_CHARS,
        minChars: BOARD_BORDER_CHARS + 1,
    });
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
        return `No decision tickers loaded.\n${USAGE_LINE}`;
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
                row.config?.metrics?.eventHold ? 'Research hold' : formatBoardSizing(decision),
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
    if (!paneInitialization) {
        return null;
    }
    const section = document.getElementById('analysisSection');
    return section && !section.classList.contains('is-hidden') ? section : null;
}

async function handleBoardSubcommand(lab, appendMessage) {
    const section = await initPane(lab);
    if (!section) {
        appendMessage('Decision pane is not available on this page.');
        return;
    }
    const board = lab.showDecisionBoard();
    section.classList.add('is-hidden');
    updateCrosshairUI(null, null);
    appendMessage(formatBoardMessage(board));
}

async function handleTickerSubcommand(lab, rawSymbol, tokens, appendMessage) {
    const options = parseOptions(tokens);
    if (!options) {
        appendMessage(`Unknown decision option: ${tokens.join(' ')}\n${USAGE_LINE}`);
        return;
    }
    const symbol = rawSymbol.toUpperCase();
    const visibleSection = getVisibleAnalysisSection();
    const activeCfg = visibleSection ? lab.getActiveAnalysisConfig() : null;
    const repeat =
        !tokens.length ||
        (options.horizonMode &&
            !selectedRange() &&
            options.horizonMode === lab.getActiveAnalysisHorizonMode());
    if (visibleSection && activeCfg?.symbol === symbol && repeat) {
        visibleSection.classList.add('is-hidden');
        updateCrosshairUI(null, null);
        appendMessage(`Hidden ${symbol} decision chart.`);
        return;
    }

    const section = await initPane(lab);
    if (!section) {
        appendMessage('Decision pane is not available on this page.');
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
        appendMessage('Decision pane is not available on this page.');
        return;
    }

    if (showFilteredTicker(lab, symbol, options, appendMessage, Boolean(visibleSection))) {
        return;
    }

    const available = lab.getAnalysisSymbols().join(', ');
    appendMessage(
        `Unknown decision symbol: ${rawSymbol}\nAvailable symbols: ${available}\n${USAGE_LINE}`
    );
}

export async function handleActiveValuationShortcut(cmdLower, args, { appendMessage }) {
    const visibleSection = getVisibleAnalysisSection();
    if (!visibleSection || !cmdLower) {
        return false;
    }

    const lab = await loadLabModule();
    const upper = cmdLower.toUpperCase();
    if (lab.getAnalysisSymbols().includes(upper)) {
        await handleTickerSubcommand(lab, upper, args, appendMessage);
        return true;
    }
    const options = cmdLower === 'summary' ? {} : parseOptions([cmdLower, ...args]);
    const symbol = options && lab.getActiveAnalysisConfig()?.symbol;
    if (!symbol) {
        if (!options && /^(?:\d{4}|q\d|(?:from|f|to):)/.test(cmdLower)) {
            appendMessage(
                `Unknown decision option: ${[cmdLower, ...args].join(' ')}\n${USAGE_LINE}`
            );
            return true;
        }
        return false;
    }
    showFilteredTicker(lab, symbol, options, appendMessage);
    return true;
}

export async function handleAnalysisCommand(args, { appendMessage }) {
    const [first, ...tokens] = args.map((arg) => String(arg).trim()).filter(Boolean);
    const lab = await loadLabModule();
    if (!first) {
        await handleBoardSubcommand(lab, appendMessage);
        return;
    }
    await handleTickerSubcommand(lab, first, tokens, appendMessage);
}
