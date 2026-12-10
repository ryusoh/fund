import { getGeographySummaryText } from '../../../../../js/transactions/terminal/handlers/geographySummary.js';
import { logger } from '../../../../../js/utils/logger.js';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';

jest.mock('../../../../../js/utils/logger.js', () => ({
    logger: {
        warn: jest.fn(),
    },
}));

describe('geographySummary handler', () => {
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

    it('returns text when fetch is successful', async () => {
        fetchMock.mockResolvedValueOnce({
            ok: true,
            text: jest.fn().mockResolvedValue('Mocked Geography Summary'),
        });

        const result = await getGeographySummaryText();

        expect(global.fetch).toHaveBeenCalledWith('/data/output/figures/geography_summary.txt');
        expect(result).toBe('Mocked Geography Summary');
    });

    it('throws error and returns error message when fetch is not ok', async () => {
        fetchMock.mockResolvedValueOnce({
            ok: false,
            status: 404,
        });

        const result = await getGeographySummaryText();

        expect(global.fetch).toHaveBeenCalledWith('/data/output/figures/geography_summary.txt');
        expect(logger.warn).toHaveBeenCalledWith(
            'Geography summary processing failed:',
            expect.any(Error)
        );
        expect(result).toBe('Error: Unable to load geography summary. Run data generation first.');
    });

    it('throws error and returns error message when fetch throws an exception', async () => {
        const error = new Error('Network error');
        fetchMock.mockRejectedValueOnce(error);

        const result = await getGeographySummaryText();

        expect(logger.warn).toHaveBeenCalledWith('Geography summary processing failed:', error);
        expect(result).toBe('Error: Unable to load geography summary. Run data generation first.');
    });
});
