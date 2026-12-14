jest.mock('../../../../../js/pages/analysis/lab.js', () => ({
    initAnalysisPane: jest.fn(async () => {}),
    showDecisionBoard: jest.fn(() => ({
        rows: [
            { symbol: 'CBRS', decision: { verdictDisplay: 'AVOID · THESIS BROKEN' } },
            { symbol: 'GOOG', decision: { verdictDisplay: 'ADD (+5.3% to cap)' } },
        ],
        totalCurrentWeight: 1.0,
        totalRecommendedWeight: 0.689,
        residualTargetCash: 0.311,
    })),
    showTickerDecision: jest.fn(),
    getTickerDecisionSnapshot: jest.fn(),
    getAnalysisSymbols: jest.fn(() => ['AEHR', 'ANET', 'CBRS', 'GOOG', 'PDD', 'VT']),
    getValuationSymbols: jest.fn(() => ['ANET', 'GOOG', 'PDD', 'VT', 'AEHR']),
    getActiveAnalysisConfig: jest.fn(() => null),
    getActiveAnalysisHorizonMode: jest.fn(() => '2y'),
}));

const labModule = require('../../../../../js/pages/analysis/lab.js');

const HANDLER_PATH = '../../../../../js/transactions/terminal/handlers/analysis.js';
const PLOT_HANDLER_PATH = '../../../../../js/transactions/terminal/handlers/plot.js';
const TRANSACTION_HANDLER_PATH = '../../../../../js/transactions/terminal/handlers/transaction.js';
const UI_PATH = '../../../../../js/transactions/ui.js';
const AUTOCOMPLETE_PATH = '../../../../../js/transactions/terminal/autocomplete.js';

function paneHtml() {
    return (
        '<div class="table-responsive-container"><table><tbody id="transactionBody"></tbody></table></div>' +
        '<section id="runningAmountSection"></section>' +
        '<section id="analysisSection" class="chart-card analysis-pane is-hidden">' +
        '<h2 id="analysisTitle" class="sr-only">Analysis Lab</h2>' +
        '</section>'
    );
}

describe('handleAnalysisCommand (via plot valuation / p val)', () => {
    let handleAnalysisCommand;
    let handleActiveValuationShortcut;
    let prewarmAnalysis;
    let openTickerValuation;
    let handlePlotCommand;
    let handleTransactionCommand;
    let createUiController;
    let getAnalysisAutocompleteSymbols;
    let appendMessage;

    beforeEach(() => {
        jest.isolateModules(() => {
            ({
                handleAnalysisCommand,
                handleActiveValuationShortcut,
                prewarmAnalysis,
                openTickerValuation,
            } = require(HANDLER_PATH));
            ({ handlePlotCommand } = require(PLOT_HANDLER_PATH));
            ({ handleTransactionCommand } = require(TRANSACTION_HANDLER_PATH));
            ({ createUiController } = require(UI_PATH));
            ({ getAnalysisAutocompleteSymbols } = require(AUTOCOMPLETE_PATH));
        });
        document.body.innerHTML = paneHtml();
        appendMessage = jest.fn();
        jest.clearAllMocks();
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue(null);
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('2y');
    });

    it('opens the Decision Board via plot valuation, hides other panes, and seeds ticker autocomplete', async () => {
        await handlePlotCommand(['valuation'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(
            document.querySelector('.table-responsive-container').classList.contains('is-hidden')
        ).toBe(true);
        expect(
            document.getElementById('runningAmountSection').classList.contains('is-hidden')
        ).toBe(true);
        expect(labModule.initAnalysisPane).toHaveBeenCalledWith(section);
        expect(labModule.showDecisionBoard).toHaveBeenCalledTimes(1);
        expect(getAnalysisAutocompleteSymbols()).toEqual([
            'AEHR',
            'ANET',
            'CBRS',
            'GOOG',
            'PDD',
            'VT',
        ]);
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('PORT Decision Board'));
        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining('Residual Target Cash 31.1%')
        );
        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining(
                'Usage: plot valuation | plot valuation <TICKER> [all] (alias: p val)'
            )
        );
    });

    it('toggles the board closed when invoked again on the board, and switches back from ticker to board', async () => {
        await handlePlotCommand(['val'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(false);

        // Repeat on board -> toggles hidden
        await handlePlotCommand(['valuation'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(appendMessage).toHaveBeenLastCalledWith('Hidden valuation board.');

        // Re-open on ticker, then `p val` returns to board instead of closing
        jest.mocked(labModule.showTickerDecision).mockReturnValue({
            text: 'GOOG: ADD · Mean 13.7%',
        });
        await handlePlotCommand(['val', 'goog'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });

        await handlePlotCommand(['val'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showDecisionBoard).toHaveBeenCalledTimes(2);
    });

    it('initializes the pane only once across invocations', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue({
            text: 'GOOG: ADD · Mean 13.7%',
        });
        await handleAnalysisCommand([], { appendMessage });
        await handleAnalysisCommand(['goog'], { appendMessage });
        expect(labModule.initAnalysisPane).toHaveBeenCalledTimes(1);
    });

    it('opens a single ticker in 2y/all modes and toggles closed on repeat with identical ticker+horizon', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue({
            text: 'GOOG: ADD (+5.3% to cap) · Mean 13.7% · Fair > $306.2 (+11.4%)',
        });

        await handlePlotCommand(['val', 'goog'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('GOOG', { horizonMode: '2y' });
        expect(appendMessage).toHaveBeenCalledWith(
            'GOOG: ADD (+5.3% to cap) · Mean 13.7% · Fair > $306.2 (+11.4%)'
        );

        // Switching to `all` updates horizon instead of hiding
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('2y');
        await handlePlotCommand(['valuation', 'goog', 'ALL'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('GOOG', { horizonMode: 'full' });

        // Repeating the same ticker + horizon toggles hidden
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('full');
        await handlePlotCommand(['val', 'goog', 'all'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(appendMessage).toHaveBeenLastCalledWith('Hidden GOOG valuation chart.');
    });

    it('rejects unknown symbols (including retired close) and invalid horizon flags', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue(null);
        await handlePlotCommand(['valuation', 'close'], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining('Unknown valuation symbol: close')
        );
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('Available symbols'));

        await handlePlotCommand(['val', 'goog', 'kelly'], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining('Unknown valuation option: kelly')
        );
    });

    it('handles missing #analysisSection cleanly', async () => {
        document.body.innerHTML = '';
        await handleAnalysisCommand([], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith('Valuation pane is not available on this page.');
    });

    it('supports contextual ticker and all shortcuts while the valuation pane is open', async () => {
        // Hidden pane -> shortcuts do not intercept
        expect(await handleActiveValuationShortcut('anet', [], { appendMessage })).toBe(false);
        expect(await handleActiveValuationShortcut('all', [], { appendMessage })).toBe(false);

        // Open board via plot valuation
        await handlePlotCommand(['valuation'], { appendMessage });

        // `all` on the board does not intercept (only applies on a ticker chart)
        expect(await handleActiveValuationShortcut('all', [], { appendMessage })).toBe(false);

        // Typing `anet` switches to ANET valuation chart
        jest.mocked(labModule.showTickerDecision).mockReturnValue({
            text: 'ANET: TRIM (-25.3%) · Mean 11.5% · Buy < $174.0 (-2.2%)',
        });
        expect(await handleActiveValuationShortcut('anet', [], { appendMessage })).toBe(true);
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('ANET', { horizonMode: '2y' });

        // Typing `all` on ANET valuation chart expands horizon to full
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'ANET' });
        expect(await handleActiveValuationShortcut('all', [], { appendMessage })).toBe(true);
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('ANET', { horizonMode: 'full' });

        // Unknown word while open falls through
        expect(await handleActiveValuationShortcut('zzzz', [], { appendMessage })).toBe(false);
    });

    it('verifies real export contract on @pages/analysis/lab.js', () => {
        const realLab = jest.requireActual('@pages/analysis/lab.js');
        expect(typeof realLab.initAnalysisPane).toBe('function');
        expect(typeof realLab.showDecisionBoard).toBe('function');
        expect(typeof realLab.showTickerDecision).toBe('function');
        expect(typeof realLab.getTickerDecisionSnapshot).toBe('function');
        expect(typeof realLab.getAnalysisSymbols).toBe('function');
        expect(typeof realLab.getActiveAnalysisConfig).toBe('function');
        expect(typeof realLab.getActiveAnalysisHorizonMode).toBe('function');
        expect(realLab.showAnalysisSection).toBeUndefined();
        expect(realLab.setActiveAnalysisSymbol).toBeUndefined();
        expect(realLab.buildAnalysisSnapshot).toBeUndefined();
    });

    it('hides #analysisSection when switching to transaction table after plot valuation', async () => {
        const uiController = createUiController({
            chartManager: { update: jest.fn(), redraw: jest.fn() },
        });
        const txContext = {
            toggleTable: uiController.toggleTable,
            filterAndSort: jest.fn(),
            chartManager: { update: jest.fn() },
            appendMessage,
        };

        await handlePlotCommand(['valuation'], { appendMessage });
        const analysisSection = document.getElementById('analysisSection');
        const plotSection = document.getElementById('runningAmountSection');
        const tableContainer = document.querySelector('.table-responsive-container');
        expect(analysisSection.classList.contains('is-hidden')).toBe(false);
        expect(tableContainer.classList.contains('is-hidden')).toBe(true);

        await handleTransactionCommand([], txContext);
        expect(analysisSection.classList.contains('is-hidden')).toBe(true);
        expect(plotSection.classList.contains('is-hidden')).toBe(true);
        expect(tableContainer.classList.contains('is-hidden')).toBe(false);

        jest.mocked(labModule.showTickerDecision).mockReturnValue({
            text: 'GOOG: ADD · Mean 13.7%',
        });
        await handlePlotCommand(['valuation', 'goog'], { appendMessage });
        expect(analysisSection.classList.contains('is-hidden')).toBe(false);
        expect(tableContainer.classList.contains('is-hidden')).toBe(true);

        await handleTransactionCommand([], txContext);
        expect(analysisSection.classList.contains('is-hidden')).toBe(true);
        expect(plotSection.classList.contains('is-hidden')).toBe(true);
        expect(tableContainer.classList.contains('is-hidden')).toBe(false);
    });

    it('prewarms the valuation lab for the mobile carousel without revealing the pane', async () => {
        const section = document.getElementById('analysisSection');

        const symbols = await prewarmAnalysis();

        expect(symbols).toEqual(['ANET', 'GOOG', 'PDD', 'VT', 'AEHR']);
        expect(labModule.initAnalysisPane).toHaveBeenCalledWith(section);
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(appendMessage).not.toHaveBeenCalled();
        // Autocomplete keeps the analysis index order; the carousel reorders.
        expect(getAnalysisAutocompleteSymbols()).toEqual([
            'AEHR',
            'ANET',
            'CBRS',
            'GOOG',
            'PDD',
            'VT',
        ]);
    });

    it('opens a per-ticker valuation chart for the mobile carousel without terminal output', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValueOnce({
            symbol: 'GOOG',
            text: 'GOOG: HOLD',
        });

        const snapshot = await openTickerValuation('GOOG');

        expect(snapshot).toEqual({ symbol: 'GOOG', text: 'GOOG: HOLD' });
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('GOOG', { horizonMode: '2y' });
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            false
        );
        expect(
            document.getElementById('runningAmountSection').classList.contains('is-hidden')
        ).toBe(true);
        expect(appendMessage).not.toHaveBeenCalled();
    });

    it('treats Gate 1 (thesis broken) tickers like a stats command without opening the pane', async () => {
        jest.mocked(labModule.getTickerDecisionSnapshot).mockReturnValueOnce({
            symbol: 'CBRS',
            gate1Broken: true,
            text: 'CBRS: AVOID · THESIS BROKEN · Mean n/a · n/a\nGate 1 THESIS BROKEN (thesis-intact p 15%)',
        });

        await handlePlotCommand(['val', 'cbrs'], { appendMessage });

        expect(labModule.initAnalysisPane).toHaveBeenCalledTimes(1);
        expect(labModule.getTickerDecisionSnapshot).toHaveBeenCalledWith('CBRS');
        expect(labModule.showTickerDecision).not.toHaveBeenCalled();
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            true
        );
        expect(
            document.querySelector('.table-responsive-container').classList.contains('is-hidden')
        ).toBe(false);
        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining('CBRS: AVOID · THESIS BROKEN')
        );

        // With the Decision Board open, `cbrs` shortcut prints summary without disturbing the board
        await handlePlotCommand(['val'], { appendMessage });
        jest.mocked(labModule.getTickerDecisionSnapshot).mockReturnValueOnce({
            symbol: 'CBRS',
            gate1Broken: true,
            text: 'CBRS: AVOID · THESIS BROKEN · Mean n/a · n/a\nGate 1 THESIS BROKEN (thesis-intact p 15%)',
        });
        expect(await handleActiveValuationShortcut('cbrs', [], { appendMessage })).toBe(true);
        expect(labModule.showTickerDecision).not.toHaveBeenCalled();
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            false
        );
        expect(appendMessage).toHaveBeenLastCalledWith(
            expect.stringContaining('Gate 1 THESIS BROKEN')
        );
    });
});
