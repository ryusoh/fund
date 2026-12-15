import {
    buildLookthroughRows,
    formatLookthroughSummaryText,
    getLookthroughSummaryText,
} from '../../../../../js/transactions/terminal/handlers/lookthroughSummary.js';
import { logger } from '../../../../../js/utils/logger.js';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';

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
