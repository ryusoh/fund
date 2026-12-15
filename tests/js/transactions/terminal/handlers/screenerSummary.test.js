import {
    formatPublicScreenerText,
    getScreenerSummaryText,
} from '../../../../../js/transactions/terminal/handlers/screenerSummary.js';
import { logger } from '../../../../../js/utils/logger.js';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';

jest.mock('../../../../../js/utils/logger.js', () => ({
    logger: {
        warn: jest.fn(),
    },
}));

const SAMPLE_PAYLOAD = {
    schemaVersion: '1.0.0',
    generatedAt: '2026-12-08T13:15:00+00:00',
    candidateCount: 4,
    candidates: [
        {
            symbol: 'NVDA',
            name: 'NVIDIA Corporation',
            source: 'cur+mkt',
            themeBucket: 'ai_networking_silicon',
            trackingStatus: 'NEW',
            screenBucket: 'FAT_PITCH',
            ddTier: 'WARM',
            graphScore: 72.5,
            qualityScore: 97.3,
            valuationScore: 85.0,
            compositeScore: 91.8,
            disqualifiers: [],
            metrics: {
                forwardPE: 7.9,
                enterpriseToEbitda: 12.1,
                fcfYield: 0.032,
                operatingMargins: 0.62,
                revenueGrowth: 0.55,
                drawdownFrom52wHigh: -0.462,
            },
        },
        {
            symbol: 'AVGO',
            name: 'Broadcom Inc.',
            source: 'curated',
            themeBucket: 'ai_networking_silicon',
            trackingStatus: 'NEW',
            screenBucket: 'QUALITY_WATCH',
            qualityScore: 94.3,
            valuationScore: 58.6,
            compositeScore: 78.2,
            disqualifiers: [],
            metrics: {
                forwardPE: 16.0,
                fcfYield: 0.02,
                drawdownFrom52wHigh: -0.373,
            },
        },
        {
            symbol: 'KO',
            name: 'The Coca-Cola Company',
            source: 'market',
            themeBucket: 'market_screen',
            trackingStatus: 'NEW',
            screenBucket: 'PASS',
            qualityScore: 64.1,
            valuationScore: 26.1,
            compositeScore: 47.0,
            disqualifiers: [],
            metrics: {
                forwardPE: 27.3,
                fcfYield: 0.01,
                drawdownFrom52wHigh: -0.042,
            },
        },
        {
            symbol: 'COHR',
            name: 'Coherent Corp.',
            source: 'curated',
            themeBucket: 'ai_networking_silicon',
            trackingStatus: 'NEW',
            screenBucket: 'REJECT',
            qualityScore: 55.7,
            valuationScore: 49.8,
            compositeScore: 53.0,
            disqualifiers: ['NEG_OCF'],
            metrics: {
                forwardPE: 15.2,
                fcfYield: -0.034,
                drawdownFrom52wHigh: -0.457,
            },
        },
    ],
};

describe('screenerSummary handler', () => {
    let originalFetch;
    let fetchMock;

    beforeEach(() => {
        originalFetch = global.fetch;
        fetchMock = mockGlobalFetch();
        jest.clearAllMocks();
    });

    afterEach(() => {
        global.fetch = originalFetch;
    });

    it('defaults to FAT_PITCH and QUALITY_WATCH with hidden PASS/REJECT counts', () => {
        const text = formatPublicScreenerText(SAMPLE_PAYLOAD);
        expect(text).toContain('NVDA');
        expect(text).toContain('AVGO');
        expect(text).not.toContain('\nKO ');
        expect(text).not.toContain('\nCOHR ');
        expect(text).toContain('Hidden: 1 PASS, 1 REJECT');
    });

    it('supports all, bucket filters, ticker lookup, and empty states', () => {
        expect(formatPublicScreenerText(SAMPLE_PAYLOAD, 'all')).toContain('KO');
        expect(formatPublicScreenerText(SAMPLE_PAYLOAD, 'fat')).toContain('FAT_PITCH');
        expect(formatPublicScreenerText(SAMPLE_PAYLOAD, 'watch')).toContain('AVGO');
        expect(formatPublicScreenerText(SAMPLE_PAYLOAD, 'pass')).toContain('KO');
        expect(formatPublicScreenerText(SAMPLE_PAYLOAD, 'reject')).toContain('NEG_OCF');

        const detail = formatPublicScreenerText(SAMPLE_PAYLOAD, 'nvda');
        expect(detail).toContain('Munger Screen — NVDA (NVIDIA Corporation)');
        expect(detail).toContain('Competence: DD WARM  |  Graph 72.5');
        expect(detail).toContain('Op Margin 62.0%');
        expect(detail).toContain('Rev Growth +55.0%');

        expect(formatPublicScreenerText(SAMPLE_PAYLOAD, 'zzzz')).toContain(
            'No screener entry found for ZZZZ'
        );
        expect(formatPublicScreenerText({ candidates: [] })).toContain('no candidates available');
    });

    it('fetches public screener JSON and handles errors gracefully', async () => {
        fetchMock.mockResolvedValueOnce({
            ok: true,
            json: jest.fn().mockResolvedValue(SAMPLE_PAYLOAD),
        });
        const text = await getScreenerSummaryText(['fat']);
        expect(global.fetch).toHaveBeenCalledWith('../data/analysis/screener_public.json', {
            cache: 'no-cache',
        });
        expect(text).toContain('NVDA');
        expect(text).not.toContain('AVGO');

        fetchMock.mockResolvedValueOnce({ ok: false, status: 404 });
        const httpErr = await getScreenerSummaryText();
        expect(logger.warn).toHaveBeenCalled();
        expect(httpErr).toContain('Error: Unable to load screener data.');

        fetchMock.mockRejectedValueOnce(new Error('offline'));
        const netErr = await getScreenerSummaryText();
        expect(netErr).toContain('Error: Unable to load screener data.');
    });
});
