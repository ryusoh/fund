/* global KeyboardEvent */
import { jest } from '@jest/globals';

// Mock zoom module functions since they are imported by terminal.js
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
    transactionState.allTransactions = [
        {
            transactionId: 1,
            tradeDate: '2024-01-01',
            orderType: 'Buy',
            security: 'AAA',
            quantity: 1,
            price: 100,
            netAmount: 100,
        },
        {
            transactionId: 2,
            tradeDate: '2025-01-01',
            orderType: 'Buy',
            security: 'BBB',
            quantity: 1,
            price: 200,
            netAmount: 200,
        },
    ];
    transactionState.filteredTransactions = [...transactionState.allTransactions];
    transactionState.splitHistory = [];
    transactionState.selectedCurrency = 'USD';
    transactionState.currencySymbol = '$';
    transactionState.fxRatesByCurrency = {};
    transactionState.historicalPrices = {};
    transactionState.showChartLabels = true;
    transactionState.compositionFilterTickers = [];
    transactionState.compositionAssetClassFilter = null;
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

    if (!global.requestAnimationFrame) {
        global.requestAnimationFrame = (cb) => setTimeout(cb, 0);
    }

    const { initTerminal } = require('../../../js/transactions/terminal.js');
    initTerminal(
        /** @type {{ filterAndSort: any; toggleTable: any; closeAllFilterDropdowns: any; resetSortState: any; chartManager: any; onCommandExecuted: any; }} */ ({
            filterAndSort,
            toggleTable,
            closeAllFilterDropdowns,
            resetSortState,
            chartManager,
        })
    );

    const submitCommand = async (command) => {
        const input = /** @type {HTMLInputElement} */ (document.getElementById('terminalInput'));
        input.value = command;
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        await new Promise((resolve) => setTimeout(resolve, 0));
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

/**
 * @param {string} command
 * @param {{ tableVisible?: boolean; chartManager?: any; setupState?: (state: any) => void }} [options]
 */
async function runCommand(
    command,
    { tableVisible = false, chartManager: providedChartManager = null, setupState } = {}
) {
    const session = initTerminalSession(
        /** @type {{ tableVisible?: boolean; chartManager?: any; }} */ ({
            tableVisible,
            chartManager: providedChartManager,
            setupState,
        })
    );
    await session.submitCommand(command);
    return {
        filterAndSort: session.filterAndSort,
        chartManager: session.chartManager,
        toggleTable: session.toggleTable,
        closeAllFilterDropdowns: session.closeAllFilterDropdowns,
        resetSortState: session.resetSortState,
    };
}

function getLastTerminalMessage() {
    const output = document.querySelector('#terminalOutput pre:last-child');
    return output ? output.textContent : '';
}

describe('terminal date filters respect table visibility', () => {
    beforeEach(() => {
        jest.resetModules();
    });

    test('fits a stats table in scrollback on resize without reloading the data', async () => {
        const session = initTerminalSession();
        const output = document.getElementById('terminalOutput');
        const {
            getStatsText,
            renderAsciiTable,
        } = require('../../../js/transactions/terminalStats.js');
        const table = renderAsciiTable({
            headers: ['Metric', 'Value'],
            rows: [
                ['Total Transactions', '3,456'],
                ['Total Buy Amount', '$6,345,678.12'],
            ],
        });
        jest.mocked(getStatsText).mockResolvedValue(table);
        const original = window.ResizeObserver;
        const resize = jest.fn();
        window.ResizeObserver = class {
            constructor(callback) {
                resize.mockImplementation(callback);
            }
            observe = jest.fn();
            unobserve = jest.fn();
            disconnect = jest.fn();
        };
        output.style.padding = '0px';
        let width = 320;
        Object.defineProperty(output, 'clientWidth', { get: () => width });
        const probe = jest
            .spyOn(Object.getPrototypeOf(document.createElement('pre')), 'getBoundingClientRect')
            .mockReturnValue({ width: 1000 });
        try {
            await session.submitCommand('s transactions');
            const pre = output.querySelector('pre');
            expect(pre.textContent).toContain('$6,345,678.12');
            expect(
                Math.max(...pre.textContent.split('\n').map((line) => line.length))
            ).toBeLessThanOrEqual(31);
            width = 1200;
            resize([{ contentRect: { width } }]);
            expect(pre.textContent).toBe(table);
            expect(getStatsText).toHaveBeenCalledTimes(1);
        } finally {
            probe.mockRestore();
            window.ResizeObserver = original;
        }
    });

    test('rejects date filters when transaction table is hidden', async () => {
        // Single session with proper state initialization
        const session = initTerminalSession({ tableVisible: false });

        await session.submitCommand('2025');

        expect(session.filterAndSort).not.toHaveBeenCalled();
        expect(transactionState.chartDateRange).toEqual({ from: null, to: null });
        expect(getLastTerminalMessage()).toContain('Transaction table is hidden');
    }, 30000);

    test('applies date filters when transaction table is visible', async () => {
        const session = initTerminalSession({ tableVisible: true });

        await session.submitCommand('2025');

        expect(session.filterAndSort).toHaveBeenCalledTimes(1);
        expect(session.filterAndSort).toHaveBeenCalledWith('');
        expect(transactionState.chartDateRange).toEqual({
            from: '2025-01-01',
            to: '2025-12-31',
        });
        expect(getLastTerminalMessage()).toContain(
            'Applied date filter 2025 to transactions table.'
        );
    }, 30000);
});

describe('label command', () => {
    beforeEach(() => {
        jest.resetModules();
    });

    test('turns chart labels off and requests redraw', async () => {
        const chartManager = { update: jest.fn(), redraw: jest.fn() };
        // Ensure labels start as visible (default)
        const session = initTerminalSession(
            /** @type {{ tableVisible?: boolean; chartManager?: any; }} */ ({
                chartManager,
                setupState: (state) => {
                    state.showChartLabels = true;
                },
            })
        );

        await session.submitCommand('label');

        expect(transactionState.showChartLabels).toBe(false);
        expect(chartManager.redraw).toHaveBeenCalledTimes(1);
        expect(getLastTerminalMessage()).toContain('Chart labels are now hidden.');
    }, 30000);

    test('turns chart labels back on when already hidden', async () => {
        const chartManager = { update: jest.fn(), redraw: jest.fn() };
        await runCommand(
            'label',
            /** @type {{ tableVisible?: boolean; chartManager?: any; }} */ ({
                chartManager,
                setupState: (state) => {
                    state.showChartLabels = false;
                },
            })
        );

        expect(transactionState.showChartLabels).toBe(true);
        expect(chartManager.redraw).toHaveBeenCalledTimes(1);
        expect(getLastTerminalMessage()).toContain('Chart labels are now visible.');
    });
});

describe('allstock command clears ticker filters', () => {
    let chartManagerMock;

    beforeEach(() => {
        jest.resetModules();
        chartManagerMock = { update: jest.fn(), redraw: jest.fn() };
    });

    it('removes ticker filters and refreshes chart', async () => {
        const session = initTerminalSession(
            /** @type {{ tableVisible?: boolean; chartManager?: any; }} */ ({
                chartManager: chartManagerMock,
                setupState: (state) => {
                    state.compositionFilterTickers = ['ANET', 'GOOG'];
                    state.compositionAssetClassFilter = 'stock';
                    state.activeChart = 'composition';
                },
            })
        );

        // Ensure chart is visible in DOM
        document.getElementById('runningAmountSection').classList.remove('is-hidden');

        await session.submitCommand('allstock');

        expect(session.filterAndSort).toHaveBeenCalledWith('');
        expect(chartManagerMock.update).toHaveBeenCalled();
        expect(transactionState.compositionFilterTickers).toEqual([]);
        expect(transactionState.compositionAssetClassFilter).toBeNull();
    });

    it('preserves remaining non-ticker filter text in terminal input', async () => {
        const session = initTerminalSession(
            /** @type {{ tableVisible?: boolean; chartManager?: any; }} */ ({
                chartManager: chartManagerMock,
                setupState: (state) => {
                    state.activeFilterTerm = 'stock: ANET type:buy';
                    state.compositionFilterTickers = ['ANET'];
                    state.compositionAssetClassFilter = 'stock';
                    state.activeChart = 'composition';
                },
            })
        );

        await session.submitCommand('allstock');

        const terminalInput = /** @type {HTMLInputElement} */ (
            document.getElementById('terminalInput')
        );
        expect(terminalInput.value).toBe('type:buy');
        expect(session.filterAndSort).toHaveBeenCalledWith('type:buy');
    });
});

describe('Regression: DrawdownAbs Filter Commands', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        jest.resetModules();
    });

    test('filter command in drawdownAbs mode should process and clear input', async () => {
        // This test verifies that commands are processed correctly in drawdownAbs mode
        // Previously, a require() error threw inside command execution
        const chartManagerMock = { update: jest.fn(), redraw: jest.fn() };

        const session = initTerminalSession(
            /** @type {{ tableVisible?: boolean; chartManager?: any; }} */ ({
                tableVisible: true,
                chartManager: chartManagerMock,
                setupState: (state) => {
                    state.activeChart = 'drawdownAbs';
                    state.selectedCurrency = 'CNY'; // Non-USD to trigger the fixed code path
                    state.portfolioSeriesByCurrency = {
                        CNY: [
                            { date: '2024-01-01', value: 7000 },
                            { date: '2024-02-01', value: 7700 },
                        ],
                    };
                },
            })
        );

        document.getElementById('runningAmountSection').classList.remove('is-hidden');

        // Submit a filter command - should process without error
        const input = /** @type {HTMLInputElement} */ (document.getElementById('terminalInput'));
        input.value = 'AAA';
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        await new Promise((resolve) => setTimeout(resolve, 50));

        // Input clears immediately on Enter; verify the handler actually ran
        expect(input.value).toBe('');
        expect(session.filterAndSort).toHaveBeenCalledWith('AAA');
    });

    test('sequential filter commands should all process in drawdownAbs mode', async () => {
        const chartManagerMock = { update: jest.fn(), redraw: jest.fn() };

        const session = initTerminalSession(
            /** @type {{ tableVisible?: boolean; chartManager?: any; }} */ ({
                tableVisible: true,
                chartManager: chartManagerMock,
                setupState: (state) => {
                    state.activeChart = 'drawdownAbs';
                    state.selectedCurrency = 'CNY';
                    state.portfolioSeriesByCurrency = {
                        CNY: [
                            { date: '2024-01-01', value: 7000 },
                            { date: '2024-02-01', value: 7700 },
                        ],
                    };
                },
            })
        );

        document.getElementById('runningAmountSection').classList.remove('is-hidden');
        const input = /** @type {HTMLInputElement} */ (document.getElementById('terminalInput'));

        // First command
        input.value = 'AAA';
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        await new Promise((resolve) => setTimeout(resolve, 50));
        expect(input.value).toBe('');
        expect(session.filterAndSort).toHaveBeenCalledWith('AAA');

        // Second command (this was failing before the fix)
        input.value = '2025';
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        await new Promise((resolve) => setTimeout(resolve, 50));
        expect(input.value).toBe('');
        expect(chartManagerMock.update).toHaveBeenCalled();
        expect(document.getElementById('terminalOutput').textContent).toContain(
            'Applied date filter'
        );
    });
});

describe('updateTerminalCrosshair displays dateLabel correctly', () => {
    beforeEach(() => {
        jest.resetModules();
        document.body.innerHTML = `
            <div id="terminal"></div>
        `;
    });

    test('uses snapshot.dateLabel for the date display, not snapshot.label', () => {
        const { updateTerminalCrosshair } = require('../../../js/transactions/terminal.js');

        // Call with a snapshot that has dateLabel (the correct property)
        const snapshot = {
            time: Date.parse('2024-06-15'),
            dateLabel: '2024-06-15',
            series: [{ key: 'balance', label: 'Balance', color: '#4caf50', formatted: '$10,000' }],
            chartKey: 'contribution',
        };

        updateTerminalCrosshair(snapshot, null);

        // The overlay should now exist and show the date
        const dateElement = document.getElementById('terminalCrosshairDate');
        expect(dateElement).not.toBeNull();
        expect(dateElement.textContent).toBe('2024-06-15');
    });

    test('handles missing dateLabel gracefully', () => {
        const { updateTerminalCrosshair } = require('../../../js/transactions/terminal.js');

        const snapshot = {
            time: Date.parse('2024-06-15'),
            // dateLabel is missing
            series: [{ key: 'balance', label: 'Balance', color: '#4caf50', formatted: '$10,000' }],
            chartKey: 'contribution',
        };

        updateTerminalCrosshair(snapshot, null);

        const dateElement = document.getElementById('terminalCrosshairDate');
        expect(dateElement).not.toBeNull();
        expect(dateElement.textContent).toBe('');
    });

    test('hides overlay when snapshot is null', async () => {
        const { updateTerminalCrosshair } = require('../../../js/transactions/terminal.js');

        // First show the overlay
        updateTerminalCrosshair(
            {
                time: Date.parse('2024-06-15'),
                dateLabel: '2024-06-15',
                series: [],
                chartKey: 'contribution',
            },
            null
        );

        // Wait for the pending requestAnimationFrame to add the active class.
        // rAF callbacks run FIFO within a frame, so awaiting our own rAF
        // guarantees the show callback above has already run (a setTimeout(0)
        // races the rAF callback and is flaky under Stryker's sandbox).
        await new Promise((resolve) => requestAnimationFrame(resolve));

        const overlay = document.getElementById('terminalCrosshairOverlay');
        expect(overlay).not.toBeNull();
        expect(overlay.classList.contains('terminal-crosshair-active')).toBe(true);

        // Now hide it
        updateTerminalCrosshair(null, null);

        // Let any timers execute or sync logic run
        await new Promise((resolve) => setTimeout(resolve, 0));

        expect(overlay.classList.contains('terminal-crosshair-active')).toBe(false);
    });
});
