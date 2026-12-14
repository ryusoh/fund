import { setAnalysisAutocompleteSymbols } from '../autocomplete.js';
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

const USAGE_LINE = 'Usage: plot valuation | plot valuation <TICKER> [all] (alias: p val)';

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
 */
export async function openTickerValuation(symbol, { horizonMode = '2y' } = {}) {
    const lab = await loadLabModule();
    const section = await openAnalysisPane(lab);
    if (!section) {
        return null;
    }
    return lab.showTickerDecision(symbol, { horizonMode });
}

function formatBoardMessage(board) {
    if (!board || !Array.isArray(board.rows) || board.rows.length === 0) {
        return `Portfolio Decision Board — no tickers loaded.\n${USAGE_LINE}`;
    }
    const summaryRows = board.rows
        .map(
            (row) => `${row.symbol}: ${row.decision?.verdictDisplay || row.decision?.verdictLabel}`
        )
        .join(' | ');
    const wCurrPct = (board.totalCurrentWeight * 100).toFixed(1);
    const wRecPct = (board.totalRecommendedWeight * 100).toFixed(1);
    const cashPct = (board.residualTargetCash * 100).toFixed(1);
    return (
        `PORT Decision Board — ${summaryRows}\n` +
        `Σw_curr ${wCurrPct}% · Σw_rec ${wRecPct}% · Residual Target Cash ${cashPct}%\n` +
        USAGE_LINE
    );
}

function getVisibleAnalysisSection() {
    if (!paneInitialized) {
        return null;
    }
    const section = document.getElementById('analysisSection');
    return section && !section.classList.contains('is-hidden') ? section : null;
}

async function handleBoardSubcommand(lab, appendMessage) {
    const visibleSection = getVisibleAnalysisSection();
    if (visibleSection && lab.getActiveAnalysisConfig() === null) {
        visibleSection.classList.add('is-hidden');
        updateCrosshairUI(null, null);
        appendMessage('Hidden valuation board.');
        return;
    }
    const section = await openAnalysisPane(lab);
    if (!section) {
        appendMessage('Valuation pane is not available on this page.');
        return;
    }
    appendMessage(formatBoardMessage(lab.showDecisionBoard()));
}

async function handleTickerSubcommand(lab, rawSymbol, horizonMode, appendMessage) {
    const symbol = rawSymbol.toUpperCase();
    const visibleSection = getVisibleAnalysisSection();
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
    if (cmdLower === 'all' && args.length === 0) {
        const activeCfg = lab.getActiveAnalysisConfig();
        if (!activeCfg?.symbol) {
            return false;
        }
        const snapshot = lab.showTickerDecision(activeCfg.symbol, { horizonMode: 'full' });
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
    if (flag && flag !== 'all') {
        appendMessage(`Unknown valuation option: ${args[0]}\n${USAGE_LINE}`);
        return true;
    }
    const horizonMode = flag === 'all' ? 'full' : '2y';
    await handleTickerSubcommand(lab, upper, horizonMode, appendMessage);
    return true;
}

export async function handleAnalysisCommand(args, { appendMessage }) {
    const first = args[0] ? String(args[0]).trim() : '';
    const flag = args[1] ? String(args[1]).trim().toLowerCase() : '';
    if (first && flag && flag !== 'all') {
        appendMessage(`Unknown valuation option: ${args[1]}\n${USAGE_LINE}`);
        return;
    }

    const lab = await loadLabModule();
    if (!first) {
        await handleBoardSubcommand(lab, appendMessage);
        return;
    }

    const horizonMode = flag === 'all' ? 'full' : '2y';
    await handleTickerSubcommand(lab, first, horizonMode, appendMessage);
}
