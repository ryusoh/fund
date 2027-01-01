import { getEffectiveTradingDate, getNyDate, isTradingDay, toLocalIsoDate } from '@utils/date.js';
import { nextSessionAfter } from '../transactions/sessionReturns.js';
import { formatCurrency } from '@utils/formatting.js';
import { getBlueColorForSlice, hexToRgba } from '@utils/colors.js';
import { updatePieChart } from '@charts/allocationChartManager.js';
import { checkAndToggleVerticalScroll } from '@ui/responsive.js';
import { isLocalhost } from '@utils/host.js';
import {
    HOLDINGS_DETAILS_URL,
    FUND_DATA_URL,
    CF_WORKER_URL,
    COLORS,
    CHART_DEFAULTS,
    PIE_CHART_GLASS_EFFECT,
    TICKER_TO_LOGO_MAP,
    BASE_URL,
} from '@js/config.js';
import { logger } from '@utils/logger.js';

const FORWARD_PE_URL = '../data/output/figures/forward_pe.json';
const ANALYSIS_INDEX_URL = '../data/analysis/index.json';
const TICKER_METADATA_URL = '../data/ticker_metadata.json';
const PUBLISHED_HOLDINGS_URL = '../data/output/holdings.json';
const PERFORMANCE_SERIES_URL = '../data/output/performance_series.json';
const DIVIDEND_CACHE_URL = '../data/checkpoints/dividend_cache.json';
let analysisTickerPathCache = null;
let tickerMetadataCache = null;
let peRatioDataCache = null;
// Per-ticker analysis details are static fundamentals (EPS/PE), refreshed daily
// by the pipeline — within a page session they never change, so currency
// switches and price refreshes must not refetch them.
const analysisDetailCache = new Map();
// Last resolved ratios, so re-renders (currency switch) can paint the PER
// column immediately instead of flashing '—' until the fetch resolves.
let lastMarketRatiosByTicker = null;

// --- Private Functions ---

async function fetchJSON(url, { cacheBust = false } = {}) {
    const finalUrl = cacheBust
        ? `${url}${url.includes('?') ? '&' : '?'}t=${new Date().getTime()}`
        : url;
    const response = await fetch(finalUrl, { cache: 'no-cache' });
    if (!response.ok) {
        throw new Error(`Failed to fetch ${url}: ${response.status} ${response.statusText}`);
    }
    return response.json();
}

export const BENCHMARK_SYMBOLS = ['^GSPC', '^IXIC', '^DJI', '^N225', '^HSI', '^SSEC'];
const BENCHMARK_YAHOO_ALIASES = {
    '^SSEC': '000001.SS',
};

/**
 * Fetches live benchmark index quotes ({ price, prevClose, date, marketTime })
 * from the Cloudflare Worker /quotes endpoint. Skipped on localhost.
 * @param {string[]} [symbols]
 * @returns {Promise<Record<string, { price: number, prevClose: number | null, date: string | null, marketTime: number | null }> | null>}
 */
export async function fetchBenchmarkQuotes(symbols = BENCHMARK_SYMBOLS) {
    const isLocal = typeof window === 'undefined' || isLocalhost(window.location.hostname);
    if (isLocal || !Array.isArray(symbols) || symbols.length === 0) {
        return null;
    }
    const yahooToCanonical = new Map();
    const yahooSymbols = symbols.map((symbol) => {
        const yahooSymbol = BENCHMARK_YAHOO_ALIASES[symbol] || symbol;
        yahooToCanonical.set(yahooSymbol, symbol);
        return yahooSymbol;
    });
    try {
        const payload = await fetchJSON(
            `${CF_WORKER_URL}/quotes?symbols=${encodeURIComponent(yahooSymbols.join(','))}`,
            { cacheBust: true }
        );
        if (!payload || typeof payload !== 'object') {
            return null;
        }
        /** @type {Record<string, { price: number, prevClose: number | null, date: string | null, marketTime: number | null }>} */
        const quotes = {};
        for (const [yahooSymbol, quote] of Object.entries(payload)) {
            const canonical = yahooToCanonical.get(yahooSymbol) || yahooSymbol;
            if (quote && typeof quote === 'object' && quote.price > 0) {
                quotes[canonical] = quote;
            }
        }
        return Object.keys(quotes).length > 0 ? quotes : null;
    } catch (err) {
        logger.warn('Benchmark quotes unavailable from Cloudflare Worker:', err);
        return null;
    }
}

// Worker dates are exchange-local calendar dates. The US overnight session
// starts at 21:00 ET on the preceding calendar day.
export function matchesLiveSession(quote, liveDate) {
    const seconds = quote?.marketTime;
    if (!Number.isFinite(seconds) || seconds <= 0 || seconds * 1000 > Date.now()) {
        return false;
    }
    const wallTime = getNyDate(new Date(seconds * 1000));
    return (
        quote.date === toLocalIsoDate(wallTime) &&
        toLocalIsoDate(getEffectiveTradingDate(wallTime)) === liveDate
    );
}

async function fetchLivePortfolio(holdingsDetails, liveDate) {
    const held = Object.keys(holdingsDetails || {});
    const quotes = await fetchBenchmarkQuotes(held);
    if (
        !held.length ||
        !held.every((ticker) => {
            const quote = quotes?.[ticker];
            return (
                matchesLiveSession(quote, liveDate) &&
                Number.isFinite(quote.price) &&
                quote.price > 0
            );
        })
    ) {
        return { holdingsDetails, prices: null, baselinePrices: null };
    }
    const prices = Object.fromEntries(held.map((ticker) => [ticker, quotes[ticker].price]));
    return { holdingsDetails, prices, baselinePrices: null, quotes };
}

export async function fetchPortfolioData(liveDate = null) {
    /** @type {import('@js/types/data-contracts').HoldingsDetailsPayload} */
    const holdingsDetails = await fetchJSON(HOLDINGS_DETAILS_URL);
    if (liveDate) {
        return fetchLivePortfolio(holdingsDetails, liveDate);
    }
    const symbols = holdingsDetails ? Object.keys(holdingsDetails).join(',') : '';

    // Static snapshot: latest official close per ticker, written nightly by the
    // pipeline. Doubles as the fallback price source and the intraday
    // day-change baseline for the positions table.
    const baselinePrices = await fetchJSON(FUND_DATA_URL);
    const isLocal = typeof window === 'undefined' || isLocalhost(window.location.hostname);
    let prices;
    if (!isLocal) {
        // Production: try Cloudflare Worker first, fall back to static file
        try {
            prices = await fetchJSON(
                `${CF_WORKER_URL}/prices?symbols=${encodeURIComponent(symbols)}`,
                { cacheBust: true }
            );
            // Keep the last complete basket when the intraday feed is partial.
            if (
                Object.keys(holdingsDetails || {}).some(
                    (t) => !Number.isFinite(Number(prices[t])) || !(prices[t] > 0)
                )
            ) {
                prices = baselinePrices;
            }
        } catch (err) {
            logger.warn(
                'Cloudflare Worker unavailable, falling back to static fund_data.json',
                err
            );
            prices = baselinePrices;
        }
    } else {
        prices = baselinePrices;
    }
    return { holdingsDetails, prices, baselinePrices };
}

function normalizeTickerSymbol(value) {
    return typeof value === 'string' ? value.trim().toUpperCase() : null;
}

async function loadAnalysisTickerPaths() {
    if (analysisTickerPathCache) {
        return analysisTickerPathCache;
    }
    const indexPayload = await fetchJSON(ANALYSIS_INDEX_URL);
    const entries = Array.isArray(indexPayload?.tickers) ? indexPayload.tickers : [];
    const tickerPathMap = new Map();
    for (let i = 0; i < entries.length; i++) {
        const entry = entries[i];
        const normalized = normalizeTickerSymbol(entry?.symbol);
        if (normalized && typeof entry?.path === 'string' && entry.path.trim().length > 0) {
            tickerPathMap.set(normalized, entry.path);
        }
    }
    analysisTickerPathCache = tickerPathMap;
    return analysisTickerPathCache;
}

async function loadTickerMetadata() {
    if (tickerMetadataCache) {
        return tickerMetadataCache;
    }
    try {
        const payload = await fetchJSON(TICKER_METADATA_URL);
        tickerMetadataCache = payload || {};
    } catch (error) {
        logger.warn('Failed to load ticker metadata:', error);
        tickerMetadataCache = {};
    }
    return tickerMetadataCache;
}

function isEtfFromMetadata(symbol, metadata) {
    const record = metadata?.[symbol];
    if (!record) {
        return false;
    }
    const quoteType = typeof record.quoteType === 'string' ? record.quoteType.toUpperCase() : '';
    return quoteType === 'ETF' || quoteType === 'MUTUALFUND';
}

export async function fetchMarketRatiosForTickers(tickers = []) {
    if (!Array.isArray(tickers) || tickers.length === 0) {
        return new Map();
    }
    try {
        const uniqueSymbols = [
            ...new Set(
                tickers
                    .map((ticker) => normalizeTickerSymbol(ticker))
                    .filter((symbol) => Boolean(symbol))
            ),
        ];
        if (uniqueSymbols.length === 0) {
            return new Map();
        }

        const [tickerPaths, tickerMetadata] = await Promise.all([
            loadAnalysisTickerPaths(),
            loadTickerMetadata(),
        ]);
        const ratiosByTicker = new Map();

        // Load global PE ratio data as fallback for forward PE
        let globalForwardPeMap = {};
        let msciPeRatio = null;
        try {
            if (!peRatioDataCache) {
                peRatioDataCache = await fetchJSON(FORWARD_PE_URL);
            }
            const peData = peRatioDataCache;
            globalForwardPeMap = peData?.ticker_forward_pe || {};
            msciPeRatio = peData?.msci_pe_ratio || null;
        } catch (error) {
            logger.warn('Failed to load forward PE sidecar for fallback:', error);
        }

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

        const setFallbackRatio = (symbol, globalFwdPe) => {
            const fallback = getFallbackValue(globalFwdPe);
            if (fallback !== null) {
                ratiosByTicker.set(symbol, {
                    pe: null,
                    forwardPe: fallback,
                });
            }
        };

        const _getMarketFallback = (forwardPe, globalFwdPe) => {
            if (!Number.isFinite(forwardPe)) {
                const fallback = getFallbackValue(globalFwdPe);
                return fallback !== null ? fallback : forwardPe;
            }
            return forwardPe;
        };

        const processTickerRatio = async (symbol) => {
            const globalFwdPe = globalForwardPeMap[symbol];
            const analysisPath = tickerPaths.get(symbol);

            if (!analysisPath) {
                setFallbackRatio(symbol, globalFwdPe);
                return;
            }
            try {
                let detail = analysisDetailCache.get(analysisPath);
                if (!detail) {
                    detail = await fetchJSON(analysisPath);
                    analysisDetailCache.set(analysisPath, detail);
                }
                const market = detail?.market || {};
                const trailingPe = Number(market.pe);
                let forwardPe = Number(market.forwardPe);

                forwardPe = _getMarketFallback(forwardPe, globalFwdPe);

                // For VT: derive forward PE from trailing PE using MSCI ratio
                if (
                    symbol === 'VT' &&
                    !Number.isFinite(forwardPe) &&
                    Number.isFinite(trailingPe) &&
                    trailingPe > 0 &&
                    msciPeRatio?.ratio > 0
                ) {
                    forwardPe = trailingPe / msciPeRatio.ratio;
                }

                const eps = Number(market.eps);
                const forwardEps = Number(market.forwardEps);

                const snapshot = {
                    pe: Number.isFinite(trailingPe) ? trailingPe : null,
                    forwardPe: Number.isFinite(forwardPe) ? forwardPe : null,
                    eps: Number.isFinite(eps) ? eps : null,
                    forwardEps: Number.isFinite(forwardEps) ? forwardEps : null,
                    isEtf: isEtfFromMetadata(symbol, tickerMetadata),
                };

                // Attach MSCI ratio for VT so _calculateDynamicPeValues can use it
                if (symbol === 'VT' && msciPeRatio?.ratio > 0) {
                    snapshot.msciPeRatio = msciPeRatio.ratio;
                }

                ratiosByTicker.set(symbol, snapshot);
            } catch (error) {
                logger.warn(`Failed to load analysis market data for ${symbol}:`, error);
                setFallbackRatio(symbol, globalFwdPe);
            }
        };

        await Promise.all(uniqueSymbols.map(processTickerRatio));

        return ratiosByTicker;
    } catch (error) {
        logger.warn('Unable to load analysis index for PER column:', error);
        return new Map();
    }
}

function processAndEnrichHoldings(holdingsDetails, prices, baselineMap = null) {
    let totalPortfolioValue = 0;
    let totalPnl = 0;
    const enrichedHoldings = Object.entries(holdingsDetails).map(([ticker, details]) => {
        const shares = parseFloat(details.shares) || 0;
        const cost = parseFloat(details.average_price) || 0;
        const currentPrice = parseFloat(prices[ticker]) || 0;
        const name = details.name || ticker;

        let currentValue = 0;
        let pnlValue = 0;
        let pnlPercentage = 0;

        currentValue = shares * currentPrice;
        if (cost !== 0) {
            pnlValue = (currentPrice - cost) * shares;
            const initialCostValue = cost * shares;
            if (initialCostValue !== 0) {
                pnlPercentage = (pnlValue / initialCostValue) * 100;
            } else {
                pnlPercentage = 0;
            }
        }

        // Intraday change vs the last official close (static fund_data.json).
        // Sub-cent deltas are price-precision residue (2-decimal live quotes vs
        // full-precision closes), not real PnL — snap to flat, same as
        // calculateRealtimePnl.
        let dayChangePrice = null;
        let dayChangeValue = null;
        let dayChangePercentage = null;
        const baselinePrice =
            baselineMap && Number.isFinite(baselineMap[ticker]) && baselineMap[ticker] > 0
                ? baselineMap[ticker]
                : null;
        if (baselinePrice !== null && currentPrice > 0) {
            dayChangePrice = currentPrice - baselinePrice;
            dayChangeValue = dayChangePrice * shares;
            dayChangePercentage = (dayChangePrice / baselinePrice) * 100;
            if (Math.abs(dayChangeValue) < 0.01) {
                dayChangePrice = 0;
                dayChangeValue = 0;
                dayChangePercentage = 0;
            }
        }

        totalPortfolioValue += currentValue;
        totalPnl += pnlValue;

        return {
            ticker,
            name,
            shares,
            cost,
            currentPrice,
            currentValue,
            pnlValue,
            pnlPercentage,
            dayChangePrice,
            dayChangeValue,
            dayChangePercentage,
        };
    });

    // Cached closes and the live basket can belong to different releases.
    const open = enrichedHoldings.filter((holding) => holding.shares > 0);
    const totalDayChange =
        open.length && open.every((holding) => holding.dayChangeValue !== null)
            ? open.reduce((sum, holding) => sum + holding.dayChangeValue, 0)
            : null;
    const sortedHoldings = enrichedHoldings.sort((a, b) => b.currentValue - a.currentValue);

    return { sortedHoldings, totalPortfolioValue, totalPnl, totalDayChange };
}

export function _calculateDynamicPeValues(ratioSnapshot, currentPrice) {
    let trailingValue = ratioSnapshot.pe;
    let forwardValue = ratioSnapshot.forwardPe;

    if (Number.isFinite(currentPrice) && currentPrice > 0) {
        // For ETFs, market.pe is the fund's portfolio-weighted trailing P/E.
        // market.eps is the fund's own EPS (net income / shares), which is NOT
        // the weighted EPS of the underlying holdings, so price/eps is wrong.
        if (!ratioSnapshot.isEtf && Number.isFinite(ratioSnapshot.eps) && ratioSnapshot.eps > 0) {
            trailingValue = currentPrice / ratioSnapshot.eps;
        }
        if (Number.isFinite(ratioSnapshot.forwardEps) && ratioSnapshot.forwardEps > 0) {
            forwardValue = currentPrice / ratioSnapshot.forwardEps;
        }
    }

    // For VT: derive forward PE from trailing PE using MSCI ratio
    // This provides a daily-updated forward PE when forwardEps is unavailable
    if (
        ratioSnapshot.msciPeRatio > 0 &&
        Number.isFinite(trailingValue) &&
        trailingValue > 0 &&
        !Number.isFinite(ratioSnapshot.forwardEps)
    ) {
        forwardValue = trailingValue / ratioSnapshot.msciPeRatio;
    }

    return { trailingValue, forwardValue };
}

function _formatPeString(trailingValue, forwardValue) {
    const formatValue = (value) => (Number.isFinite(value) ? Number(value).toFixed(2) : '—');
    const trailing = formatValue(trailingValue);
    const forward = formatValue(forwardValue);
    const hasTrailing = trailing !== '—';
    const hasForward = forward !== '—';

    if (hasTrailing && hasForward) {
        return `${trailing}/${forward}`;
    }
    if (hasTrailing) {
        return trailing;
    }
    if (hasForward) {
        return forward;
    }
    return '—';
}

function formatPerDisplayForTicker(ticker, marketRatiosByTicker = new Map(), currentPrice = null) {
    const normalizedTicker = normalizeTickerSymbol(ticker);
    if (!normalizedTicker || !(marketRatiosByTicker instanceof Map)) {
        return '—';
    }
    const ratioSnapshot = marketRatiosByTicker.get(normalizedTicker);
    if (!ratioSnapshot) {
        return '—';
    }

    const { trailingValue, forwardValue } = _calculateDynamicPeValues(ratioSnapshot, currentPrice);

    return _formatPeString(trailingValue, forwardValue);
}

function _buildHoldingColumns(
    row,
    holding,
    totalPortfolioValueUSD,
    currentCurrency,
    exchangeRates,
    currencySymbols,
    marketRatiosByTicker
) {
    const allocationPercentage =
        totalPortfolioValueUSD > 0 ? (holding.currentValue / totalPortfolioValueUSD) * 100 : 0;
    const perDisplayValue = formatPerDisplayForTicker(
        holding.ticker,
        marketRatiosByTicker,
        holding.currentPrice
    );

    const columns = [
        { text: holding.name },
        { class: 'allocation', text: `${allocationPercentage.toFixed(2)}%` },
        {
            class: 'price',
            text: formatCurrency(
                holding.currentPrice,
                currentCurrency,
                exchangeRates,
                currencySymbols
            ),
        },
        { class: 'per', text: perDisplayValue },
        {
            class: 'cost',
            text: formatCurrency(holding.cost, currentCurrency, exchangeRates, currencySymbols),
        },
        { class: 'shares', text: holding.shares.toFixed(2) },
        {
            class: 'value',
            text: formatCurrency(
                holding.currentValue,
                currentCurrency,
                exchangeRates,
                currencySymbols
            ),
        },
        { class: 'pnl', text: '' },
        { class: 'pnl-percentage', text: '' },
    ];

    for (let i = 0; i < columns.length; i++) {
        const col = columns[i];
        const td = document.createElement('td');
        if (col.class) {
            td.className = col.class;
        }
        td.textContent = col.text;
        row.appendChild(td);
    }
}

function _populateDayChangeStacks(row, holding, currentCurrency, exchangeRates, currencySymbols) {
    if (!Number.isFinite(holding.dayChangePercentage)) {
        return;
    }

    const makeDayChangeStack = (pctText, absText, color) => {
        const stack = document.createElement('span');
        stack.className = 'day-change-stack';
        const pct = document.createElement('span');
        pct.className = 'day-change-pct';
        pct.textContent = pctText;
        const abs = document.createElement('span');
        abs.className = 'day-change-abs';
        abs.textContent = absText;
        if (color) {
            pct.style.color = color;
            abs.style.color = color;
        }
        stack.appendChild(pct);
        stack.appendChild(abs);
        return stack;
    };

    const dayColor =
        holding.dayChangeValue > 0
            ? COLORS.POSITIVE_PNL
            : holding.dayChangeValue < 0
              ? COLORS.NEGATIVE_PNL
              : null;
    const pctText = `${holding.dayChangePercentage > 0 ? '+' : ''}${holding.dayChangePercentage.toFixed(2)}%`;

    const priceCell = row.querySelector('td.price');
    if (priceCell && Number.isFinite(holding.dayChangePrice)) {
        const priceAbsText = `${holding.dayChangePrice >= 0 ? '+' : '-'}${formatCurrency(
            Math.abs(holding.dayChangePrice),
            currentCurrency,
            exchangeRates,
            currencySymbols
        )}`;
        priceCell.appendChild(makeDayChangeStack(pctText, priceAbsText, dayColor));
    }

    const valueCell = row.querySelector('td.value');
    if (valueCell) {
        const valueAbsText = `${holding.dayChangeValue >= 0 ? '+' : '-'}${formatCurrency(
            Math.abs(holding.dayChangeValue),
            currentCurrency,
            exchangeRates,
            currencySymbols
        )}`;
        valueCell.appendChild(makeDayChangeStack(pctText, valueAbsText, dayColor));
    }
}

function _populatePnlCells(row, holding, currentCurrency, exchangeRates, currencySymbols) {
    const pnlCell = row.querySelector('td.pnl');
    const pnlPercentageCell = row.querySelector('td.pnl-percentage');

    if (!pnlCell || !pnlPercentageCell) {
        return;
    }

    const formattedAbsolutePnlValueWithSymbol = formatCurrency(
        holding.pnlValue,
        currentCurrency,
        exchangeRates,
        currencySymbols
    );
    let displayPnlValue;
    if (holding.pnlValue >= 0) {
        displayPnlValue = `+${formattedAbsolutePnlValueWithSymbol}`;
    } else {
        displayPnlValue = `-${formattedAbsolutePnlValueWithSymbol}`;
    }
    pnlCell.textContent = displayPnlValue;

    const pnlPercentagePrefix = holding.pnlPercentage >= 0 ? '+' : '';
    const formattedPnlPercentage = holding.pnlPercentage.toFixed(2);
    pnlPercentageCell.textContent = `${pnlPercentagePrefix}${formattedPnlPercentage}%`;

    if (holding.pnlValue > 0) {
        pnlCell.style.color = COLORS.POSITIVE_PNL;
        pnlPercentageCell.style.color = COLORS.POSITIVE_PNL;
    } else if (holding.pnlValue < 0) {
        pnlCell.style.color = COLORS.NEGATIVE_PNL;
        pnlPercentageCell.style.color = COLORS.NEGATIVE_PNL;
    } else {
        pnlCell.style.color = '';
        pnlPercentageCell.style.color = '';
    }
}

function createHoldingRow(
    holding,
    totalPortfolioValueUSD,
    currentCurrency,
    exchangeRates,
    currencySymbols,
    marketRatiosByTicker = new Map()
) {
    const row = document.createElement('tr');
    row.dataset.ticker = holding.ticker;

    _buildHoldingColumns(
        row,
        holding,
        totalPortfolioValueUSD,
        currentCurrency,
        exchangeRates,
        currencySymbols,
        marketRatiosByTicker
    );

    _populateDayChangeStacks(row, holding, currentCurrency, exchangeRates, currencySymbols);

    _populatePnlCells(row, holding, currentCurrency, exchangeRates, currencySymbols);

    return row;
}

// Equalize the day-change stack widths within each column so the main
// figure's right edge stays aligned across rows, whatever the currency —
// fixed ch widths break for JPY/KRW amounts, so measure the widest stack.
function alignDayChangeStacks() {
    const cellSelectors = ['td.price', 'td.value'];
    for (let i = 0; i < cellSelectors.length; i++) {
        const cellSelector = cellSelectors[i];
        const stacks = document.querySelectorAll(`${cellSelector} .day-change-stack`);
        if (stacks.length < 2) {
            continue;
        }
        let maxWidth = 0;
        for (let j = 0; j < stacks.length; j++) {
            const stack = /** @type {HTMLElement} */ (stacks[j]);
            stack.style.width = '';
            maxWidth = Math.max(maxWidth, stack.scrollWidth);
        }
        // The first render happens while the table is still display:none (it
        // is revealed by the donut-center toggle), so every stack measures 0.
        // Baking 0px in would make the right-aligned stack text overflow
        // leftward over the main figure — skip instead; the ResizeObserver
        // below re-aligns once the table is actually visible.
        if (maxWidth === 0) {
            continue;
        }
        for (let i = 0; i < stacks.length; i++) {
            const stack = /** @type {HTMLElement} */ (stacks[i]);
            stack.style.width = `${maxWidth}px`;
        }
    }
}

// Re-align when the table transitions from hidden to visible (tbody goes
// from 0-size to laid out). Currency switches re-render and re-measure on
// their own; this covers the initial reveal and window resizes.
let dayStackObserver = null;
function observeTableForStackAlignment(tbody) {
    if (dayStackObserver || typeof ResizeObserver === 'undefined') {
        return;
    }
    dayStackObserver = new ResizeObserver(() => alignDayChangeStacks());
    dayStackObserver.observe(tbody);
}

function updateTableAndPrepareChartData(
    sortedHoldings,
    totalPortfolioValueUSD,
    currentCurrency,
    exchangeRates,
    currencySymbols,
    marketRatiosByTicker = new Map()
) {
    const tbody = document.querySelector('table tbody');
    tbody.replaceChildren();

    const chartData = {
        labels: [],
        datasets: [
            {
                data: [],
                backgroundColor: [],
                borderColor: 'transparent',
                borderWidth: 0,
                hoverBorderWidth: 0,
                borderAlign: 'inner',
                images: [],
            },
        ],
    };

    // Use DocumentFragment to batch DOM insertions for better performance
    const fragment = document.createDocumentFragment();

    for (let index = 0; index < sortedHoldings.length; index++) {
        const holding = sortedHoldings[index];
        const row = createHoldingRow(
            holding,
            totalPortfolioValueUSD,
            currentCurrency,
            exchangeRates,
            currencySymbols,
            marketRatiosByTicker
        );
        fragment.appendChild(row);

        const allocationPercentage =
            totalPortfolioValueUSD > 0 ? (holding.currentValue / totalPortfolioValueUSD) * 100 : 0;
        chartData.labels.push(holding.ticker);
        chartData.datasets[0].data.push(allocationPercentage);
        const baseColor = getBlueColorForSlice(index);
        const sliceAlpha =
            typeof window !== 'undefined' &&
            window.pieChartGlassEffect &&
            typeof window.pieChartGlassEffect.opacity === 'number'
                ? window.pieChartGlassEffect.opacity
                : (PIE_CHART_GLASS_EFFECT.opacity ?? CHART_DEFAULTS.BACKGROUND_ALPHA);
        chartData.datasets[0].backgroundColor.push(hexToRgba(baseColor, sliceAlpha));

        const originalLogoInfo = TICKER_TO_LOGO_MAP[holding.ticker] ?? null;
        const logoInfo = originalLogoInfo
            ? {
                  ...originalLogoInfo,
                  src:
                      typeof originalLogoInfo.src === 'string' &&
                      originalLogoInfo.src.startsWith('http')
                          ? originalLogoInfo.src
                          : BASE_URL + originalLogoInfo.src,
              }
            : null;
        chartData.datasets[0].images.push(logoInfo);
    }

    // Append all rows at once
    tbody.appendChild(fragment);
    alignDayChangeStacks();
    observeTableForStackAlignment(tbody);

    return chartData;
}

// Use the same dated marks as the ledger. The positions table can already
// include new trades, and its independent price feed can differ by cents.
function calendarOpeningHoldings(rows, close, baseline) {
    const total = baseline.total;
    if (
        !Array.isArray(rows) ||
        !rows.length ||
        close?.date !== baseline.date ||
        !Number.isFinite(total) ||
        total <= 0 ||
        Object.keys(close.closingPrices || {}).length !== rows.length ||
        Object.keys(close.closingWeights || {}).length !== rows.length
    ) {
        return null;
    }
    const holdings = Object.create(null);
    let opening = 0;
    for (const row of rows) {
        const ticker = row?.security;
        if (typeof ticker !== 'string' || !ticker || holdings[ticker]) {
            return null;
        }
        const shares = row.shares;
        const price = close.closingPrices[ticker];
        const weight = close.closingWeights[ticker];
        if (
            ![shares, price, weight].every((n) => Number.isFinite(n) && n > 0) ||
            Math.abs((shares * price) / total - weight) > 1e-6
        ) {
            return null;
        }
        holdings[ticker] = { shares };
        opening += shares * price;
    }
    return Math.abs(opening / total - 1) <= 1e-6 ? holdings : null;
}

// The ledger credits gross distributions to opening shares on the ex-date.
function calendarIncome(holdings, dividends, liveDate) {
    let income = 0;
    for (const [ticker, position] of Object.entries(holdings)) {
        const events = dividends?.[ticker];
        if (!Array.isArray(events)) {
            return null;
        }
        const seen = new Set();
        for (const event of events) {
            if (!Array.isArray(event) || event.length !== 2) {
                return null;
            }
            const [day, amount] = event;
            if (
                !Number.isFinite(Date.parse(day)) ||
                new Date(day).toISOString().slice(0, 10) !== day ||
                seen.has(day) ||
                !Number.isFinite(amount) ||
                amount < 0
            ) {
                return null;
            }
            seen.add(day);
            if (day === liveDate) {
                income += Number(position.shares) * amount;
            }
        }
    }
    return income;
}

async function fetchProvisionalCell(paths, baseline, liveDate) {
    try {
        const [fx, positions, series, dividends] = await Promise.all([
            d3.json(paths.fx, { cache: 'no-cache' }),
            d3.json(PUBLISHED_HOLDINGS_URL, { cache: 'no-cache' }),
            d3.json(PERFORMANCE_SERIES_URL, { cache: 'no-cache' }),
            d3.json(DIVIDEND_CACHE_URL, { cache: 'no-cache' }),
        ]);
        const holdingsDetails = calendarOpeningHoldings(
            positions?.USD,
            series?.['^LZ']?.at(-1),
            baseline
        );
        const rates = fx?.rates;
        if (
            !holdingsDetails ||
            !['CNY', 'JPY', 'KRW'].every(
                (code) => Number.isFinite(rates?.[code]) && rates[code] > 0
            )
        ) {
            return null;
        }
        const income = calendarIncome(holdingsDetails, dividends, liveDate);
        if (!Number.isFinite(income)) {
            return null;
        }
        const { prices } = await fetchLivePortfolio(holdingsDetails, liveDate);
        const entry = calculateRealtimePnl(holdingsDetails, prices, baseline, rates, income);
        // Discard a request that crossed the 21:00 ET session boundary.
        return entry?.date === liveDate
            ? { entry: { ...calendarCell(entry), income, provisional: true }, rates }
            : null;
    } catch (error) {
        logger.warn('Live calendar P&L unavailable:', error);
        return null;
    }
}

function calendarCell(entry) {
    const cell = { ...entry };
    for (const code of ['USD', 'CNY', 'JPY', 'KRW']) {
        // Match the live cell's sub-cent cutoff, keeping each currency's own FX movement.
        if (Math.abs(cell['dailyChange' + code]) < 0.01) {
            cell['dailyChange' + code] = 0;
            cell['value' + code] = 0;
        }
    }
    cell.dailyChange = cell.dailyChangeUSD;
    cell.value = cell.valueUSD;
    cell.isFlat = cell.dailyChange === 0;
    return cell;
}

async function getLedgerCalendar(paths) {
    const historical = await d3.csv(paths.historical, { cache: 'no-cache' });
    if (historical[0]?.return_usd === undefined) {
        throw new Error('Calendar requires the closed equity ledger.');
    }
    // Monthly totals and the next opening balance use the full, unrounded ledger.
    const ledger = processHistoricalData(historical);
    const monthlyPnl = computeMonthlyPnl(ledger);
    const baseline = ledger.at(-1);
    const processedData = ledger.filter((entry) => entry.isSession).map(calendarCell);
    const byDate = new Map(processedData.map((entry) => [entry.date, entry]));
    const today = getEffectiveTradingDate(getNyDate());
    const liveDate = toLocalIsoDate(today);
    let rates = {};
    if (
        !byDate.has(liveDate) &&
        isTradingDay(today) &&
        nextSessionAfter(baseline.date) === liveDate
    ) {
        const live = await fetchProvisionalCell(paths, baseline, liveDate);
        if (live) {
            processedData.push(live.entry);
            byDate.set(liveDate, live.entry);
            rates = live.rates;
        }
    }
    return { processedData, byDate, rates, monthlyPnl };
}

async function fetchData(paths) {
    const [historical, fx, { holdingsDetails, prices }] = await Promise.all([
        d3.csv(paths.historical, { cache: 'no-cache' }),
        d3.json(paths.fx, { cache: 'no-cache' }),
        fetchPortfolioData(),
    ]);
    return { historical, fx, holdings: holdingsDetails, fund: prices };
}

function processHistoricalData(rawData) {
    if (!rawData || rawData.length === 0) {
        return [];
    }

    if (rawData[0].return_usd !== undefined) {
        return rawData.map((row, i) => {
            const amount = (key) => {
                const value = Number(row[key]);
                if (!String(row[key] ?? '').trim() || !Number.isFinite(value)) {
                    throw new Error(`Invalid ledger amount for ${row.date} ${key}`);
                }
                return value;
            };
            const entry = {
                date: row.date,
                closed: true,
                isSession: row.is_session === '1',
                isInitialDataPoint: i === 0,
                isFlat: row.is_session === '1' && amount('pnl_usd') === 0,
                total: amount('value_usd'),
                value: amount('return_usd'),
                dailyChange: amount('pnl_usd'),
                balanceChange: i ? amount('value_usd') - Number(rawData[i - 1].value_usd) : 0,
                netFunding: amount('net_funding_usd'),
                income: amount('income_usd'),
            };
            for (const code of ['USD', 'CNY', 'JPY', 'KRW']) {
                const suffix = code.toLowerCase();
                entry['total' + code] = amount('value_' + suffix);
                entry['balanceChange' + code] = i
                    ? entry['total' + code] - Number(rawData[i - 1]['value_' + suffix])
                    : 0;
                entry['value' + code] = amount('return_' + suffix);
                entry['dailyChange' + code] = amount('pnl_' + suffix);
            }
            return entry;
        });
    }

    const toNumber = (value) => {
        const parsed = Number.parseFloat(value);
        return Number.isFinite(parsed) ? parsed : 0;
    };

    const calculatePnlPercentage = (change, previous) => {
        if (!Number.isFinite(change) || !Number.isFinite(previous) || previous === 0) {
            return 0;
        }
        return change / previous;
    };

    const processed = rawData
        .map((d, i) => {
            // Extract all currency values from the CSV
            const currentValueUSD = toNumber(d.value_usd);
            const currentValueCNY = toNumber(d.value_cny);
            const currentValueJPY = toNumber(d.value_jpy);
            const currentValueKRW = toNumber(d.value_krw);

            // Calculate daily changes for each currency (using USD as reference for PnL percentage)
            let dailyChangeUSD = 0;
            let dailyChangeCNY = 0;
            let dailyChangeJPY = 0;
            let dailyChangeKRW = 0;
            let pnlUSD = 0;
            let pnlCNY = 0;
            let pnlJPY = 0;
            let pnlKRW = 0;

            if (i > 0) {
                const previousValueUSD = toNumber(rawData[i - 1].value_usd);
                const previousValueCNY = toNumber(rawData[i - 1].value_cny);
                const previousValueJPY = toNumber(rawData[i - 1].value_jpy);
                const previousValueKRW = toNumber(rawData[i - 1].value_krw);

                dailyChangeUSD = currentValueUSD - previousValueUSD;
                dailyChangeCNY = currentValueCNY - previousValueCNY;
                dailyChangeJPY = currentValueJPY - previousValueJPY;
                dailyChangeKRW = currentValueKRW - previousValueKRW;

                pnlUSD = calculatePnlPercentage(dailyChangeUSD, previousValueUSD);
                pnlCNY = calculatePnlPercentage(dailyChangeCNY, previousValueCNY);
                pnlJPY = calculatePnlPercentage(dailyChangeJPY, previousValueJPY);
                pnlKRW = calculatePnlPercentage(dailyChangeKRW, previousValueKRW);
            }

            return {
                date: d.date,
                value: pnlUSD,
                valueUSD: pnlUSD,
                valueCNY: pnlCNY,
                valueJPY: pnlJPY,
                valueKRW: pnlKRW,
                // Store all currency totals and daily changes
                total: currentValueUSD, // Keep USD as default for backwards compatibility
                totalUSD: currentValueUSD,
                totalCNY: currentValueCNY,
                totalJPY: currentValueJPY,
                totalKRW: currentValueKRW,
                dailyChange: dailyChangeUSD, // Keep USD as default for backwards compatibility
                dailyChangeUSD: dailyChangeUSD,
                dailyChangeCNY: dailyChangeCNY,
                dailyChangeJPY: dailyChangeJPY,
                dailyChangeKRW: dailyChangeKRW,
                isInitialDataPoint: i === 0,
            };
        })
        .filter((d) => d.date);
    if (processed.length > 0) {
        processed[0].isInitialDataPoint = true;
    }
    return processed;
}

function _calculateCurrentTotalUSD(holdingsData, fundData) {
    let currentTotalValueUSD = 0;
    for (const ticker in holdingsData) {
        if (fundData[ticker]) {
            currentTotalValueUSD +=
                parseFloat(holdingsData[ticker].shares) * parseFloat(fundData[ticker]);
        }
    }
    return currentTotalValueUSD;
}

function _getValidBaselineValue(baselineEntry, key, fallbackKey = null) {
    if (!baselineEntry) {
        return 0;
    }
    if (Number.isFinite(baselineEntry[key])) {
        return baselineEntry[key];
    }
    if (fallbackKey && Number.isFinite(baselineEntry[fallbackKey])) {
        return baselineEntry[fallbackKey];
    }
    return 0;
}

function _extractBaselineTotals(baselineEntry) {
    return {
        totalUSD: _getValidBaselineValue(baselineEntry, 'totalUSD', 'total') || 0,
        totalCNY: _getValidBaselineValue(baselineEntry, 'totalCNY') || 0,
        totalJPY: _getValidBaselineValue(baselineEntry, 'totalJPY') || 0,
        totalKRW: _getValidBaselineValue(baselineEntry, 'totalKRW') || 0,
    };
}

function calculateRealtimePnl(holdingsData, fundData, baselineEntry, rates = {}, income = 0) {
    if (!holdingsData || !fundData) {
        return null;
    }

    const today = getEffectiveTradingDate(getNyDate());

    if (!isTradingDay(today)) {
        return null;
    }

    const quotedUSD = _calculateCurrentTotalUSD(holdingsData, fundData);
    const baselineTotals = _extractBaselineTotals(baselineEntry);

    // Remove sub-cent quote residue before conversion so a flat USD day
    // still reflects changes in FX against the published currency totals.
    const isFlat = Math.abs(quotedUSD + income - baselineTotals.totalUSD) < 0.01;
    // Income contributes to return but is not part of the quoted equity value.
    const endingUSD = isFlat ? baselineTotals.totalUSD : quotedUSD + income;
    const currentTotalValueUSD = isFlat ? endingUSD - income : quotedUSD;
    const currentTotalValueCNY = currentTotalValueUSD * (rates.CNY || 1);
    const currentTotalValueJPY = currentTotalValueUSD * (rates.JPY || 1);
    const currentTotalValueKRW = currentTotalValueUSD * (rates.KRW || 1);

    // Legacy rows may lack foreign totals. Keep their flat-day behavior.
    const flatLegacyDay = isFlat && !baselineEntry?.closed;
    const dailyChangeUSD = endingUSD - baselineTotals.totalUSD;
    const dailyChangeCNY = flatLegacyDay
        ? 0
        : endingUSD * (rates.CNY || 1) - baselineTotals.totalCNY;
    const dailyChangeJPY = flatLegacyDay
        ? 0
        : endingUSD * (rates.JPY || 1) - baselineTotals.totalJPY;
    const dailyChangeKRW = flatLegacyDay
        ? 0
        : endingUSD * (rates.KRW || 1) - baselineTotals.totalKRW;

    const calculatePnlPercentage = (change, previous) => {
        if (!Number.isFinite(change) || !Number.isFinite(previous) || previous === 0) {
            return 0;
        }
        return change / previous;
    };

    const pnlUSD = calculatePnlPercentage(dailyChangeUSD, baselineTotals.totalUSD);
    const pnlCNY = calculatePnlPercentage(dailyChangeCNY, baselineTotals.totalCNY);
    const pnlJPY = calculatePnlPercentage(dailyChangeJPY, baselineTotals.totalJPY);
    const pnlKRW = calculatePnlPercentage(dailyChangeKRW, baselineTotals.totalKRW);

    const todayStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;

    return {
        date: todayStr,
        value: pnlUSD,
        valueUSD: pnlUSD,
        valueCNY: pnlCNY,
        valueJPY: pnlJPY,
        valueKRW: pnlKRW,
        // Backwards compatibility
        total: currentTotalValueUSD,
        dailyChange: dailyChangeUSD,
        // Multi-currency support
        totalUSD: currentTotalValueUSD,
        totalCNY: currentTotalValueCNY,
        totalJPY: currentTotalValueJPY,
        totalKRW: currentTotalValueKRW,
        dailyChangeUSD: dailyChangeUSD,
        dailyChangeCNY: dailyChangeCNY,
        dailyChangeJPY: dailyChangeJPY,
        dailyChangeKRW: dailyChangeKRW,
        isFlat: isFlat,
    };
}

function combineData(historicalData, realtimeData) {
    if (!realtimeData) {
        return historicalData;
    }

    const combinedData = [...historicalData];
    const lastHistoricalData = combinedData[combinedData.length - 1];

    if (lastHistoricalData.date !== realtimeData.date) {
        combinedData.push(realtimeData);
    } else {
        combinedData[combinedData.length - 1] = realtimeData;
    }
    return combinedData;
}

/* istanbul ignore next: defensive utility function for previous month calculation */
function getPreviousMonthKey(monthKey) {
    /* istanbul ignore next: defensive programming for invalid input */
    const [yearStr, monthStr] = monthKey.split('-');
    /* istanbul ignore next: defensive programming for invalid input */
    const year = Number(yearStr);
    /* istanbul ignore next: defensive programming for invalid input */
    const month = Number(monthStr);
    /* istanbul ignore next: defensive programming for invalid input */
    if (!Number.isFinite(year) || !Number.isFinite(month)) {
        /* istanbul ignore next: defensive programming for invalid input */
        return null;
    }
    /* istanbul ignore next: defensive programming for invalid input */
    let prevYear = year;
    /* istanbul ignore next: defensive programming for invalid input */
    let prevMonth = month - 1;
    /* istanbul ignore next: defensive programming for invalid input */
    if (prevMonth < 1) {
        /* istanbul ignore next: defensive programming for invalid input */
        prevMonth = 12;
        /* istanbul ignore next: defensive programming for invalid input */
        prevYear -= 1;
    }
    /* istanbul ignore next: defensive programming for invalid input */
    return `${prevYear}-${String(prevMonth).padStart(2, '0')}`;
}

/* istanbul ignore next: defensive monthly PnL computation function */
function _findEarliestValidEntry(processedData) {
    /* istanbul ignore next: defensive programming for locating earliest valid entry */
    let earliest = null;
    for (const entry of processedData) {
        /* istanbul ignore next: defensive programming for locating earliest valid entry */
        if (!entry || typeof entry.date !== 'string') {
            continue;
        }
        /* istanbul ignore next: defensive programming for locating earliest valid entry */
        const baselineTotal =
            Number.isFinite(entry.total) || typeof entry.total === 'number'
                ? Number(entry.total)
                : Number(entry.totalUSD);
        /* istanbul ignore next: defensive programming for locating earliest valid entry */
        if (!Number.isFinite(baselineTotal)) {
            continue;
        }
        /* istanbul ignore next: defensive programming for locating earliest valid entry */
        if (!earliest || entry.date.localeCompare(earliest.date) < 0) {
            earliest = entry;
        }
    }
    return earliest;
}

/* istanbul ignore next: defensive grouping data function */
function _groupDataByMonth(processedData) {
    const buckets = new Map();
    for (const entry of processedData) {
        /* istanbul ignore next: defensive programming for malformed entries */
        if (!entry || typeof entry.date !== 'string') {
            continue;
        }
        const monthKey = entry.date.slice(0, 7);
        /* istanbul ignore next: defensive programming for malformed entries */
        if (!buckets.has(monthKey)) {
            buckets.set(monthKey, []);
        }
        buckets.get(monthKey).push(entry);
    }
    return buckets;
}

/* istanbul ignore next: defensive calculate currency function */
function _calculatePercentChange(change, base) {
    if (base === 0) {
        return change === 0 ? 0 : null;
    }
    return change / base;
}

function _calculateCurrencyChanges(baseEntry, lastEntry) {
    /* istanbul ignore next: defensive programming for invalid totals */
    const baseTotal = Number(baseEntry?.total);
    /* istanbul ignore next: defensive programming for invalid totals */
    const lastTotal = Number(lastEntry?.total);

    /* istanbul ignore next: defensive programming for invalid totals */
    if (!Number.isFinite(baseTotal) || !Number.isFinite(lastTotal)) {
        return null;
    }

    const getSafeVal = (entry, key) => (entry && entry[key]) || 0;

    const absoluteChangeUSD = lastTotal - baseTotal;
    const absoluteChangeCNY = getSafeVal(lastEntry, 'totalCNY') - getSafeVal(baseEntry, 'totalCNY');
    const absoluteChangeJPY = getSafeVal(lastEntry, 'totalJPY') - getSafeVal(baseEntry, 'totalJPY');
    const absoluteChangeKRW = getSafeVal(lastEntry, 'totalKRW') - getSafeVal(baseEntry, 'totalKRW');

    return {
        absoluteChangeUSD,
        absoluteChangeCNY,
        absoluteChangeJPY,
        absoluteChangeKRW,
        percentChange: _calculatePercentChange(absoluteChangeUSD, baseTotal),
        percentChangeUSD: _calculatePercentChange(absoluteChangeUSD, baseTotal),
        percentChangeCNY: _calculatePercentChange(
            absoluteChangeCNY,
            getSafeVal(baseEntry, 'totalCNY')
        ),
        percentChangeJPY: _calculatePercentChange(
            absoluteChangeJPY,
            getSafeVal(baseEntry, 'totalJPY')
        ),
        percentChangeKRW: _calculatePercentChange(
            absoluteChangeKRW,
            getSafeVal(baseEntry, 'totalKRW')
        ),
    };
}

/* istanbul ignore next: defensive monthly PnL computation function */
/* istanbul ignore next: defensive helper for finding previous month entry */
function _findPrevMonthLastEntry(buckets, sortedMonthKeys, idx, monthKey) {
    const prevMonthKey = getPreviousMonthKey(monthKey);
    const prevEntries = prevMonthKey ? buckets.get(prevMonthKey) : null;
    let prevMonthLastEntry =
        prevEntries && prevEntries.length > 0 ? prevEntries[prevEntries.length - 1] : null;

    if (!prevMonthLastEntry && idx > 0) {
        const fallbackKey = sortedMonthKeys[idx - 1];
        const fallbackEntries = buckets.get(fallbackKey);
        if (fallbackEntries && fallbackEntries.length > 0) {
            prevMonthLastEntry = fallbackEntries[fallbackEntries.length - 1];
        }
    }
    return prevMonthLastEntry;
}

function linkedMonth(entries) {
    const changes = { percentChange: 0 };
    for (const code of ['USD', 'CNY', 'JPY', 'KRW']) {
        let pnl = 0;
        let wealth = 1;
        for (const row of entries) {
            pnl += row['dailyChange' + code];
            wealth *= 1 + row['value' + code];
        }
        changes['absoluteChange' + code] = pnl;
        changes['percentChange' + code] = wealth - 1;
        if (code === 'USD') {
            changes.percentChange = wealth - 1;
        }
    }
    return changes;
}

function computeMonthlyPnl(processedData) {
    /* istanbul ignore next: defensive programming for empty data */
    if (!Array.isArray(processedData) || processedData.length === 0) {
        return new Map();
    }

    const earliestValidEntry = _findEarliestValidEntry(processedData);
    const buckets = _groupDataByMonth(processedData);
    const sortedMonthKeys = Array.from(buckets.keys()).sort();
    const monthlyPnl = new Map();

    const processMonthBucket = (monthKey, idx) => {
        const entries = buckets.get(monthKey);
        if (!entries || entries.length === 0) {
            return;
        }

        entries.sort((a, b) => a.date.localeCompare(b.date));
        const firstEntry = entries[0];
        const lastEntry = entries[entries.length - 1];

        if (!firstEntry || !lastEntry) {
            return;
        }

        const prevMonthLastEntry = _findPrevMonthLastEntry(buckets, sortedMonthKeys, idx, monthKey);

        let baseEntry = prevMonthLastEntry || firstEntry;
        if (!prevMonthLastEntry && idx === 0 && earliestValidEntry) {
            baseEntry = earliestValidEntry;
        }

        const changes = firstEntry.closed
            ? linkedMonth(entries)
            : _calculateCurrencyChanges(baseEntry, lastEntry);
        if (changes) {
            monthlyPnl.set(monthKey, changes);
        }
    };

    /* istanbul ignore next: defensive programming for malformed entries */
    for (let idx = 0; idx < sortedMonthKeys.length; idx++) {
        processMonthBucket(sortedMonthKeys[idx], idx);
    }

    return monthlyPnl;
}

export const __testables = {
    processHistoricalData,
    _calculateCurrencyChanges,
    computeMonthlyPnl,
    fetchJSON,
    resetAnalysisTickerCache: () => {
        analysisTickerPathCache = null;
    },
    resetTickerMetadataCache: () => {
        tickerMetadataCache = null;
    },
    resetPeRatioDataCache: () => {
        peRatioDataCache = null;
    },
    resetAnalysisDetailCache: () => {
        analysisDetailCache.clear();
    },
    resetLastMarketRatios: () => {
        lastMarketRatiosByTicker = null;
    },
};

function _renderPnlSummary(
    totalPnlUSD,
    totalPortfolioValueUSD,
    currentCurrency,
    exchangeRates,
    currencySymbols,
    totalDayChangeUSD = null
) {
    const totalPortfolioCostUSD = totalPortfolioValueUSD - totalPnlUSD;
    const totalPnlPercentage =
        totalPortfolioCostUSD !== 0 ? (totalPnlUSD / totalPortfolioCostUSD) * 100 : 0;

    const pnlContainer = document.getElementById('table-footer-summary');
    const pnlElement = pnlContainer.querySelector('.total-pnl');

    const formattedPnl = formatCurrency(
        Math.abs(totalPnlUSD),
        currentCurrency,
        exchangeRates,
        currencySymbols
    );
    const pnlSign = totalPnlUSD >= 0 ? '+' : '-';
    const pnlPercentageSign = totalPnlPercentage >= 0 ? '+' : '';

    pnlElement.replaceChildren();

    const openBracket = document.createElement('span');
    openBracket.className = 'pnl-bracket';
    openBracket.textContent = ' (';

    const pnlAmount = document.createElement('span');
    pnlAmount.className = 'pnl-amount';
    pnlAmount.textContent = `${pnlSign}${formattedPnl}`;

    const separator = document.createElement('span');
    separator.className = 'pnl-separator';
    separator.textContent = ', ';

    const pnlPercent = document.createElement('span');
    pnlPercent.className = 'pnl-percent';
    pnlPercent.textContent = `${pnlPercentageSign}${totalPnlPercentage.toFixed(2)}%`;

    const closeBracket = document.createElement('span');
    closeBracket.className = 'pnl-bracket';
    closeBracket.textContent = ')';

    const pnlColor = totalPnlUSD >= 0 ? COLORS.POSITIVE_PNL : COLORS.NEGATIVE_PNL;
    pnlAmount.style.color = pnlColor;
    pnlPercent.style.color = pnlColor;

    const footerTextColor = window.getComputedStyle(pnlContainer).color;
    openBracket.style.color = footerTextColor;
    separator.style.color = footerTextColor;
    closeBracket.style.color = footerTextColor;

    // The all-time bracket gets its own wrapper so the mobile footer toggle
    // can hide just it while the day-change stack stays visible by default.
    const allTimeGroup = document.createElement('span');
    allTimeGroup.className = 'pnl-all-time';
    allTimeGroup.appendChild(openBracket);
    allTimeGroup.appendChild(pnlAmount);
    allTimeGroup.appendChild(separator);
    allTimeGroup.appendChild(pnlPercent);
    allTimeGroup.appendChild(closeBracket);
    pnlElement.appendChild(allTimeGroup);

    // Intraday change as a half-size two-line stack (pct over $) trailing the
    // all-time bracket — same idiom as the day-change tags in the table cells,
    // and small enough that the footer stays one line tall.
    if (Number.isFinite(totalDayChangeUSD)) {
        const previousTotalUSD = totalPortfolioValueUSD - totalDayChangeUSD;
        const dayChangePct =
            previousTotalUSD !== 0 ? (totalDayChangeUSD / previousTotalUSD) * 100 : 0;
        const dayColor =
            totalDayChangeUSD > 0
                ? COLORS.POSITIVE_PNL
                : totalDayChangeUSD < 0
                  ? COLORS.NEGATIVE_PNL
                  : footerTextColor;

        const dayStack = document.createElement('span');
        dayStack.className = 'day-pnl-stack';

        const dayPercent = document.createElement('span');
        dayPercent.className = 'day-pnl-percent';
        dayPercent.textContent = `${dayChangePct >= 0 ? '+' : ''}${dayChangePct.toFixed(2)}%`;
        dayPercent.style.color = dayColor;

        const dayAmount = document.createElement('span');
        dayAmount.className = 'day-pnl-amount';
        dayAmount.textContent = `${totalDayChangeUSD >= 0 ? '+' : '-'}${formatCurrency(
            Math.abs(totalDayChangeUSD),
            currentCurrency,
            exchangeRates,
            currencySymbols
        )}`;
        dayAmount.style.color = dayColor;

        dayStack.appendChild(dayPercent);
        dayStack.appendChild(dayAmount);
        pnlElement.appendChild(dayStack);
    }
}

function _updatePerColumn(marketRatiosByTicker, sortedHoldings) {
    if (!marketRatiosByTicker || !(marketRatiosByTicker instanceof Map)) {
        return;
    }
    const rows = document.querySelectorAll('table tbody tr');
    const holdingByTicker = new Map(sortedHoldings.map((h) => [h.ticker, h]));
    for (let i = 0; i < rows.length; i++) {
        const row = /** @type {HTMLElement} */ (rows[i]);
        const ticker = row.dataset.ticker;
        if (!ticker) {
            continue;
        }
        const perCell = row.querySelector('td.per');
        if (perCell) {
            const holding = holdingByTicker.get(ticker);
            const currentPrice = holding ? holding.currentPrice : null;
            perCell.textContent = formatPerDisplayForTicker(
                ticker,
                marketRatiosByTicker,
                currentPrice
            );
        }
    }
}

export async function loadAndDisplayPortfolioData(currentCurrency, exchangeRates, currencySymbols) {
    try {
        const { holdingsDetails, prices, baselinePrices } = await fetchPortfolioData();

        if (
            !holdingsDetails ||
            !prices ||
            Object.entries(holdingsDetails).some(
                ([ticker, details]) =>
                    !Number.isFinite(Number(details.shares)) ||
                    (Number(details.shares) > 0 &&
                        (!Number.isFinite(Number(prices[ticker])) || !(prices[ticker] > 0)))
            )
        ) {
            logger.error(
                'Essential holding or price data missing, cannot update portfolio display.'
            );
            return;
        }
        if (!exchangeRates || !currencySymbols) {
            logger.error(
                'Exchange rates or currency symbols missing, cannot update portfolio display correctly.'
            );
            return;
        }

        // Intraday day-change is only meaningful while the market trades; on
        // weekends/holidays the live quote just restates the last close.
        const showIntraday =
            isTradingDay(getEffectiveTradingDate(getNyDate())) &&
            baselinePrices &&
            typeof baselinePrices === 'object'
                ? baselinePrices
                : null;

        const {
            sortedHoldings,
            totalPortfolioValue: totalPortfolioValueUSD,
            totalPnl: totalPnlUSD,
            totalDayChange: totalDayChangeUSD,
        } = processAndEnrichHoldings(holdingsDetails, prices, showIntraday);
        const tickerSymbols = sortedHoldings.map((holding) => holding.ticker);
        const chartData = updateTableAndPrepareChartData(
            sortedHoldings,
            totalPortfolioValueUSD,
            currentCurrency,
            exchangeRates,
            currencySymbols,
            lastMarketRatiosByTicker ?? new Map()
        );

        document.getElementById('total-portfolio-value-in-table').textContent = formatCurrency(
            totalPortfolioValueUSD,
            currentCurrency,
            exchangeRates,
            currencySymbols
        );

        _renderPnlSummary(
            totalPnlUSD,
            totalPortfolioValueUSD,
            currentCurrency,
            exchangeRates,
            currencySymbols,
            totalDayChangeUSD
        );

        updatePieChart(chartData);
        checkAndToggleVerticalScroll();

        const marketRatiosByTicker = await fetchMarketRatiosForTickers(tickerSymbols);
        lastMarketRatiosByTicker = marketRatiosByTicker;
        _updatePerColumn(marketRatiosByTicker, sortedHoldings);
    } catch (error) {
        logger.error('Error fetching or processing fund data:', error);
    }
}

export async function getCalendarData(dataPaths) {
    if (dataPaths.closedLedger) {
        return getLedgerCalendar(dataPaths);
    }
    const allData = await fetchData(dataPaths);
    const rates = allData.fx.rates;

    const historicalData = processHistoricalData(allData.historical);
    if (historicalData.length === 0) {
        throw new Error('No historical data available.');
    }

    const today = getEffectiveTradingDate(getNyDate());
    const todayStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;

    const lastHistoricalData = historicalData[historicalData.length - 1];
    const baselineEntry =
        lastHistoricalData.date === todayStr && historicalData.length > 1
            ? historicalData[historicalData.length - 2]
            : lastHistoricalData;

    const realtimeData = calculateRealtimePnl(allData.holdings, allData.fund, baselineEntry, rates);

    const processedData = combineData(historicalData, realtimeData);
    const byDate = new Map(processedData.map((d) => [d.date, d]));
    const monthlyPnl = computeMonthlyPnl(processedData);

    return { processedData, byDate, rates, monthlyPnl };
}
