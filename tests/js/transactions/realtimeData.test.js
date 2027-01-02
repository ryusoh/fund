import { jest } from '@jest/globals';

// Regex to verify date format YYYY-MM-DD
const DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;

// Module-level variable captured by the jest.mock factory below.
// Reassigned in beforeEach so each test gets a fresh jest.fn().
let mockFetchPortfolioData;

jest.mock('@services/dataService.js', () => ({
    fetchPortfolioData: (...args) => mockFetchPortfolioData(...args),
    fetchMarketRatiosForTickers: jest.fn(() => Promise.resolve(new Map())),
    _calculateDynamicPeValues: jest.fn(() => ({ trailingValue: null, forwardValue: null })),
}));

jest.mock('@utils/logger.js', () => ({
    logger: { warn: jest.fn(), error: jest.fn(), log: jest.fn() },
}));

jest.mock('@utils/date.js', () => ({
    .../** @type {typeof import('@utils/date.js')} */ (jest.requireActual('@utils/date.js')),
    getNyDate: jest.fn(() => new Date()),
    isTradingDay: jest.fn(() => true),
    getEffectiveTradingDate: jest.fn((/** @type {Date} */ d) =>
        /** @type {typeof import('@utils/date.js')} */ (
            jest.requireActual('@utils/date.js')
        ).getEffectiveTradingDate(d)
    ),
}));

describe('realtimeData', () => {
    let fetchRealTimeData;
    let mockFetch;

    beforeEach(() => {
        jest.resetModules();

        mockFetchPortfolioData = jest.fn();
        mockFetch = jest.fn();
        global.fetch = /** @type {typeof fetch} */ (mockFetch);
    });

    afterEach(() => {
        jest.restoreAllMocks();
    });

    async function loadModule() {
        const mod = await import('../../../js/transactions/realtimeData.js');
        fetchRealTimeData = mod.fetchRealTimeData;
    }

    // fx is still fetched directly via fetch()
    function mockFx(rates = { USD: 1.0 }) {
        mockFetch.mockResolvedValueOnce({
            ok: true,
            json: () => Promise.resolve({ rates }),
        });
    }

    describe('fetchRealTimeData', () => {
        it('should calculate total balance from holdings and prices', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: {
                    VT: { shares: '100', average_price: '100' },
                    GOOG: { shares: '10', average_price: '150' },
                },
                prices: { VT: 110, GOOG: 180 },
            });
            mockFx({ USD: 1.0, CNY: 7.2 });

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result).not.toBeNull();
            // VT: 100 * 110 = 11000, GOOG: 10 * 180 = 1800 → total = 12800
            expect(result.balance).toBe(12800);
            expect(result.date).toMatch(DATE_REGEX);
        });

        it('should calculate composition percentages', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: {
                    VT: { shares: '100', average_price: '100' },
                    GOOG: { shares: '10', average_price: '150' },
                },
                prices: { VT: 100, GOOG: 100 },
            });
            mockFx({ USD: 1.0 });

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result.composition).toHaveLength(2);
            // VT: 10000 / 11000 = 90.909%, GOOG: 1000 / 11000 = 9.09%
            const vt = result.composition.find((c) => c.ticker === 'VT');
            const goog = result.composition.find((c) => c.ticker === 'GOOG');
            expect(vt.percent).toBeCloseTo(90.909, 1);
            expect(goog.percent).toBeCloseTo(9.09, 1);
        });

        it('should return null if fetchPortfolioData fails', async () => {
            mockFetchPortfolioData.mockRejectedValueOnce(new Error('Network error'));

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result).toBeNull();
        });

        it('keeps the USD balance available when the FX snapshot returns 404', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { VT: { shares: '100', average_price: '100' } },
                prices: { VT: 100 },
            });
            mockFetch.mockResolvedValueOnce({
                ok: false,
                status: 404,
                statusText: 'Not Found',
            });

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result).toMatchObject({ balance: 10000, fxRates: { USD: 1 } });
        });

        it('checks each original FX date against the effective session, even overnight', async () => {
            const { getNyDate } = require('@utils/date.js');
            jest.mocked(getNyDate).mockReturnValueOnce(new Date('2026-01-04T21:30:00'));
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { VT: { shares: '1' } },
                prices: { VT: 110 },
            });
            mockFetch.mockResolvedValueOnce({
                ok: true,
                json: async () => ({
                    rates: { USD: 1, CNY: 7, JPY: 150, KRW: 1300 },
                    retrievedAt: '2026-01-04T05:00:00Z',
                    last_updated: '2025-12-31T00:00:00Z',
                    observations: {
                        CNY: { date: '2025-12-31' },
                        JPY: { date: '2026-01-01' },
                    },
                }),
            });
            await loadModule();
            const result = await fetchRealTimeData();
            expect(result.date).toBe('2026-01-05');
            expect(result.balance).toBe(110);
            expect(result.fxRates).toEqual({ USD: 1, JPY: 150 });
        });

        it('does not stamp a closed session with a live value', async () => {
            const { isTradingDay } = require('@utils/date.js');
            jest.mocked(isTradingDay).mockReturnValueOnce(false);

            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: {
                    VT: { shares: '100', average_price: '100' },
                },
                prices: { VT: 110 },
            });
            mockFx({ USD: 1.0 });

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result).toBeNull();
        });

        it('rejects invalid prices on active positions', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: {
                    VT: { shares: '100', average_price: '100' },
                    GOOG: { shares: '0', average_price: '150' },
                    AAPL: { shares: '10', average_price: '100' },
                },
                prices: { VT: 0, GOOG: 100, AAPL: -10 },
            });
            mockFx({ USD: 1.0 });

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result).toBeNull();
        });

        it('keeps the last chart point when a second held ticker has no price', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { VT: { shares: '2' }, ABC: { shares: '1' } },
                prices: { VT: 100 },
            });
            mockFx();
            await loadModule();
            expect(await fetchRealTimeData()).toBeNull();
            expect(mockFetchPortfolioData).toHaveBeenCalledWith(expect.stringMatching(DATE_REGEX));
        });

        it('should process dynamic PE values and calculate portfolio PE', async () => {
            const {
                fetchMarketRatiosForTickers,
                _calculateDynamicPeValues,
            } = require('@services/dataService.js');
            const mockMap = new Map();
            mockMap.set('VT', { trailingValue: 10, forwardValue: 12 });
            mockMap.set('GOOG', { trailingValue: 15, forwardValue: 18 });
            jest.mocked(fetchMarketRatiosForTickers).mockResolvedValueOnce(mockMap);

            jest.mocked(_calculateDynamicPeValues).mockImplementation((snapshot) => {
                if (snapshot.trailingValue === 10) {
                    return { trailingValue: 10, forwardValue: 12 };
                }
                if (snapshot.trailingValue === 15) {
                    return { trailingValue: 15, forwardValue: 18 };
                }
                return { trailingValue: null, forwardValue: null };
            });

            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: {
                    VT: { shares: '100', average_price: '100' },
                    GOOG: { shares: '10', average_price: '150' },
                },
                prices: { VT: 110, GOOG: 180 },
            });
            mockFx({ USD: 1.0 });

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result).not.toBeNull();
            expect(result.pe).toBeCloseTo(12800 / (11000 / 10 + 1800 / 15), 8);
            expect(result.forwardPe).toBeCloseTo(12800 / (11000 / 12 + 1800 / 18), 8);
        });

        it.each([null, 0, -5, NaN, Infinity])(
            'uses independent covered market values when a multiple is %s',
            async (missing) => {
                const {
                    fetchMarketRatiosForTickers,
                    _calculateDynamicPeValues,
                } = require('@services/dataService.js');
                const ratios = new Map([
                    ['A', { trailingValue: missing, forwardValue: 20 }],
                    ['B', { trailingValue: 10, forwardValue: missing }],
                ]);
                jest.mocked(fetchMarketRatiosForTickers).mockResolvedValueOnce(ratios);
                jest.mocked(_calculateDynamicPeValues).mockImplementation((snapshot) => snapshot);
                mockFetchPortfolioData.mockResolvedValueOnce({
                    holdingsDetails: { A: { shares: '1' }, B: { shares: '2' }, C: { shares: '2' } },
                    prices: { A: 100, B: 100, C: 50 },
                });
                mockFx();
                await loadModule();
                expect(await fetchRealTimeData()).toMatchObject({
                    pe: 10,
                    forwardPe: 20,
                    balance: 400,
                    tickerWeights: { A: 100, B: 200, C: 100 },
                });
            }
        );

        it('keeps both multiples unavailable when no holding has a valid estimate', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { A: { shares: '1' } },
                prices: { A: 100 },
            });
            mockFx();
            await loadModule();
            expect(await fetchRealTimeData()).toMatchObject({ pe: null, forwardPe: null });
        });

        it('ignores a quoted zero-share position without dropping the funded holding', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { HELD: { shares: '2' }, SOLD: { shares: '0' } },
                prices: { HELD: 100, SOLD: 50 },
            });
            mockFx();
            await loadModule();
            const result = await fetchRealTimeData();
            expect(result.balance).toBe(200);
            expect(result.tickerWeights).toEqual({ HELD: 200 });
            expect(result.composition).toEqual([{ ticker: 'HELD', value: 200, percent: 100 }]);
        });

        it.each([
            // The implied earnings round to zero, overflow, or leave an overflowing ratio.
            ['0.00000000000000001', 1, 1e308],
            ['1', 100, 1e-308],
            ['2', 1, Number.MAX_VALUE],
        ])(
            'withholds an unrepresentable P/E for %s shares at %s and multiple %s',
            async (shares, price, multiple) => {
                const {
                    fetchMarketRatiosForTickers,
                    _calculateDynamicPeValues,
                } = require('@services/dataService.js');
                const snapshot = { trailingValue: multiple, forwardValue: 16 };
                jest.mocked(fetchMarketRatiosForTickers).mockResolvedValueOnce(
                    new Map([['A', snapshot]])
                );
                jest.mocked(_calculateDynamicPeValues).mockReturnValueOnce(snapshot);
                mockFetchPortfolioData.mockResolvedValueOnce({
                    holdingsDetails: { A: { shares } },
                    prices: { A: price },
                });
                mockFx();
                await loadModule();
                expect(await fetchRealTimeData()).toMatchObject({ pe: null, forwardPe: 16 });
            }
        );

        it.each([
            { shares: '2', price: Number.MAX_VALUE },
            { shares: '0.1', price: Number.MIN_VALUE },
            { shares: '1', price: 1e308 },
        ])(
            'rejects a basket with unrepresentable position or total values ($shares × $price)',
            async ({ shares, price }) => {
                mockFetchPortfolioData.mockResolvedValueOnce({
                    holdingsDetails: { A: { shares }, B: { shares } },
                    prices: { A: price, B: price },
                });
                mockFx();
                await loadModule();
                expect(await fetchRealTimeData()).toBeNull();
                // A caught TypeError also returns null but signals a broken calculation.
                const { logger } = require('@utils/logger.js');
                expect(logger.warn).not.toHaveBeenCalledWith(
                    expect.any(String),
                    expect.any(TypeError)
                );
            }
        );

        it('should return null if holdings data is missing', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: null,
                prices: { VT: 100 },
            });
            mockFx(/** @type {{ USD: number; }} */ ({}));

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result).toBeNull();
        });

        it('fetches fx_data.json without timestamp cache-bust', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { VT: { shares: '100', average_price: '100' } },
                prices: { VT: 110 },
            });
            mockFx({ USD: 1.0 });

            await loadModule();
            await fetchRealTimeData();

            const url = String(mockFetch.mock.calls[0][0]);
            expect(url).not.toMatch(/[?&]t=\d+/);
            expect(mockFetch.mock.calls[0][1]).toEqual({ cache: 'no-cache' });
        });

        it('dedupes concurrent fetchRealTimeData calls (single-flight)', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { VT: { shares: '100', average_price: '100' } },
                prices: { VT: 110 },
            });
            mockFx({ USD: 1.0 });

            await loadModule();
            const [a, b] = await Promise.all([fetchRealTimeData(), fetchRealTimeData()]);

            expect(mockFetchPortfolioData).toHaveBeenCalledTimes(1);
            expect(a).toEqual(b);
        });

        it('rolls Sunday 21:30 ET to Monday date string for 23/5 overnight open', async () => {
            const { getNyDate } = require('@utils/date.js');
            jest.mocked(getNyDate).mockReturnValueOnce(new Date('2026-12-06T21:30:00'));

            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { VT: { shares: '100', average_price: '100' } },
                prices: { VT: 110 },
            });
            mockFx({ USD: 1.0 });

            await loadModule();
            const result = await fetchRealTimeData();

            expect(result).not.toBeNull();
            expect(result.date).toBe('2026-12-07');
        });

        it('re-fetches after the in-flight call settles', async () => {
            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { VT: { shares: '100', average_price: '100' } },
                prices: { VT: 110 },
            });
            mockFx({ USD: 1.0 });

            await loadModule();
            await fetchRealTimeData();

            mockFetchPortfolioData.mockResolvedValueOnce({
                holdingsDetails: { VT: { shares: '100', average_price: '100' } },
                prices: { VT: 115 },
            });
            mockFx({ USD: 1.0 });

            const result = await fetchRealTimeData();

            expect(mockFetchPortfolioData).toHaveBeenCalledTimes(2);
            expect(result.balance).toBe(11500);
        });
    });
});
