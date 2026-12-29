import { fitReport } from '../tableLayout.js';
import { transactionState, isTransactionDataReady, whenTransactionDataReady } from '../../state.js';
import {
    getStatsText,
    getHoldingsText,
    getHoldingsDebugText,
    getCagrText,
    getAnnualReturnText,
    getRatioText,
    getDurationStatsText,
    getLifespanStatsText,
    getConcentrationText,
    getFinancialStatsText,
    getTechnicalStatsText,
} from '../../terminalStats.js';
import { fitGeography, getGeographySummaryText } from './geographySummary.js';
import { getLookthroughSummaryText } from './lookthroughSummary.js';
import { getRateSummary } from './rateSummary.js';
import { getScreenerSummaryText } from './screenerSummary.js';
import { STATS_SUBCOMMANDS } from '../constants.js';
import { formatDefinitionRows, measureTerminalChars, wrapTerminalText } from '../textWrap.js';

const STATS_DISPATCH = {
    transactions: () => getStatsText(transactionState.selectedCurrency || 'USD'),
    holdings: () => getHoldingsText(transactionState.selectedCurrency || 'USD'),
    'holdings-debug': () => getHoldingsDebugText(),
    financial: () => getFinancialStatsText(),
    technical: () => getTechnicalStatsText(),
    cagr: () => getCagrText(),
    return: () => getAnnualReturnText(),
    ratio: () => getRatioText(),
    duration: () => getDurationStatsText(),
    lifespan: () => getLifespanStatsText(),
    concentration: () => getConcentrationText(),
    geography: () => getGeographySummaryText(),
    rates: getRateSummary,
    screen: (extraArgs) => getScreenerSummaryText(extraArgs),
    lookthrough: () => getLookthroughSummaryText(),
};

export async function handleStatsCommand(args, { appendMessage }) {
    if (args.length === 0) {
        // Show stats help
        const { lines } = formatDefinitionRows([
            ['stats transactions', 'Show transaction statistics'],
            ['stats holdings', 'Show current holdings'],
            ['stats financial', 'Show market data for current holdings'],
            ['stats technical', 'Show technical indicators (price, ranges, averages)'],
            ['stats duration', 'Show value-weighted holding ages'],
            ['stats lifespan', 'Show holding lifespans for open and closed tickers'],
            ['stats concentration', 'Show Herfindahl concentration & effective holdings'],
            ['stats cagr', 'Show CAGR based on TWRR series'],
            ['stats return', 'Show annual returns for portfolio and benchmarks'],
            ['stats ratio', 'Show Sharpe, Sortino, CAPM alpha, beta, and info ratio'],
            ['stats geography', 'Show geographic allocation by continent/region'],
            [
                'stats rates [ticker]',
                'Show Treasury yields and rate sensitivity (s rates [ticker])',
            ],
            ['stats screen', 'Show weekly public Munger quality & fat-pitch screen'],
            ['stats lookthrough', 'Show look-through holding-company earnings & FCF'],
        ]);
        const result =
            `Stats commands:\n${lines.join('\n')}\n` +
            '\nUsage: stats <subcommand> or s <subcommand>';
        appendMessage(wrapTerminalText(result));
        return;
    }

    // Stats builders read transactionState directly; if the initial page load
    // is still in flight they would compute from empty state.
    if (!isTransactionDataReady()) {
        appendMessage('Loading portfolio data...');
        await whenTransactionDataReady();
    }

    const subcommand = args[0].toLowerCase();
    let result;

    if (Object.prototype.hasOwnProperty.call(STATS_DISPATCH, subcommand)) {
        result = await STATS_DISPATCH[subcommand](args.slice(1));
    } else {
        result = `Unknown stats subcommand: ${subcommand}\nAvailable: ${STATS_SUBCOMMANDS.join(', ')}`;
    }

    if (typeof result === 'function') {
        appendMessage(result(measureTerminalChars()), result);
    } else if (result?.includes('\n') && ['geography', 'screen'].includes(subcommand)) {
        const fit = subcommand === 'geography' ? fitGeography : fitReport;
        const format = (width) => fit(result, width);
        appendMessage(format(measureTerminalChars()), format);
    } else if (result) {
        appendMessage(result);
    }
}
