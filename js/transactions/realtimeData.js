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
function _calculatePortfolioPE(weightSum, yieldSum) {
    return weightSum > 0 && yieldSum > 0 ? weightSum / yieldSum : null;
}

/**
 * Computes trailing and forward yield delta for a holding.
 * @param {Object} ratioSnapshot
 * @param {number} price
 * @param {number} value
 * @returns {Object}
 */
function _computeHoldingYields(ratioSnapshot, price, value) {
    let yieldDelta = 0;
    let fwdYieldDelta = 0;
    let peValue = null;

    if (ratioSnapshot) {
        const { trailingValue, forwardValue } = _calculateDynamicPeValues(ratioSnapshot, price);

        if (Number.isFinite(trailingValue) && trailingValue > 0) {
            peValue = trailingValue;
            yieldDelta = value / trailingValue;
        }
        if (Number.isFinite(forwardValue) && forwardValue > 0) {
            fwdYieldDelta = value / forwardValue;
        }
    }

    return { yieldDelta, fwdYieldDelta, peValue };
}

/**
 * Processes holdings to compute metrics
 * @param {string[]} tickers
 * @param {Object} holdings
 * @param {Object} prices
 * @param {Map} marketRatiosByTicker
 * @returns {Object}
 */
function _processHoldings(tickers, holdings, prices, marketRatiosByTicker) {
    let weightSum = 0;
    let weightedYieldSum = 0;
    let weightedFwdYieldSum = 0;
    let balanceDelta = 0;
    const newCompositionItems = [];
    const tickerPEs = {};
    const tickerWeights = {};

    for (let i = 0; i < tickers.length; i++) {
        const ticker = tickers[i];
        const details = holdings[ticker];
        const shares = parseFloat(details.shares) || 0;
        const price = parseFloat(prices[ticker]) || 0;
        if (shares > 0 && price > 0) {
            const value = shares * price;
            balanceDelta += value;
            newCompositionItems.push({
                ticker,
                value,
            });

            const ratioSnapshot = marketRatiosByTicker.get(ticker);
            const { yieldDelta, fwdYieldDelta, peValue } = _computeHoldingYields(
                ratioSnapshot,
                price,
                value
            );

            if (peValue !== null) {
                tickerPEs[ticker] = peValue;
            }
            weightedYieldSum += yieldDelta;
            weightedFwdYieldSum += fwdYieldDelta;

            tickerWeights[ticker] = value;
            weightSum += value;
        }
    }

    return {
        weightSum,
        weightedYieldSum,
        weightedFwdYieldSum,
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
 *   fxRates: Object,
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
            fetchJSON(FX_DATA_URL),
        ]);

        if (!holdings || !prices) {
            return null;
        }

        let totalBalanceUSD = 0;
        const composition = [];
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

        const {
            weightSum,
            weightedYieldSum,
            weightedFwdYieldSum,
            tickerPEs,
            tickerWeights,
            balanceDelta,
            newCompositionItems,
        } = _processHoldings(tickers, holdings, prices, marketRatiosByTicker);

        totalBalanceUSD += balanceDelta;
        composition.push(...newCompositionItems);

        const portfolioPE = _calculatePortfolioPE(weightSum, weightedYieldSum);
        const portfolioFwdPE = _calculatePortfolioPE(weightSum, weightedFwdYieldSum);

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
            fxObservedAt: fx.last_updated ?? null,
            balance: totalBalanceUSD,
            composition,
            fxRates: fx.rates || { USD: 1.0 },
            pe: portfolioPE,
            forwardPe: portfolioFwdPE,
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
