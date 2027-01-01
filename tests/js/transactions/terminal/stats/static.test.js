import fs from 'fs';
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
