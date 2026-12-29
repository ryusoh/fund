/* global KeyboardEvent */
import { setImmediate as nextTurn } from 'node:timers/promises';
import { jest } from '@jest/globals';

jest.mock('../../../js/transactions/dataLoader.js', () => {
    const actual = jest.requireActual('../../../js/transactions/dataLoader.js');
    return {
        .../** @type {Record<string, any>} */ (actual),
        ensurePerformanceSeries: jest.fn(async () => ({})),
    };
});

// Mock zoom
jest.mock('../../../js/transactions/zoom.js', () => ({
    toggleZoom: jest
        .fn()
        .mockResolvedValue(/** @type {never} */ ({ zoomed: false, message: 'Mock Zoomed Out' })),
    getZoomState: jest.fn(),
}));

jest.mock('../../../js/transactions/terminalStats.js', () => {
    const original = jest.requireActual('../../../js/transactions/terminalStats.js');
    return {
        .../** @type {Record<string, any>} */ (original),
        getStatsText: jest.fn(),
        getDynamicStatsText: jest.fn(),
    };
});

let transactionState;

/** @type {Array<() => void>} */
const removeListeners = [];

afterEach(() => {
    for (const remove of removeListeners.splice(0)) {
        remove();
    }
    jest.useRealTimers();
    document.body.innerHTML = '';
});

function resetTransactionState() {
    transactionState = require('../../../js/transactions/state.js').transactionState;
    transactionState.commandHistory = [];
    transactionState.historyIndex = -1;
    transactionState.activeChart = null;
    transactionState.chartDateRange = { from: null, to: null };
    transactionState.runningAmountSeries = [
        { tradeDate: '2024-01-01', amount: 0, netAmount: 0 },
        { tradeDate: '2024-02-01', amount: 100, netAmount: 100 },
    ];
    transactionState.portfolioSeries = [
        { date: '2024-01-01', value: 1000 },
        { date: '2024-02-01', value: 1100 },
    ];
    transactionState.runningAmountSeriesByCurrency = {};
    transactionState.portfolioSeriesByCurrency = {};
    // Simplified reset
    transactionState.selectedCurrency = 'USD';
    transactionState.currencySymbol = '$';
    transactionState.filteredTransactions = [];
    transactionState.allTransactions = [];
    transactionState.fxRatesByCurrency = {};
    transactionState.historicalPrices = {};
    transactionState.showChartLabels = true;
}

function setupDom({ tableVisible = false } = {}) {
    const tableClass = tableVisible ? '' : 'is-hidden';
    document.body.innerHTML = `
        <div id="terminal">
            <div id="terminalOutput"></div>
            <div class="terminal-prompt">
                <input type="text" id="terminalInput" />
            </div>
        </div>
        <section id="runningAmountSection" class="is-hidden"></section>
        <div class="table-responsive-container ${tableClass}">
            <table>
                <tbody id="transactionBody"></tbody>
            </table>
        </div>
    `;
}

/**
 * @param {{ tableVisible?: boolean; chartManager?: any; setupState?: (state: any) => void }} [options]
 */
function initTerminalSession({
    tableVisible = false,
    chartManager: providedChartManager = null,
    setupState,
} = {}) {
    const filterAndSort = jest.fn();
    const toggleTable = jest.fn();
    const closeAllFilterDropdowns = jest.fn();
    const resetSortState = jest.fn();

    setupDom({ tableVisible });
    resetTransactionState();
    if (typeof setupState === 'function') {
        setupState(transactionState);
    }

    const chartManager = providedChartManager || {
        update: jest.fn(),
        redraw: jest.fn(),
    };

    const { initTerminal } = require('../../../js/transactions/terminal.js');
    const onCommandExecuted = jest.fn();
    const listeners = jest.spyOn(document, 'addEventListener');
    try {
        initTerminal({
            filterAndSort,
            toggleTable,
            closeAllFilterDropdowns,
            resetSortState,
            chartManager,
            onCommandExecuted,
        });
        for (const [type, handler, options] of listeners.mock.calls) {
            if (type === 'transactionFilterResult') {
                removeListeners.push(() => document.removeEventListener(type, handler, options));
            }
        }
    } finally {
        listeners.mockRestore();
    }

    /** @param {string} command */
    const submitCommand = (command) => {
        const input = /** @type {HTMLInputElement} */ (document.getElementById('terminalInput'));
        /** @type {Promise<void>} */
        const completed = new Promise((resolve) => {
            onCommandExecuted.mockImplementationOnce(() => resolve());
        });
        input.value = command;
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        return completed;
    };

    return {
        submitCommand,
        filterAndSort,
        chartManager,
        toggleTable,
        closeAllFilterDropdowns,
        resetSortState,
    };
}

function getLastTerminalMessage() {
    const output = document.querySelector('#terminalOutput pre:last-child');
    return output ? output.textContent : '';
}

describe('plot command chart toggling', () => {
    let session;
    let chartSection;

    beforeEach(() => {
        jest.resetModules();
        session = initTerminalSession();
        chartSection = document.getElementById('runningAmountSection');
    });

    const toggleCases = [
        ['balance', 'contribution', 'Hidden contribution chart.'],
        ['performance', 'performance', 'Hidden performance chart.'],
        ['composition', 'composition', 'Hidden composition chart.'],
        ['sectors', 'sectors', 'Hidden sector allocation chart.'],
        ['geography', 'geography', 'Hidden geography allocation chart.'],
        ['fx', 'fx', 'Hidden FX rate chart.'],
        ['drawdown', 'drawdown', 'Hidden drawdown chart.'],
        ['concentration', 'concentration', 'Hidden concentration chart.'],
        ['pe', 'pe', 'Hidden P/E ratio chart.'],
        ['rolling', 'rolling', 'Hidden 1-Year rolling returns chart.'],
        ['volatility', 'volatility', 'Hidden 90-session annualized rolling volatility chart.'],
        ['beta', 'beta', 'Hidden portfolio beta chart.'],
        ['yield', 'yield', 'Hidden dividend yield and income chart.'],
    ];

    test.each(toggleCases)(
        'toggles off %s chart when already active without date args',
        async (commandArgs, expectedChartState, expectedMessage) => {
            const command = `plot ${commandArgs}`;

            // Ensure section has a clean start for visibility toggle test
            chartSection.classList.add('is-hidden');

            const localState = require('../../../js/transactions/state.js').transactionState;

            // First call activates the chart
            await session.submitCommand(command);
            expect(localState.activeChart).toBe(expectedChartState);
            expect(chartSection.classList.contains('is-hidden')).toBe(false);

            // Second call toggles it off
            await session.submitCommand(command);
            expect(localState.activeChart).toBe(null);
            expect(chartSection.classList.contains('is-hidden')).toBe(true);
            expect(getLastTerminalMessage()).toContain(expectedMessage);
        }
    );
});

describe('plot command hides table when showing chart', () => {
    const chartCommands = [
        ['balance', 'contribution'],
        ['performance', 'performance'],
        ['composition', 'composition'],
        ['sectors', 'sectors'],
        ['geography', 'geography'],
        ['fx', 'fx'],
        ['drawdown', 'drawdown'],
        ['concentration', 'concentration'],
        ['pe', 'pe'],
        ['rolling', 'rolling'],
        ['volatility', 'volatility'],
        ['beta', 'beta'],
        ['yield', 'yield'],
    ];

    test.each(chartCommands)(
        'plot %s hides the transaction table when it is visible',
        async (commandArgs) => {
            jest.useFakeTimers();
            jest.resetModules();
            const session = initTerminalSession({ tableVisible: true });
            const tableContainer = document.querySelector('.table-responsive-container');

            // Table should start visible
            expect(tableContainer.classList.contains('is-hidden')).toBe(false);

            await session.submitCommand(`plot ${commandArgs}`);

            // Table must be hidden when chart is shown
            expect(tableContainer.classList.contains('is-hidden')).toBe(true);

            // Chart section must be visible
            const chartSection = document.getElementById('runningAmountSection');
            expect(chartSection.classList.contains('is-hidden')).toBe(false);
        }
    );
});

describe('plot command help strings', () => {
    let session;

    beforeEach(() => {
        jest.resetModules();
        session = initTerminalSession();
    });

    test('all subcommands in PLOT_SUBCOMMANDS must be documented in help output', async () => {
        const { PLOT_SUBCOMMANDS } = require('../../../js/transactions/terminal/constants.js');
        await session.submitCommand('plot');
        const output = getLastTerminalMessage();

        PLOT_SUBCOMMANDS.forEach((subcommand) => {
            // Clean the subcommand (e.g., 'sectors-abs' -> 'sectors abs' for help string matching)
            const documentedName = subcommand.replace('-', ' ');
            expect(output).toContain(documentedName);
        });
    });
});

describe('plot command date range handling', () => {
    beforeEach(() => {
        jest.resetModules();
    });

    test.each([
        ['volatility', { from: '2025-01-02', to: null }, 'from 2025-01-02', 'square root of 252'],
        ['beta', { from: null, to: '2025-03-28' }, 'to 2025-03-28', '126 trading days'],
    ])('describes the one-sided %s window once', async (command, range, period, explanation) => {
        const session = initTerminalSession();
        const { setChartDateRange } = require('../../../js/transactions/state.js');
        setChartDateRange(range);
        await session.submitCommand(`plot ${command}`);
        const message = getLastTerminalMessage().replace(/\s+/g, ' ');
        expect(message).toContain(`chart ${period}.`);
        expect(message).toContain(explanation);
    });

    test('retains active date filter across chart toggles', async () => {
        const session = initTerminalSession();
        const localState = require('../../../js/transactions/state.js').transactionState;

        await session.submitCommand('plot balance 2025');
        expect(localState.chartDateRange).toEqual({
            from: '2025-01-01',
            to: '2025-12-31',
        });

        await session.submitCommand('plot composition');
        expect(localState.chartDateRange).toEqual({
            from: '2025-01-01',
            to: '2025-12-31',
        });

        await session.submitCommand('plot performance');
        expect(localState.chartDateRange).toEqual({
            from: '2025-01-01',
            to: '2025-12-31',
        });

        await session.submitCommand('plot fx');
        expect(localState.chartDateRange).toEqual({
            from: '2025-01-01',
            to: '2025-12-31',
        });
        expect(getLastTerminalMessage()).toContain('Showing FX rate chart for 2025.');
    }, 30000);

    test('allows explicit reset via special tokens', async () => {
        const session = initTerminalSession();
        const localState = require('../../../js/transactions/state.js').transactionState;

        await session.submitCommand('plot balance 2025');
        expect(localState.chartDateRange.from).toBe('2025-01-01');

        // Reset chart visibility before testing composition to avoid toggle behavior
        const chartSection = document.getElementById('runningAmountSection');
        if (chartSection) {
            chartSection.classList.add('is-hidden');
        }
        localState.activeChart = null;

        await session.submitCommand('plot composition all');
        expect(localState.chartDateRange).toEqual({ from: null, to: null });
        expect(getLastTerminalMessage()).toContain('Showing composition chart for all time.');
    }, 30000);

    test('waits for a pending initial data load instead of reporting "(no data)"', async () => {
        const session = initTerminalSession(
            /** @type {{ tableVisible?: boolean; chartManager?: any; }} */ ({
                setupState: (state) => {
                    // Simulate the page before loadTransactions() has populated anything
                    state.runningAmountSeries = [];
                    state.portfolioSeries = [];
                    state.allTransactions = [];
                    state.filteredTransactions = [];
                },
            })
        );
        const stateModule = require('../../../js/transactions/state.js');
        const localState = stateModule.transactionState;

        /** @type {any} */
        let finishLoad;
        stateModule.trackTransactionDataLoad(
            new Promise((resolve) => {
                finishLoad = resolve;
            })
        );

        const completed = session.submitCommand('plot balance');
        await nextTurn();

        // While the load is pending: input cleared, feedback shown, no empty-state summary
        const terminalInput = /** @type {HTMLInputElement} */ (
            document.getElementById('terminalInput')
        );
        expect(terminalInput.value).toBe('');
        const outputWhilePending = document.getElementById('terminalOutput').textContent;
        expect(outputWhilePending).toContain('Loading portfolio data');
        expect(outputWhilePending).not.toContain('(no data for selected range)');
        expect(outputWhilePending).not.toContain('Contribution & Balance Summary');

        // Simulate loadTransactions() finishing
        localState.allTransactions = [
            { tradeDate: '2024-01-05', netAmount: 1000, orderType: 'buy', security: 'AAPL' },
        ];
        localState.filteredTransactions = localState.allTransactions;
        localState.portfolioSeries = [
            { date: '2024-01-05', value: 1000 },
            { date: '2024-02-01', value: 1200 },
        ];
        finishLoad();
        await completed;

        const finalMessage = getLastTerminalMessage();
        expect(finalMessage).toContain('Showing contribution chart');
        expect(finalMessage).toContain('Contribution & Balance Summary');
        expect(finalMessage).not.toContain('(no data for selected range)');

        stateModule.trackTransactionDataLoad(null);
    });

    test('waits for lazily-loaded performance data before rendering a performance chart', async () => {
        const session = initTerminalSession();
        const stateModule = require('../../../js/transactions/state.js');
        const dataLoader = require('../../../js/transactions/dataLoader.js');

        /** @type {any} */
        let finishPerf;
        stateModule.trackPerformanceDataLoad(
            new Promise((resolve) => {
                finishPerf = resolve;
            })
        );
        /** @type {jest.Mock} */ (dataLoader.ensurePerformanceSeries).mockReturnValue(
            Promise.resolve()
        );

        const completed = session.submitCommand('plot performance');
        await nextTurn();

        const terminalInput = /** @type {HTMLInputElement} */ (
            document.getElementById('terminalInput')
        );
        expect(terminalInput.value).toBe('');
        const pending = document.getElementById('terminalOutput').textContent;
        expect(pending).toContain('Loading performance data');
        expect(pending).not.toContain('Showing performance chart');

        finishPerf();
        await completed;

        const text = getLastTerminalMessage().replace(/\s+/g, ' ');
        expect(text).toContain('Showing performance chart');
        expect(text).toContain('contributions at the open and withdrawals at the close');
        expect(text).toContain('closing value + withdrawals + gross distributions + internal cash');
        expect(text).toContain('prior close + contributions');
        expect(text).toContain('Index lines show price returns');
        stateModule.trackPerformanceDataLoad(null);
    });

    test('prints no loading notice when data is already loaded', async () => {
        const session = initTerminalSession();

        await session.submitCommand('plot balance');

        const output = document.getElementById('terminalOutput').textContent;
        expect(output).not.toContain('Loading portfolio data');
        expect(getLastTerminalMessage()).toContain('Showing contribution chart');
    });

    test('ignores unrecognized date tokens and keeps existing range', async () => {
        const session = initTerminalSession();
        const localState = require('../../../js/transactions/state.js').transactionState;

        await session.submitCommand('plot balance 2025');

        await session.submitCommand('plot composition someday');
        expect(localState.chartDateRange).toEqual({
            from: '2025-01-01',
            to: '2025-12-31',
        });
        expect(getLastTerminalMessage()).toContain('Showing composition chart for 2025.');
    }, 30000);
});
