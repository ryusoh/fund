import { fetchBenchmarkQuotes as fetchMarketQuotes } from '../../services/dataService.js';
import { fetchRealTimeData } from '../../transactions/realtimeData.js';
import { logger } from '../../utils/logger.js';
import { fetchPaperTiming } from './decisionTiming.js';

const DATA_CACHE_BUST = Date.now().toString();

export async function fetchJson(path) {
    const url = new URL(path, window.location.href);
    url.searchParams.set('v', DATA_CACHE_BUST);
    const response = await fetch(url.toString(), { cache: 'no-store' });
    if (!response.ok) {
        throw new Error(`Failed to load ${path}`);
    }
    return response.json();
}

export function unavailableHistory(symbol) {
    return {
        symbol,
        prices: [],
        eps: [],
        priceBasis: 'unavailable',
        priceBasisVerified: false,
        epsPointInTimeCertified: false,
    };
}

// A history belongs to one index load. Share the in-flight request with mobile
// prewarming and subsequent views of the same ticker.
function historyLoader(entry) {
    const path = entry.historyPath || `../data/analysis/${entry.symbol}.history.json`;
    let request;
    return () => {
        if (!request) {
            request = Promise.all([
                fetchJson(path),
                fetchJson(`../data/analysis/replay/${entry.symbol}.json`).catch(() => null),
            ])
                .then(([history, replay]) => (replay?.rows ? { ...history, replay } : history))
                .catch(() => unavailableHistory(entry.symbol));
        }
        return request;
    };
}

async function loadEntry(entry, initialSymbol) {
    try {
        const loadHistory = historyLoader(entry);
        if (String(entry.symbol).toUpperCase() === initialSymbol) {
            loadHistory();
        }
        const [raw, forecast] = await Promise.all([
            fetchJson(entry.path),
            entry.symbol === 'MRVL'
                ? fetchJson('../data/analysis/events/MRVL.json').catch(() => null)
                : undefined,
        ]);
        return { entry, raw, forecast, loadHistory };
    } catch (error) {
        logger.warn('Analysis lab load failed:', error);
        return null;
    }
}

async function loadTickers(initialSymbol) {
    /** @type {import('@js/types/data-contracts').AnalysisIndexPayload} */
    const index = await fetchJson('../data/analysis/index.json');
    const entries = Array.isArray(index?.tickers) ? index.tickers : [];
    return Promise.all([
        fetchMarketQuotes(entries.map((entry) => entry.symbol)).catch(() => null),
        Promise.all(entries.map((entry) => loadEntry(entry, initialSymbol))),
    ]);
}

export async function loadDecisionData(initialSymbol = '') {
    const [[liveQuotes, tickers], holdingsData, eventFlags, riskPolicy, realTimeData, paper] =
        await Promise.all([
            loadTickers(initialSymbol),
            fetchJson('../data/holdings_details.json'),
            fetchJson('../data/analysis/event_flags.json').catch(() => null),
            fetchJson('../data/analysis/risk_policy.json').catch(() => null),
            fetchRealTimeData().catch(() => null),
            fetchPaperTiming(),
        ]);
    return { tickers, liveQuotes, holdingsData, eventFlags, riskPolicy, realTimeData, paper };
}
