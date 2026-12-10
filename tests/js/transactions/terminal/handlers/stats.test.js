import { handleStatsCommand } from '../../../../../js/transactions/terminal/handlers/stats.js';
import {
    transactionState,
    isTransactionDataReady,
    whenTransactionDataReady,
} from '../../../../../js/transactions/state.js';
import * as terminalStats from '../../../../../js/transactions/terminalStats.js';
import { getGeographySummaryText } from '../../../../../js/transactions/terminal/handlers/geographySummary.js';
import { getScreenerSummaryText } from '../../../../../js/transactions/terminal/handlers/screenerSummary.js';

jest.mock('../../../../../js/transactions/state.js', () => ({
    transactionState: {
        selectedCurrency: 'USD',
    },
    isTransactionDataReady: jest.fn(() => true),
    whenTransactionDataReady: jest.fn(() => Promise.resolve()),
}));

jest.mock('../../../../../js/transactions/terminalStats.js', () => ({
    getStatsText: jest.fn(),
    getHoldingsText: jest.fn(),
    getHoldingsDebugText: jest.fn(),
    getFinancialStatsText: jest.fn(),
    getTechnicalStatsText: jest.fn(),
    getCagrText: jest.fn(),
    getAnnualReturnText: jest.fn(),
    getRatioText: jest.fn(),
    getDurationStatsText: jest.fn(),
    getLifespanStatsText: jest.fn(),
    getConcentrationText: jest.fn(),
}));

jest.mock('../../../../../js/transactions/terminal/handlers/geographySummary.js', () => ({
    getGeographySummaryText: jest.fn(),
}));

jest.mock('../../../../../js/transactions/terminal/handlers/screenerSummary.js', () => ({
    getScreenerSummaryText: jest.fn(),
}));

jest.mock('../../../../../js/transactions/terminal/constants.js', () => ({
    STATS_SUBCOMMANDS: [
        'transactions',
        'holdings',
        'financial',
        'technical',
        'cagr',
        'return',
        'ratio',
        'duration',
        'lifespan',
        'concentration',
        'geography',
        'screen',
    ],
}));

describe('handleStatsCommand', () => {
    let appendMessage;

    beforeEach(() => {
        appendMessage = jest.fn();
        jest.clearAllMocks();
        jest.mocked(isTransactionDataReady).mockReturnValue(true);
        jest.mocked(whenTransactionDataReady).mockResolvedValue(undefined);
    });

    it('displays help when no arguments are provided', async () => {
        await handleStatsCommand([], { appendMessage });

        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('Stats commands:\n'));
        expect(terminalStats.getStatsText).not.toHaveBeenCalled();
    });

    it('handles "transactions" subcommand', async () => {
        jest.mocked(terminalStats.getStatsText).mockResolvedValue('Mocked Transactions Stats');
        await handleStatsCommand(['transactions'], { appendMessage });

        expect(terminalStats.getStatsText).toHaveBeenCalledWith('USD');
        expect(appendMessage).toHaveBeenCalledWith('Mocked Transactions Stats');
    });

    it('handles "transactions" subcommand with fallback currency', async () => {
        transactionState.selectedCurrency = null;
        jest.mocked(terminalStats.getStatsText).mockResolvedValue('Mocked Transactions Stats');
        await handleStatsCommand(['transactions'], { appendMessage });

        expect(terminalStats.getStatsText).toHaveBeenCalledWith('USD');
        expect(appendMessage).toHaveBeenCalledWith('Mocked Transactions Stats');
        transactionState.selectedCurrency = 'USD';
    });

    it('handles "holdings" subcommand', async () => {
        jest.mocked(terminalStats.getHoldingsText).mockResolvedValue('Mocked Holdings Stats');
        await handleStatsCommand(['holdings'], { appendMessage });

        expect(terminalStats.getHoldingsText).toHaveBeenCalledWith('USD');
        expect(appendMessage).toHaveBeenCalledWith('Mocked Holdings Stats');
    });

    it('handles "holdings" subcommand with fallback currency', async () => {
        transactionState.selectedCurrency = undefined;
        jest.mocked(terminalStats.getHoldingsText).mockResolvedValue('Mocked Holdings Stats');
        await handleStatsCommand(['holdings'], { appendMessage });

        expect(terminalStats.getHoldingsText).toHaveBeenCalledWith('USD');
        expect(appendMessage).toHaveBeenCalledWith('Mocked Holdings Stats');
        transactionState.selectedCurrency = 'USD';
    });

    it('handles "holdings-debug" subcommand', async () => {
        jest.mocked(terminalStats.getHoldingsDebugText).mockResolvedValue('Mocked Debug Holdings');
        await handleStatsCommand(['holdings-debug'], { appendMessage });

        expect(terminalStats.getHoldingsDebugText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Debug Holdings');
    });

    it('handles "financial" subcommand', async () => {
        jest.mocked(terminalStats.getFinancialStatsText).mockResolvedValue(
            'Mocked Financial Stats'
        );
        await handleStatsCommand(['financial'], { appendMessage });

        expect(terminalStats.getFinancialStatsText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Financial Stats');
    });

    it('handles "technical" subcommand', async () => {
        jest.mocked(terminalStats.getTechnicalStatsText).mockResolvedValue(
            'Mocked Technical Stats'
        );
        await handleStatsCommand(['technical'], { appendMessage });

        expect(terminalStats.getTechnicalStatsText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Technical Stats');
    });

    it('handles "cagr" subcommand', async () => {
        jest.mocked(terminalStats.getCagrText).mockResolvedValue('Mocked CAGR Stats');
        await handleStatsCommand(['cagr'], { appendMessage });

        expect(terminalStats.getCagrText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked CAGR Stats');
    });

    it('handles "return" subcommand', async () => {
        jest.mocked(terminalStats.getAnnualReturnText).mockResolvedValue('Mocked Return Stats');
        await handleStatsCommand(['return'], { appendMessage });

        expect(terminalStats.getAnnualReturnText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Return Stats');
    });

    it('handles "ratio" subcommand', async () => {
        jest.mocked(terminalStats.getRatioText).mockResolvedValue('Mocked Ratio Stats');
        await handleStatsCommand(['ratio'], { appendMessage });

        expect(terminalStats.getRatioText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Ratio Stats');
    });

    it('handles "duration" subcommand', async () => {
        jest.mocked(terminalStats.getDurationStatsText).mockResolvedValue('Mocked Duration Stats');
        await handleStatsCommand(['duration'], { appendMessage });

        expect(terminalStats.getDurationStatsText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Duration Stats');
    });

    it('handles "lifespan" subcommand', async () => {
        jest.mocked(terminalStats.getLifespanStatsText).mockResolvedValue('Mocked Lifespan Stats');
        await handleStatsCommand(['lifespan'], { appendMessage });

        expect(terminalStats.getLifespanStatsText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Lifespan Stats');
    });

    it('handles "concentration" subcommand', async () => {
        jest.mocked(terminalStats.getConcentrationText).mockResolvedValue(
            'Mocked Concentration Stats'
        );
        await handleStatsCommand(['concentration'], { appendMessage });

        expect(terminalStats.getConcentrationText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Concentration Stats');
    });

    it('handles "geography" subcommand', async () => {
        jest.mocked(getGeographySummaryText).mockResolvedValue('Mocked Geography Stats');
        await handleStatsCommand(['geography'], { appendMessage });

        expect(getGeographySummaryText).toHaveBeenCalled();
        expect(appendMessage).toHaveBeenCalledWith('Mocked Geography Stats');
    });

    it('handles "screen" subcommand and forwards optional filter arguments', async () => {
        jest.mocked(getScreenerSummaryText).mockResolvedValue('Mocked Screener Summary');
        await handleStatsCommand(['screen', 'fat'], { appendMessage });

        expect(getScreenerSummaryText).toHaveBeenCalledWith(['fat']);
        expect(appendMessage).toHaveBeenCalledWith('Mocked Screener Summary');
    });

    it('handles unknown subcommands', async () => {
        await handleStatsCommand(['unknown_command'], { appendMessage });

        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining('Unknown stats subcommand: unknown_command\nAvailable: ')
        );
    });

    it('does not append message if result is empty', async () => {
        jest.mocked(terminalStats.getStatsText).mockResolvedValue('');
        await handleStatsCommand(['transactions'], { appendMessage });

        expect(appendMessage).not.toHaveBeenCalled();
    });

    it('waits for a pending initial data load before computing stats', async () => {
        // Simulate the page before loadTransactions() has resolved
        jest.mocked(isTransactionDataReady).mockReturnValue(false);
        /** @type {any} */
        let finishLoad;
        jest.mocked(whenTransactionDataReady).mockReturnValue(
            new Promise((resolve) => {
                finishLoad = resolve;
            })
        );
        jest.mocked(terminalStats.getStatsText).mockResolvedValue('Mocked Transactions Stats');

        const pending = handleStatsCommand(['transactions'], { appendMessage });
        await Promise.resolve();

        // While the load is pending: feedback, but no stats built from empty state
        expect(appendMessage).toHaveBeenCalledWith('Loading portfolio data...');
        expect(terminalStats.getStatsText).not.toHaveBeenCalled();

        finishLoad();
        await pending;

        expect(terminalStats.getStatsText).toHaveBeenCalledWith('USD');
        expect(appendMessage).toHaveBeenLastCalledWith('Mocked Transactions Stats');
    });

    it('prints no loading notice when data is already loaded', async () => {
        jest.mocked(terminalStats.getStatsText).mockResolvedValue('Mocked Transactions Stats');
        await handleStatsCommand(['transactions'], { appendMessage });

        expect(appendMessage).not.toHaveBeenCalledWith('Loading portfolio data...');
        expect(appendMessage).toHaveBeenCalledWith('Mocked Transactions Stats');
    });

    it('does not wait for data when showing help', async () => {
        jest.mocked(isTransactionDataReady).mockReturnValue(false);
        jest.mocked(whenTransactionDataReady).mockReturnValue(new Promise(() => {}));

        await handleStatsCommand([], { appendMessage });

        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('Stats commands:\n'));
        expect(whenTransactionDataReady).not.toHaveBeenCalled();
    });
});
