import {
    COMMAND_ALIASES,
    STATS_SUBCOMMANDS,
    PLOT_SUBCOMMANDS,
    DECISION_COMMANDS,
    HELP_SUBCOMMANDS,
    VALUATION_HORIZON_FLAGS,
} from './constants.js';

export const autocompleteState = {
    prefix: '',
    matches: [],
    index: -1,
};

let analysisTickerSymbols = [];
let analysisSymbolsFetchPromise = null;

export function setAnalysisAutocompleteSymbols(symbols = []) {
    if (!Array.isArray(symbols)) {
        analysisTickerSymbols = [];
        return;
    }
    const unique = new Set();
    symbols.forEach((sym) => {
        const clean = String(sym || '')
            .trim()
            .toUpperCase();
        if (clean && clean !== 'PORT') {
            unique.add(clean);
        }
    });
    analysisTickerSymbols = Array.from(unique).sort();
}

export function getAnalysisAutocompleteSymbols() {
    return [...analysisTickerSymbols];
}

export function ensureAnalysisAutocompleteSymbols() {
    if (
        analysisTickerSymbols.length > 0 ||
        analysisSymbolsFetchPromise ||
        typeof fetch !== 'function'
    ) {
        return analysisSymbolsFetchPromise;
    }
    analysisSymbolsFetchPromise = fetch('../data/analysis/index.json', { cache: 'no-store' })
        .then((res) => (res && res.ok ? res.json() : null))
        .then((payload) => {
            const list = Array.isArray(payload?.tickers) ? payload.tickers : [];
            if (list.length > 0) {
                setAnalysisAutocompleteSymbols(list.map((entry) => entry?.symbol));
            }
        })
        .catch(() => null);
    return analysisSymbolsFetchPromise;
}

export function resetAutocompleteState() {
    autocompleteState.prefix = '';
    autocompleteState.matches = [];
    autocompleteState.index = -1;
}

function isRatesTicker(parts) {
    return ['stats', 's'].includes(parts[0]) && parts[1] === 'rates' && parts.length === 3;
}

function tickerMatches(prefix) {
    ensureAnalysisAutocompleteSymbols();
    return prefix
        ? analysisTickerSymbols.filter((item) => item.toLowerCase().startsWith(prefix))
        : analysisTickerSymbols;
}

function getStatsMatches(parts) {
    if (isRatesTicker(parts)) {
        return tickerMatches(parts[2]);
    }
    const subPrefix = parts[1] ? parts[1].toLowerCase() : '';
    return subPrefix
        ? STATS_SUBCOMMANDS.filter((cmd) => cmd.startsWith(subPrefix))
        : STATS_SUBCOMMANDS;
}

function isValuationPaneVisible() {
    if (typeof document === 'undefined') {
        return false;
    }
    const section = document.getElementById('analysisSection');
    return Boolean(section && !section.classList.contains('is-hidden'));
}

function isStandaloneValuationTicker(token) {
    const lower = String(token || '').toLowerCase();
    return analysisTickerSymbols.some((sym) => sym.toLowerCase() === lower);
}

function isDecisionCommand(parts) {
    return (
        (parts[0] === 'plot' || parts[0] === 'p') &&
        DECISION_COMMANDS.includes(parts[1]) &&
        parts.length >= 3
    );
}

function getPlotMatches(parts) {
    if (isDecisionCommand(parts)) {
        if (parts.length >= 4) {
            const flagPrefix = parts[3] ? parts[3].toLowerCase() : '';
            return flagPrefix
                ? VALUATION_HORIZON_FLAGS.filter((flag) => flag.startsWith(flagPrefix))
                : VALUATION_HORIZON_FLAGS;
        }
        return tickerMatches(parts[2]);
    }
    const subPrefixRaw = parts.slice(1).join(' ').toLowerCase();
    const normalizedSubPrefix = subPrefixRaw.replace(/\s+/g, '-');
    return normalizedSubPrefix
        ? PLOT_SUBCOMMANDS.filter((cmd) => cmd.startsWith(normalizedSubPrefix))
        : PLOT_SUBCOMMANDS;
}

function getHelpMatches(parts) {
    const subPrefix = parts[1] ? parts[1].toLowerCase() : '';
    return subPrefix
        ? HELP_SUBCOMMANDS.filter((cmd) => cmd.startsWith(subPrefix))
        : HELP_SUBCOMMANDS;
}

function getSubcommandMatches(parts) {
    if (parts.length < 2) {
        return null;
    }
    if (parts[0] === 'stats' || parts[0] === 's') {
        return getStatsMatches(parts);
    }
    if (parts[0] === 'plot' || parts[0] === 'p') {
        return getPlotMatches(parts);
    }
    if (parts[0] === 'help' || parts[0] === 'h') {
        return getHelpMatches(parts);
    }
    if (isValuationPaneVisible() && parts.length === 2 && isStandaloneValuationTicker(parts[0])) {
        const flagPrefix = parts[1] ? parts[1].toLowerCase() : '';
        return flagPrefix
            ? VALUATION_HORIZON_FLAGS.filter((flag) => flag.startsWith(flagPrefix))
            : VALUATION_HORIZON_FLAGS;
    }
    return null;
}

function getCommandMatches(searchPrefix) {
    const base = searchPrefix
        ? COMMAND_ALIASES.filter((cmd) => cmd.startsWith(searchPrefix))
        : COMMAND_ALIASES;
    const extra = isValuationPaneVisible()
        ? searchPrefix
            ? analysisTickerSymbols.filter((sym) => sym.toLowerCase().startsWith(searchPrefix))
            : analysisTickerSymbols
        : [];
    return [...base, ...extra].filter((cmd, index, arr) => arr.indexOf(cmd) === index);
}

function updateAutocompleteState(currentPrefixKey, matches, trimmedValue) {
    const lowerTrimmed = trimmedValue.toLowerCase();
    const prevMatch = autocompleteState.matches[autocompleteState.index];
    if (
        autocompleteState.prefix === currentPrefixKey &&
        autocompleteState.matches.length > 0 &&
        prevMatch &&
        lowerTrimmed.endsWith(prevMatch.toLowerCase())
    ) {
        autocompleteState.index = (autocompleteState.index + 1) % autocompleteState.matches.length;
    } else {
        autocompleteState.prefix = currentPrefixKey;
        autocompleteState.matches = matches;
        autocompleteState.index = 0;
    }
}

function resolveCanonicalTicker(token) {
    const lower = String(token || '').toLowerCase();
    const found = analysisTickerSymbols.find((s) => s.toLowerCase() === lower);
    return found || String(token || '').toUpperCase();
}

function applyAutocomplete(input, matches, hasSpace, parts) {
    const completed = autocompleteState.matches[autocompleteState.index];
    const suffix = matches.length === 1 ? ' ' : '';

    if (hasSpace && isDecisionCommand(parts) && parts.length >= 4) {
        input.value = `${parts[0]} ${parts[1]} ${resolveCanonicalTicker(parts[2])} ${completed}${suffix}`;
    } else if (hasSpace && (isDecisionCommand(parts) || isRatesTicker(parts))) {
        input.value = `${parts[0]} ${parts[1]} ${completed}${suffix}`;
    } else if (hasSpace && isValuationPaneVisible() && isStandaloneValuationTicker(parts[0])) {
        input.value = `${resolveCanonicalTicker(parts[0])} ${completed}${suffix}`;
    } else if (hasSpace && ['stats', 's', 'plot', 'p', 'help', 'h'].includes(parts[0])) {
        input.value = `${parts[0]} ${completed}${suffix}`;
    } else {
        input.value = `${completed}${suffix}`;
    }

    const newLength = input.value.length;
    input.setSelectionRange(newLength, newLength);
}

export function autocompleteCommand(input) {
    if (!input) {
        return;
    }
    const val = input.value;
    const trimmedValue = val.trim();
    const searchPrefix = trimmedValue.toLowerCase();

    if (!searchPrefix) {
        resetAutocompleteState();
        return;
    }

    const hasSpace = searchPrefix.includes(' ');
    const parts = searchPrefix.split(' ');
    if (
        /^(stats|s) rates $/i.test(val) ||
        (val.endsWith(' ') &&
            (parts.length === 2 || (parts.length === 3 && isStandaloneValuationTicker(parts[2]))) &&
            ['plot', 'p'].includes(parts[0]) &&
            DECISION_COMMANDS.includes(parts[1]))
    ) {
        parts.push('');
    }
    let matches = [];

    if (hasSpace) {
        const subMatches = getSubcommandMatches(parts);
        if (subMatches === null) {
            resetAutocompleteState();
            return;
        }
        matches = subMatches;
    } else {
        matches = getCommandMatches(searchPrefix);
    }

    if (matches.length === 0) {
        resetAutocompleteState();
        return;
    }

    updateAutocompleteState(searchPrefix, matches, trimmedValue);
    applyAutocomplete(input, matches, hasSpace, parts);
}
