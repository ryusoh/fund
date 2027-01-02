import fs from 'fs';
import { nextSessionAfter } from '../../../../../js/transactions/sessionReturns.js';
import {
    getCagrText,
    getAnnualReturnText,
    getRatioText,
    buildCagrTextFromSeries,
    buildAnnualReturnTextFromSeries,
    buildRatioTextFromSeries,
} from '../../../../../js/transactions/terminal/stats/static.js';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';
import { logger } from '../../../../../js/utils/logger.js';
import { transactionState } from '../../../../../js/transactions/state.js';
import { displayWidth } from '../../../../../js/transactions/terminal/textWrap.js';

jest.mock('../../../../../js/utils/logger.js', () => ({
    logger: {
        warn: jest.fn(),
    },
}));

jest.mock('../../../../../js/transactions/dataLoader.js', () => ({
    ensurePerformanceSeries: jest.fn().mockResolvedValue({}),
    whenPerformanceRealtimeReady: jest.fn().mockResolvedValue(undefined),
}));

describe('static stats', () => {
    let originalFetch;

    beforeEach(() => {
        originalFetch = global.fetch;
        mockGlobalFetch();
        jest.clearAllMocks();
        transactionState.performanceSeries = {};
    });

    afterEach(() => {
        global.fetch = originalFetch;
    });

    describe('getCagrText', () => {
        it('returns text when fetch is successful', async () => {
            jest.mocked(global.fetch).mockResolvedValueOnce(
                /** @type {any} */ ({
                    ok: true,
                    text: jest.fn().mockResolvedValue('CAGR: 10%'),
                })
            );
            const result = await getCagrText();
            expect(global.fetch).toHaveBeenCalledWith('../data/output/cagr.txt');
            expect(result).toBe('CAGR: 10%');
        });

        it('returns error message when fetch is not ok', async () => {
            jest.mocked(global.fetch).mockResolvedValueOnce(/** @type {any} */ ({ ok: false }));
            const result = await getCagrText();
            expect(result).toBe('Error loading CAGR data.');
        });

        it('returns error message on exception', async () => {
            jest.mocked(global.fetch).mockRejectedValueOnce(new Error('Network error'));
            const result = await getCagrText();
            expect(logger.warn).toHaveBeenCalled();
            expect(result).toBe('Error loading CAGR data.');
        });
    });

    describe('getAnnualReturnText', () => {
        it('returns text when fetch is successful', async () => {
            jest.mocked(global.fetch).mockResolvedValueOnce(
                /** @type {any} */ ({
                    ok: true,
                    text: jest.fn().mockResolvedValue('Annual Return: 15%'),
                })
            );
            const result = await getAnnualReturnText();
            expect(global.fetch).toHaveBeenCalledWith('../data/output/annual_returns.txt');
            expect(result).toBe('Annual Return: 15%');
        });

        it('returns error message when fetch is not ok', async () => {
            jest.mocked(global.fetch).mockResolvedValueOnce(/** @type {any} */ ({ ok: false }));
            const result = await getAnnualReturnText();
            expect(result).toBe('Error loading annual returns.');
        });

        it('returns error message on exception', async () => {
            jest.mocked(global.fetch).mockRejectedValueOnce(new Error('Network error'));
            const result = await getAnnualReturnText();
            expect(logger.warn).toHaveBeenCalled();
            expect(result).toBe('Error loading annual returns.');
        });
    });

    describe('getRatioText', () => {
        it('returns text when fetch is successful', async () => {
            jest.mocked(global.fetch).mockResolvedValueOnce(
                /** @type {any} */ ({
                    ok: true,
                    text: jest.fn().mockResolvedValue('Sharpe: 1.5'),
                })
            );
            const result = await getRatioText();
            expect(global.fetch).toHaveBeenCalledWith('../data/output/ratios.txt');
            expect(result).toBe('Sharpe: 1.5');
        });

        it('returns error message when fetch is not ok', async () => {
            jest.mocked(global.fetch).mockResolvedValueOnce(/** @type {any} */ ({ ok: false }));
            const result = await getRatioText();
            expect(result).toBe('Error loading Sharpe and Sortino ratios.');
        });

        it('returns error message on exception', async () => {
            jest.mocked(global.fetch).mockRejectedValueOnce(new Error('Network error'));
            const result = await getRatioText();
            expect(logger.warn).toHaveBeenCalled();
            expect(result).toBe('Error loading Sharpe and Sortino ratios.');
        });
    });

    describe('live performanceSeries stats', () => {
        it('computes live CAGR text from performanceSeries without fetching cagr.txt', async () => {
            transactionState.performanceSeries = {
                '^LZ': [
                    { date: '2024-01-01', value: 1.0 },
                    { date: '2025-01-01', value: 1.21 },
                ],
                '^GSPC': [
                    { date: '2024-01-01', value: 1.0 },
                    { date: '2024-12-31', value: 1.1 },
                    { date: '2025-01-01', value: 1.1 },
                ],
            };

            const result = await getCagrText();
            expect(global.fetch).not.toHaveBeenCalled();
            expect(result).toContain('PERFORMANCE CAGR (2024-01-01 → 2025-01-01');
            expect(result).toContain('^LZ');
            expect(result).toContain('21.00%');
            expect(result).toContain('^GSPC');
            expect(result).toContain('10.00%');
            const cagrBox = result
                .split('\n')
                .filter((line) => line.startsWith('+') || line.startsWith('|'));
            expect(new Set(cagrBox.map(displayWidth)).size).toBe(1);
            expect(cagrBox[1]).toMatch(/^\| PERFORMANCE CAGR .* \|$/);
        });

        it('computes live annual returns across multiple years without fetching annual_returns.txt', async () => {
            transactionState.performanceSeries = {
                '^LZ': [
                    { date: '2024-06-01', value: 1.0 },
                    { date: '2024-12-31', value: 1.1 },
                    { date: '2025-06-30', value: 1.21 },
                ],
                '^GSPC': [
                    { date: '2024-06-01', value: 1.0 },
                    { date: '2024-12-31', value: 1.05 },
                    { date: '2025-06-30', value: 1.155 },
                ],
            };

            const result = await getAnnualReturnText();
            expect(global.fetch).not.toHaveBeenCalled();
            expect(result).toContain('ANNUAL RETURNS');
            expect(result).toContain('2024');
            expect(result).toContain('2025');
            expect(result).toContain('10.00%');
            expect(result).toContain('5.00%');
            const annualBox = result
                .split('\n')
                .filter((line) => line.startsWith('+') || line.startsWith('|'));
            expect(new Set(annualBox.map(displayWidth)).size).toBe(1);
        });

        it('computes live risk ratios from performanceSeries and rf_daily_rates.csv', async () => {
            transactionState.performanceSeries = {
                '^LZ': [
                    { date: '2026-12-01', value: 1.0 },
                    { date: '2026-12-02', value: 1.02 },
                    { date: '2026-12-03', value: 1.01 },
                    { date: '2026-12-04', value: 1.04 },
                    { date: '2026-12-07', value: 1.05 },
                ],
                '^GSPC': [
                    { date: '2026-12-01', value: 1.0 },
                    { date: '2026-12-02', value: 1.01 },
                    { date: '2026-12-03', value: 1.0 },
                    { date: '2026-12-04', value: 1.015 },
                    { date: '2026-12-07', value: 1.02 },
                ],
            };
            jest.mocked(global.fetch).mockResolvedValueOnce(
                /** @type {any} */ ({
                    ok: true,
                    text: jest
                        .fn()
                        .mockResolvedValue('date,rf_annual\n2026-12-01,0.04\n2026-12-07,0.042\n'),
                })
            );

            const result = await getRatioText();
            expect(global.fetch).toHaveBeenCalledWith('../data/rf_daily_rates.csv');
            expect(result).toContain('RISK RATIOS');
            expect(result).toContain('PSR(>0)');
            expect(result.replace(/\s+/g, ' ')).toContain(
                'historical ^IRX risk-free rate, prior 7 days or 4% fallback (avg 4.10%, latest 4.20%)'
            );
            expect(result).toContain('^LZ');
            expect(result).toContain('^GSPC');
        });

        it('requires a matching frozen NAV to display investable benchmark estimates', () => {
            const series = {
                '^LZ': [
                    { date: '2026-01-05', value: 1 },
                    { date: '2026-01-06', value: 1.02 },
                    { date: '2026-01-07', value: 1.01 },
                ],
            };
            const report = {
                status: 'ok',
                primary: 'SPY',
                end: '2026-01-07',
                endLevel: 1.01,
                portfolioAsOf: '2026-01-07',
                portfolioLevel: 1.01,
                notes: ['Matched interval includes zero'],
                relative: { '^LZ': { beta: 0.83, alpha: 0.123, info_ratio: 0.5 } },
            };
            const text = buildRatioTextFromSeries(series, null, 'SPY', report);
            expect(text).toContain('+12.30%');
            expect(text).toContain('Matched interval includes zero');
            const live = {
                '^LZ': [...series['^LZ'], { date: '2026-01-08', value: 99, provisional: true }],
            };
            expect(buildRatioTextFromSeries(live, null, 'SPY', report)).toEqual(text);
            expect(
                buildRatioTextFromSeries(live, null, 'SPY', {
                    ...report,
                    end: '2026-01-08',
                    endLevel: 99,
                })
            ).toContain('withheld');
            const stale = buildRatioTextFromSeries(series, null, 'SPY', {
                ...report,
                endLevel: 1.5,
            });
            expect(stale).not.toContain('+12.30%');
            expect(stale).toContain('withheld');
            const later = {
                '^LZ': [...series['^LZ'], { date: '2026-01-08', value: 1.02 }],
                SPY: series['^LZ'],
            };
            const staleTail = buildRatioTextFromSeries(later, null, 'SPY', report);
            expect(staleTail).not.toContain('+12.30%');
            expect(staleTail).toContain('withheld');
            const missing = buildRatioTextFromSeries(series, null, 'SPY', {
                ...report,
                relative: {},
            });
            expect(missing).not.toContain('+12.30%');
            expect(missing).toContain('N/A');
        });

        it('returns null from builders when series data is insufficient', () => {
            expect(
                buildCagrTextFromSeries({ '^LZ': [{ date: '2024-01-01', value: 1 }] })
            ).toBeNull();
            expect(buildAnnualReturnTextFromSeries({})).toBeNull();
            expect(
                buildRatioTextFromSeries({ '^LZ': [{ date: '2024-01-01', value: 1 }] })
            ).toBeNull();
        });
    });

    it('annualizes from each first close and leaves live quotes out of settled tables', () => {
        const history = {
            '^LZ': [
                { date: '2022-01-01', value: 1 },
                { date: '2023-01-01', value: 1.08 },
                { date: '2024-01-01', value: 1.1 },
            ],
            '^HSI': [
                { date: '2023-01-01', value: 1 },
                { date: '2023-04-01', value: 1.06 },
                { date: '2024-01-01', value: 1.21 },
            ],
        };
        const live = {
            '^LZ': [...history['^LZ'], { date: '2024-01-02', value: 99, provisional: true }],
            '^HSI': [
                ...history['^HSI'].slice(0, -1),
                { date: '2024-01-01', value: 9, settledValue: 1.21 },
            ],
        };
        expect(buildCagrTextFromSeries(live)).toContain('21.02%');
        expect(buildCagrTextFromSeries(live)).toContain('^HSI 2023-01-01');
        expect(buildCagrTextFromSeries(live)).toEqual(buildCagrTextFromSeries(history));
        expect(buildAnnualReturnTextFromSeries(live)).toEqual(
            buildAnnualReturnTextFromSeries(history)
        );
        expect(buildRatioTextFromSeries(live)).toEqual(buildRatioTextFromSeries(history));
    });

    it.each([3, 30, 265])('withholds zero-variance ratios over %i sessions', (count) => {
        const points = [{ date: '2025-01-02', value: 1 }];
        for (let i = 0; i < count; i++) {
            points.push({ date: nextSessionAfter(points[i].date), value: 1 });
        }
        const result = buildRatioTextFromSeries({ '^LZ': points, '^GSPC': points }, null, '^GSPC');
        const row = result.split('\n').find((line) => line.includes('^LZ'));
        expect(
            row
                .split('|')
                .slice(2, -1)
                .map((v) => v.trim())
        ).toEqual(['N/A', '-15.875', 'N/A', 'N/A', 'N/A', 'N/A']);
    });

    it('withholds ill-conditioned CAPM fits without losing the information ratio', () => {
        const prices = [{ date: '2025-01-02', value: 1 }];
        for (let i = 0; i < 30; i++) {
            const rate = i % 2 === 0 ? 0.0005 : 0.0005 + 3e-12;
            prices.push({
                date: nextSessionAfter(prices[i].date),
                value: prices[i].value * (1 + rate),
            });
        }
        const portfolio = prices.map(({ date }) => ({ date, value: 1 }));
        const table = buildRatioTextFromSeries(
            { '^LZ': portfolio, '^GSPC': prices },
            null,
            '^GSPC'
        );
        const row = table
            .split('\n')
            .find((line) => line.includes('^LZ'))
            .split('|');
        expect(row.slice(5, 7).map((v) => v.trim())).toEqual(['N/A', 'N/A']);
        expect(Number(row[7])).toBeLessThan(0);
    });

    it.each([
        ['2023-12-28', '2023-12-31', '2024-01-02'],
        ['2024-12-27', '2024-12-30', '2025-01-02'],
    ])('requires the last scheduled US session after %s', (first, last, next) => {
        const points = [
            { date: first, value: 1 },
            { date: last, value: 1 },
            { date: next, value: 1.2 },
        ];
        const table = buildAnnualReturnTextFromSeries({ '^GSPC': points, '^N225': points });
        expect(table.match(/N\/A/g)).toHaveLength(2);
        expect(table).toContain('20.00%');
    });

    it.each([true, false])('uses observed US year-end closes with carried=%s', (carried) => {
        const days = ['2024-12-27', '2024-12-30', '2024-12-31', '2025-01-02'];
        const points = days.map((date, i) => ({
            date,
            value: [1, 1.1, 1.1, 1.32][i],
            carried: carried && i === 2,
        }));
        const result = buildAnnualReturnTextFromSeries({ '^GSPC': points, '^N225': points });
        const rows = result.split('\n').filter((r) => r.includes('202'));
        expect(
            rows.map((r) =>
                r
                    .split('|')
                    .slice(1, -1)
                    .map((v) => v.trim())
            )
        ).toEqual([
            ['2024', carried ? 'N/A' : '10.00%', '10.00%'],
            ['2025', carried ? 'N/A' : '20.00%', '20.00%'],
        ]);
    });

    it('keeps a missing US close unavailable through weekend padding and recovers', () => {
        const days = ['2023-12-28', '2023-12-29', '2023-12-31', '2024-12-31', '2025-01-02'];
        const points = days.map((date, i) => ({
            date,
            value: [1, 1, 1, 1.2, 1.32][i],
            carried: i === 1,
        }));
        const result = buildAnnualReturnTextFromSeries({ '^IXIC': points });
        expect(result.match(/N\/A/g)).toHaveLength(2);
        expect(result).toContain('10.00%');
    });

    describe('parity with Python-generated output files', () => {
        const parseTableRows = (text) =>
            text
                .split('\n')
                .filter((line) => line.startsWith('| ') && !line.includes('Series'))
                .filter((line) => !line.includes('Year') && !line.includes('Period'))
                .filter((line) => !line.includes('Years'))
                .map((line) =>
                    line
                        .slice(1, -1)
                        .split('|')
                        .map((cell) => cell.trim().replace(/^-0\.00%$/, '+0.00%'))
                )
                .filter((cells) => cells.length > 1);

        const loadParityFixtures = () => {
            const seriesMap = JSON.parse(
                fs.readFileSync('data/output/performance_series.json', 'utf8')
            );
            const rfLines = fs
                .readFileSync('data/rf_daily_rates.csv', 'utf8')
                .trim()
                .split(/\r?\n/)
                .slice(1);
            const rfEntries = rfLines
                .map((line) => {
                    const [date, rate] = line.split(',');
                    return { date: date.trim(), rate: Number(rate) };
                })
                .filter((entry) => entry.date && Number.isFinite(entry.rate));
            return { seriesMap, rfEntries };
        };

        it('matches cagr.txt, annual_returns.txt, and ratios.txt row-for-row', () => {
            const { seriesMap, rfEntries } = loadParityFixtures();

            const cagrExpected = fs.readFileSync('data/output/cagr.txt', 'utf8');
            expect(parseTableRows(buildCagrTextFromSeries(seriesMap))).toEqual(
                parseTableRows(cagrExpected)
            );

            const returnsExpected = fs.readFileSync('data/output/annual_returns.txt', 'utf8');
            expect(parseTableRows(buildAnnualReturnTextFromSeries(seriesMap))).toEqual(
                parseTableRows(returnsExpected)
            );

            const ratiosExpected = fs.readFileSync('data/output/ratios.txt', 'utf8');
            const matched = JSON.parse(fs.readFileSync('data/output/capm.json', 'utf8'));
            expect(
                parseTableRows(buildRatioTextFromSeries(seriesMap, rfEntries, 'SPY', matched))
            ).toEqual(parseTableRows(ratiosExpected));
        });
    });
});

test('only observed US closes support CAGR, even with weekend padding', () => {
    const points = [
        { date: '2023-12-28', value: 1 },
        { date: '2023-12-29', value: 1.2, carried: true },
        { date: '2023-12-31', value: 1.2 },
    ];
    const portfolio = points.map(({ date }) => ({ date, value: 1 }));
    for (const n of [2, 3]) {
        const reports = { '^LZ': portfolio.slice(0, n), '^DJI': points.slice(0, n) };
        expect(buildCagrTextFromSeries(reports).match(/N\/A/g)).toHaveLength(2);
    }
    points[1].carried = false;
    expect(buildCagrTextFromSeries({ '^LZ': portfolio, '^DJI': points })).toContain('20.00%');
});

test('loss to zero counts once in wealth CAGR and annual returns', () => {
    const series = {
        '^LZ': [
            { date: '2023-12-29', value: 1 },
            { date: '2024-12-30', value: 1.2 },
            { date: '2024-12-31', value: 0 },
            { date: '2025-01-02', value: 0 },
        ],
    };
    expect(buildCagrTextFromSeries(series).match(/-100\.00%/g)).toHaveLength(2);
    const annual = buildAnnualReturnTextFromSeries(series);
    expect(annual).toContain('-100.00%');
    expect(annual).toContain('N/A');
});

test('zero prices and nonpositive opening wealth cannot establish CAGR', () => {
    const pair = (start, end) => [
        { date: '2026-01-05', value: start },
        { date: '2026-01-06', value: end },
    ];
    const text = buildCagrTextFromSeries({ '^LZ': pair(0, 1), '^GSPC': pair(1, 0) });
    expect(text.match(/N\/A/g)).toHaveLength(4);
    expect(text).not.toContain('-100.00%');
});
