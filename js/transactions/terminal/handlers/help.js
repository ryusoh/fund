import { HELP_SUBCOMMANDS } from '../constants.js';
import { formatDefinitionRows, wrapTerminalText } from '../textWrap.js';

/**
 * @param {Array<{ label: string, description: string, notes?: string[] }>} items
 * @returns {string}
 */
function renderHelpItems(items) {
    const rows = /** @type {Array<[string, string]>} */ (
        items.map((item) => [item.label, item.description])
    );
    const { lines, descriptionColumn } = formatDefinitionRows(rows);
    const noteIndent = ' '.repeat(descriptionColumn);
    const output = [];
    items.forEach((item, index) => {
        output.push(lines[index]);
        for (const note of item.notes || []) {
            output.push(noteIndent + note);
        }
    });
    return output.join('\n');
}

export function handleHelpCommand(args, { appendMessage }) {
    if (args.length === 0) {
        // Show main help
        const mainHelp = renderHelpItems([
            {
                label: 'stats (s)',
                description: 'Statistics commands',
                notes: [
                    'Use "stats" or "s" for subcommands',
                    'Subcommands: transactions, holdings, financial, technical, duration, lifespan, concentration, cagr, return, ratio, geography, rates, screen',
                    'Examples: stats lifespan, s cagr, stats concentration, s screen, stats rates, s rates ANET',
                ],
            },
            {
                label: 'plot (p)',
                description: 'Chart commands',
                notes: [
                    'Use "plot" or "p" for subcommands',
                    'Subcommands: balance, performance, drawdown, rolling, volatility, beta, yield, composition, composition-abs, sectors, sectors-abs, geography, geography-abs, marketcap, marketcap-abs, concentration, pe, fx, decision (dec)',
                    'Examples: plot balance, p performance, plot drawdown, plot rolling, plot volatility, plot beta, plot yield, plot composition 2023, plot composition abs 2023, plot sectors, plot sectors abs, plot geography, plot geography abs, plot marketcap, plot marketcap abs, plot concentration, plot pe, plot fx, plot decision, p dec GOOG, p dec GOOG all, p dec GOOG default',
                ],
            },
            { label: 'transaction (t)', description: 'Toggle the transaction table visibility' },
            {
                label: 'zoom (z)',
                description: 'Toggle terminal zoom (expand to take over chart area)',
            },
            { label: 'summary', description: 'Show summary of the currently active chart' },
            { label: 'all', description: 'Show all data (remove filters and date ranges)' },
            { label: 'reset', description: 'Restore full transaction list and show table/chart' },
            { label: 'clear', description: 'Clear the terminal screen' },
            {
                label: 'help (h)',
                description: 'Show this help message',
                notes: ['Use "help filter" for filter commands'],
            },
        ]);
        const result =
            `Available commands:\n${mainHelp}\n\n` +
            'Hint: Press Tab to auto-complete command names and subcommands\n\n' +
            'Any other input is treated as a filter for the transaction table\n' +
            "When a chart is active, you can use simplified date commands like '2023', '2023q1', 'from:2023q2' (or 'f:2023q2'), '2022:2023'";
        appendMessage(wrapTerminalText(result));
    } else {
        const subcommand = args[0].toLowerCase();
        let result = '';
        switch (subcommand) {
            case 'filter':
                result =
                    'Usage: <filter>:<value>\n\nAvailable filters:\n' +
                    renderHelpItems([
                        {
                            label: 'type',
                            description: 'Filter by order type (buy or sell).',
                            notes: ['Example: type:buy'],
                        },
                        {
                            label: 'security',
                            description: 'Filter by security ticker.',
                            notes: ['Example: security:NVDA or s:NVDA'],
                        },
                        {
                            label: 'min',
                            description: 'Show transactions with a net amount greater than value.',
                            notes: ['Example: min:1000'],
                        },
                        {
                            label: 'max',
                            description: 'Show transactions with a net amount less than value.',
                            notes: ['Example: max:5000'],
                        },
                        {
                            label: 'stock',
                            description: 'Show individual stock positions (excludes ETFs/funds).',
                            notes: ['Example: stock'],
                        },
                        {
                            label: 'etf',
                            description:
                                'Show ETF/mutual fund positions (excludes individual stocks).',
                            notes: ['Example: etf'],
                        },
                        {
                            label: 'abs/a',
                            description:
                                'When composition, sectors, geography, or marketcap chart is open, switch to absolute view.',
                            notes: ['Example: abs'],
                        },
                        {
                            label: 'per',
                            description:
                                'When absolute view is open, switch back to percentage view.',
                            notes: ['Example: per'],
                        },
                        {
                            label: 'alltime',
                            description: 'Clear chart date filters without touching other filters.',
                            notes: ['Example: alltime'],
                        },
                        {
                            label: 'allstock',
                            description: 'Clear composition ticker filters (show all holdings).',
                            notes: ['Example: allstock'],
                        },
                    ]) +
                    '\n\nDate filters (when chart is active):\n' +
                    renderHelpItems([
                        {
                            label: 'from:YYYY or f:YYYY',
                            description: 'Filter from year (e.g., from:2022 or f:2022)',
                        },
                        { label: 'to:YYYY', description: 'Filter to year (e.g., to:2023)' },
                        { label: 'YYYY:YYYY', description: 'Filter year range (e.g., 2022:2023)' },
                        { label: 'YYYYqN', description: 'Filter by quarter (e.g., 2023q1)' },
                        {
                            label: 'YYYYqN:YYYYqN',
                            description: 'Filter between two quarters (e.g., 2022q1:2023q2)',
                        },
                        {
                            label: 'from:YYYYqN or f:YYYYqN',
                            description: 'Filter from quarter (e.g., from:2022q3)',
                        },
                        { label: 'qN', description: 'Quarter of the current range (e.g., q2)' },
                        {
                            label: 'from:qN or f:qN',
                            description: 'From the start of that quarter (e.g., f:q3)',
                        },
                        {
                            label: 'to:qN',
                            description: 'To the end of that quarter (e.g., to:q4)',
                        },
                    ]) +
                    '\n\nChart label toggle:\n' +
                    renderHelpItems([
                        {
                            label: 'label (l)',
                            description:
                                'Toggle chart labels (start/end annotations, FX/composition hover panels).',
                            notes: ['Example: label'],
                        },
                    ]) +
                    '\n\nExclusions:\n' +
                    renderHelpItems([
                        {
                            label: '-<keyword>',
                            description:
                                'Exclude transactions matching a ticker, order type, or trade date.',
                            notes: [
                                'Examples: -AAPL, -2024, -sell',
                                'Combine with filters: type:buy -MSFT',
                            ],
                        },
                    ]) +
                    '\n\nAny text not part of a command is used for a general text search.';
                break;
            default:
                result = `Unknown help subcommand: ${subcommand}\nAvailable: ${HELP_SUBCOMMANDS.join(', ')}`;
                break;
        }
        appendMessage(wrapTerminalText(result));
    }
}
