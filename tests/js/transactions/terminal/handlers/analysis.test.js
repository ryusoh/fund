jest.mock('../../../../../js/pages/analysis/lab.js', () => ({
    initAnalysisPane: jest.fn(async () => {}),
    showDecisionBoard: jest.fn(() => ({
        rows: [
            {
                symbol: 'MRVL',
                config: {
                    metrics: { expectedCagr: 0.12, eventHold: 'Quarterly validation pending' },
                },
                decision: {
                    verdictLabel: 'WATCH',
                    kellyUnavailable: true,
                    scenarioSplit: '75% close',
                },
            },

            {
                symbol: 'CBRS',
                config: { metrics: { expectedCagr: null } },
                decision: {
                    verdictLabel: 'AVOID · THESIS BROKEN',
                    currentWeight: 0,
                    targetWeight: 0,
                    kellyUnavailable: true,
                    scenarioSplit: '',
                    confidencePct: null,
                    tickerWarnings: [],
                },
            },
            {
                symbol: 'GOOG',
                config: { metrics: { expectedCagr: 0.137 } },
                decision: {
                    verdictDisplay: 'ADD (+5.3% to cap)',
                    verdictLabel: 'ADD',
                    zone: 'BUY',
                    nextTrigger: { label: 'Buy <', price: 300, distancePct: -0.02 },
                    currentWeight: 0.2,
                    targetWeight: 0.253,
                    scenarioSplit: '20/60/20',
                    confidencePct: 80,
                    hasTickerFlag: true,
                    tickerWarnings: ['8-K 2026-11-05'],
                },
            },
        ],
        totalCurrentWeight: 1.0,
        totalRecommendedWeight: 0.689,
        residualTargetCash: 0.311,
        warnings: ['FLAGS STALE'],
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

function tickerSnapshot(text) {
    return /** @type {any} */ ({ text });
}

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

    it('prints the full Decision Board as terminal text without revealing a portfolio pane', async () => {
        await handlePlotCommand(['valuation'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(
            document.querySelector('.table-responsive-container').classList.contains('is-hidden')
        ).toBe(false);
        expect(
            document.getElementById('runningAmountSection').classList.contains('is-hidden')
        ).toBe(false);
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
        const output = appendMessage.mock.calls[0][0];
        expect(output).toMatch(/^\+[-+]+\+\n\| TICKER/);
        expect(output).not.toContain('PORT Decision Board');
        expect(output).toContain('VERDICT');
        expect(output).toContain('VALUATION');
        expect(output).toContain('CBRS');
        expect(output).toContain('Kelly n/a');
        expect(output).toContain('Research hold');
        expect(output).toContain('GOOG');
        expect(output).toContain('ADD');
        expect(output).toContain('Buy <');
        expect(output).toContain('$300.0');
        expect(output).toContain('(-2.0%)');
        expect(output).toContain('20.0%→25.3%');
        expect(output).toContain('20/60/20');
        expect(output).toContain('c80%');
        expect(output).toContain('⚑');
        expect(output).toContain('Flags GOOG: 8-K 2026-11-05');
        expect(output).toContain('Residual Target Cash 31.1%');
        expect(output).toContain('Warnings: FLAGS STALE');
        expect(output).toContain(
            'Usage: plot valuation | plot valuation <TICKER> [all|default] (alias: p val)'
        );
    });

    it('keeps every ticker visible in terminal scrollback as the watchlist grows', async () => {
        const rows = Array.from({ length: 30 }, (_, index) => ({
            symbol: `W${String(index + 1).padStart(2, '0')}`,
            config: { metrics: { expectedCagr: 0.06 } },
            decision: {
                verdictLabel: 'WATCH',
                zone: 'FAIR',
                currentWeight: 0,
                targetWeight: 0,
                scenarioSplit: '20/60/20',
                confidencePct: 70,
                tickerWarnings: [],
            },
        }));
        jest.mocked(labModule.showDecisionBoard).mockReturnValueOnce(
            /** @type {any} */ ({
                rows,
                totalCurrentWeight: 0,
                totalRecommendedWeight: 0,
                residualTargetCash: 1,
                warnings: [],
            })
        );

        await handlePlotCommand(['valuation'], { appendMessage });

        const output = appendMessage.mock.calls[0][0];
        rows.forEach((row) => expect(output).toContain(row.symbol));
        expect(output.split('\n')).toHaveLength(36);
        const tableLines = output.split('\n').filter((line) => /^[+|]/.test(line));
        expect(new Set(tableLines.map((line) => line.length)).size).toBe(1);
        expect(tableLines[0].length).toBeLessThanOrEqual(100);
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            true
        );
    });

    it('reports an empty portfolio board without opening the analysis pane', async () => {
        jest.mocked(labModule.showDecisionBoard).mockReturnValueOnce(
            /** @type {any} */ ({ rows: [] })
        );

        await handlePlotCommand(['valuation'], { appendMessage });

        expect(appendMessage).toHaveBeenCalledWith(
            'No valuation tickers loaded.\nUsage: plot valuation | plot valuation <TICKER> [all|default] (alias: p val)'
        );
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            true
        );
    });

    it('reprints the board on repeat and hides an open ticker chart when switching to portfolio text', async () => {
        await handlePlotCommand(['val'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(true);

        await handlePlotCommand(['valuation'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(appendMessage).toHaveBeenLastCalledWith(expect.stringContaining('PROBS / FLAGS'));

        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('GOOG: ADD · Mean 13.7%')
        );
        await handlePlotCommand(['val', 'goog'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });

        await handlePlotCommand(['val'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(labModule.showDecisionBoard).toHaveBeenCalledTimes(3);
    });

    it('initializes the pane only once across invocations', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('GOOG: ADD · Mean 13.7%')
        );
        await handleAnalysisCommand([], { appendMessage });
        await handleAnalysisCommand(['goog'], { appendMessage });
        expect(labModule.initAnalysisPane).toHaveBeenCalledTimes(1);
    });

    it('opens a single ticker in 2y/all modes and toggles closed on repeat with identical ticker+horizon', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('GOOG: ADD (+5.3% to cap) · Mean 13.7% · Fair > $306.2 (+11.4%)')
        );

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

        // Reopening from closed resets to 2y even if lab still holds 'full'
        await handlePlotCommand(['val', 'goog'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
            horizonMode: '2y',
        });

        // Explicit `default` flag switches back to 2y while open in 'full'
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('full');
        await handlePlotCommand(['val', 'goog', 'DEFAULT'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
            horizonMode: '2y',
        });
    });

    it('preserves full horizon across ticker switches while open and resets when reopened from closed', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('ANET: TRIM · Mean 11.5%')
        );

        await handlePlotCommand(['val', 'goog', 'all'], { appendMessage });
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('full');

        // Switching tickers via `plot valuation <TICKER>` keeps `full`
        await handlePlotCommand(['val', 'anet'], { appendMessage });
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('ANET', {
            horizonMode: 'full',
        });

        // Switching tickers via contextual shortcut keeps `full`
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'ANET' });
        expect(await handleActiveValuationShortcut('goog', [], { appendMessage })).toBe(true);
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
            horizonMode: 'full',
        });

        // Repeating the same ticker with no flag in `full` toggles hidden
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });
        await handlePlotCommand(['val', 'goog'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(true);

        // Opening fresh from closed resets back to `2y`
        await handlePlotCommand(['val', 'anet'], { appendMessage });
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('ANET', {
            horizonMode: '2y',
        });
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

        // Portfolio text leaves no active pane, so contextual shortcuts stay inactive.
        await handlePlotCommand(['valuation'], { appendMessage });
        expect(await handleActiveValuationShortcut('all', [], { appendMessage })).toBe(false);
        expect(await handleActiveValuationShortcut('anet', [], { appendMessage })).toBe(false);

        // Open a ticker chart; typing another ticker switches the active chart.
        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('ANET: TRIM (-25.3%) · Mean 11.5% · Buy < $174.0 (-2.2%)')
        );
        await handlePlotCommand(['valuation', 'goog'], { appendMessage });
        expect(await handleActiveValuationShortcut('anet', [], { appendMessage })).toBe(true);
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('ANET', { horizonMode: '2y' });

        // Typing `all` on ANET valuation chart expands horizon to full
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'ANET' });
        expect(await handleActiveValuationShortcut('all', [], { appendMessage })).toBe(true);
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('ANET', { horizonMode: 'full' });

        // Typing `default` switches back to 2y
        expect(await handleActiveValuationShortcut('default', [], { appendMessage })).toBe(true);
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('ANET', {
            horizonMode: '2y',
        });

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
        expect(analysisSection.classList.contains('is-hidden')).toBe(true);
        expect(tableContainer.classList.contains('is-hidden')).toBe(false);

        await handleTransactionCommand([], txContext);
        expect(analysisSection.classList.contains('is-hidden')).toBe(true);
        expect(plotSection.classList.contains('is-hidden')).toBe(false);
        expect(tableContainer.classList.contains('is-hidden')).toBe(true);

        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('GOOG: ADD · Mean 13.7%')
        );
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

    it.each(['2y', 'full'])(
        'preserves the %s valuation horizon across plot entry and ticker switches',
        async (horizonMode) => {
            jest.mocked(labModule.showTickerDecision).mockImplementation(
                (symbol) => /** @type {any} */ ({ symbol, text: `${symbol}: HOLD` })
            );
            jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue(horizonMode);

            const snapshot = await openTickerValuation('GOOG');
            expect(snapshot).toEqual({ symbol: 'GOOG', text: 'GOOG: HOLD' });
            expect(labModule.showTickerDecision).toHaveBeenCalledWith('GOOG', { horizonMode });
            expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
                false
            );
            expect(
                document.getElementById('runningAmountSection').classList.contains('is-hidden')
            ).toBe(true);
            expect(appendMessage).not.toHaveBeenCalled();

            await openTickerValuation('ANET');
            expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('ANET', { horizonMode });

            const explicitHorizon = horizonMode === 'full' ? '2y' : 'full';
            await openTickerValuation('PDD', { horizonMode: explicitHorizon });
            expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('PDD', {
                horizonMode: explicitHorizon,
            });
        }
    );

    it('treats Gate 1 (thesis broken) tickers like a stats command without opening the pane', async () => {
        jest.mocked(labModule.getTickerDecisionSnapshot).mockReturnValueOnce(
            /** @type {any} */ ({
                symbol: 'CBRS',
                gate1Broken: true,
                text: 'CBRS: AVOID · THESIS BROKEN · Mean n/a · n/a\nGate 1 THESIS BROKEN (thesis-intact p 15%)',
            })
        );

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

        // Repeating the explicit Gate 1 command remains text-only after portfolio output.
        await handlePlotCommand(['val'], { appendMessage });
        jest.mocked(labModule.getTickerDecisionSnapshot).mockReturnValueOnce(
            /** @type {any} */ ({
                symbol: 'CBRS',
                gate1Broken: true,
                text: 'CBRS: AVOID · THESIS BROKEN · Mean n/a · n/a\nGate 1 THESIS BROKEN (thesis-intact p 15%)',
            })
        );
        await handlePlotCommand(['val', 'cbrs'], { appendMessage });
        expect(labModule.showTickerDecision).not.toHaveBeenCalled();
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            true
        );
        expect(appendMessage).toHaveBeenLastCalledWith(
            expect.stringContaining('Gate 1 THESIS BROKEN')
        );
    });
});
