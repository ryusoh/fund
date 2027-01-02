import { logger } from '../../../utils/logger.js';
import {
    renderAsciiTable,
    formatNumeric,
    formatNumericPair,
    formatMarketCap,
    formatPercentageValue,
    formatPrice,
    format52WeekRange,
    formatVolume,
} from './formatting.js';

let analysisIndexCache = null;
const analysisDetailCache = new Map();

function resolveCurrency(market) {
    return typeof market.currency === 'string' && market.currency.trim()
        ? market.currency.trim().toUpperCase()
        : 'USD';
}

function resolveForwardPe(market, symbol, globalForwardPeMap, getFallbackValue) {
    let forwardPe = Number(market.forwardPe ?? NaN);
    if (!Number.isFinite(forwardPe)) {
        const fallback = getFallbackValue(globalForwardPeMap[symbol]);
        if (fallback !== null) {
            forwardPe = fallback;
        }
    }
    return forwardPe;
}

function marketNumber(value) {
    if (typeof value === 'string' && value.trim()) {
        return Number(value);
    }
    return typeof value === 'number' ? value : NaN;
}

function resolveEvToEbitda(directValue, enterpriseValue, ebitda) {
    if (Number.isFinite(directValue)) {
        return formatNumeric(directValue, 2);
    }
    if (Number.isFinite(enterpriseValue) && Number.isFinite(ebitda) && ebitda !== 0) {
        return formatNumeric(enterpriseValue / ebitda, 2);
    }
    return '–';
}

async function loadAnalysisIndex() {
    if (analysisIndexCache) {
        return analysisIndexCache;
    }
    const response = await fetch('../data/analysis/index.json', { cache: 'no-cache' });
    if (!response.ok) {
        throw new Error('Failed to load analysis index');
    }
    analysisIndexCache = await response.json();
    return analysisIndexCache;
}

async function loadAnalysisDetails(path) {
    if (!path) {
        return null;
    }
    if (analysisDetailCache.has(path)) {
        return analysisDetailCache.get(path);
    }
    const response = await fetch(path, { cache: 'no-cache' });
    if (!response.ok) {
        throw new Error(`Failed to load analysis details for ${path}`);
    }
    const payload = await response.json();
    analysisDetailCache.set(path, payload);
    return payload;
}

let peRatioCache = null;

async function loadPeRatioData() {
    if (peRatioCache) {
        return peRatioCache;
    }
    try {
        const response = await fetch('../data/output/figures/pe_ratio.json', { cache: 'no-cache' });
        if (response.ok) {
            peRatioCache = await response.json();
            return peRatioCache;
        }
    } catch (error) {
        logger.warn('Caught exception loading PE ratio data:', error);
    }
    return null;
}

export async function getFinancialStatsText() {
    try {
        const indexData = await loadAnalysisIndex();
        const tickers = Array.isArray(indexData?.tickers) ? indexData.tickers : [];
        if (!tickers.length) {
            return 'No financial data available for holdings.';
        }

        const peRatioData = await loadPeRatioData();
        const globalForwardPeMap = peRatioData?.forward_pe?.ticker_forward_pe || {};

        const getFallbackValue = (val) => {
            if (Number.isFinite(val)) {
                return Number(val);
            }
            if (Array.isArray(val) && val.length > 0) {
                for (let i = val.length - 1; i >= 0; i--) {
                    if (Number.isFinite(val[i])) {
                        return Number(val[i]);
                    }
                }
            }
            return null;
        };

        const rows = await Promise.all(
            tickers.map(async (entry) => {
                try {
                    const { symbol: entrySymbol, path } = entry || {};
                    const detail = await loadAnalysisDetails(path);
                    if (!detail || !detail.market) {
                        return null;
                    }
                    const market = detail.market;

                    const forwardPe = resolveForwardPe(
                        market,
                        detail.symbol || entrySymbol,
                        globalForwardPeMap,
                        getFallbackValue
                    );
                    const currency = resolveCurrency(market);
                    const enterpriseValue = marketNumber(market.enterpriseValue);
                    const ebitda = marketNumber(market.ebitda);

                    return [
                        detail.symbol || entrySymbol || '—',
                        formatNumericPair(market.eps, market.forwardEps, 2, '/'),
                        formatNumericPair(market.pe, forwardPe, 2, '/'),
                        formatNumeric(market.pegRatio, 2),
                        resolveEvToEbitda(marketNumber(market.evToEbitda), enterpriseValue, ebitda),
                        formatMarketCap(enterpriseValue, currency),
                        formatMarketCap(ebitda, currency),
                        formatPercentageValue(market.dividendYield, { digits: 2, mode: 'percent' }),
                        formatMarketCap(market.marketCap, currency),
                    ];
                } catch (error) {
                    logger.warn('Financial stats processing failed:', error);
                    return null;
                }
            })
        );

        const normalizedRows = rows.filter((row) => Array.isArray(row));
        if (!normalizedRows.length) {
            return 'No financial data available for holdings.';
        }

        const table = renderAsciiTable({
            title: 'FINANCIAL SNAPSHOT',
            compact: true,
            headers: ['Tkr', 'EPS/F', 'P/E/F', 'PEG', 'EV/EB', 'EV', 'EBITDA', 'Div%', 'MktCap'],
            rows: normalizedRows,
            alignments: [
                'left',
                'right',
                'right',
                'right',
                'right',
                'right',
                'right',
                'right',
                'right',
            ],
        });

        return `
${table}
`;
    } catch (error) {
        logger.warn('Financial stats processing failed:', error);
        return 'Error loading financial analysis data.';
    }
}

export async function getTechnicalStatsText() {
    try {
        const indexData = await loadAnalysisIndex();
        const tickers = Array.isArray(indexData?.tickers) ? indexData.tickers : [];
        if (!tickers.length) {
            return 'No technical data available for holdings.';
        }

        const rows = await Promise.all(
            tickers.map(async (entry) => {
                try {
                    const { symbol: entrySymbol, path } = entry || {};
                    const detail = await loadAnalysisDetails(path);
                    if (!detail || !detail.market) {
                        return null;
                    }
                    const market = detail.market;
                    const currency = resolveCurrency(market);

                    return [
                        detail.symbol || entrySymbol || '—',
                        formatPrice(market.price, currency),
                        format52WeekRange(
                            market.fiftyTwoWeekLow,
                            market.fiftyTwoWeekHigh,
                            currency
                        ),
                        formatPrice(market.fiftyDayAverage, currency),
                        formatPrice(market.twoHundredDayAverage, currency),
                        formatVolume(market.averageVolume),
                        formatVolume(market.averageDailyVolume10Day),
                        formatNumeric(market.beta, 2),
                        formatPercentageValue(market.volatility, { digits: 2, mode: 'fraction' }),
                    ];
                } catch (error) {
                    logger.warn('Financial stats processing failed:', error);
                    return null;
                }
            })
        );

        const normalizedRows = rows.filter((row) => Array.isArray(row));
        if (!normalizedRows.length) {
            return 'No technical data available for holdings.';
        }

        const table = renderAsciiTable({
            title: 'TECHNICAL SNAPSHOT',
            headers: [
                'Ticker',
                'Price',
                '52W Range',
                '50D Avg',
                '200D Avg',
                'Avg Vol',
                '10D Vol',
                'Beta',
                'Vol%',
            ],
            rows: normalizedRows,
            alignments: [
                'left',
                'right',
                'right',
                'right',
                'right',
                'right',
                'right',
                'right',
                'right',
            ],
        });

        return `
${table}
`;
    } catch (error) {
        logger.warn('Financial stats processing failed:', error);
        return 'Error loading technical analysis data.';
    }
}
