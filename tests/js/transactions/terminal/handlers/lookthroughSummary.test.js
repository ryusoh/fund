import {
    buildLookthroughRows,
    formatLookthroughSummaryText,
    getLookthroughSummaryText,
} from '../../../../../js/transactions/terminal/handlers/lookthroughSummary.js';
import { logger } from '../../../../../js/utils/logger.js';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';
import { displayWidth } from '../../../../../js/transactions/terminal/textWrap.js';

jest.mock('../../../../../js/utils/logger.js', () => ({
    logger: {
        warn: jest.fn(),
    },
}));

const SAMPLE_HOLDINGS = {
    NVDA: { shares: '100.0' },
    VT: { shares: '200.0' },
};

const SAMPLE_CONFIGS = {
    NVDA: {
        market: {
            price: 150,
            marketCap: 3000000000000,
            eps: 3.0,
            forwardEps: 4.5,
            ebitda: 90000000000,
            fcfPerShare: 2.5,
        },
        model: { preferences: { overrides: {} } },
    },
    VT: {
        market: {
            price: 120,
            marketCap: null,
            eps: 6.0,
            forwardEps: null,
            ebitda: null,
            fcfPerShare: null,
        },
        model: { preferences: { overrides: {} } },
    },
};

describe('lookthroughSummary', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('computes look-through rows and ownership fractions sorted by MV', () => {
        const rows = buildLookthroughRows(SAMPLE_HOLDINGS, SAMPLE_CONFIGS);
        expect(rows.map((r) => r.symbol)).toEqual(['VT', 'NVDA']);

        const nvda = rows[1];
        expect(nvda.mv).toBeCloseTo(15000, 4);
        expect(nvda.ltmEarnings).toBeCloseTo(300, 4);
        expect(nvda.fwdEarnings).toBeCloseTo(450, 4);
        expect(nvda.ebitda).toBeCloseTo(450, 4);
        expect(nvda.fcf).toBeCloseTo(250, 4);

        const vt = rows[0];
        expect(vt.mv).toBeCloseTo(24000, 4);
        expect(vt.ownershipFrac).toBeNull();
        expect(vt.ltmEarnings).toBeCloseTo(1200, 4);
        expect(vt.fcf).toBeNull();
    });

    it('formats table with coverage and missing-metric footnotes', () => {
        const text = formatLookthroughSummaryText(SAMPLE_HOLDINGS, SAMPLE_CONFIGS);
        expect(text).toContain('LOOK-THROUGH HOLDING COMPANY (USD)');
        expect(text).toContain('NVDA');
        expect(text).toContain('VT');
        expect(text).toContain('TOTAL');
        expect(text).toContain('Coverage: LTM Earn 100%');
        expect(text).toContain('Missing FCF: VT');
        expect(text).toContain('Missing EBITDA: VT');
        const boxLines = text
            .split('\n')
            .filter((line) => line.startsWith('+') || line.startsWith('|'));
        expect(new Set(boxLines.map(displayWidth)).size).toBe(1);
        expect(boxLines[1]).toMatch(/^\| LOOK-THROUGH HOLDING COMPANY \(USD\) .* \|$/);
    });

    it('fetches holdings_details and analysis configs via getLookthroughSummaryText', async () => {
        mockGlobalFetch(async (url) => {
            if (url.includes('holdings_details.json')) {
                return { ok: true, json: async () => SAMPLE_HOLDINGS };
            }
            if (url.includes('analysis/index.json')) {
                return {
                    ok: true,
                    json: async () => ({
                        tickers: [
                            { symbol: 'NVDA', path: '../data/analysis/NVDA.json' },
                            { symbol: 'VT', path: '../data/analysis/VT.json' },
                        ],
                    }),
                };
            }
            if (url.includes('NVDA.json')) {
                return { ok: true, json: async () => SAMPLE_CONFIGS.NVDA };
            }
            if (url.includes('VT.json')) {
                return { ok: true, json: async () => SAMPLE_CONFIGS.VT };
            }
            return { ok: false, status: 404 };
        });

        const text = await getLookthroughSummaryText();
        expect(text).toContain('LOOK-THROUGH HOLDING COMPANY (USD)');
        expect(text).toContain('NVDA');
        expect(text).toContain('VT');
    });

    it('handles fetch errors gracefully', async () => {
        mockGlobalFetch(() => {
            throw new Error('network down');
        });
        const text = await getLookthroughSummaryText();
        expect(text).toContain('Error: Unable to load look-through holding-company data.');
        expect(logger.warn).toHaveBeenCalled();
    });
});

describe('reported look-through', () => {
    const report = {
        currency: 'USD',
        periodStart: '2025-10-01',
        periodEnd: '2026-09-30',
        filed: '2026-10-31',
        dilutedShares: 1000,
        revenue: 10000,
        operatingIncome: -50,
        netIncome: 0,
        operatingCashFlow: null,
        freeCashFlow: 1200,
    };
    const market = { ...SAMPLE_CONFIGS.NVDA.market, currency: 'USD', lookthrough: report };
    it('uses reported diluted ownership independently of the market cap estimate', () => {
        const configs = { NVDA: { market }, VT: { market } };
        const rows = buildLookthroughRows(SAMPLE_HOLDINGS, configs);
        expect(rows.find((r) => r.symbol === 'NVDA').reported).toMatchObject({
            fraction: 0.1,
            revenue: 1000,
            operatingIncome: -5,
            netIncome: 0,
            operatingCashFlow: null,
            freeCashFlow: 120,
        });
        const output = formatLookthroughSummaryText(SAMPLE_HOLDINGS, configs);
        for (const expected of [
            '-$5',
            '$0',
            '1/2',
            '0/2',
            'No eligible XBRL report: VT',
            'pre-IPO',
            '2026-09-30',
        ]) {
            expect(output).toContain(expected);
        }
    });
    it('excludes unknown, invalid and non-USD ownership without imputing zero', () => {
        for (const lookthrough of [
            null,
            { ...report, dilutedShares: 0 },
            { ...report, currency: 'EUR' },
        ]) {
            const rows = buildLookthroughRows(
                { TEST: { shares: 10 } },
                { TEST: { market: { ...market, lookthrough } } }
            );
            expect(rows[0].reported.fraction).toBeNull();
            expect(rows[0].reported.netIncome).toBeNull();
        }
        const text = formatLookthroughSummaryText(
            { X: { shares: 3, assetType: 'PRE-IPO' }, Y: { shares: 50 }, Z: { shares: 8 } },
            { X: { market }, Y: { market: { ...market, currency: 'EUR' } } }
        );
        expect(text).toContain('unavailable for all holdings');
        expect(text).toContain('X, Y, Z');
    });
});

it('keeps non-USD overrides and unpriced amounts out of covered USD yields', () => {
    const configs = {
        USD: { market: { currency: 'USD', price: 100, eps: 5, fcfPerShare: 3 } },
        EUR: {
            market: { currency: 'EUR', price: 20 },
            model: { preferences: { overrides: { eps: 2 } } },
        },
        UNPRICED: { market: { currency: 'USD', eps: 10, fcfPerShare: 3 } },
    };
    const holdings = { USD: { shares: 1 }, EUR: { shares: 10 }, UNPRICED: { shares: 1 } };
    const parsed = buildLookthroughRows(holdings, configs);
    expect(parsed.find((row) => row.symbol === 'EUR').ltmEarnings).toBeNull();
    expect(formatLookthroughSummaryText(holdings, configs)).toContain('Earnings 5.00% | FCF 3.00%');
});
