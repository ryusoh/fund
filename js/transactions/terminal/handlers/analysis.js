import { INITIAL_CHART_DATE_RANGE } from '../../../config.js';
import { transactionState, setChartDateRange } from '../../state.js';
import { currentPlotHorizon } from '../../chart/mobileTimeline.js';
import {
    formatDateRange,
    parseDateRange,
    parseSimplifiedDateRange,
    updateContextYearFromRange,
} from '../dateUtils.js';
import { setAnalysisAutocompleteSymbols } from '../autocomplete.js';
import { VALUATION_HORIZON_FLAG_MAP, VALUATION_HORIZON_FLAGS } from '../constants.js';
import { updateCrosshairUI } from '../../chart/interaction.js';
import { beginPaneRequest, showOnlyTerminalPane } from '../../paneVisibility.js';
import { measureTerminalChars, wrapLine } from '../textWrap.js';
import { logger } from '../../../utils/logger.js';

let paneInitialization = null;
let warmingScheduled = false;

function warmRemainingHistories(lab) {
    if (warmingScheduled || window.navigator.connection?.saveData) {
        return;
    }
    void warmHistories(lab);
}

async function warmHistories(lab) {
    warmingScheduled = true;
    const symbols = lab.getValuationSymbols();
    await Promise.all(symbols.map((symbol) => lab.prepareTickerDecision(symbol)));
    return symbols;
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
    const format = (text) =>
        range ? `${symbol} · ${formatDateRange(range)}\n${text}`.trimEnd() : text;
    const replace = appendMessage(format(snapshot.text));
    if (snapshot.historyReady) {
        void snapshot.historyReady.then((complete) => {
            if (complete) {
                replace?.(format(complete.text));
            }
        });
    }
    return true;
}

async function initializePane(section, symbol) {
    // Begin the index and quote requests while the chart's module graph loads.
    const [lab, data] = await Promise.all([
        import('@pages/analysis/lab.js'),
        import('@pages/analysis/decisionData.js').then((loader) => loader.loadDecisionData(symbol)),
    ]);
    await lab.initAnalysisPane(section, { data });
    setAnalysisAutocompleteSymbols(lab.getAnalysisSymbols());
    return lab;
}

function initPane(symbol = '') {
    const section = document.getElementById('analysisSection');
    if (!section) {
        return null;
    }
    if (!paneInitialization) {
        paneInitialization = initializePane(section, symbol).catch((error) => {
            logger.error('Analysis init failed:', error);
            paneInitialization = null;
            return null;
        });
    }
    return paneInitialization;
}

/**
 * Load the valuation lab without revealing the pane. Mobile calls this once
 * after boot so the swipe carousel can append one entry per ticker without a
 * first-swipe fetch stall. Returns the carousel order (held positions first,
 * then watchlist) and is empty when the index cannot be loaded.
 */
export async function prewarmAnalysis() {
    const lab = await initPane();
    if (!lab) {
        return [];
    }
    return warmHistories(lab);
}

/**
 * Per-ticker Decision Chart for the mobile carousel: reveals the pane and
 * renders the chart without printing a terminal snapshot. Returns the snapshot,
 * or null when the pane or symbol is unavailable.
 * @param {string} symbol
 * @param {{ horizonMode?: '1y' | '2y' | 'full' }} [options]
 */
export async function openTickerValuation(symbol, { horizonMode } = {}) {
    const isCurrent = beginPaneRequest();
    const lab = await initPane(symbol);
    if (!lab) {
        return null;
    }
    await lab.prepareTickerDecision(symbol);
    if (!isCurrent()) {
        return null;
    }
    showOnlyTerminalPane('analysis');
    const range = selectedRange();
    return lab.showTickerDecision(symbol, {
        horizonMode: horizonMode || currentPlotHorizon() || lab.getActiveAnalysisHorizonMode(),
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

function boardBorder(widths) {
    return `+${widths.map((width) => '-'.repeat(width + 2)).join('+')}+`;
}

function boardRow(cells, widths) {
    return `| ${cells.map((cell, i) => cell.padEnd(widths[i])).join(' | ')} |`;
}

function stackedBoard(rows, maxChars, tickerWidth, meanWidth) {
    const width = Math.max(1, maxChars - 4);
    const border = boardBorder([width]);
    const lines = [border];
    for (const [symbol, verdict, valuation, mean, sizing, probs] of rows) {
        const details = [
            `${symbol.padEnd(tickerWidth)} ${verdict}`,
            valuation,
            `MEAN ${mean.padStart(meanWidth)}  SIZING ${sizing}`,
            `PROBS / FLAGS ${probs}`,
        ];
        for (const detail of details) {
            for (const line of wrapLine(detail, width).split('\n')) {
                lines.push(boardRow([line], [width]));
            }
        }
        lines.push(border);
    }
    return lines;
}

function formatBoardTable(rows, maxChars) {
    const widths = BOARD_HEADERS.map((header, column) =>
        Math.max(header.length, ...rows.map((cells) => cells[column].length))
    );
    const border = boardBorder(widths);
    if (border.length <= maxChars) {
        return [
            border,
            boardRow(BOARD_HEADERS, widths),
            border,
            ...rows.map((cells) => boardRow(cells, widths)),
            border,
        ];
    }

    // Pair related fields on two lines, keeping prices, weights and splits intact.
    const [ticker, verdict, valuation, mean, sizing, probs] = widths;
    const middle = Math.max(valuation, verdict + 2 + mean);
    const paired = [ticker, middle, Math.max(sizing, probs)];
    const rule = boardBorder(paired);
    if (rule.length > maxChars) {
        return stackedBoard(rows, maxChars, ticker, mean);
    }
    /** @param {string[]} cells */
    const pair = ([symbol, action, trigger, rate, weights, split]) => [
        boardRow([symbol, action.padEnd(middle - mean) + rate.padStart(mean), weights], paired),
        boardRow(['', trigger, split], paired),
    ];
    return [rule, ...pair(BOARD_HEADERS), rule, ...rows.flatMap(pair), rule];
}

function appendBoardMessage(board, appendMessage) {
    if (!board || !Array.isArray(board.rows) || board.rows.length === 0) {
        appendMessage(`No decision tickers loaded.\n${USAGE_LINE}`);
        return;
    }
    const lines = [];
    const cells = board.rows.map((row) => {
        const decision = row.decision || {};
        const warnings = Array.isArray(decision.tickerWarnings) ? decision.tickerWarnings : [];
        if (warnings.length > 0) {
            lines.push(`Flags ${row.symbol}: ${warnings.join(' · ')}`);
        }
        return [
            row.symbol,
            decision.verdictLabel || decision.verdictDisplay || 'HOLD',
            formatBoardValuation(decision),
            formatBoardPercent(row.config?.metrics?.expectedCagr),
            row.config?.metrics?.eventHold ? 'Research hold' : formatBoardSizing(decision),
            formatBoardProbabilities(decision),
        ];
    });
    const wCurrPct = formatBoardPercent(board.totalCurrentWeight);
    const wRecPct = formatBoardPercent(board.totalRecommendedWeight);
    const cashPct = formatBoardPercent(board.residualTargetCash);
    lines.push(`Σw_curr ${wCurrPct} · Σw_rec ${wRecPct} · Residual Target Cash ${cashPct}`);
    if (Array.isArray(board.warnings) && board.warnings.length > 0) {
        lines.push(`Warnings: ${board.warnings.join(' · ')}`);
    }
    lines.push(USAGE_LINE);
    const format = (chars) => [...formatBoardTable(cells, chars), ...lines].join('\n');
    appendMessage(format(measureTerminalChars()), format);
}

function getVisibleAnalysisSection() {
    if (!paneInitialization) {
        return null;
    }
    const section = document.getElementById('analysisSection');
    return section && !section.classList.contains('is-hidden') ? section : null;
}

async function handleBoardSubcommand(appendMessage) {
    const isCurrent = beginPaneRequest();
    const lab = await initPane();
    if (!isCurrent()) {
        return;
    }
    const section = document.getElementById('analysisSection');
    if (!lab || !section) {
        appendMessage('Decision pane is not available on this page.');
        return;
    }
    section.classList.add('is-hidden');
    const board = lab.showDecisionBoard();
    updateCrosshairUI(null, null);
    appendBoardMessage(board, appendMessage);
    warmRemainingHistories(lab);
}

async function handleTickerSubcommand(rawSymbol, tokens, appendMessage) {
    const options = parseOptions(tokens);
    if (!options) {
        appendMessage(`Unknown decision option: ${tokens.join(' ')}\n${USAGE_LINE}`);
        return;
    }
    const symbol = rawSymbol.toUpperCase();
    const isCurrent = beginPaneRequest();
    const lab = await initPane(symbol);
    if (!isCurrent()) {
        return;
    }
    if (!lab) {
        appendMessage('Decision pane is not available on this page.');
        return;
    }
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

    const symbols = lab.getAnalysisSymbols();
    if (!symbols.includes(symbol)) {
        appendMessage(
            `Unknown decision symbol: ${rawSymbol}\nAvailable symbols: ${symbols.join(', ')}\n${USAGE_LINE}`
        );
        return;
    }
    if (!lab.getValuationSymbols().includes(symbol)) {
        appendMessage(lab.getTickerDecisionSnapshot(symbol).text);
        return;
    }

    showOnlyTerminalPane('analysis');
    showFilteredTicker(lab, symbol, options, appendMessage, Boolean(visibleSection));
    warmRemainingHistories(lab);
}

export async function handleActiveValuationShortcut(cmdLower, args, { appendMessage }) {
    const visibleSection = getVisibleAnalysisSection();
    if (!visibleSection || !cmdLower) {
        return false;
    }

    const lab = await paneInitialization;
    const upper = cmdLower.toUpperCase();
    if (lab.getAnalysisSymbols().includes(upper)) {
        await handleTickerSubcommand(upper, args, appendMessage);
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
    beginPaneRequest();
    showFilteredTicker(lab, symbol, options, appendMessage);
    return true;
}

export async function handleAnalysisCommand(args, { appendMessage }) {
    const [first, ...tokens] = args.map((arg) => String(arg).trim()).filter(Boolean);
    if (!first) {
        await handleBoardSubcommand(appendMessage);
        return;
    }
    await handleTickerSubcommand(first, tokens, appendMessage);
}
