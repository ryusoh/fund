import { jest } from '@jest/globals';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';

function mockFetchResponse(payload) {
    return Promise.resolve({
        ok: true,
        json: async () => payload,
    });
}

describe('getFinancialStatsText', () => {
    afterEach(() => {
        delete global.fetch;
        jest.resetModules();
    });

    test('fetches analysis data without timestamp cache-bust', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [
                    {
                        symbol: 'ANET',
                        name: 'Arista Networks',
                        path: '../data/analysis/ANET.json',
                    },
                ],
            },
            '../data/analysis/ANET.json': {
                symbol: 'ANET',
                market: {
                    price: 122.36,
                    eps: 2.63,
                    forwardEps: 3.3607,
                    pe: 46.5247,
                    forwardPe: 36.4096,
                    currency: 'USD',
                },
            },
        };

        mockGlobalFetch((url) => {
            expect(url).not.toMatch(/[?&]t=\d+/);
            const normalized = url.split('?')[0];
            const payload = fixtures[normalized];
            if (!payload) {
                return Promise.resolve({ ok: false, json: async () => ({}) });
            }
            return mockFetchResponse(payload);
        });

        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const snapshot = await getFinancialStatsText();

        expect(snapshot).toContain('FINANCIAL SNAPSHOT');
    });

    test('renders financial snapshot table from analysis data', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [
                    {
                        symbol: 'ANET',
                        name: 'Arista Networks',
                        path: '../data/analysis/ANET.json',
                    },
                ],
            },
            '../data/analysis/ANET.json': {
                symbol: 'ANET',
                market: {
                    price: 122.36,
                    eps: 2.63,
                    forwardEps: 3.3607,
                    pe: 46.5247,
                    forwardPe: 36.4096,
                    pegRatio: 1.25,
                    evToEbitda: 39.219,
                    enterpriseValue: 210000000000.0,
                    ebitda: 5000000000.0,
                    marketCap: 154086129664.0,
                    dividendYield: 1.25,
                    beta: 1.11,
                    volatility: 0.34,
                    fiftyDayAverage: 118.5,
                    twoHundredDayAverage: 102.25,
                    averageVolume: 1250000,
                    averageDailyVolume10Day: 950000,
                    fiftyTwoWeekHigh: 164.94,
                    fiftyTwoWeekLow: 59.43,
                    marketDataUpdatedAt: '2025-12-18T07:50:20.219405+00:00',
                    currency: 'USD',
                },
            },
        };

        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            const payload = fixtures[normalized];
            if (!payload) {
                return Promise.resolve({ ok: false, json: async () => ({}) });
            }
            return mockFetchResponse(payload);
        });

        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const snapshot = await getFinancialStatsText();

        expect(global.fetch).toHaveBeenCalledWith(
            expect.stringContaining('../data/analysis/index.json'),
            expect.anything()
        );
        expect(snapshot).toContain('FINANCIAL SNAPSHOT');
        expect(snapshot).toContain('ANET');
        expect(snapshot).toContain('2.63/3.36');
        expect(snapshot).toContain('1.25');
        expect(snapshot).toContain('1.25%');
    });

    test('falls back to pe_ratio.json for missing forwardPe (like VT)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [
                    {
                        symbol: 'VT',
                        name: 'Vanguard Total World Stock ETF',
                        path: '../data/analysis/VT.json',
                    },
                ],
            },
            '../data/analysis/VT.json': {
                symbol: 'VT',
                market: {
                    pe: 18.5,
                    currency: 'USD',
                },
            },
            '../data/output/figures/pe_ratio.json': {
                forward_pe: {
                    ticker_forward_pe: {
                        VT: [16.5, 17.2],
                    },
                },
            },
        };

        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            const payload = fixtures[normalized];
            if (!payload) {
                return Promise.resolve({ ok: false, json: async () => ({}) });
            }
            return mockFetchResponse(payload);
        });

        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const snapshot = await getFinancialStatsText();

        expect(snapshot).toContain('18.50/17.20');
    });

    test('renders technical snapshot table from analysis data', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [
                    {
                        symbol: 'ANET',
                        name: 'Arista Networks',
                        path: '../data/analysis/ANET.json',
                    },
                ],
            },
            '../data/analysis/ANET.json': {
                symbol: 'ANET',
                market: {
                    price: 122.36,
                    beta: 1.11,
                    volatility: 0.34,
                    fiftyTwoWeekHigh: 164.94,
                    fiftyTwoWeekLow: 59.43,
                    fiftyDayAverage: 118.5,
                    twoHundredDayAverage: 102.25,
                    averageVolume: 1250000,
                    averageDailyVolume10Day: 950000,
                    currency: 'USD',
                },
            },
        };

        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            const payload = fixtures[normalized];
            if (!payload) {
                return Promise.resolve({ ok: false, json: async () => ({}) });
            }
            return mockFetchResponse(payload);
        });

        const { getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const snapshot = await getTechnicalStatsText();

        expect(snapshot).toContain('TECHNICAL SNAPSHOT');
        expect(snapshot).toContain('ANET');
        expect(snapshot).toContain('50D Avg');
        expect(snapshot).toContain('1.11');
    });

    test('handles fetch failures gracefully', async () => {
        mockGlobalFetch(() =>
            Promise.resolve({
                ok: false,
                json: async () => ({}),
            })
        );

        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const snapshot = await getFinancialStatsText();

        expect(snapshot).toBe('Error loading financial analysis data.');
    });

    test('handles corrupt detail fetch with empty market payload', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'BAD', path: '../data/analysis/BAD.json' }],
            },
            '../data/analysis/BAD.json': {
                symbol: 'BAD',
                market: null, // trigger condition: !detail || !detail.market
            },
        };

        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return mockFetchResponse(fixtures[normalized] || {});
        });

        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const snapshot = await getFinancialStatsText();

        expect(snapshot).toBe('No financial data available for holdings.');
    });

    test('handles corrupted market objects in details returning no financial rows', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'ERR', path: '../data/analysis/ERR.json' }],
            },
        };
        // Intentionally throw inside loadAnalysisDetails handling to hit the catch block and return null
        mockGlobalFetch((url) => {
            if (url.includes('ERR.json')) {
                return Promise.reject(new Error('Network failure'));
            }
            const normalized = url.split('?')[0];
            return mockFetchResponse(fixtures[normalized] || {});
        });

        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const snapshot = await getFinancialStatsText();

        expect(snapshot).toBe('No financial data available for holdings.');
    });
});

describe('Additional branch coverage and error paths', () => {
    afterEach(() => {
        delete global.fetch;
        jest.resetModules();
    });

    test('getTechnicalStatsText empty tickers (line 199)', async () => {
        mockGlobalFetch(() => Promise.resolve({ ok: true, json: async () => ({ tickers: [] }) }));
        const { getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getTechnicalStatsText();
        expect(res).toBe('No technical data available for holdings.');
    });

    test('getTechnicalStatsText corrupted market object (line 208 and 237)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'ERR', path: '../data/analysis/ERR.json' }],
            },
            '../data/analysis/ERR.json': { symbol: 'ERR' },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getTechnicalStatsText();
        expect(res).toBe('No technical data available for holdings.');
    });

    test('getTechnicalStatsText handles individual row rejection (line 229-230)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'THROW', path: '../data/analysis/THROW.json' }],
            },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            if (normalized === '../data/analysis/THROW.json') {
                return Promise.reject(new Error('Row error'));
            }
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getTechnicalStatsText();
        expect(res).toBe('No technical data available for holdings.');
    });

    test('getTechnicalStatsText handles overall index rejection (line 271-272)', async () => {
        mockGlobalFetch(() => Promise.reject(new Error('Global error')));
        const { getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getTechnicalStatsText();
        expect(res).toBe('Error loading technical analysis data.');
    });

    test('getFallbackValue finite check (line 105)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'TEST', path: '../data/analysis/TEST.json' }],
            },
            '../data/analysis/TEST.json': { market: { currency: 'USD', price: 100 } },
            '../data/output/figures/pe_ratio.json': {
                forward_pe: { ticker_forward_pe: { TEST: 15.5 } },
            },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toContain('15.50');
    });

    async function snapshotRow(market, fallback = null) {
        const fixtures = {
            '../data/analysis/index.json': { tickers: [{ symbol: 'TEST', path: 'detail' }] },
            detail: { symbol: 'TEST', market: { currency: 'USD', ...market } },
            '../data/output/figures/pe_ratio.json': {
                forward_pe: { ticker_forward_pe: { TEST: fallback } },
            },
        };
        mockGlobalFetch(async (url) => mockFetchResponse(fixtures[url]));
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const lines = (await getFinancialStatsText()).split('\n');
        const cells = (label) =>
            lines
                .find((line) => line.startsWith('|') && line.split('|')[1].trim() === label)
                .split('|')
                .map((cell) => cell.trim());
        const header = cells('Tkr');
        const row = cells('TEST');
        return Object.fromEntries(header.map((key, i) => [key, row[i]]));
    }

    test.each([
        [null, 1000, 100, '10.00'],
        [null, 1000, 0, '–'],
        [null, null, 100, '–'],
        [null, 1000, null, '–'],
        [null, 0, 100, '0.00'],
        [null, -900, 100, '-9.00'],
        [null, 800, -100, '-8.00'],
        [null, 1, 3, '0.33'],
        [0, 1000, 100, '0.00'],
        [12.3456, 1000, 100, '12.35'],
        [-2, null, null, '-2.00'],
        [4, 1, 0, '4.00'],
    ])(
        'EV/EB direct %s with EV %s and EBITDA %s',
        async (evToEbitda, enterpriseValue, ebitda, expected) => {
            const row = await snapshotRow({ pe: 27.31, evToEbitda, enterpriseValue, ebitda });
            expect(row['P/E/F']).toBe('27.31');
            expect(row['EV/EB']).toBe(expected);
        }
    );

    test('omitted EV/EB uses enterprise value divided by EBITDA', async () => {
        const row = await snapshotRow({ pe: 10, enterpriseValue: 1000, ebitda: 100 });
        expect(row['EV/EB']).toBe('10.00');
    });

    test.each(['1e309', '-1e309'])(
        'withholds EV/EB for an overflowing JSON denominator %s',
        async (token) => {
            const row = await snapshotRow(JSON.parse(`{"enterpriseValue":1000,"ebitda":${token}}`));
            expect(row['EV/EB']).toBe('–');
            expect(row.EBITDA).toBe('–');
        }
    );

    test.each(['', '  ', false, true, [], [10], null])(
        'treats a malformed EV/EB input %j as unavailable, preserving the fallback',
        async (invalid) => {
            const row = await snapshotRow({
                evToEbitda: invalid,
                enterpriseValue: 1200,
                ebitda: 100,
            });
            expect(row['EV/EB']).toBe('12.00');
        }
    );

    test.each(['', ' ', false, true, [], [10], null])(
        'does not invent enterprise value from %j',
        async (invalid) => {
            const row = await snapshotRow({ enterpriseValue: invalid, ebitda: 100 });
            expect(row['EV/EB']).toBe('–');
            expect(row.EV).toBe('–');
        }
    );

    test.each(['', ' ', false, true, [], [10], null])(
        'does not invent EBITDA from %j',
        async (invalid) => {
            const row = await snapshotRow({ enterpriseValue: 1000, ebitda: invalid });
            expect(row['EV/EB']).toBe('–');
            expect(row.EBITDA).toBe('–');
        }
    );

    test('keeps decimal strings and negative EBITDA usable', async () => {
        const row = await snapshotRow({ enterpriseValue: ' 1200.50 ', ebitda: '-100' });
        expect(row['EV/EB']).toBe('-12.01');
    });

    test.each([
        [null, null, '18.50'],
        [null, [], '18.50'],
        [null, [null], '18.50'],
        [null, [16.5, 17.2, null], '18.50/17.20'],
        [null, 15.5, '18.50/15.50'],
        [null, 0, '18.50/0.00'],
        [null, [-5, null], '18.50/-5.00'],
        [0, 99, '18.50/0.00'],
        [25, [99], '18.50/25.00'],
        [-2.5, null, '18.50/-2.50'],
    ])('P/E/F direct %s with fallback %j', async (forwardPe, fallback, expected) => {
        const row = await snapshotRow({ pe: 18.5, forwardPe, evToEbitda: 9 }, fallback);
        expect(row['P/E/F']).toBe(expected);
        expect(row['EV/EB']).toBe('9.00');
    });

    test('loadAnalysisDetails with empty path (line 60)', async () => {
        const fixtures = {
            '../data/analysis/index.json': { tickers: [{ symbol: 'NOPATH', path: '' }] },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toBe('No financial data available for holdings.');
    });

    test('getFinancialStatsText empty tickers (line 97)', async () => {
        mockGlobalFetch(() => Promise.resolve({ ok: true, json: async () => ({ tickers: [] }) }));
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toBe('No financial data available for holdings.');
    });

    test('resolveCurrency fallback (line 33) and getFallbackValue internal loop fallback (109-120)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'TEST', path: '../data/analysis/TEST.json' }],
            },
            '../data/analysis/TEST.json': {
                symbol: 'TEST',
                market: { price: 100 },
            },
            '../data/output/figures/pe_ratio.json': {
                forward_pe: {
                    ticker_forward_pe: {
                        TEST: [null, undefined, 'abc', 42.5],
                    },
                },
            },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toContain('42.50');
    });

    test('getFinancialStatsText handling null ticker array and null symbol (lines 95, 129, 136)', async () => {
        const fixtures = {
            '../data/analysis/index.json': { tickers: 'not an array' },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toBe('No financial data available for holdings.');
    });

    test('getFinancialStatsText handling detail symbol fallback', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'ENTRYSYM', path: '../data/analysis/TEST.json' }],
            },
            '../data/analysis/TEST.json': { market: { price: 100 } },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toContain('ENTRYSYM');
    });

    test('getTechnicalStatsText handling null ticker array and null symbol (lines 197, 205, 214)', async () => {
        const fixtures = {
            '../data/analysis/index.json': { tickers: 'not an array' },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getTechnicalStatsText();
        expect(res).toBe('No technical data available for holdings.');
    });

    test('getTechnicalStatsText handling detail symbol fallback (line 214)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'TECHSYM', path: '../data/analysis/TEST.json' }],
            },
            '../data/analysis/TEST.json': { market: { price: 100 } },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getTechnicalStatsText();
        expect(res).toContain('TECHSYM');
    });

    test('handling empty ticker entries map', async () => {
        const fixtures = {
            '../data/analysis/index.json': { tickers: [null, undefined] },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });

        const { getFinancialStatsText, getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const resFin = await getFinancialStatsText();
        const resTech = await getTechnicalStatsText();
        expect(resFin).toBe('No financial data available for holdings.');
        expect(resTech).toBe('No technical data available for holdings.');
    });

    test('resolveCurrency with empty string (line 33)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'TEST', path: '../data/analysis/TEST.json' }],
            },
            '../data/analysis/TEST.json': {
                symbol: 'TEST',
                market: { currency: '   ', price: 100 },
            },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toContain('FINANCIAL');
    });

    test('getFallbackValue loop condition with non-finite values (line 109)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'TEST', path: '../data/analysis/TEST.json' }],
            },
            '../data/analysis/TEST.json': {
                symbol: 'TEST',
                market: { currency: 'USD', price: 100 },
            },
            '../data/output/figures/pe_ratio.json': {
                forward_pe: { ticker_forward_pe: { TEST: ['a', 'b'] } },
            },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toContain('FINANCIAL');
    });

    test('symbol fallback to em dash (lines 136 and 214)', async () => {
        const fixtures = {
            '../data/analysis/index.json': { tickers: [{ path: '../data/analysis/TEST.json' }] },
            '../data/analysis/TEST.json': { market: { price: 100 } },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText, getTechnicalStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const resFin = await getFinancialStatsText();
        const resTech = await getTechnicalStatsText();
        expect(resFin).toContain('—');
        expect(resTech).toContain('—');
    });

    test('cache usage (lines 48, 63, 78)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'TEST', path: '../data/analysis/TEST.json' }],
            },
            '../data/analysis/TEST.json': {
                symbol: 'TEST',
                market: { currency: 'USD', price: 100 },
            },
            '../data/output/figures/pe_ratio.json': {
                forward_pe: { ticker_forward_pe: { TEST: 15.5 } },
            },
        };
        let fetchCount = 0;
        mockGlobalFetch((url) => {
            fetchCount++;
            const normalized = url.split('?')[0];
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');

        // First call populates caches
        await getFinancialStatsText();
        const fetchCountAfterFirstCall = fetchCount;

        // Second call should hit caches
        await getFinancialStatsText();

        // The caches are module level singletons so no new fetch should happen
        expect(fetchCount).toBe(fetchCountAfterFirstCall);
    });

    test('handles exception loading PE ratio data (line 87)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'TEST', path: '../data/analysis/TEST.json' }],
            },
            '../data/analysis/TEST.json': { symbol: 'TEST', market: { price: 100 } },
        };
        // Reset modules so peRatioCache is null initially
        jest.resetModules();
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            if (normalized === '../data/output/figures/pe_ratio.json') {
                return Promise.reject(new Error('Network error'));
            }
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toContain('FINANCIAL SNAPSHOT');
    });

    test('throws on details fetch failure (line 67)', async () => {
        const fixtures = {
            '../data/analysis/index.json': {
                tickers: [{ symbol: 'FAIL', path: '../data/analysis/FAIL.json' }],
            },
        };
        mockGlobalFetch((url) => {
            const normalized = url.split('?')[0];
            if (normalized === '../data/analysis/FAIL.json') {
                return Promise.resolve({ ok: false });
            }
            return Promise.resolve({ ok: true, json: async () => fixtures[normalized] || {} });
        });
        const { getFinancialStatsText } =
            await import('../../../../../js/transactions/terminal/stats/financial.js');
        const res = await getFinancialStatsText();
        expect(res).toBe('No financial data available for holdings.');
    });
});
