import { liveFxRates } from '@utils/fxObservation.js';
import { logger } from '@utils/logger.js';
import { getEffectiveTradingDate, getNyDate, isTradingDay } from '@utils/date.js';
import {
    fetchPortfolioData,
    fetchBenchmarkQuotes,
    fetchMarketRatiosForTickers,
    _calculateDynamicPeValues,
} from '@services/dataService.js';

const FX_DATA_URL = '../data/fx_data.json';

async function fetchJSON(url) {
    const response = await fetch(url, { cache: 'no-cache' });
    if (!response.ok) {
        throw new Error(`Failed to fetch ${url}: ${response.status} ${response.statusText}`);
    }
    return response.json();
}

/**
 * Calculates portfolio PE
 * @param {number} weightSum
 * @param {number} yieldSum
 * @returns {number | null}
 */
export function calculatePortfolioPE(weightSum, yieldSum) {
    // Even finite inputs can overflow implied earnings or the final multiple.
    const multiple = weightSum / yieldSum;
    return Number.isFinite(multiple) && multiple > 0 ? multiple : null;
}

/**
 * Processes holdings to compute metrics
 * @param {string[]} tickers
 * @param {Object} holdings
 * @param {Object} prices
 * @param {Map} marketRatiosByTicker
 * @returns {Object | null}
 */
function _processHoldings(tickers, holdings, prices, marketRatiosByTicker) {
    let trailingWeight = 0;
    let forwardWeight = 0;
    let weightedYieldSum = 0;
    let weightedFwdYieldSum = 0;
    let balanceDelta = 0;
    const newCompositionItems = [];
    const tickerPEs = {};
    const tickerWeights = {};

    for (let i = 0; i < tickers.length; i++) {
        const ticker = tickers[i];
        const details = holdings[ticker];
        const shares = Number(details.shares);
        const price = Number(prices[ticker]);
        if (shares > 0 && price > 0) {
            const value = shares * price;
            balanceDelta += value;
            if (value === 0 || !Number.isFinite(balanceDelta)) {
                return null;
            }
            newCompositionItems.push({
                ticker,
                value,
            });

            const ratioSnapshot = marketRatiosByTicker.get(ticker);
            // Each harmonic mean covers the holdings with its own positive multiple.
            if (ratioSnapshot) {
                const { trailingValue, forwardValue } = _calculateDynamicPeValues(
                    ratioSnapshot,
                    price
                );
                if (Number.isFinite(trailingValue) && trailingValue > 0) {
                    tickerPEs[ticker] = trailingValue;
                    trailingWeight += value;
                    weightedYieldSum += value / trailingValue;
                }
                if (Number.isFinite(forwardValue) && forwardValue > 0) {
                    forwardWeight += value;
                    weightedFwdYieldSum += value / forwardValue;
                }
            }
            tickerWeights[ticker] = value;
        }
    }

    return {
        pe: calculatePortfolioPE(trailingWeight, weightedYieldSum),
        forwardPe: calculatePortfolioPE(forwardWeight, weightedFwdYieldSum),
        tickerPEs,
        tickerWeights,
        balanceDelta,
        newCompositionItems,
    };
}

let inFlightRealTimeData = null;
let inFlightRealtimeBenchmarks = null;

/**
 * Fetches live benchmark index quotes shared across terminal charts
 * (performance family and S&P 500 P/E overlay).
 * @returns {Promise<Record<string, { price: number, prevClose: number | null, date: string | null, marketTime: number | null }> | null>}
 */
export function fetchRealtimeBenchmarks() {
    if (!inFlightRealtimeBenchmarks) {
        inFlightRealtimeBenchmarks = fetchBenchmarkQuotes()
            .catch((err) => {
                logger.warn('Failed to fetch realtime benchmark quotes:', err);
                return null;
            })
            .finally(() => {
                inFlightRealtimeBenchmarks = null;
            });
    }
    return inFlightRealtimeBenchmarks;
}

/**
 * Fetches real-time data and calculates the current portfolio state.
 * @returns {Promise<{
 *   date: string,
 *   balance: number,
 *   composition: Array<{ticker: string, value: number, percent: number}>,
 *   fxRates: Record<string, number>,
 *   fxObservations?: Record<string, {date?: string}>,
 *   fxObservedAt: string | null,
 *   pe: number | null,
 *   forwardPe: number | null,
 *   tickerPEs: Object,
 *   tickerWeights: Object
 * } | null>}
 */
export function fetchRealTimeData() {
    if (!inFlightRealTimeData) {
        inFlightRealTimeData = fetchRealTimeDataUncached().finally(() => {
            inFlightRealTimeData = null;
        });
    }
    return inFlightRealTimeData;
}

async function fetchRealTimeDataUncached() {
    try {
        const today = getEffectiveTradingDate(getNyDate());
        if (!isTradingDay(today)) {
            return null;
        }
        const year = today.getFullYear();
        const month = String(today.getMonth() + 1).padStart(2, '0');
        const day = String(today.getDate()).padStart(2, '0');
        const dateStr = `${year}-${month}-${day}`;

        const [{ holdingsDetails: holdings, prices, quotes }, fx] = await Promise.all([
            fetchPortfolioData(dateStr),
            fetchJSON(FX_DATA_URL).catch((error) => {
                logger.warn('Live FX unavailable:', error);
                return null;
            }),
        ]);

        if (!holdings || !prices) {
            return null;
        }

        const tickers = Object.keys(holdings);

        if (
            !tickers.length ||
            tickers.some((ticker) => {
                const quantity = Number(holdings[ticker].shares);
                const price = Number(prices[ticker]);
                return (
                    !Number.isFinite(quantity) ||
                    quantity < 0 ||
                    (quantity > 0 && (!Number.isFinite(price) || price <= 0))
                );
            })
        ) {
            return null;
        }
        const marketRatiosByTicker = await fetchMarketRatiosForTickers(tickers);

        const summary = _processHoldings(tickers, holdings, prices, marketRatiosByTicker);
        if (!summary) {
            return null;
        }
        const {
            pe,
            forwardPe,
            tickerPEs,
            tickerWeights,
            balanceDelta: totalBalanceUSD,
            newCompositionItems: composition,
        } = summary;

        // 2. Add Composition Percentages
        if (totalBalanceUSD > 0) {
            for (let i = 0; i < composition.length; i++) {
                composition[i].percent = (composition[i].value / totalBalanceUSD) * 100;
            }
        }

        // Sort composition by value desc for consistency
        composition.sort((a, b) => b.value - a.value);

        return {
            date: dateStr,
            quotes,
            retrievedAt: new Date().toISOString(),
            fxObservedAt: fx?.last_updated ?? null,
            fxObservations: fx?.observations,
            balance: totalBalanceUSD,
            composition,
            fxRates: liveFxRates(fx, dateStr),
            pe,
            forwardPe,
            tickerPEs,
            tickerWeights,
            holdings,
            prices,
        };
    } catch (error) {
        logger.warn('Failed to fetch real-time data:', error);
        return null;
    }
}
