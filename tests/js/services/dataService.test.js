import {
    loadAndDisplayPortfolioData,
    getCalendarData,
    fetchMarketRatiosForTickers,
    fetchPortfolioData,
    _calculateDynamicPeValues,
    __testables,
} from '@services/dataService.js';
import { fetchRealTimeData } from '../../../js/transactions/realtimeData.js';
import * as chartManager from '@charts/allocationChartManager.js';
import { isLocalhost } from '@utils/host.js';
global.d3 = /** @type {any} */ ({
    csv: jest.fn(),
    json: jest.fn(),
});
import { getEffectiveTradingDate, getNyDate, isTradingDay } from '@utils/date.js';

// Mock dependencies
global.fetch = jest.fn();
// The service tests use string URLs and only the response fields read by each case.
const fetch = /** @type {jest.MockedFunction<(url:string)=>Promise<Partial<Response>>>} */ (
    global.fetch
);
global.console = { ...console, log: jest.fn(), error: jest.fn() };

// Mock d3

// Mock chartManager
jest.mock('@charts/allocationChartManager.js', () => ({
    updatePieChart: jest.fn(),
}));

// Mock responsive module
jest.mock('@ui/responsive.js', () => ({
    checkAndToggleVerticalScroll: jest.fn(),
}));

jest.mock('@utils/host.js', () => ({
    isLocalhost: jest.fn(() => true), // default: localhost (dev path)
}));

// Mock utils
jest.mock('@utils/date.js', () => ({
    ...jest.requireActual('@utils/date.js'),
    getNyDate: jest.fn(),
    isTradingDay: jest.fn(),
    getEffectiveTradingDate: jest.fn((d) =>
        jest.requireActual('@utils/date.js').getEffectiveTradingDate(d)
    ),
}));

jest.mock('@utils/formatting.js', () => ({
    // Mirror real formatCurrency behavior for sign handling: always format absolute value with symbol
    formatCurrency: jest.fn((value) => `$${Math.abs(Number(value)).toFixed(2)}`),
    formatNumber: jest.fn((value) => value.toString()),
}));

jest.mock('@utils/colors.js', () => ({
    getBlueColorForSlice: jest.fn((index) => `#color-${index}`),
    hexToRgba: jest.fn((color, alpha) => `rgba(${color}, ${alpha})`),
}));

describe('dataService', () => {
    beforeEach(() => {
        // Set up DOM
        document.body.innerHTML = `
            <table>
                <tbody></tbody>
            </table>
            <div id="total-portfolio-value-in-table"></div>
            <div id="table-footer-summary" aria-live="polite">
                <span class="total-pnl"></span>
            </div>
        `;
        if (typeof __testables.resetAnalysisTickerCache === 'function') {
            __testables.resetAnalysisTickerCache();
        }
        if (typeof __testables.resetTickerMetadataCache === 'function') {
            __testables.resetTickerMetadataCache();
        }
        if (typeof __testables.resetPeRatioDataCache === 'function') {
            __testables.resetPeRatioDataCache();
        }
        if (typeof __testables.resetAnalysisDetailCache === 'function') {
            __testables.resetAnalysisDetailCache();
        }
        if (typeof __testables.resetLastMarketRatios === 'function') {
            __testables.resetLastMarketRatios();
        }

        // Clear all mocks
        jest.mocked(fetch).mockClear();
        jest.mocked(console.log).mockClear();
        jest.mocked(console.error).mockClear();
        jest.mocked(chartManager.updatePieChart).mockClear();
        jest.mocked(d3.csv).mockClear();
        jest.mocked(d3.json).mockClear();
        jest.mocked(getNyDate).mockClear();
        jest.mocked(isTradingDay).mockClear();
        jest.mocked(getEffectiveTradingDate).mockClear();
        jest.mocked(getEffectiveTradingDate).mockImplementation((d) =>
            jest.requireActual('@utils/date.js').getEffectiveTradingDate(d)
        );

        // Default mock for getNyDate (Monday)
        const mockDate = new Date('2024-01-15T10:00:00Z');
        jest.mocked(getNyDate).mockReturnValue(mockDate);

        // Default mock for isTradingDay (weekday)
        jest.mocked(isTradingDay).mockReturnValue(true);
    });

    describe('loadAndDisplayPortfolioData', () => {
        it('should successfully load and display portfolio data', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: {
                    shares: '10',
                    average_price: '150.00',
                    name: 'Apple Inc.',
                },
                GOOG: {
                    shares: '5',
                    average_price: '2500.00',
                    name: 'Alphabet Inc.',
                },
            };
            const mockPrices = {
                AAPL: '160.00',
                GOOG: '2600.00',
            };
            const mockAnalysisIndex = {
                tickers: [
                    { symbol: 'AAPL', path: '../data/analysis/AAPL.json' },
                    { symbol: 'GOOG', path: '../data/analysis/GOOG.json' },
                ],
            };
            const analysisDetails = {
                AAPL: { market: { pe: 15, forwardPe: 12 } },
                GOOG: { market: { pe: 25, forwardPe: 22 } },
            };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockHoldings),
                    });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockPrices),
                    });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockAnalysisIndex),
                    });
                }
                if (url.includes('analysis/AAPL')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(analysisDetails.AAPL),
                    });
                }
                if (url.includes('analysis/GOOG')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(analysisDetails.GOOG),
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            expect(chartManager.updatePieChart).toHaveBeenCalled();

            const totalValueElement = document.getElementById('total-portfolio-value-in-table');
            expect(totalValueElement.textContent).toBe('$14600.00');

            // Check table was populated
            const tableRows = document.querySelectorAll('tbody tr');
            expect(tableRows).toHaveLength(2);
            expect(document.querySelector('tr[data-ticker="AAPL"] td.per').textContent).toBe(
                '15.00/12.00'
            );
            expect(document.querySelector('tr[data-ticker="GOOG"] td.per').textContent).toBe(
                '25.00/22.00'
            );
        });

        it('should display placeholder PER values when analysis data is unavailable', async () => {
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockHoldings),
                    });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockPrices),
                    });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ tickers: [] }),
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            expect(document.querySelector('tr[data-ticker="AAPL"] td.per').textContent).toBe('—');
        });

        it('should render single PER value when only trailing multiple is available', async () => {
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' };
            const mockAnalysisIndex = {
                tickers: [{ symbol: 'AAPL', path: '../data/analysis/AAPL.json' }],
            };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockHoldings),
                    });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockPrices),
                    });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockAnalysisIndex),
                    });
                }
                if (url.includes('analysis/AAPL')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ market: { pe: 22.37 } }),
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            expect(document.querySelector('tr[data-ticker="AAPL"] td.per').textContent).toBe(
                '22.37'
            );
        });

        it('should fallback to forward_pe.json when forwardPe is missing in analysis data', async () => {
            const mockHoldings = {
                VT: { shares: '10', average_price: '100.00', name: 'Vanguard Total World' },
            };
            const mockPrices = { VT: '110.00' };
            const mockAnalysisIndex = {
                tickers: [{ symbol: 'VT', path: '../data/analysis/VT.json' }],
            };
            const mockPeRatio = {
                forward_pe: {
                    ticker_forward_pe: {
                        VT: 20.02,
                    },
                },
            };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockAnalysisIndex),
                    });
                }
                if (url.includes('analysis/VT')) {
                    // Return trailing PE but NO forwardPe
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ market: { pe: 23.1 } }),
                    });
                }
                if (url.includes('forward_pe.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockPeRatio.forward_pe),
                    });
                }
                return Promise.reject(new Error(`Unexpected URL: ${url}`));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            expect(document.querySelector('tr[data-ticker="VT"] td.per').textContent).toBe(
                '23.10/20.02'
            );
        });

        it.each([
            [{ ticker_forward_pe: { VT: 20 } }, '24.00/20.00'],
            [{ msci_pe_ratio: { ratio: 1.5 } }, '24.00/16.00'],
            [null, '24.00'],
        ])('uses nullable estimates and the available fallback %j', async (sidecar, expected) => {
            const responses = {
                'holdings_details.json': { VT: { shares: '1', average_price: '100' } },
                'fund_data.json': { VT: 120 },
                'index.json': { tickers: [{ symbol: 'VT', path: 'VT.json' }] },
                'ticker_metadata.json': { VT: { quoteType: 'ETF' } },
                'VT.json': { market: { pe: 24, forwardPe: null, eps: null, forwardEps: null } },
                'forward_pe.json': sidecar,
            };
            jest.mocked(fetch).mockImplementation(async (url) => {
                const data = responses[url.split('/').pop()];
                return { ok: Boolean(data), json: async () => data };
            });
            await loadAndDisplayPortfolioData('USD', { USD: 1 }, { USD: '$' });
            expect(document.querySelector('tr[data-ticker="VT"] td.per').textContent).toBe(
                expected
            );
        });

        it('reads forward PE from the compact sidecar, not the full pe_ratio.json', async () => {
            const mockHoldings = {
                VT: { shares: '10', average_price: '100.00', name: 'Vanguard Total World' },
            };
            const mockPrices = { VT: '110.00' };
            const mockAnalysisIndex = {
                tickers: [{ symbol: 'VT', path: '../data/analysis/VT.json' }],
            };
            const mockForwardPe = {
                ticker_forward_pe: { VT: 20.02 },
                msci_pe_ratio: 0.95,
            };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockAnalysisIndex),
                    });
                }
                if (url.includes('analysis/VT')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ market: { pe: 23.1 } }),
                    });
                }
                if (url.includes('forward_pe.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockForwardPe),
                    });
                }
                return Promise.reject(new Error(`Unexpected URL: ${url}`));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const peRatioFetches = jest
                .mocked(fetch)
                .mock.calls.filter((c) => String(c[0]).includes('pe_ratio.json'));
            expect(peRatioFetches).toHaveLength(0);
            expect(document.querySelector('tr[data-ticker="VT"] td.per').textContent).toBe(
                '23.10/20.02'
            );
        });

        it('should dynamically calculate P/E ratios using real-time price and EPS data', async () => {
            const mockHoldings = {
                NVDA: { shares: '10', average_price: '100.00', name: 'Nvidia Corp.' },
            };
            // Current price is $120.00
            const mockPrices = { NVDA: '120.00' };
            const mockAnalysisIndex = {
                tickers: [{ symbol: 'NVDA', path: '../data/analysis/NVDA.json' }],
            };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockAnalysisIndex),
                    });
                }
                if (url.includes('analysis/NVDA')) {
                    // Return fixed EPS values. Trailing = 4.00, Forward = 5.00
                    return Promise.resolve({
                        ok: true,
                        json: () =>
                            Promise.resolve({
                                market: { pe: 25.0, forwardPe: 20.0, eps: 4.0, forwardEps: 5.0 },
                            }),
                    });
                }
                return Promise.reject(new Error(`Unexpected URL: ${url}`));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Trailing PE = 120.00 / 4.00 = 30.00
            // Forward PE = 120.00 / 5.00 = 24.00
            expect(document.querySelector('tr[data-ticker="NVDA"] td.per').textContent).toBe(
                '30.00/24.00'
            );
        });

        it('should handle fetch error with proper error message', async () => {
            // Arrange
            jest.mocked(fetch).mockRejectedValue(new Error('Network error'));

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            expect(console.error).toHaveBeenCalledWith(
                'Error fetching or processing fund data:',
                expect.any(Error)
            );
        });

        it('should handle fetch response not ok', async () => {
            // Arrange
            jest.mocked(fetch).mockResolvedValue(
                /** @type {Response | Promise<Response>} */ ({
                    ok: false,
                    status: 404,
                    statusText: 'Not Found',
                })
            );

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            expect(console.error).toHaveBeenCalledWith(
                'Error fetching or processing fund data:',
                expect.any(Error)
            );
        });

        it('should return early when holdingsDetails is missing', async () => {
            // Arrange
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(null) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            expect(console.error).toHaveBeenCalledWith(
                'Essential holding or price data missing, cannot update portfolio display.'
            );
            expect(chartManager.updatePieChart).not.toHaveBeenCalled();
        });

        it('should return early when prices is missing', async () => {
            // Arrange
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve({ AAPL: {} }) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(null) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            expect(console.error).toHaveBeenCalledWith(
                'Essential holding or price data missing, cannot update portfolio display.'
            );
        });

        it('should return early when exchangeRates is missing', async () => {
            // Arrange
            jest.mocked(fetch).mockImplementation(() => {
                return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
            });

            // Act
            await loadAndDisplayPortfolioData('USD', null, { USD: '$' });

            // Assert
            expect(console.error).toHaveBeenCalledWith(
                'Exchange rates or currency symbols missing, cannot update portfolio display correctly.'
            );
        });

        it('should return early when currencySymbols is missing', async () => {
            // Arrange
            jest.mocked(fetch).mockImplementation(() => {
                return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, null);

            // Assert
            expect(console.error).toHaveBeenCalledWith(
                'Exchange rates or currency symbols missing, cannot update portfolio display correctly.'
            );
        });

        it('should handle holdings with missing price data', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' }; // No price for AAPL

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            const totalValueElement = document.getElementById('total-portfolio-value-in-table');
            expect(totalValueElement.textContent).toBe('$1600.00');
        });

        it('should handle holdings with invalid numeric data', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: {
                    shares: 'invalid',
                    average_price: 'not-a-number',
                    name: 'Apple Inc.',
                },
            };
            const mockPrices = { AAPL: 'also-invalid' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            const totalValueElement = document.getElementById('total-portfolio-value-in-table');
            expect(totalValueElement.textContent).toBe('');
        });

        it('should handle zero cost holdings', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '0', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            expect(chartManager.updatePieChart).toHaveBeenCalled();
            const totalValueElement = document.getElementById('total-portfolio-value-in-table');
            expect(totalValueElement.textContent).toBe('$1600.00');
        });

        it('should handle positive PnL formatting', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' }; // Positive PnL

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            const pnlElement = document.querySelector('.total-pnl');
            const pnlAmount = /** @type {HTMLElement} */ (document.querySelector('.pnl-amount'));
            expect(pnlElement).toBeTruthy();
            expect(pnlAmount).toBeTruthy();
            expect(pnlAmount.textContent).toBe('+$100.00');
            expect(pnlAmount.style.color).toBe('rgb(52, 168, 83)'); // COLORS.POSITIVE_PNL
        });

        it('should handle negative PnL formatting', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '170.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' }; // Negative PnL

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            const pnlElement = document.querySelector('.total-pnl');
            const pnlAmount = /** @type {HTMLElement} */ (document.querySelector('.pnl-amount'));
            expect(pnlElement).toBeTruthy();
            expect(pnlAmount).toBeTruthy();
            expect(pnlAmount.textContent).toBe('-$100.00');
            expect(pnlAmount.style.color).toBe('rgb(234, 67, 53)'); // COLORS.NEGATIVE_PNL
        });

        it('should handle missing name in holdings data', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00' }, // No name
            };
            const mockPrices = { AAPL: '160.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            const tableRows = document.querySelectorAll('tbody tr');
            expect(tableRows[0].querySelector('td').textContent).toBe('AAPL'); // Falls back to ticker
        });

        it('should handle zero PnL formatting (lines 122-123)', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '160.00', name: 'Apple Inc.' }, // Same as current price
            };
            const mockPrices = { AAPL: '160.00' }; // Zero PnL

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            const pnlCells = /** @type {NodeListOf<HTMLElement>} */ (
                document.querySelectorAll('.pnl')
            );
            const pnlPercentageCells = /** @type {NodeListOf<HTMLElement>} */ (
                document.querySelectorAll('.pnl-percentage')
            );
            // Should have default color (empty string) for zero PnL
            expect(pnlCells[0].style.color).toBe('');
            expect(pnlPercentageCells[0].style.color).toBe('');
        });

        it('should handle negative PnL display formatting (lines 105-108)', async () => {
            // Arrange
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '170.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' }; // Negative PnL

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Assert
            const pnlCells = /** @type {NodeListOf<HTMLElement>} */ (
                document.querySelectorAll('.pnl')
            );
            // Should display with minus sign prefix for negative values
            expect(pnlCells[0].textContent).toContain('-$100.00');
        });

        it('should update pie chart before market ratios resolve and then update PER column', async () => {
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' };
            const mockAnalysisIndex = {
                tickers: [{ symbol: 'AAPL', path: '../data/analysis/AAPL.json' }],
            };
            const analysisDetails = {
                AAPL: { market: { pe: 18.5, forwardPe: 15.2 } },
            };

            let chartDrawnBeforeRatiosResolved = false;
            jest.mocked(chartManager.updatePieChart).mockImplementation(() => {
                const perCell = document.querySelector('tr[data-ticker="AAPL"] td.per');
                if (perCell && perCell.textContent === '—') {
                    chartDrawnBeforeRatiosResolved = true;
                }
            });

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockAnalysisIndex),
                    });
                }
                if (url.includes('analysis/AAPL')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(analysisDetails.AAPL),
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            expect(chartDrawnBeforeRatiosResolved).toBe(true);
            const perCell = document.querySelector('tr[data-ticker="AAPL"] td.per');
            expect(perCell.textContent).toBe('18.50/15.20');
        });

        it('should render PER from cached ratios on subsequent loads (no placeholder flash)', async () => {
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' };
            const mockAnalysisIndex = {
                tickers: [{ symbol: 'AAPL', path: '../data/analysis/AAPL.json' }],
            };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockAnalysisIndex),
                    });
                }
                if (url.includes('analysis/AAPL')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ market: { pe: 18.5, forwardPe: 15.2 } }),
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // On the second load (e.g. a currency switch), the rebuilt rows must
            // already carry the cached PER values when the chart updates.
            let perAtChartUpdate = null;
            jest.mocked(chartManager.updatePieChart).mockImplementation(() => {
                perAtChartUpdate = document.querySelector(
                    'tr[data-ticker="AAPL"] td.per'
                )?.textContent;
            });

            await loadAndDisplayPortfolioData(
                'CNY',
                { USD: 1.0, CNY: 7.2 },
                { USD: '$', CNY: '¥' }
            );

            expect(perAtChartUpdate).toBe('18.50/15.20');
            expect(document.querySelector('tr[data-ticker="AAPL"] td.per').textContent).toBe(
                '18.50/15.20'
            );
        });

        it('should use responsive glass opacity for pie chart slice background colors', async () => {
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ tickers: [] }),
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Set global window.pieChartGlassEffect with desktop opacity = 0.4
            window.pieChartGlassEffect = { opacity: 0.4 };

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            expect(chartManager.updatePieChart).toHaveBeenCalledWith(
                expect.objectContaining({
                    datasets: [
                        expect.objectContaining({
                            backgroundColor: ['rgba(#color-0, 0.4)'],
                        }),
                    ],
                })
            );

            // Clean up
            delete window.pieChartGlassEffect;
        });

        it('should keep dataset arc borders transparent so slice dividers are drawn only by the plugin', async () => {
            const mockHoldings = {
                AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
            };
            const mockPrices = { AAPL: '160.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ tickers: [] }),
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            expect(chartManager.updatePieChart).toHaveBeenCalledWith(
                expect.objectContaining({
                    datasets: [
                        expect.objectContaining({
                            borderColor: 'transparent',
                            borderWidth: 0,
                        }),
                    ],
                })
            );
        });
    });

    describe('intraday day-change', () => {
        const mockHoldings = {
            AAPL: { shares: '10', average_price: '150.00', name: 'Apple Inc.' },
        };
        const mockLivePrices = { AAPL: 160.0 };
        const mockBaseline = { AAPL: 155.0 };

        beforeEach(() => {
            jest.mocked(isLocalhost).mockReturnValue(false); // day change = live Worker price vs static close
        });

        afterEach(() => {
            jest.mocked(isLocalhost).mockReturnValue(true); // restore default for other tests
        });

        const mockFetches = (baselinePayload) => {
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockHoldings),
                    });
                }
                if (url.includes('workers.dev') || url.includes('lyeutsaon.com')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(mockLivePrices),
                    });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve(baselinePayload),
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
        };

        it('renders the day-change stack in price cell, value cell, and footer', async () => {
            mockFetches(mockBaseline);

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // (160 - 155) / 155 = +3.2258...%; per-share change +$5.00
            const priceStack = document.querySelector('td.price .day-change-stack');
            expect(priceStack).not.toBeNull();
            expect(priceStack.querySelector('.day-change-pct').textContent).toBe('+3.23%');
            expect(priceStack.querySelector('.day-change-abs').textContent).toBe('+$5.00');
            expect(
                /** @type {HTMLElement} */ (priceStack.querySelector('.day-change-pct')).style.color
            ).toBe('rgb(52, 168, 83)');

            // Position total day change: (160 - 155) * 10 = +$50
            const valueStack = document.querySelector('td.value .day-change-stack');
            expect(valueStack).not.toBeNull();
            expect(valueStack.querySelector('.day-change-pct').textContent).toBe('+3.23%');
            expect(valueStack.querySelector('.day-change-abs').textContent).toBe('+$50.00');

            // Footer: half-size stack (pct over $) trailing the total.
            // Day change $50 on a $1550 previous total = +3.23%
            const dayPercent = document.querySelector('.day-pnl-stack .day-pnl-percent');
            const dayAmount = document.querySelector('.day-pnl-stack .day-pnl-amount');
            expect(dayPercent.textContent).toBe('+3.23%');
            expect(dayAmount.textContent).toBe('+$50.00');
        });

        it.each([
            { AAA: 100 },
            { BBB: 100 },
            { AAA: 100, BBB: null },
            { AAA: 0, BBB: 100 },
            { AAA: 100, BBB: Infinity },
        ])('withholds the aggregate until every open holding has a close: %j', async (partial) => {
            const holding = { shares: '1', average_price: '100' };
            const complete = { AAA: 100, BBB: 100 };
            let baseline = /** @type {object} */ (complete);
            jest.mocked(fetch).mockImplementation(async (url) => {
                if (url.includes('holdings_details')) {
                    return {
                        ok: true,
                        json: async () => ({ AAA: holding, BBB: holding, CLOSED: { shares: '0' } }),
                    };
                }
                if (url.includes('/prices?')) {
                    return { ok: true, json: async () => ({ AAA: 110, BBB: 80, CLOSED: 50 }) };
                }
                if (url.includes('fund_data')) {
                    return { ok: true, json: async () => baseline };
                }
                return { ok: false };
            });
            for (const marks of [complete, partial, complete]) {
                baseline = marks;
                await loadAndDisplayPortfolioData('USD', { USD: 1 }, { USD: '$' });
                expect(document.querySelector('#total-portfolio-value-in-table').textContent).toBe(
                    '$190.00'
                );
                const footer = document.querySelector('.day-pnl-stack');
                if (marks === partial) {
                    expect(footer).toBeNull();
                    expect(document.querySelectorAll('td.price .day-change-stack')).toHaveLength(1);
                } else {
                    expect(footer.querySelector('.day-pnl-amount').textContent).toBe('-$10.00');
                    expect(footer.querySelector('.day-pnl-percent').textContent).toBe('-5.00%');
                }
            }
        });

        it('hides day-change on non-trading days', async () => {
            jest.mocked(isTradingDay).mockReturnValue(false);
            mockFetches(mockBaseline);

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            expect(document.querySelector('td.price .day-change-stack')).toBeNull();
            expect(document.querySelector('td.value .day-change-stack')).toBeNull();
            expect(document.querySelector('.day-pnl-amount')).toBeNull();
        });

        it('renders day-change during Sunday 21:30 ET overnight open for Monday session', async () => {
            jest.mocked(getNyDate).mockReturnValue(new Date('2026-12-06T21:30:00'));
            jest.mocked(isTradingDay).mockImplementation(
                jest.requireActual('@utils/date.js').isTradingDay
            );
            mockFetches(mockBaseline);

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const checkedDate = jest.mocked(isTradingDay).mock.calls[0][0];
            expect(checkedDate.getFullYear()).toBe(2026);
            expect(checkedDate.getMonth()).toBe(11);
            expect(checkedDate.getDate()).toBe(7);
            expect(document.querySelector('td.price .day-change-stack')).not.toBeNull();
        });

        it('shows a flat day change on localhost, where the static close is both price and baseline', async () => {
            jest.mocked(isLocalhost).mockReturnValue(true);
            mockFetches({ AAPL: 160.0 });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // Table renders from the static snapshot alone
            expect(document.querySelector('td.price').textContent).toContain('$160.00');
            const priceStack = document.querySelector('td.price .day-change-stack');
            expect(priceStack).not.toBeNull();
            expect(priceStack.querySelector('.day-change-pct').textContent).toBe('0.00%');
            expect(
                /** @type {HTMLElement} */ (priceStack.querySelector('.day-change-pct')).style.color
            ).toBe('');
        });

        it('snaps sub-cent day changes to flat without color', async () => {
            mockFetches({ AAPL: 159.9995 });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const priceStack = document.querySelector('td.price .day-change-stack');
            expect(priceStack).not.toBeNull();
            expect(priceStack.querySelector('.day-change-pct').textContent).toBe('0.00%');
            expect(
                /** @type {HTMLElement} */ (priceStack.querySelector('.day-change-pct')).style.color
            ).toBe('');
        });

        it('colors negative day-change red', async () => {
            mockFetches({ AAPL: 170.0 });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            // (160 - 170) / 170 = -5.882...%
            const priceStack = document.querySelector('td.price .day-change-stack');
            expect(priceStack.querySelector('.day-change-pct').textContent).toBe('-5.88%');
            expect(priceStack.querySelector('.day-change-abs').textContent).toBe('-$10.00');
            expect(
                /** @type {HTMLElement} */ (priceStack.querySelector('.day-change-pct')).style.color
            ).toBe('rgb(234, 67, 53)'); // COLORS.NEGATIVE_PNL

            const valueStack = document.querySelector('td.value .day-change-stack');
            expect(valueStack.querySelector('.day-change-abs').textContent).toBe('-$100.00');

            const dayAmount = document.querySelector('.day-pnl-amount');
            expect(dayAmount.textContent).toBe('-$100.00');
        });
    });

    describe('fetchJSON', () => {
        it('uses cache: no-cache and no timestamp by default', async () => {
            jest.mocked(fetch).mockResolvedValueOnce(
                /** @type {Response | Promise<Response>} */ ({
                    ok: true,
                    json: () => Promise.resolve({ ok: true }),
                })
            );
            await __testables.fetchJSON('../data/foo.json');
            expect(fetch).toHaveBeenCalledWith('../data/foo.json', { cache: 'no-cache' });
            expect(String(jest.mocked(fetch).mock.calls[0][0])).not.toMatch(/[?&]t=\d+/);
        });

        it('cache-busts only when explicitly requested', async () => {
            jest.mocked(fetch).mockResolvedValueOnce(
                /** @type {Response | Promise<Response>} */ ({
                    ok: true,
                    json: () => Promise.resolve({ ok: true }),
                })
            );
            await __testables.fetchJSON('../data/foo.json?bar=1', { cacheBust: true });
            const url = String(jest.mocked(fetch).mock.calls[0][0]);
            expect(url).toContain('bar=1');
            expect(url).toMatch(/[?&]t=\d+/);
            expect(jest.mocked(fetch).mock.calls[0][1]).toEqual({ cache: 'no-cache' });
        });
    });

    describe('fetchMarketRatiosForTickers', () => {
        it('caches the forward PE sidecar across calls', async () => {
            jest.mocked(fetch)
                .mockResolvedValueOnce(
                    /** @type {Response | Promise<Response>} */ ({
                        ok: true,
                        json: () =>
                            Promise.resolve({
                                tickers: [{ symbol: 'AAPL', path: '../data/analysis/AAPL.json' }],
                            }),
                    })
                )
                .mockResolvedValueOnce(
                    /** @type {Response | Promise<Response>} */ ({
                        ok: true,
                        json: () => Promise.resolve({}),
                    })
                )
                .mockResolvedValueOnce(
                    /** @type {Response | Promise<Response>} */ ({
                        ok: true,
                        json: () =>
                            Promise.resolve({
                                ticker_forward_pe: { AAPL: 25.0 },
                                msci_pe_ratio: 0.95,
                            }),
                    })
                )
                .mockResolvedValueOnce(
                    /** @type {Response | Promise<Response>} */ ({
                        ok: true,
                        json: () => Promise.resolve({ market: { pe: 22.0 } }),
                    })
                );

            await fetchMarketRatiosForTickers(['AAPL']);
            await fetchMarketRatiosForTickers(['AAPL']);

            const forwardPeFetches = jest
                .mocked(fetch)
                .mock.calls.filter((c) => String(c[0]).includes('forward_pe.json'));
            expect(forwardPeFetches).toHaveLength(1);
        });

        it('caches per-ticker analysis details across calls', async () => {
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('analysis/index')) {
                    return Promise.resolve({
                        ok: true,
                        json: () =>
                            Promise.resolve({
                                tickers: [{ symbol: 'AAPL', path: '../data/analysis/AAPL.json' }],
                            }),
                    });
                }
                if (url.includes('forward_pe.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
                }
                if (url.includes('analysis/AAPL')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ market: { pe: 22.0 } }),
                    });
                }
                return Promise.reject(new Error(`Unexpected URL: ${url}`));
            });

            await fetchMarketRatiosForTickers(['AAPL']);
            await fetchMarketRatiosForTickers(['AAPL']);

            const detailFetches = jest
                .mocked(fetch)
                .mock.calls.filter((c) => String(c[0]).includes('analysis/AAPL'));
            expect(detailFetches).toHaveLength(1);
        });
    });

    describe('getCalendarData', () => {
        beforeEach(() => {
            // fetchPortfolioData() now calls fetch() directly (not d3.json) for
            // holdings_details.json and fund_data.json.  Default to null so tests
            // that only care about historical processing don't accidentally get a
            // real-time entry from a previous test's leaked implementation.
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json') || url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(null) });
                }
                return Promise.reject(
                    new Error(`Unexpected fetch call in getCalendarData test: ${url}`)
                );
            });
        });

        it('should successfully process calendar data', async () => {
            // Arrange
            const mockHistoricalCsv = [
                { date: '2024-01-01', value_usd: '10000' },
                { date: '2024-01-02', value_usd: '10200' },
            ];
            const mockFx = { last_updated: '2024-01-14T00:00:00Z', rates: { USD: 1.0, EUR: 0.85 } };
            const mockHoldings = { AAPL: { shares: '10' } };
            const mockFund = { AAPL: '160.00' };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            const mockDate = new Date('2024-01-15');
            jest.mocked(getNyDate).mockReturnValue(mockDate);

            // Act
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Assert
            expect(result).toHaveProperty('processedData');
            expect(result).toHaveProperty('byDate');
            expect(result).toHaveProperty('rates');
            expect(result.rates).toEqual({ USD: 1.0, EUR: 0.85 });
        });

        it('should throw error when historical data is empty', async () => {
            // Arrange
            jest.mocked(d3.csv).mockResolvedValue([]);
            jest.mocked(d3.json).mockResolvedValue({});

            // Act & Assert
            await expect(getCalendarData({})).rejects.toThrow('No historical data available.');
        });

        it('should handle today being the last day in historical data', async () => {
            // Arrange
            const today = new Date('2024-01-15T12:00:00Z');
            const todayStr = '2024-01-15';
            jest.mocked(getNyDate).mockReturnValue(today);

            const mockHistoricalCsv = [
                { date: '2024-01-14', value_usd: '10000' },
                { date: todayStr, value_usd: '10200' },
            ];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = { AAPL: { shares: '10' } };
            const mockFund = { AAPL: '160.00' };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Assert
            expect(result.processedData.length).toBeGreaterThanOrEqual(2);
            // The last entry should be today's data (either historical or real-time updated)
            const lastEntry = result.processedData[result.processedData.length - 1];
            expect(lastEntry.date).toBe(todayStr);
        });

        it('should handle case where only today exists in historical data (lines 322-326)', async () => {
            // Arrange
            const today = new Date('2024-01-15T12:00:00Z');
            const todayStr = '2024-01-15';
            jest.mocked(getNyDate).mockReturnValue(today);

            const mockHistoricalCsv = [{ date: todayStr, value_usd: '10200' }];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = { AAPL: { shares: '10' } };
            const mockFund = { AAPL: '160.00' };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Assert
            expect(result.processedData.length).toBeGreaterThanOrEqual(1);
            // Should use valueForPnlCalculation = 0 (lines 325-326)
            const todayEntry = result.processedData.find((d) => d.date === todayStr);
            expect(todayEntry).toBeDefined();
        });

        it('should handle missing holdings data', async () => {
            // Arrange
            const mockHistoricalCsv = [{ date: '2024-01-01', value_usd: '10000' }];
            const mockFx = { rates: { USD: 1.0 } };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(null);
                }
                if (url.includes('fund')) {
                    return Promise.resolve({ AAPL: '160.00' });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            const today = new Date('2024-01-15');
            jest.mocked(getNyDate).mockReturnValue(today);

            // Act
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Assert
            expect(result.processedData).toHaveLength(1); // Only historical data, no real-time
        });

        it('should handle missing fund data', async () => {
            // Arrange
            const mockHistoricalCsv = [{ date: '2024-01-01', value_usd: '10000' }];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = { AAPL: { shares: '10' } };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(null);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            const today = new Date('2024-01-15');
            jest.mocked(getNyDate).mockReturnValue(today);

            // Act
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Assert
            expect(result.processedData).toHaveLength(1); // Only historical data
        });

        it('should handle historical data with missing dates', async () => {
            // Arrange
            const mockHistoricalCsv = [
                { date: '2024-01-01', value_usd: '10000' },
                { date: '', value_usd: '10100' }, // Missing date
                { date: '2024-01-02', value_usd: '10200' },
            ];
            const mockFx = { rates: { USD: 1.0 } };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                return Promise.resolve({});
            });

            const today = new Date('2024-01-15');
            jest.mocked(getNyDate).mockReturnValue(today);

            // Act
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Assert
            // Should filter out entry with missing date, plus may add real-time data
            expect(result.processedData.length).toBeGreaterThanOrEqual(2);
            // Verify that entry with empty date was filtered out
            const emptyDateEntry = result.processedData.find((d) => d.date === '');
            expect(emptyDateEntry).toBeUndefined();
        });

        it('should replace existing today data when dates match (line 246)', async () => {
            // Arrange - create scenario where today's date already exists in historical
            const today = new Date('2024-01-15T12:00:00Z');
            const todayStr = '2024-01-15';
            jest.mocked(getNyDate).mockReturnValue(today);

            const mockHistoricalCsv = [
                { date: '2024-01-14', value_usd: '10000' },
                { date: todayStr, value_usd: '10200' }, // Today already in historical
            ];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = { AAPL: { shares: '15' } }; // Different from historical to trigger replacement
            const mockFund = { AAPL: '170.00' };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockFund) });
                }
                return Promise.reject(new Error(`Unexpected fetch: ${url}`));
            });

            // Act
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Assert
            const todayEntries = result.processedData.filter((d) => d.date === todayStr);
            // Should only have one entry for today (replaced, not added)
            expect(todayEntries).toHaveLength(1);

            // The last entry should be the real-time updated data
            const lastEntry = result.processedData[result.processedData.length - 1];
            expect(lastEntry.date).toBe(todayStr);
            expect(lastEntry.total).toBe(2550); // 15 * 170 = 2550
        });

        it('should not calculate real-time data on weekends (lines 214-216)', async () => {
            // Arrange
            const today = new Date('2024-01-13'); // Saturday
            const todayStr = '2024-01-13';
            jest.mocked(getNyDate).mockReturnValue(today);
            jest.mocked(isTradingDay).mockReturnValue(false); // Weekend

            const mockHistoricalCsv = [
                { date: '2024-01-12', value_usd: '10000' }, // Friday
            ];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = { AAPL: { shares: '10' } };
            const mockFund = { AAPL: '160.00' };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // Act
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Assert
            // Should only have historical data, no real-time data for weekend
            expect(result.processedData).toHaveLength(1);
            expect(result.processedData[0].date).toBe('2024-01-12'); // Only Friday data

            // No Saturday data should be present
            const saturdayEntry = result.processedData.find((d) => d.date === todayStr);
            expect(saturdayEntry).toBeUndefined();
        });

        it('appends Monday realtime PnL on Sunday 21:30 ET overnight open', async () => {
            jest.mocked(getNyDate).mockReturnValue(new Date('2026-12-06T21:30:00'));
            jest.mocked(isTradingDay).mockImplementation(
                jest.requireActual('@utils/date.js').isTradingDay
            );

            const mockHistoricalCsv = [{ date: '2026-12-04', value_usd: '1000' }];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = { AAPL: { shares: '10' } };
            const mockFund = { AAPL: '110.00' };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockFund) });
                }
                return Promise.reject(new Error(`Unexpected fetch: ${url}`));
            });

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            const mondayEntry = result.processedData.find((d) => d.date === '2026-12-07');
            expect(mondayEntry).toBeDefined();
            expect(mondayEntry.total).toBe(1100);
            expect(mondayEntry.dailyChange).toBe(100);
        });

        it('preserves Monday historical entry and appends Tuesday realtime PnL at Monday 21:30 ET', async () => {
            jest.mocked(getNyDate).mockReturnValue(new Date('2026-12-07T21:30:00'));
            jest.mocked(isTradingDay).mockImplementation(
                jest.requireActual('@utils/date.js').isTradingDay
            );

            const mockHistoricalCsv = [
                { date: '2026-12-04', value_usd: '950' },
                { date: '2026-12-07', value_usd: '1000' },
            ];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = { AAPL: { shares: '10' } };
            const mockFund = { AAPL: '110.00' };

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockFund) });
                }
                return Promise.reject(new Error(`Unexpected fetch: ${url}`));
            });

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            const mondayEntry = result.processedData.find((d) => d.date === '2026-12-07');
            const tuesdayEntry = result.processedData.find((d) => d.date === '2026-12-08');
            expect(mondayEntry).toBeDefined();
            expect(mondayEntry.total).toBe(1000);
            expect(tuesdayEntry).toBeDefined();
            expect(tuesdayEntry.total).toBe(1100);
            expect(tuesdayEntry.dailyChange).toBe(100);
        });
    });
    describe('additional coverage: processAndEnrichHoldings / createHoldingRow / processHistoricalData / calculateRealtimePnl', () => {
        beforeEach(() => {
            // fetchPortfolioData() uses fetch() directly — provide null defaults so
            // getCalendarData tests that don't care about real-time data are isolated.
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json') || url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(null) });
                }
                return Promise.reject(
                    new Error(`Unexpected fetch call in additional coverage test: ${url}`)
                );
            });
        });

        it('computes non-zero pnlPercentage and populates .pnl-percentage (lines 52,57,101)', async () => {
            const mockHoldings = { ZZZZ: { shares: '3', average_price: '100.00', name: 'Zeta' } };
            const mockPrices = { ZZZZ: '110.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const row = document.querySelector('tbody tr');
            expect(row).toBeTruthy();
            const pct = row.querySelector('.pnl-percentage').textContent;
            expect(pct).toBe('+10.00%');
        });

        it('computes daily PnL from previous day (line 190)', async () => {
            jest.mocked(d3.csv).mockResolvedValue([
                { date: '2024-01-14', value_usd: '100.00' },
                { date: '2024-01-15', value_usd: '110.00' },
            ]);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve({ rates: { USD: 1.0 } });
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(null);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(null);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(getNyDate).mockReturnValue(new Date('2024-01-15T12:00:00Z'));

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            const todayEntry = result.processedData.find((d) => d.date === '2024-01-15');
            expect(todayEntry.value).toBeCloseTo(0.1, 5);
        });

        it('computes per-currency daily changes using historical currency columns', async () => {
            jest.mocked(d3.csv).mockResolvedValue([
                {
                    date: '2024-01-14',
                    value_usd: '100.00',
                    value_cny: '700.00',
                    value_jpy: '11000',
                    value_krw: '120000',
                },
                {
                    date: '2024-01-15',
                    value_usd: '110.00',
                    value_cny: '690.00',
                    value_jpy: '11150',
                    value_krw: '119000',
                },
            ]);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve({
                        rates: { USD: 1, CNY: 7, JPY: 110, KRW: 1200 },
                    });
                }
                if (url.includes('holdings') || url.includes('fund')) {
                    return Promise.resolve(null);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(getNyDate).mockReturnValue(new Date('2024-01-15T12:00:00Z'));

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            const dayEntry = result.processedData.find((d) => d.date === '2024-01-15');
            expect(dayEntry).toBeDefined();
            expect(dayEntry.valueUSD).toBeCloseTo(0.1, 5);
            expect(dayEntry.valueCNY).toBeCloseTo(-10 / 700, 5);
            expect(dayEntry.dailyChangeCNY).toBeCloseTo(-10);
            expect(dayEntry.valueJPY).toBeCloseTo((11150 - 11000) / 11000, 5);
        });

        it('sums only tickers present in fund data (line 211)', async () => {
            jest.mocked(d3.csv).mockResolvedValue([{ date: '2024-01-14', value_usd: '900' }]);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve({ rates: { USD: 1.0 } });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () =>
                            Promise.resolve({ AAPL: { shares: '10' }, MSFT: { shares: '5' } }),
                    });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ AAPL: '100.00' }),
                    });
                }
                return Promise.reject(new Error(`Unexpected fetch: ${url}`));
            });
            jest.mocked(getNyDate).mockReturnValue(new Date('2024-01-15T12:00:00Z'));

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            const lastEntry = result.processedData[result.processedData.length - 1];
            expect(lastEntry.total).toBe(1000);
        });

        it('snaps sub-cent realtime daily changes to zero (price-precision residue)', async () => {
            jest.mocked(d3.csv).mockResolvedValue([{ date: '2024-01-12', value_usd: '1000.00' }]);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve({
                        last_updated: '2024-01-15T00:00:00Z',
                        rates: { USD: 1.0, CNY: 7, JPY: 110, KRW: 1200 },
                    });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ AAPL: { shares: '10' } }),
                    });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ AAPL: '100.0005' }),
                    });
                }
                return Promise.reject(new Error(`Unexpected fetch: ${url}`));
            });
            jest.mocked(getNyDate).mockReturnValue(new Date('2024-01-15T12:00:00Z'));

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            const todayEntry = result.processedData[result.processedData.length - 1];
            expect(todayEntry.date).toBe('2024-01-15');
            // delta is $0.005 — residue between 2-decimal quotes and the
            // pipeline's full-precision close, not real PnL
            expect(todayEntry.dailyChange).toBe(0);
            expect(todayEntry.dailyChangeCNY).toBe(0);
            expect(todayEntry.dailyChangeJPY).toBe(0);
            expect(todayEntry.dailyChangeKRW).toBe(0);
            expect(todayEntry.value).toBe(0);
            expect(todayEntry.isFlat).toBe(true);
        });

        it('keeps realtime daily changes of at least one cent', async () => {
            jest.mocked(d3.csv).mockResolvedValue([{ date: '2024-01-12', value_usd: '1000.00' }]);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve({ rates: { USD: 1.0 } });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ AAPL: { shares: '10' } }),
                    });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({
                        ok: true,
                        json: () => Promise.resolve({ AAPL: '100.002' }),
                    });
                }
                return Promise.reject(new Error(`Unexpected fetch: ${url}`));
            });
            jest.mocked(getNyDate).mockReturnValue(new Date('2024-01-15T12:00:00Z'));

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            const todayEntry = result.processedData[result.processedData.length - 1];
            expect(todayEntry.dailyChange).toBeCloseTo(0.02, 10);
            expect(todayEntry.isFlat).toBe(false);
            expect(todayEntry.totalCNY).toBeNull();
            expect(todayEntry.dailyChangeCNY).toBeNull();
            expect(todayEntry.valueCNY).toBeNull();
            expect(result.monthlyPnl.get('2024-01')).toMatchObject({
                absoluteChangeCNY: null,
                percentChangeCNY: null,
            });
        });

        it('covers allocation 100% and triggers pnl calc (lines 52,57,101)', async () => {
            const mockHoldings = { ONE: { shares: '2', average_price: '50.00', name: 'One Inc.' } };
            const mockPrices = { ONE: '75.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const row = document.querySelector('tbody tr');
            expect(row).toBeTruthy();
            // allocation 100% ensures currentValue path executed (line 52)
            expect(row.querySelector('.allocation').textContent).toBe('100.00%');
            // non-zero cost path triggers pnl% calculation (line 57) and text assignment (line 101)
            expect(row.querySelector('.pnl-percentage').textContent).toBe('+50.00%');
        });

        it('handles previous value = 0 in daily PnL calc (line 190)', async () => {
            jest.mocked(d3.csv).mockResolvedValue([
                { date: '2024-01-14', value_usd: '0' },
                { date: '2024-01-15', value_usd: '50' },
            ]);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve({ rates: { USD: 1.0 } });
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(null);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(null);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });
            jest.mocked(getNyDate).mockReturnValue(new Date('2024-01-15T12:00:00Z'));

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            const today = result.processedData.find((d) => d.date === '2024-01-15');
            expect(today).toBeTruthy();
            // With previous value 0, guarded division should yield 0
            expect(today.value).toBe(0);
        });

        it('renders pnl cell text with plus sign and percentage (covers line 101)', async () => {
            const mockHoldings = {
                GAIN: { shares: '2', average_price: '50.00', name: 'Gain Corp' },
            };
            const mockPrices = { GAIN: '75.00' }; // +$50.00 total PnL, +50.00%

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const row = document.querySelector('tbody tr');
            expect(row).toBeTruthy();
            expect(row.querySelector('.pnl').textContent).toBe('+$50.00');
            expect(row.querySelector('.pnl-percentage').textContent).toBe('+50.00%');
        });

        it('renders computed currentValue in value cell (covers line 52)', async () => {
            const mockHoldings = { ONE: { shares: '2', average_price: '50.00', name: 'One Inc.' } };
            const mockPrices = { ONE: '75.00' }; // currentValue = 150.00

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const row = document.querySelector('tbody tr');
            expect(row).toBeTruthy();
            expect(row.querySelector('.value').textContent).toBe('$150.00');
        });

        it('sets footer total PnL text from accumulated totals (covers line 57)', async () => {
            // Two holdings to ensure accumulation path executes
            // PnL: AAA = +30.00 (1 * (130 - 100)), BBB = 0.00 => total +30.00 on cost 200.00 => +15.00%
            const mockHoldings = {
                AAA: { shares: '1', average_price: '100.00', name: 'Alpha' },
                BBB: { shares: '2', average_price: '50.00', name: 'Beta' },
            };
            const mockPrices = { AAA: '130.00', BBB: '50.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const pnlFooter = document.querySelector('#table-footer-summary .total-pnl');
            expect(pnlFooter.textContent).toBe(' (+$30.00, +15.00%)');
        });

        it('should handle zero initialCostValue for pnlPercentage (line 57)', async () => {
            const mockHoldings = {
                ZERO_COST: { shares: '10', average_price: '0', name: 'Zero Cost Stock' },
            };
            const mockPrices = { ZERO_COST: '150.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const row = document.querySelector('tbody tr');
            expect(row).toBeTruthy();
            const pnlPercentageText = row.querySelector('.pnl-percentage').textContent;
            expect(pnlPercentageText).toBe('+0.00%'); // Expecting 0% PnL when cost is 0
        });

        it('should cover line 59 when shares are zero but cost is not', async () => {
            const mockHoldings = {
                ZERO_SHARES: { shares: '0', average_price: '100.00', name: 'Zero Shares Stock' },
            };
            const mockPrices = { ZERO_SHARES: '150.00' };

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const row = document.querySelector('tbody tr');
            expect(row).toBeTruthy();
            const pnlPercentageText = row.querySelector('.pnl-percentage').textContent;
            // shares = 0, cost = 100 => initialCostValue = 0.
            // pnlPercentage should be 0.
            expect(pnlPercentageText).toBe('+0.00%');
        });

        it('should render negative PnL value with minus sign (covers line 103)', async () => {
            const mockHoldings = {
                LOSS: { shares: '5', average_price: '200.00', name: 'Loss Corp' },
            };
            const mockPrices = { LOSS: '150.00' }; // PnL = (150-200)*5 = -250

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const row = document.querySelector('tbody tr');
            expect(row).toBeTruthy();
            expect(row.querySelector('.pnl').textContent).toBe('-$250.00');
            // Also verify the per-row negative color styling for both value and percentage cells
            const pnlCell = /** @type {HTMLElement} */ (row.querySelector('.pnl'));
            const pctCell = /** @type {HTMLElement} */ (row.querySelector('.pnl-percentage'));
            expect(pnlCell.style.color).toBe('rgb(234, 67, 53)'); // NEGATIVE_PNL
            expect(pctCell.style.color).toBe('rgb(234, 67, 53)'); // NEGATIVE_PNL
            const pctText = row.querySelector('.pnl-percentage').textContent;
            expect(pctText).toBe('-25.00%');
        });

        it('skips per-row pnl/pct updates when cells are missing (covers branch at lines 103/108)', async () => {
            // Mock createElement so that for <tr> we pretend the specific cells cannot be found
            const originalCreateElement = document.createElement.bind(document);
            jest.spyOn(document, 'createElement').mockImplementation((tagName) => {
                const el = originalCreateElement(tagName);
                if (tagName && tagName.toString().toLowerCase() === 'tr') {
                    const nativeQS = el.querySelector.bind(el);
                    el.querySelector = (selector) => {
                        if (selector === 'td.pnl' || selector === 'td.pnl-percentage') {
                            return null; // Force the if (pnlCell && pnlPercentageCell) branch to be false
                        }
                        return nativeQS(selector);
                    };
                }
                return el;
            });

            const mockHoldings = {
                MISS: { shares: '2', average_price: '10.00', name: 'Missing Cells' },
            };
            const mockPrices = { MISS: '15.00' }; // positive PnL so code would try to write values

            jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
                }
                if (url.includes('fund_data.json')) {
                    return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

            const row = document.querySelector('tbody tr');
            expect(row).toBeTruthy();

            // Even though the cells exist in the DOM, our overridden row.querySelector returned null to the function,
            // so it should have skipped writing any text content to these cells.
            const pnlCellInDom = document.querySelector('tbody tr td.pnl');
            const pctCellInDom = document.querySelector('tbody tr td.pnl-percentage');
            expect(pnlCellInDom.textContent).toBe('');
            expect(pctCellInDom.textContent).toBe('');

            // Restore original implementation
            jest.mocked(document.createElement).mockRestore();
        });
    });

    // Tests for internal utility functions to achieve 100% coverage
    describe('internal utility functions', () => {
        it('should handle edge cases in computeMonthlyPnl', async () => {
            // Test empty array (line 297)
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = {};
            const mockFund = {};

            jest.mocked(d3.csv).mockResolvedValue([]);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            try {
                await getCalendarData({
                    historical: 'historical.csv',
                    fx: 'fx.json',
                    holdings: 'holdings.json',
                    fund: 'fund.json',
                });
            } catch (error) {
                // Expected to throw "No historical data available."
                expect(error.message).toContain('No historical data available');
            }
        });

        it('should handle invalid entries in computeMonthlyPnl', async () => {
            // Test entries with missing/invalid date fields (lines 303, 318, 327, 340)
            const mockHistoricalCsv = [
                { date: '2024-01-01', value_usd: '1000' },
                { date: null, value_usd: '1100' }, // invalid entry
                { date: '2024-01-02', value_usd: 'invalid' }, // invalid value
                { date: '2024-01-03', value_usd: '1200' },
            ];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = {};
            const mockFund = {};

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Should handle invalid entries gracefully
            expect(result).toHaveProperty('monthlyPnl');
        });

        it('should handle invalid month key in getPreviousMonthKey', async () => {
            // Create test data that would trigger getPreviousMonthKey with invalid input (line 284)
            const mockHistoricalCsv = [
                { date: '2024-01-01', value_usd: '1000' },
                { date: '2024-02-01', value_usd: '1100' },
            ];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = {};
            const mockFund = {};

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            // This should exercise the getPreviousMonthKey function internally
            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            expect(result).toHaveProperty('monthlyPnl');
        });

        it('should handle edge cases with empty entries arrays and invalid data', async () => {
            // Create test data that exercises more edge cases in computeMonthlyPnl
            const mockHistoricalCsv = [
                { date: '2024-01-01', value_usd: '1000' },
                { date: '2024-01-15', value_usd: '' }, // empty value
                { date: '2024-01-31', value_usd: '1200' },
                { value_usd: '1100' }, // missing date property (line 303)
                { date: '', value_usd: '1050' }, // empty date
                { date: '2024-02-01', value_usd: 'NaN' }, // invalid number
            ];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = {};
            const mockFund = {};

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            // Should handle all edge cases gracefully
            expect(result).toHaveProperty('monthlyPnl');
            expect(result.monthlyPnl).toBeInstanceOf(Map);
        });

        it('should handle months with no valid entries', async () => {
            // Test case where entries array exists but has no valid entries (line 318, 327, 340)
            const mockHistoricalCsv = [
                { date: '2024-01-01', value_usd: 'invalid' }, // invalid value
                { date: '2024-01-15', value_usd: '' }, // empty value
                { date: '2024-02-01', value_usd: '1100' }, // valid entry
            ];
            const mockFx = { rates: { USD: 1.0 } };
            const mockHoldings = {};
            const mockFund = {};

            jest.mocked(d3.csv).mockResolvedValue(mockHistoricalCsv);
            jest.mocked(d3.json).mockImplementation((url) => {
                if (url.includes('fx')) {
                    return Promise.resolve(mockFx);
                }
                if (url.includes('holdings')) {
                    return Promise.resolve(mockHoldings);
                }
                if (url.includes('fund')) {
                    return Promise.resolve(mockFund);
                }
                return Promise.reject(new Error('Unexpected URL'));
            });

            const result = await getCalendarData({
                historical: 'historical.csv',
                fx: 'fx.json',
                holdings: 'holdings.json',
                fund: 'fund.json',
            });

            expect(result).toHaveProperty('monthlyPnl');
        });

        it('computes first available month PnL using the earliest data point when no prior month exists', () => {
            const processedData = [
                {
                    date: '2024-03-15',
                    total: 1000,
                    totalCNY: 7000,
                    totalJPY: 100000,
                    totalKRW: 1200000,
                },
                {
                    date: '2024-03-31',
                    total: 1500,
                    totalCNY: 7200,
                    totalJPY: 130000,
                    totalKRW: 1500000,
                },
            ];

            const monthlyPnl = __testables.computeMonthlyPnl(processedData);
            const marchInfo = monthlyPnl.get('2024-03');
            expect(marchInfo).toBeTruthy();
            expect(marchInfo.absoluteChangeUSD).toBeCloseTo(500);
            expect(marchInfo.percentChangeUSD).toBeCloseTo(0.5);
        });

        it('falls back to the most recent data month when the immediate previous month has no entries', () => {
            const processedData = [
                { date: '2024-01-15', total: 900, totalCNY: 0, totalJPY: 0, totalKRW: 0 },
                { date: '2024-01-31', total: 1000, totalCNY: 0, totalJPY: 0, totalKRW: 0 },
                // February missing entirely
                { date: '2024-03-01', total: 1100, totalCNY: 0, totalJPY: 0, totalKRW: 0 },
                { date: '2024-03-31', total: 1500, totalCNY: 0, totalJPY: 0, totalKRW: 0 },
            ];

            const monthlyPnl = __testables.computeMonthlyPnl(processedData);
            const marchInfo = monthlyPnl.get('2024-03');
            expect(marchInfo).toBeTruthy();
            expect(marchInfo.absoluteChangeUSD).toBeCloseTo(500);
        });
    });
});

describe('_calculateDynamicPeValues — ETF trailing P/E must not use price/eps', () => {
    // ETFs report an EPS figure, but it is the fund's own EPS (net income /
    // shares outstanding), not the weighted EPS of the underlying holdings.
    // The historical PE pipeline uses info.trailingPE for ETFs; overriding it
    // with price/eps in realtime creates a jump on the chart.
    const vtSnapshot = () => ({
        pe: 22.0335,
        forwardPe: null,
        eps: 6.22,
        forwardEps: null,
        msciPeRatio: 1.2622,
        isEtf: true,
    });

    it('keeps ETF trailing P/E at the fetched market.pe instead of price/eps', () => {
        const { trailingValue } = _calculateDynamicPeValues(vtSnapshot(), 154.33);
        // 154.33 / 6.22 = 24.81, which is NOT the portfolio-weighted trailing PE
        expect(trailingValue).toBeCloseTo(22.0335, 2);
        expect(trailingValue).not.toBeCloseTo(154.33 / 6.22, 2);
    });

    it('still derives VT forward P/E from trailing / msci ratio', () => {
        const { forwardValue } = _calculateDynamicPeValues(vtSnapshot(), 154.33);
        expect(forwardValue).toBeCloseTo(22.0335 / 1.2622, 2);
    });

    it('leaves forward P/E blank when the msci ratio is missing (broken-data case)', () => {
        const snap = { ...vtSnapshot(), msciPeRatio: undefined };
        const { forwardValue } = _calculateDynamicPeValues(snap, 154.33);
        expect(Number.isFinite(forwardValue)).toBe(false);
    });
});

describe('_calculateDynamicPeValues — stocks still use live price/eps', () => {
    it('overrides trailing PE with currentPrice / eps for non-ETFs', () => {
        const snapshot = {
            pe: 25.0,
            forwardPe: 20.0,
            eps: 4.0,
            forwardEps: 5.0,
            isEtf: false,
        };
        const { trailingValue, forwardValue } = _calculateDynamicPeValues(snapshot, 120.0);
        expect(trailingValue).toBeCloseTo(120.0 / 4.0, 2);
        expect(forwardValue).toBeCloseTo(120.0 / 5.0, 2);
    });
});

describe('fetchMarketRatiosForTickers', () => {
    beforeEach(() => {
        __testables.resetAnalysisTickerCache();
        __testables.resetTickerMetadataCache();
        __testables.resetAnalysisDetailCache();
    });

    it('tags ETFs with isEtf so realtime PE does not use price/eps', async () => {
        const mockAnalysisIndex = {
            tickers: [
                { symbol: 'VT', path: '../data/analysis/VT.json' },
                { symbol: 'AAPL', path: '../data/analysis/AAPL.json' },
            ],
        };
        const mockTickerMetadata = {
            VT: { quoteType: 'ETF' },
            AAPL: { quoteType: 'EQUITY' },
        };

        jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
            if (url.includes('analysis/index')) {
                return Promise.resolve({
                    ok: true,
                    json: () => Promise.resolve(mockAnalysisIndex),
                });
            }
            if (url.includes('ticker_metadata')) {
                return Promise.resolve({
                    ok: true,
                    json: () => Promise.resolve(mockTickerMetadata),
                });
            }
            if (url.includes('forward_pe.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
            }
            if (url.includes('analysis/VT')) {
                return Promise.resolve({
                    ok: true,
                    json: () => Promise.resolve({ market: { pe: 22.0, eps: 6.0 } }),
                });
            }
            if (url.includes('analysis/AAPL')) {
                return Promise.resolve({
                    ok: true,
                    json: () => Promise.resolve({ market: { pe: 25.0, eps: 5.0 } }),
                });
            }
            return Promise.reject(new Error(`Unexpected URL: ${url}`));
        });

        const { fetchMarketRatiosForTickers } = require('@services/dataService.js');
        const ratios = await fetchMarketRatiosForTickers(['VT', 'AAPL']);

        expect(ratios.get('VT').isEtf).toBe(true);
        expect(ratios.get('AAPL').isEtf).toBe(false);
    });
});

describe('_calculateCurrencyChanges', () => {
    it('should correctly calculate absolute and percentage changes across currencies', () => {
        const baseEntry = {
            total: 1000,
            totalCNY: 7000,
            totalJPY: 150000,
            totalKRW: 1300000,
        };
        const lastEntry = {
            total: 1100, // +10%
            totalCNY: 7700, // +10%
            totalJPY: 142500, // -5%
            totalKRW: 1300000, // 0%
        };

        const result = __testables._calculateCurrencyChanges(baseEntry, lastEntry);

        expect(result.absoluteChangeUSD).toBe(100);
        expect(result.absoluteChangeCNY).toBe(700);
        expect(result.absoluteChangeJPY).toBe(-7500);
        expect(result.absoluteChangeKRW).toBe(0);

        expect(result.percentChangeUSD).toBeCloseTo(0.1);
        expect(result.percentChangeCNY).toBeCloseTo(0.1);
        expect(result.percentChangeJPY).toBeCloseTo(-0.05);
        expect(result.percentChangeKRW).toBe(0);
        expect(result.percentChange).toBeCloseTo(0.1); // USD is default
    });

    it('should handle zero base edge cases gracefully', () => {
        const baseEntry = {
            total: 0,
            totalCNY: 0,
            totalJPY: 0,
            totalKRW: 0,
        };
        const lastEntry = {
            total: 100,
            totalCNY: 0,
            totalJPY: -50,
            totalKRW: 10,
        };

        const result = __testables._calculateCurrencyChanges(baseEntry, lastEntry);

        expect(result.percentChangeUSD).toBeNull();
        expect(result.percentChangeCNY).toBe(0);
        expect(result.percentChangeJPY).toBeNull();
        expect(result.percentChangeKRW).toBeNull();
    });

    it('should return null if baseline totals are not finite', () => {
        const baseEntry = { total: 'invalid' };
        const lastEntry = { total: 100 };

        const result = __testables._calculateCurrencyChanges(baseEntry, lastEntry);
        expect(result).toBeNull();
    });
});

describe('fetchPortfolioData — Cloudflare Worker integration', () => {
    const mockHoldings = {
        VT: { shares: '10', average_price: '100.00' },
        ANET: { shares: '5', average_price: '50.00' },
    };
    const mockPrices = { VT: 139.49, ANET: 136.99 };

    beforeEach(() => {
        const dates = jest.requireActual('@utils/date.js');
        jest.mocked(getNyDate).mockImplementation(dates.getNyDate);
        jest.mocked(isTradingDay).mockImplementation(dates.isTradingDay);
        jest.mocked(getEffectiveTradingDate).mockImplementation(dates.getEffectiveTradingDate);
        jest.mocked(fetch).mockClear();
        jest.mocked(isLocalhost).mockReturnValue(false); // simulate production
    });

    afterEach(() => {
        jest.useRealTimers();
        jest.mocked(isLocalhost).mockReturnValue(true); // restore default for other tests
    });

    it('calls the Worker URL with symbols derived from holdings', async () => {
        jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
            if (url.includes('holdings_details.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
            }
            if (url.includes('workers.dev') || url.includes('lyeutsaon.com')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
            }
            if (url.includes('fund_data.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
            }
            return Promise.reject(new Error(`Unexpected URL: ${url}`));
        });

        await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

        const workerCall = jest
            .mocked(fetch)
            .mock.calls.find(
                ([url]) => url.includes('workers.dev') || url.includes('lyeutsaon.com')
            );
        expect(workerCall).toBeDefined();
        const workerUrl = workerCall[0];
        expect(workerUrl).toContain('/prices');
        expect(workerUrl).toContain('VT');
        expect(workerUrl).toContain('ANET');
    });

    it('falls back to fund_data.json when the Worker call fails', async () => {
        jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
            if (url.includes('holdings_details.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
            }
            if (url.includes('workers.dev') || url.includes('lyeutsaon.com')) {
                return Promise.reject(new Error('Worker unavailable'));
            }
            if (url.includes('fund_data.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
            }
            return Promise.reject(new Error(`Unexpected URL: ${url}`));
        });

        await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

        const fallbackCall = jest
            .mocked(fetch)
            .mock.calls.find(([url]) => url.includes('fund_data.json'));
        expect(fallbackCall).toBeDefined();
    });

    it('keeps valid forward earnings during a sidecar outage, then includes the recovered holding', async () => {
        const now = Date.parse('2026-01-05T16:30:00Z');
        jest.useFakeTimers().setSystemTime(now);
        __testables.resetAnalysisTickerCache();
        __testables.resetAnalysisDetailCache();
        __testables.resetPeRatioDataCache();
        const quote = { date: '2026-01-05', marketTime: now / 1000, price: 100 };
        const responses = {
            'holdings_details.json': { A: { shares: 1 }, B: { shares: 1 } },
            'index.json': {
                tickers: ['A', 'B'].map((symbol) => ({ symbol, path: symbol + '.json' })),
            },
            'A.json': { market: { pe: 10, forwardPe: 20 } },
            'B.json': { market: { pe: null, forwardPe: null } },
            'forward_pe.json': null,
        };
        fetch.mockImplementation(async (url) => {
            const data = url.includes('/quotes?')
                ? { A: quote, B: quote }
                : responses[url.split('/').pop()];
            return { ok: Boolean(data), json: async () => data };
        });
        expect(await fetchRealTimeData()).toMatchObject({ balance: 200, pe: 10, forwardPe: 20 });
        responses['forward_pe.json'] = { ticker_forward_pe: { B: 10 } };
        const recovered = await fetchRealTimeData();
        expect(recovered.pe).toBe(10);
        expect(recovered.forwardPe).toBeCloseTo(200 / (100 / 20 + 100 / 10), 8);
    });

    it('accepts Sunday 21:30 ET quotes for Monday but rejects a pre-open or future leg', async () => {
        const now = Date.parse('2026-01-05T02:30:00Z');
        jest.useFakeTimers().setSystemTime(now);
        const quotes = {
            VT: { date: '2026-01-04', marketTime: now / 1000, price: 100 },
            ANET: { date: '2026-01-04', marketTime: now / 1000, price: 99 },
        };
        jest.mocked(fetch).mockImplementation(async (url) => ({
            ok: true,
            json: async () => {
                if (url.includes('holdings_details')) {
                    return mockHoldings;
                }
                return url.includes('/quotes?') ? quotes : {};
            },
        }));
        expect(await fetchRealTimeData()).toMatchObject({ date: '2026-01-05', balance: 1495 });
        quotes.ANET.marketTime = Date.parse('2026-01-05T01:59:59Z') / 1000;
        expect(await fetchRealTimeData()).toBeNull();
        quotes.ANET.marketTime = now / 1000 + 60;
        expect(await fetchRealTimeData()).toBeNull();
    });

    it('withholds a live chart point unless all holdings have quotes on that date', async () => {
        const now = Date.parse('2026-01-05T16:30:00Z');
        jest.useFakeTimers().setSystemTime(now);
        const quotes = {
            VT: { date: '2026-01-05', marketTime: now / 1000, price: 100 },
            ANET: { date: '2026-01-02', marketTime: now / 1000, price: 99 },
        };
        jest.mocked(fetch).mockImplementation(async (url) => ({
            ok: true,
            json: async () =>
                url.includes('holdings_details')
                    ? mockHoldings
                    : url.includes('fund_data')
                      ? mockPrices
                      : quotes,
        }));
        expect((await fetchPortfolioData('2026-01-05')).prices).toBeNull();
        quotes.ANET.date = '2026-01-05';
        expect((await fetchPortfolioData('2026-01-05')).prices).toEqual({ VT: 100, ANET: 99 });
    });

    it('keeps the entire closing basket when a Worker quote is missing', async () => {
        jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
            if (url.includes('holdings_details.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
            }
            if (url.includes('workers.dev') || url.includes('lyeutsaon.com')) {
                // 200 OK but VT silently missing
                return Promise.resolve({
                    ok: true,
                    json: () => Promise.resolve({ ANET: 157.99 }),
                });
            }
            if (url.includes('fund_data.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
            }
            return Promise.reject(new Error(`Unexpected URL: ${url}`));
        });

        const { prices } = await fetchPortfolioData();

        expect(prices.VT).toBe(mockPrices.VT);
        expect(prices.ANET).toBe(mockPrices.ANET);
    });

    it('uses fund_data.json directly when on localhost', async () => {
        jest.mocked(isLocalhost).mockReturnValue(true);

        jest.mocked(fetch).mockImplementation((/** @type {string} */ url) => {
            if (url.includes('holdings_details.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHoldings) });
            }
            if (url.includes('fund_data.json')) {
                return Promise.resolve({ ok: true, json: () => Promise.resolve(mockPrices) });
            }
            return Promise.reject(new Error(`Unexpected URL: ${url}`));
        });

        await loadAndDisplayPortfolioData('USD', { USD: 1.0 }, { USD: '$' });

        const workerCall = jest
            .mocked(fetch)
            .mock.calls.find(
                ([url]) => url.includes('workers.dev') || url.includes('lyeutsaon.com')
            );
        expect(workerCall).toBeUndefined();
    });
});

describe('closed ledger calendar', () => {
    function ledgerRow(date, value, pnl, result, funding) {
        const row = { date, is_session: '1', net_funding_usd: funding, income_usd: 0 };
        for (const currency of ['usd', 'cny', 'jpy', 'krw']) {
            row['value_' + currency] = value;
            row['pnl_' + currency] = pnl;
            row['return_' + currency] = result;
        }
        return row;
    }
    test('deposits leave P/L flat and monthly returns chain through a withdrawal', () => {
        const entries = __testables.processHistoricalData([
            ledgerRow('2026-01-02', 100, 0, 0, 100),
            ledgerRow('2026-01-05', 200, 0, 0, 100),
            ledgerRow('2026-01-06', 120, 20, 0.1, -100),
            ledgerRow('2026-01-07', 108, -12, -0.1, 0),
        ]);
        expect(entries[1]).toMatchObject({ isFlat: true, dailyChange: 0, balanceChange: 100 });
        const month = __testables.computeMonthlyPnl(entries).get('2026-01');
        expect(month.absoluteChangeUSD).toBe(8);
        expect(month.percentChange).toBeCloseTo(-0.01, 12);
        expect(month.percentChangeJPY).toBeCloseTo(-0.01, 12);
    });
    test('monthly returns link each currency independently and the default is USD', () => {
        const rows = [
            ledgerRow('2026-01-02', 100, 0, 0, 100),
            {
                ...ledgerRow('2026-01-05', 110, 10, 0.1, 0),
                return_cny: 0.02,
                pnl_cny: 2,
                return_krw: -0.03,
                pnl_krw: -3,
            },
            {
                ...ledgerRow('2026-01-06', 110, 0, 0, 0),
                return_cny: 0.1,
                pnl_cny: 10.2,
                return_krw: 0.1,
                pnl_krw: 9.7,
            },
        ];
        const month = __testables
            .computeMonthlyPnl(__testables.processHistoricalData(rows))
            .get('2026-01');
        expect(month.percentChange).toBeCloseTo(0.1, 12);
        expect(month.percentChangeCNY).toBeCloseTo(0.122, 12);
        expect(month.absoluteChangeCNY).toBeCloseTo(12.2, 12);
        expect(month.percentChangeKRW).toBeCloseTo(0.067, 12);
        expect(month.absoluteChangeKRW).toBeCloseTo(6.7, 12);
    });
    test('missing foreign amounts stop the report', () => {
        expect(() =>
            __testables.processHistoricalData([
                { ...ledgerRow('2026-01-02', 100, 0, 0, 100), pnl_cny: '' },
            ])
        ).toThrow('Invalid ledger');
    });

    test('calendar cells show sub-cent P&L as flat per currency without rounding the month', async () => {
        const residue = -2.1297836156008998e-5;
        const rows = [
            ledgerRow('2020-08-20', 2898.4751108322143, 0, 0, 0),
            {
                ...ledgerRow('2020-08-21', 3590.779489534378, residue, -5.931257e-9, 692.3044),
                pnl_cny: -12.753437757943175,
                return_cny: -0.00051337639,
            },
            ledgerRow('2020-08-24', 3590.78, 0.009, 0.0000025, 0),
            ledgerRow('2020-08-25', 3590.79, 0.01, 0.000003, 0),
            ledgerRow('2020-08-26', 3590.78, -0.01, -0.000003, 0),
        ];
        jest.mocked(getEffectiveTradingDate).mockReturnValue(new Date(2020, 7, 26));
        jest.mocked(d3.csv).mockResolvedValueOnce(rows);
        const data = await getCalendarData({ closedLedger: true, historical: 'ledger.csv' });
        const friday = data.byDate.get('2020-08-21');
        expect(friday).toMatchObject({
            isFlat: true,
            dailyChange: 0,
            dailyChangeUSD: 0,
            value: 0,
            valueUSD: 0,
            totalUSD: 3590.779489534378,
            dailyChangeCNY: -12.753437757943175,
            valueCNY: -0.00051337639,
        });
        expect(friday.balanceChangeUSD).toBeCloseTo(692.304378702164, 9);
        expect(data.byDate.get('2020-08-24')).toMatchObject({ isFlat: true, dailyChange: 0 });
        expect(data.byDate.get('2020-08-25').dailyChangeUSD).toBe(0.01);
        expect(data.byDate.get('2020-08-26').dailyChangeUSD).toBe(-0.01);
        expect(data.monthlyPnl.get('2020-08').absoluteChangeUSD).toBeCloseTo(residue + 0.009, 12);
    });

    test('weekends and holidays stay out of cells but count toward monthly P&L', async () => {
        const rows = [
            ledgerRow('2023-06-16', 100, 0, 0, 0),
            { ...ledgerRow('2023-06-17', 111, 1, 0.01, 10), is_session: '0' },
            { ...ledgerRow('2023-06-18', 109, -2, -0.02, 0), is_session: '0' },
            { ...ledgerRow('2023-06-19', 112, 3, 0.03, 0), is_session: '0' },
            ledgerRow('2023-06-20', 112, 0, 0, 0),
        ];
        jest.mocked(getEffectiveTradingDate).mockReturnValue(new Date(2023, 5, 20));
        jest.mocked(d3.csv).mockResolvedValueOnce(rows);
        const data = await getCalendarData({ closedLedger: true, historical: 'ledger.csv' });
        const sessions = ['2023-06-16', '2023-06-20'];
        expect(data.processedData.map((entry) => entry.date)).toEqual(sessions);
        expect([...data.byDate.keys()]).toEqual(sessions);
        expect(data.byDate.get('2023-06-20')).toMatchObject({ isFlat: true, balanceChange: 0 });
        const month = data.monthlyPnl.get('2023-06');
        expect(month.absoluteChangeUSD).toBe(2);
        expect(month.percentChange).toBeCloseTo(1.01 * 0.98 * 1.03 - 1, 12);
    });

    test('a finalized session needs no live data and rejects legacy snapshots', async () => {
        jest.mocked(getEffectiveTradingDate).mockReturnValue(new Date(2026, 0, 2));
        jest.mocked(d3.json).mockClear();
        jest.mocked(fetch).mockClear();
        jest.mocked(d3.csv).mockResolvedValueOnce([ledgerRow('2026-01-02', 100, 0, 0, 100)]);
        const paths = { closedLedger: true, historical: 'ledger.csv' };
        const result = await getCalendarData(paths);
        expect(result.processedData).toHaveLength(1);
        expect(result.byDate.get('2026-01-02').totalUSD).toBe(100);
        expect(d3.json).not.toHaveBeenCalled();
        expect(fetch).not.toHaveBeenCalled();
        jest.mocked(d3.csv).mockResolvedValueOnce([{ date: '2026-01-02', value_usd: 11 }]);
        await expect(getCalendarData(paths)).rejects.toThrow('closed equity ledger');
    });

    describe('provisional P&L', () => {
        const paths = {
            closedLedger: true,
            historical: 'ledger.csv',
            fx: 'fx.json',
            fund: 'closes.json',
        };
        const friday = ledgerRow('2026-01-02', 100, 0, 0, 100);
        const monday = '2026-01-05';
        const rates = { CNY: 7, JPY: 150, KRW: 1300 };

        let dividends;
        let positions;
        let close;

        function setSession(time, price = 30) {
            const now = Date.parse(time);
            jest.useFakeTimers().setSystemTime(now);
            const quote = { date: time.slice(0, 10), marketTime: now / 1000, price };
            const quotes = { VT: quote, ANET: { ...quote, price: 50 } };
            fetch.mockImplementation(async (url) => ({
                ok: true,
                json: async () =>
                    url.includes('holdings_details')
                        ? { VT: { shares: '2' }, ANET: { shares: '1' } }
                        : quotes,
            }));
            return quotes;
        }

        beforeEach(() => {
            const dates = jest.requireActual('@utils/date.js');
            jest.mocked(getNyDate).mockImplementation(dates.getNyDate);
            jest.mocked(isTradingDay).mockImplementation(dates.isTradingDay);
            jest.mocked(getEffectiveTradingDate).mockImplementation(dates.getEffectiveTradingDate);
            jest.mocked(isLocalhost).mockReturnValue(false);
            fetch.mockClear();
            jest.mocked(d3.csv).mockResolvedValue([friday]);
            dividends = { VT: [], ANET: [] };
            positions = [
                { security: 'VT', shares: 2 },
                { security: 'ANET', shares: 1 },
            ];
            close = {
                date: friday.date,
                closingPrices: { VT: 25, ANET: 50 },
                closingWeights: { VT: 0.5, ANET: 0.5 },
            };
            jest.mocked(d3.json).mockImplementation(async (url) => {
                if (url === '../data/checkpoints/dividend_cache.json') {
                    return dividends;
                }
                if (url === '../data/output/holdings.json') {
                    return { USD: positions };
                }
                if (url === '../data/output/performance_series.json') {
                    return { '^LZ': [close] };
                }
                // Another price provider can legitimately differ by a cent.
                return url === paths.fx
                    ? { rates, last_updated: '2026-01-02T00:00:00Z' }
                    : { VT: 25.01, ANET: 50 };
            });
        });

        afterEach(() => {
            jest.useRealTimers();
            jest.mocked(isLocalhost).mockReturnValue(true);
        });

        test.each([
            ['overnight', '2026-01-04T21:30:00-05:00'],
            ['pre-market', '2026-01-05T07:30:00-05:00'],
            ['regular', '2026-01-05T12:00:00-05:00'],
            ['after-hours', '2026-01-05T18:30:00-05:00'],
        ])('adds only Monday’s live cell during %s trading', async (_, time) => {
            setSession(time);
            const result = await getCalendarData(paths);
            const closed = __testables.processHistoricalData([friday]);
            expect(result.processedData).toEqual([...closed, result.byDate.get(monday)]);
            expect(result.byDate.get(monday)).toMatchObject({
                provisional: true,
                dailyChange: 10,
                value: 0.1,
                totalUSD: 110,
                dailyChangeCNY: 670,
                totalJPY: 16500,
                totalKRW: 143000,
            });
            expect(result.monthlyPnl).toEqual(__testables.computeMonthlyPnl(closed));
            expect(fetch).toHaveBeenCalledWith(
                expect.stringContaining('/quotes?'),
                expect.anything()
            );
        });

        test('a carried rate expires on day five, then a fresh observation restores the estimate', async () => {
            setSession('2026-01-05T12:00:00-05:00');
            jest.mocked(d3.csv).mockResolvedValue([{ ...friday, value_cny: 700 }]);
            const snapshot = (date) => ({
                rates,
                retrievedAt: '2026-01-04T05:00:00Z',
                last_updated: date + 'T00:00:00Z',
                observations: {
                    CNY: { date },
                    JPY: { date: '2026-01-02' },
                    KRW: { date: '2026-01-02' },
                },
            });
            for (const date of ['2026-01-01', '2025-12-31', '2026-01-02']) {
                jest.mocked(d3.json).mockResolvedValueOnce(snapshot(date));
                const cell = (await getCalendarData(paths)).byDate.get(monday);
                if (date === '2025-12-31') {
                    expect(cell).toBeUndefined();
                } else {
                    expect(cell).toMatchObject({ totalCNY: 770, dailyChangeCNY: 70 });
                }
            }
            jest.mocked(d3.json).mockResolvedValueOnce({ rates });
            expect((await getCalendarData(paths)).byDate.has(monday)).toBe(false);
        });

        test('a provisional cell applies the same cutoff independently in each currency', async () => {
            setSession('2026-01-05T12:00:00-05:00');
            jest.mocked(d3.csv).mockResolvedValueOnce([{ ...friday, value_cny: 770.0002 }]);
            const result = await getCalendarData(paths);
            expect(result.byDate.get(monday)).toMatchObject({
                provisional: true,
                dailyChangeUSD: 10,
                dailyChangeCNY: 0,
                valueCNY: 0,
            });
        });

        test('prices the published basket even if trades have changed the current holdings', async () => {
            const quotes = setSession('2026-01-05T12:00:00-05:00');
            fetch.mockImplementation(async (url) => ({
                ok: true,
                json: async () =>
                    url.includes('holdings_details') ? { VT: { shares: '4' } } : quotes,
            }));
            const result = await getCalendarData(paths);
            expect(result.byDate.get(monday)).toMatchObject({ dailyChangeUSD: 10, totalUSD: 110 });
            expect(fetch).toHaveBeenCalledTimes(1);
            expect(fetch).toHaveBeenCalledWith(
                expect.stringContaining('/quotes?symbols=VT%2CANET'),
                expect.anything()
            );
        });

        test.each([
            [
                'stale close',
                () => {
                    close.date = '2025-12-31';
                },
            ],
            [
                'missing price',
                () => {
                    delete close.closingPrices.VT;
                },
            ],
            [
                'extra price',
                () => {
                    close.closingPrices.GOOG = 10;
                },
            ],
            [
                'invalid weight',
                () => {
                    close.closingWeights.VT = 0;
                },
            ],
            [
                'missing position',
                () => {
                    positions.pop();
                },
            ],
            [
                'duplicate position',
                () => {
                    positions[1] = positions[0];
                },
            ],
            [
                'wrong total',
                () => {
                    positions[0].shares = 3;
                },
            ],
            [
                'offsetting changes',
                () => {
                    positions[0].shares = 1;
                    positions[1].shares = 1.5;
                },
            ],
        ])('keeps only closed rows for a mismatched publication (%s)', async (_, change) => {
            setSession('2026-01-05T12:00:00-05:00');
            change();
            expect((await getCalendarData(paths)).processedData).toEqual(
                __testables.processHistoricalData([friday])
            );
            expect(fetch).not.toHaveBeenCalled();
        });

        test.each([25, 25.002])(
            'preserves FX gains and losses with flat USD at %s',
            async (price) => {
                setSession('2026-01-05T07:30:00-05:00', price);
                jest.mocked(d3.csv).mockResolvedValue([
                    { ...friday, value_cny: 699, value_jpy: 15100, value_krw: 130000 },
                ]);
                expect((await getCalendarData(paths)).byDate.get(monday)).toMatchObject({
                    provisional: true,
                    isFlat: true,
                    dailyChangeUSD: 0,
                    dailyChangeCNY: 1,
                    valueCNY: 1 / 699,
                    dailyChangeJPY: -100,
                    valueJPY: -100 / 15100,
                    dailyChangeKRW: 0,
                });
            }
        );

        test('a live gain of exactly one cent is not flat', async () => {
            setSession('2026-01-05T12:00:00-05:00', 0.02);
            positions = [{ security: 'VT', shares: 1 }];
            close = { date: friday.date, closingPrices: { VT: 0.01 }, closingWeights: { VT: 1 } };
            jest.mocked(d3.csv).mockResolvedValue([ledgerRow(friday.date, 0.01, 0, 0, 0.01)]);
            const cell = (await getCalendarData(paths)).byDate.get(monday);
            expect(cell.dailyChangeUSD).toBe(0.01);
            expect(cell.valueUSD).toBe(1);
        });

        test.each([
            [24.002, 98, 0],
            [25, 100, 2],
        ])('counts ex-date income exactly once at a quote of %s', async (price, total, gain) => {
            setSession('2026-01-05T12:00:00-05:00', price);
            dividends.VT = [[monday, 1]];
            jest.mocked(d3.csv).mockResolvedValue([
                { ...friday, value_cny: 700, value_jpy: 15000, value_krw: 130000 },
            ]);
            const cell = (await getCalendarData(paths)).byDate.get(monday);
            expect(cell.totalUSD).toBeCloseTo(total, 10);
            expect(cell.dailyChangeUSD).toBeCloseTo(gain, 10);
            expect(cell.dailyChangeJPY).toBeCloseTo(150 * gain, 10);
            expect(cell.dailyChangeKRW).toBeCloseTo(1300 * gain, 10);
        });

        test('credits opening shares on the ex-date without inflating the equity value', async () => {
            setSession('2026-01-04T21:30:00-05:00', 24);
            dividends.VT = [
                [friday.date, 3],
                [monday, 1],
                ['2026-01-06', 5],
            ];
            jest.mocked(d3.csv).mockResolvedValue([
                { ...friday, value_cny: 700, value_jpy: 15000, value_krw: 130000 },
            ]);
            expect((await getCalendarData(paths)).byDate.get(monday)).toMatchObject({
                income: 2,
                totalUSD: 98,
                totalCNY: 686,
                isFlat: true,
                value: 0,
                dailyChangeUSD: 0,
                dailyChangeCNY: 0,
                dailyChangeJPY: 0,
                dailyChangeKRW: 0,
            });
        });

        test.each([
            [undefined],
            [
                [
                    [monday, 1],
                    [monday, 1],
                ],
            ],
            [[[monday, -1]]],
            [[['invalid', 1]]],
            [[null]],
        ])('omits the estimate for unreliable dividend history %j', async (history) => {
            setSession('2026-01-05T07:30:00-05:00');
            dividends.VT = history;
            expect((await getCalendarData(paths)).processedData).toEqual(
                __testables.processHistoricalData([friday])
            );
        });

        test('a flat live day gives way to the published P&L on refresh', async () => {
            setSession('2026-01-05T17:00:00-05:00', 25);
            expect((await getCalendarData(paths)).byDate.get(monday)).toMatchObject({
                dailyChange: 0,
                isFlat: true,
            });
            fetch.mockClear();
            jest.mocked(d3.csv).mockResolvedValue([friday, ledgerRow(monday, 192, -8, -0.08, 100)]);
            const result = await getCalendarData(paths);
            expect(result.processedData).toHaveLength(2);
            expect(result.byDate.get(monday)).toMatchObject({
                closed: true,
                dailyChange: -8,
                value: -0.08,
            });
            expect(fetch).not.toHaveBeenCalled();
        });

        test.each(['2026-01-04T20:59:00-05:00', '2026-01-06T09:30:00-05:00'])(
            'skips non-trading days and missing intervening closes at %s',
            async (time) => {
                setSession(time);
                expect((await getCalendarData(paths)).processedData).toHaveLength(1);
                expect(fetch).not.toHaveBeenCalled();
            }
        );

        test('preserves the ledger through stale or partial quotes, invalid FX or a failed request', async () => {
            const quotes = setSession('2026-01-05T08:00:00-05:00');
            quotes.VT.marketTime = Date.parse('2026-01-02T16:00:00-05:00') / 1000;
            quotes.VT.date = friday.date;
            const closed = __testables.processHistoricalData([friday]);
            expect((await getCalendarData(paths)).processedData).toEqual(closed);
            const partial = setSession('2026-01-05T08:00:00-05:00');
            delete partial.ANET;
            expect((await getCalendarData(paths)).processedData).toEqual(closed);
            setSession('2026-01-05T08:00:00-05:00');
            jest.mocked(d3.json).mockResolvedValueOnce({
                last_updated: '2026-01-05T00:00:00Z',
                rates: { ...rates, KRW: 0 },
            });
            expect((await getCalendarData(paths)).processedData).toEqual(closed);
            fetch.mockRejectedValueOnce(new Error('offline'));
            expect((await getCalendarData(paths)).processedData).toEqual(closed);
        });
    });
});
