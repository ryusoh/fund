jest.mock('../../../../../js/pages/analysis/decisionData.js', () => ({
    loadDecisionData: jest.fn(async () => ({})),
}));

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
                    scenarioSplit: '22/50/28',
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
    prepareTickerDecision: jest.fn(async () => null),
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

describe('handleAnalysisCommand (via plot decision / p dec)', () => {
    let handleAnalysisCommand;
    let handleActiveValuationShortcut;
    let prewarmAnalysis;
    let openTickerValuation;
    let handlePlotCommand;
    let handleTransactionCommand;
    let createUiController;
    let getAnalysisAutocompleteSymbols;
    let appendMessage;
    let sharedState;
    let executeCommand;
    let initTerminal;

    beforeEach(() => {
        jest.isolateModules(() => {
            ({
                handleAnalysisCommand,
                handleActiveValuationShortcut,
                prewarmAnalysis,
                openTickerValuation,
            } = require(HANDLER_PATH));
            ({ handlePlotCommand } = require(PLOT_HANDLER_PATH));
            ({
                transactionState: sharedState,
            } = require('../../../../../js/transactions/state.js'));
            ({ executeCommand } = require('../../../../../js/transactions/terminal/commands.js'));
            ({ initTerminal } = require('../../../../../js/transactions/terminal.js'));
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

    it.each(['val', 'valuation'])(
        'rejects retired %s commands without opening a chart',
        async (name) => {
            await handlePlotCommand([name, 'goog'], { appendMessage });
            expect(appendMessage).toHaveBeenLastCalledWith(
                expect.stringContaining('Unknown plot subcommand')
            );
            expect(labModule.showTickerDecision).not.toHaveBeenCalled();
            expect(labModule.showDecisionBoard).not.toHaveBeenCalled();
        }
    );

    it('prints the full Decision Board as terminal text without revealing a portfolio pane', async () => {
        await handlePlotCommand(['decision'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(
            document.querySelector('.table-responsive-container').classList.contains('is-hidden')
        ).toBe(false);
        expect(
            document.getElementById('runningAmountSection').classList.contains('is-hidden')
        ).toBe(false);
        expect(labModule.initAnalysisPane).toHaveBeenCalledWith(section, { data: {} });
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
            'Usage: plot decision | plot decision <TICKER> [all|default|date] (alias: p dec)'
        );
    });

    it('fits the same board to the pane as the scrollbar appears and the window resizes', async () => {
        const originalObserver = window.ResizeObserver;
        const observe = jest.fn();
        const resize = jest.fn();
        window.ResizeObserver = jest.fn().mockImplementation((callback) => {
            resize.mockImplementation(callback);
            return { observe };
        });
        const output = document.createElement('div');
        output.id = 'terminalOutput';
        output.style.padding = '0px';
        document.body.appendChild(output);
        let width = 1400;
        Object.defineProperty(output, 'clientWidth', { get: () => width });
        const probe = jest
            .spyOn(Object.getPrototypeOf(document.createElement('pre')), 'getBoundingClientRect')
            .mockReturnValue({ width: 1000 });
        try {
            const session = initTerminal({
                filterAndSort: jest.fn(),
                closeAllFilterDropdowns: jest.fn(),
                resetSortState: jest.fn(),
            });
            await session.processCommand('plot decision');
            const pre = output.querySelector('pre');
            const wide = pre.textContent;
            expect(wide.split('\n')[1]).toMatch(/TICKER.*VERDICT.*VALUATION.*MEAN.*SIZING.*PROBS/);
            expect(observe).toHaveBeenCalledWith(output);
            for (const chars of [85, 73, 56, 38, 139]) {
                width = (chars + 1) * 10;
                resize([{ contentRect: { width } }]);
                const lines = pre.textContent.split('\n').filter((line) => /^[+|]/.test(line));
                expect(new Set(lines.map((line) => line.length)).size).toBe(1);
                expect(lines[0].length).toBeLessThanOrEqual(chars);
                for (const value of [
                    'MRVL',
                    'Research hold',
                    'AVOID · THESIS BROKEN',
                    'Kelly n/a',
                    'GOOG',
                    'Buy < $300.0 (-2.0%)',
                    '13.7%',
                    '20.0%→25.3%',
                    '20/60/20 · c80% ⚑',
                    'Flags GOOG: 8-K 2026-11-05',
                    'Residual Target Cash 31.1%',
                    'Warnings: FLAGS STALE',
                ]) {
                    expect(pre.textContent).toContain(value);
                }
                if (chars === 73) {
                    expect(lines).toHaveLength(11);
                }
            }
            const lastText = pre.firstChild;
            resize([{ contentRect: { width } }]);
            expect(pre.firstChild).toBe(lastText);
            await session.processCommand('clear');
            resize([{ contentRect: { width: 400 } }]);
            expect(output.textContent).toBe('');
            expect(pre.textContent).toBe(wide);
            expect(labModule.showDecisionBoard).toHaveBeenCalledTimes(1);
        } finally {
            probe.mockRestore();
            window.ResizeObserver = originalObserver;
        }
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

        await handlePlotCommand(['decision'], { appendMessage });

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

        await handlePlotCommand(['decision'], { appendMessage });

        expect(appendMessage).toHaveBeenCalledWith(
            'No decision tickers loaded.\nUsage: plot decision | plot decision <TICKER> [all|default|date] (alias: p dec)'
        );
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            true
        );
    });

    it('reprints the board on repeat and hides an open ticker chart when switching to portfolio text', async () => {
        await handlePlotCommand(['dec'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(true);

        await handlePlotCommand(['decision'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(appendMessage).toHaveBeenLastCalledWith(
            expect.stringContaining('PROBS / FLAGS'),
            expect.any(Function)
        );

        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('GOOG: ADD · Mean 13.7%')
        );
        await handlePlotCommand(['dec', 'goog'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });

        await handlePlotCommand(['dec'], { appendMessage });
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

        await handlePlotCommand(['dec', 'goog'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('GOOG', { horizonMode: '2y' });
        expect(appendMessage).toHaveBeenCalledWith(
            'GOOG: ADD (+5.3% to cap) · Mean 13.7% · Fair > $306.2 (+11.4%)'
        );

        // Switching to `all` updates horizon instead of hiding
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('2y');
        await handlePlotCommand(['dec', 'goog', 'ALL'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showTickerDecision).toHaveBeenCalledWith('GOOG', { horizonMode: 'full' });

        // Repeating the same ticker + horizon toggles hidden
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('full');
        await handlePlotCommand(['dec', 'goog', 'all'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(true);
        expect(appendMessage).toHaveBeenLastCalledWith('Hidden GOOG decision chart.');

        // Reopening from closed resets to 2y even if lab still holds 'full'
        await handlePlotCommand(['dec', 'goog'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
            horizonMode: '2y',
        });

        // Explicit `default` flag switches back to 2y while open in 'full'
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('full');
        await handlePlotCommand(['dec', 'goog', 'DEFAULT'], { appendMessage });
        expect(section.classList.contains('is-hidden')).toBe(false);
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
            horizonMode: '2y',
        });
    });

    it('preserves full horizon across ticker switches while open and resets when reopened from closed', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('ANET: TRIM · Mean 11.5%')
        );

        await handlePlotCommand(['dec', 'goog', 'all'], { appendMessage });
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });
        jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue('full');

        // Switching tickers via `plot decision <TICKER>` keeps `full`
        await handlePlotCommand(['dec', 'anet'], { appendMessage });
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
        await handlePlotCommand(['dec', 'goog'], { appendMessage });
        const section = document.getElementById('analysisSection');
        expect(section.classList.contains('is-hidden')).toBe(true);

        // Opening fresh from closed resets back to `2y`
        await handlePlotCommand(['dec', 'anet'], { appendMessage });
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('ANET', {
            horizonMode: '2y',
        });
    });

    it('rejects unknown symbols (including retired close) and invalid horizon flags', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue(null);
        await handlePlotCommand(['decision', 'close'], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining('Unknown decision symbol: close')
        );
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('Available symbols'));
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            true
        );

        await handlePlotCommand(['dec', 'goog', 'kelly'], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining('Unknown decision option: kelly')
        );
    });

    it('handles missing #analysisSection cleanly', async () => {
        document.body.innerHTML = '';
        await handleAnalysisCommand([], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith('Decision pane is not available on this page.');
    });

    it('supports contextual ticker and all shortcuts while the valuation pane is open', async () => {
        // Hidden pane -> shortcuts do not intercept
        expect(await handleActiveValuationShortcut('anet', [], { appendMessage })).toBe(false);
        expect(await handleActiveValuationShortcut('all', [], { appendMessage })).toBe(false);

        // Portfolio text leaves no active pane, so contextual shortcuts stay inactive.
        await handlePlotCommand(['decision'], { appendMessage });
        expect(await handleActiveValuationShortcut('all', [], { appendMessage })).toBe(false);
        expect(await handleActiveValuationShortcut('anet', [], { appendMessage })).toBe(false);

        // Open a ticker chart; typing another ticker switches the active chart.
        jest.mocked(labModule.showTickerDecision).mockReturnValue(
            tickerSnapshot('ANET: TRIM (-25.3%) · Mean 11.5% · Buy < $174.0 (-2.2%)')
        );
        await handlePlotCommand(['decision', 'goog'], { appendMessage });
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

    it.each([
        ['2026', '2026-01-01', '2026-12-31'],
        ['2026q3', '2026-07-01', '2026-09-30'],
        ['from 2025q1', '2025-01-01', null],
        ['f:2026q3', '2026-07-01', null],
        ['to:2025q1', null, '2025-03-31'],
        ['2026q4 to 2027q1', '2026-10-01', '2027-03-31'],
        ['2025q2:2026q1', '2025-04-01', '2026-03-31'],
        ['2026q3:2027', '2026-07-01', '2027-12-31'],
        ['2032:2034', '2032-01-01', '2034-12-31'],
        ['2032 to 2034', '2032-01-01', '2034-12-31'],
        ['2025:2027', '2025-01-01', '2027-12-31'],
    ])(
        'shares the ordinary plot filter %s across tickers and carousel entry',
        async (input, from, to) => {
            jest.mocked(labModule.showTickerDecision).mockReturnValue(tickerSnapshot('range'));
            await executeCommand('p dec GOOG ' + input, { appendMessage });
            const dateRange = { from, to };
            expect(sharedState.chartDateRange).toEqual(dateRange);
            expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
                horizonMode: '2y',
                dateRange,
            });
            jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });
            await executeCommand('ANET', { appendMessage });
            expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('ANET', {
                horizonMode: '2y',
                dateRange,
            });
            await openTickerValuation('PDD');
            expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('PDD', {
                horizonMode: '2y',
                dateRange,
            });
        }
    );

    it('keeps bare quarter, summary and alltime on the visible ticker and rejects invalid options', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue(tickerSnapshot('selected dates'));
        sharedState.chartDateRange = { from: '2025-01-01', to: '2025-12-31' };
        await executeCommand('plot decision GOOG', { appendMessage });
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });
        await executeCommand('GOOG 2026', { appendMessage });
        await executeCommand('Q3', { appendMessage });
        expect(sharedState.chartDateRange).toEqual({ from: '2026-07-01', to: '2026-09-30' });
        await executeCommand('summary', { appendMessage });
        expect(appendMessage).toHaveBeenLastCalledWith('GOOG · Q3 2026\nselected dates');
        await executeCommand('2027q1', { appendMessage });
        await executeCommand('plot decision GOOG 2027q1', { appendMessage });
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            false
        );
        for (const bad of ['2026q5', '2026 q3', '2027 to 2026', 'all extra']) {
            await executeCommand('p dec GOOG ' + bad, { appendMessage });
            expect(appendMessage).toHaveBeenLastCalledWith(
                expect.stringContaining('Unknown decision option')
            );
            expect(sharedState.chartDateRange).toEqual({ from: '2027-01-01', to: '2027-03-31' });
        }
        await executeCommand('alltime', { appendMessage });
        expect(sharedState.chartDateRange).toEqual({ from: null, to: null });
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
            horizonMode: 'full',
        });
        await executeCommand('default', { appendMessage });
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
            horizonMode: '2y',
        });
    });

    it('distinguishes an explicit range from the matching boot preset', async () => {
        jest.mocked(labModule.showTickerDecision).mockReturnValue(tickerSnapshot('dates'));
        await executeCommand('p dec GOOG default', { appendMessage });
        const dateRange = sharedState.chartDateRange;
        jest.mocked(labModule.getActiveAnalysisConfig).mockReturnValue({ symbol: 'GOOG' });
        await executeCommand('f:' + dateRange.from.slice(0, 4), { appendMessage });
        await executeCommand('summary', { appendMessage });
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('GOOG', {
            horizonMode: '2y',
            dateRange,
        });
        await executeCommand('ANET', { appendMessage });
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('ANET', {
            horizonMode: '2y',
            dateRange,
        });
        await executeCommand('2026q4:2026q1', { appendMessage });
        expect(appendMessage).toHaveBeenLastCalledWith(
            expect.stringContaining('Unknown decision option')
        );
        expect(sharedState.chartDateRange).toEqual(dateRange);
    });

    it('verifies real export contract on @pages/analysis/lab.js', () => {
        const realLab = jest.requireActual('@pages/analysis/lab.js');
        expect(typeof realLab.initAnalysisPane).toBe('function');
        expect(typeof realLab.showDecisionBoard).toBe('function');
        expect(typeof realLab.showTickerDecision).toBe('function');
        expect(typeof realLab.prepareTickerDecision).toBe('function');
        expect(typeof realLab.getTickerDecisionSnapshot).toBe('function');
        expect(typeof realLab.getAnalysisSymbols).toBe('function');
        expect(typeof realLab.getActiveAnalysisConfig).toBe('function');
        expect(typeof realLab.getActiveAnalysisHorizonMode).toBe('function');
        expect(realLab.showAnalysisSection).toBeUndefined();
        expect(realLab.setActiveAnalysisSymbol).toBeUndefined();
        expect(realLab.buildAnalysisSnapshot).toBeUndefined();
    });

    it('hides #analysisSection when switching to transaction table after plot decision', async () => {
        const uiController = createUiController({
            chartManager: { update: jest.fn(), redraw: jest.fn() },
        });
        const txContext = {
            toggleTable: uiController.toggleTable,
            filterAndSort: jest.fn(),
            chartManager: { update: jest.fn() },
            appendMessage,
        };

        await handlePlotCommand(['decision'], { appendMessage });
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
        await handlePlotCommand(['decision', 'goog'], { appendMessage });
        expect(analysisSection.classList.contains('is-hidden')).toBe(false);
        expect(tableContainer.classList.contains('is-hidden')).toBe(true);

        await handleTransactionCommand([], txContext);
        expect(analysisSection.classList.contains('is-hidden')).toBe(true);
        expect(plotSection.classList.contains('is-hidden')).toBe(true);
        expect(tableContainer.classList.contains('is-hidden')).toBe(false);
    });

    it('starts warming histories once as soon as the board prints', async () => {
        await handleAnalysisCommand([], { appendMessage });
        expect(appendMessage.mock.invocationCallOrder[0]).toBeLessThan(
            jest.mocked(labModule.prepareTickerDecision).mock.invocationCallOrder[0]
        );
        expect(jest.mocked(labModule.prepareTickerDecision).mock.calls).toEqual([
            ['ANET'],
            ['GOOG'],
            ['PDD'],
            ['VT'],
            ['AEHR'],
        ]);
        expect(labModule.prepareTickerDecision).not.toHaveBeenCalledWith('CBRS');
        await handleAnalysisCommand([], { appendMessage });
        expect(appendMessage).toHaveBeenCalledTimes(2);
        expect(labModule.prepareTickerDecision).toHaveBeenCalledTimes(5);
    });

    it('uses only requested histories when data saving is enabled', async () => {
        const previous = window.navigator.connection;
        window.navigator.connection = { saveData: true };
        try {
            await handleAnalysisCommand([], { appendMessage });
            expect(labModule.prepareTickerDecision).not.toHaveBeenCalled();
        } finally {
            window.navigator.connection = previous;
        }
    });

    it('switches immediately while the board warmup and first ticker are pending', async () => {
        let finish = () => {};
        const pending = new Promise((resolve) => {
            finish = () => resolve(null);
        });
        jest.mocked(labModule.prepareTickerDecision).mockImplementationOnce(async () => {
            await pending;
            return null;
        });
        const replace = jest.fn();
        await handleAnalysisCommand([], { appendMessage });
        appendMessage.mockClear().mockReturnValueOnce(replace);
        jest.mocked(labModule.showTickerDecision)
            .mockReturnValueOnce({ ...tickerSnapshot('GOOG'), historyReady: pending })
            .mockReturnValueOnce(tickerSnapshot('ANET: HOLD'));
        await executeCommand('p dec GOOG', { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith('GOOG');
        await executeCommand('ANET', { appendMessage });
        expect(appendMessage).toHaveBeenLastCalledWith('ANET: HOLD');
        finish();
        await pending;
        expect(replace).not.toHaveBeenCalled();
        expect(labModule.showTickerDecision).toHaveBeenCalledTimes(2);
        expect(labModule.prepareTickerDecision).toHaveBeenCalledTimes(5);
    });

    it('fills in a pending date selection in place without printing another message', async () => {
        const replace = jest.fn();
        appendMessage.mockReturnValueOnce(replace);
        jest.mocked(labModule.showTickerDecision).mockReturnValueOnce({
            ...tickerSnapshot(''),
            historyReady: Promise.resolve(tickerSnapshot('Week of 2026-08-03 $295')),
        });
        await executeCommand('p dec GOOG 2026q3', { appendMessage });
        expect(appendMessage).toHaveBeenCalledTimes(1);
        expect(replace).toHaveBeenCalledWith(
            appendMessage.mock.calls[0][0] + '\nWeek of 2026-08-03 $295'
        );
    });

    it('keeps the terminal cleared when pending initialization completes', async () => {
        let finish = () => {};
        const loading = new Promise((resolve) => {
            finish = () => resolve(null);
        });
        jest.mocked(labModule.initAnalysisPane).mockImplementationOnce(async () => {
            await loading;
        });
        const chart = executeCommand('p dec GOOG 2026q3', { appendMessage });
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(labModule.initAnalysisPane).toHaveBeenCalledTimes(1);
        await executeCommand('clear', {
            clearOutput: jest.fn(),
            closeAllFilterDropdowns: jest.fn(),
            resetSortState: jest.fn(),
            filterAndSort: jest.fn(),
        });
        finish();
        await chart;
        expect(labModule.showTickerDecision).not.toHaveBeenCalled();
        expect(appendMessage).not.toHaveBeenCalled();
        expect(sharedState.chartDateRange).toEqual({ from: null, to: null });
    });

    it('allows a retry after a failed index request', async () => {
        const { loadDecisionData } = require('../../../../../js/pages/analysis/decisionData.js');
        jest.mocked(loadDecisionData).mockRejectedValueOnce(new Error('offline'));
        await handleAnalysisCommand([], { appendMessage });
        expect(labModule.initAnalysisPane).not.toHaveBeenCalled();
        await handleAnalysisCommand(['goog'], { appendMessage });
        expect(loadDecisionData).toHaveBeenLastCalledWith('GOOG');
        expect(labModule.initAnalysisPane).toHaveBeenCalledTimes(1);
    });

    it('waits for mobile prewarm before rendering a simultaneous ticker request', async () => {
        let finish = () => {};
        const loading = new Promise((resolve) => {
            finish = () => resolve(null);
        });
        jest.mocked(labModule.initAnalysisPane).mockImplementationOnce(async () => {
            await loading;
        });
        jest.mocked(labModule.showTickerDecision).mockReturnValue(tickerSnapshot('dates'));
        const warming = prewarmAnalysis();
        const rendering = handleAnalysisCommand(['GOOG', '2026q3'], { appendMessage });
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(labModule.showTickerDecision).not.toHaveBeenCalled();
        finish();
        await Promise.all([warming, rendering]);
        expect(labModule.initAnalysisPane).toHaveBeenCalledTimes(1);
        expect(labModule.showTickerDecision).toHaveBeenCalledTimes(1);
    });

    it('prewarms the valuation lab for the mobile carousel without revealing the pane', async () => {
        const section = document.getElementById('analysisSection');

        const symbols = await prewarmAnalysis();

        expect(symbols).toEqual(['ANET', 'GOOG', 'PDD', 'VT', 'AEHR']);
        expect(jest.mocked(labModule.prepareTickerDecision).mock.calls).toEqual(
            symbols.map((symbol) => [symbol])
        );
        expect(labModule.initAnalysisPane).toHaveBeenCalledWith(section, { data: {} });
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

    it('retains a typed calendar filter even when its dates match YTD', async () => {
        const year = new Date().getFullYear();
        jest.mocked(labModule.showTickerDecision).mockReturnValue(tickerSnapshot('dates'));
        await executeCommand('p dec GOOG f:' + year, { appendMessage });
        await openTickerValuation('ANET');
        expect(labModule.showTickerDecision).toHaveBeenLastCalledWith('ANET', {
            horizonMode: '2y',
            dateRange: { from: year + '-01-01', to: null },
        });
    });

    it.each([
        ['1y', `${new Date().getFullYear()}-01-01`],
        ['2y', '2024-01-01'],
        ['full', null],
    ])(
        'maps the plot preset to %s on entry and ticker switches regardless of prior horizon',
        async (horizonMode, from) => {
            jest.mocked(labModule.showTickerDecision).mockImplementation(
                (symbol) => /** @type {any} */ ({ symbol, text: `${symbol}: HOLD` })
            );
            sharedState.chartDateRange = { from, to: null };
            sharedState.chartDateRangeIsPreset = true;
            jest.mocked(labModule.getActiveAnalysisHorizonMode).mockReturnValue(
                horizonMode === 'full' ? '2y' : 'full'
            );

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

        await handlePlotCommand(['dec', 'cbrs'], { appendMessage });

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
        await handlePlotCommand(['dec'], { appendMessage });
        jest.mocked(labModule.getTickerDecisionSnapshot).mockReturnValueOnce(
            /** @type {any} */ ({
                symbol: 'CBRS',
                gate1Broken: true,
                text: 'CBRS: AVOID · THESIS BROKEN · Mean n/a · n/a\nGate 1 THESIS BROKEN (thesis-intact p 15%)',
            })
        );
        await handlePlotCommand(['dec', 'cbrs'], { appendMessage });
        expect(labModule.showTickerDecision).not.toHaveBeenCalled();
        expect(document.getElementById('analysisSection').classList.contains('is-hidden')).toBe(
            true
        );
        expect(appendMessage).toHaveBeenLastCalledWith(
            expect.stringContaining('Gate 1 THESIS BROKEN')
        );
    });
});
