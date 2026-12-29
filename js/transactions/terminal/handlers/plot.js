import {
    transactionState,
    setActiveChart,
    setChartDateRange,
    isTransactionDataReady,
    whenTransactionDataReady,
    isPerformanceDataReady,
} from '../../state.js';
import {
    updateContextYearFromRange,
    parseDateRange,
    formatDateRange,
    parseSimplifiedDateRange,
} from '../dateUtils.js';
import {
    getPerformanceSnapshotLine,
    getCompositionSnapshotLine,
    getFxSnapshotLine,
    getDrawdownSnapshotLine,
    getContributionSummaryText,
    getConcentrationSnapshotText,
    getPESnapshotLine,
    getRollingSnapshotLine,
    getVolatilitySnapshotLine,
    getSectorsSnapshotLine,
    getGeographySnapshotLine,
    getMarketcapSnapshotLine,
    getBetaSnapshotLine,
    getYieldSnapshotLine,
} from '../snapshots.js';
import { ensureFilteredPricesLoaded } from '../../dataLoader.js';
import { chartNeedsPerformanceSeries, ensureChartData } from '../../chart/dataRequirements.js';
import { toggleZoom, getZoomState } from '../../zoom.js';
import { DECISION_COMMANDS, PLOT_SUBCOMMANDS, VALUATION_HORIZON_FLAGS } from '../constants.js';
import { handleAnalysisCommand } from './analysis.js';
import { showOnlyTerminalPane } from '../../paneVisibility.js';
import { formatDefinitionRows, wrapTerminalText } from '../textWrap.js';
const TWRR_MESSAGE =
    'Time-weighted return (TWRR) estimates growth in the equity portfolio from its first close. The daily calculation assumes contributions at the open and withdrawals at the close.\n\n' +
    'Daily growth = (closing value + withdrawals + gross distributions + internal cash) / (prior close + contributions). We chain these factors, credit distributions on ex-dates and deduct reinvestment costs once. Index lines show price returns. The latest live point can be provisional.';

const ROLLING_EXPLANATION =
    'Rolling returns show the investment performance for a fixed period (1 year) ending on each day. This provides a "rolling" window of performance that helps identify consistency over time and smooths out the dependency on a single arbitrary start date, offering a clearer view of historical return volatility.';

const VOLATILITY_EXPLANATION =
    'Each point uses 90 consecutive US trading sessions. We multiply the sample standard deviation of daily returns by the square root of 252. A gap restarts the window. Provisional prices are excluded.';

const BETA_EXPLANATION =
    'This chart compares the portfolio with the S&P 500 price index over 6 months (126 trading days). Beta divides their covariance by market variance. A beta of 1 means that a 1% market move corresponds on average to a 1% move in the portfolio. The ratios table uses adjusted SPY returns over its full matched history.';

const YIELD_EXPLANATION =
    'The line applies the previous 365 days of distributions per share to the holdings on each date and divides by their market value. The bars show gross income earned over those 365 days using shares held before each ex-date.';

function chartPeriod(range) {
    const label = formatDateRange(range);
    return Boolean(range.from) === Boolean(range.to) ? `for ${label}` : label;
}

function getBaseSubcommand(subcmd) {
    const prefixes = ['composition', 'sectors', 'geography', 'marketcap', 'drawdown'];
    for (const prefix of prefixes) {
        if (subcmd.startsWith(prefix)) {
            return prefix;
        }
    }
    return subcmd;
}

export async function handlePlotCommand(args, { appendMessage, chartManager }) {
    if (args.length === 0) {
        const { lines: commandLines } = formatDefinitionRows([
            ['plot balance', 'Show contribution/balance chart'],
            ['plot performance', 'Show TWRR performance chart'],
            ['plot drawdown', 'Show underwater drawdown chart (percentage)'],
            ['plot drawdown abs', 'Show drawdown chart with absolute values'],
            ['plot rolling', 'Show 1-Year rolling returns chart'],
            ['plot volatility', 'Show 90-session annualized rolling volatility chart'],
            ['plot beta', 'Show 6-Month rolling portfolio Beta vs S&P 500'],
            ['plot yield', 'Show portfolio forward yield (%) and TTM income ($)'],
            ['plot composition', 'Show portfolio composition chart (percent view)'],
            ['plot composition abs', 'Show composition chart with absolute values'],
            ['plot sectors', 'Show sector allocation chart (percent view)'],
            ['plot sectors abs', 'Show sector allocation chart with absolute values'],
            ['plot geography', 'Show geography allocation chart (percent view)'],
            ['plot geography abs', 'Show geography allocation chart with absolute values'],
            ['plot marketcap', 'Show market cap composition chart (percent view)'],
            ['plot marketcap abs', 'Show market cap composition chart with absolute values'],
            ['plot concentration', 'Show portfolio concentration (HHI) chart'],
            ['plot pe', 'Show weighted average P/E ratio chart'],
            ['plot fx', 'Show FX rate chart for the selected base currency'],
            ['plot decision (dec)', 'Show the decision board or a ticker chart'],
        ]);
        const { lines: usageLines } = formatDefinitionRows(
            [
                ['balance', '[year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['performance', '[year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['drawdown', '[abs] [year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['composition', '[abs] [year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['sectors', '[abs] [year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['geography', '[abs] [year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['marketcap', '[abs] [year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['concentration', '[year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['pe', '[year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['fx', '[year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['rolling', '[year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['beta', '[year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                ['yield', '[year|quarter|qN] | [from <...>] | [<...> to <...>]'],
                [
                    'decision',
                    `[<TICKER>] [${VALUATION_HORIZON_FLAGS.join('|')}|date] (alias: dec, e.g. p dec NVDA 2026q3)`,
                ],
            ],
            { separator: ' ' }
        );
        const result =
            `Plot commands:\n${commandLines.join('\n')}\n\n` +
            `Usage: plot <subcommand> or p <subcommand>\n${usageLines.join('\n')}`;
        appendMessage(wrapTerminalText(result));
        return;
    }

    const subcommand = args[0].toLowerCase();
    const rawArgs = args.slice(1);

    if (DECISION_COMMANDS.includes(subcommand)) {
        if (getZoomState()) {
            await toggleZoom();
        }
        await handleAnalysisCommand(rawArgs, { appendMessage });
        return;
    }

    // Summaries read transactionState directly; if the initial page load is
    // still in flight they would render "(no data for selected range)".
    if (!isTransactionDataReady()) {
        appendMessage('Loading portfolio data...');
        await whenTransactionDataReady();
    }

    if (getZoomState()) {
        await toggleZoom();
    }

    // Performance-family charts read transactionState.performanceSeries, which
    // is loaded lazily (ensurePerformanceSeries) to keep it off the boot path.
    const baseSubcommand = getBaseSubcommand(subcommand);
    if (chartNeedsPerformanceSeries(baseSubcommand)) {
        const dataReady = ensureChartData(baseSubcommand);
        if (!isPerformanceDataReady()) {
            appendMessage('Loading performance data...');
        }
        await dataReady;
    }

    const isAbsoluteSubcommand = (subcmd) => {
        return subcmd.endsWith('-abs') || subcmd.endsWith('abs') || subcmd.endsWith('absolute');
    };

    const getExistingChartRange = () => {
        const current = /** @type {{ from?: string | null, to?: string | null }} */ (
            transactionState.chartDateRange || {}
        );
        return { from: current.from || null, to: current.to || null };
    };

    const applyDateArgs = (tokens) => {
        const normalizedTokens = tokens
            .map((token) => (typeof token === 'string' ? token.trim() : ''))
            .filter((token) => token.length > 0);

        if (normalizedTokens.length === 0) {
            return getExistingChartRange();
        }

        const firstTokenLower = normalizedTokens[0].toLowerCase();
        if (normalizedTokens.length === 1 && ['all', 'reset', 'clear'].includes(firstTokenLower)) {
            const clearedRange = { from: null, to: null };
            setChartDateRange(clearedRange);
            updateContextYearFromRange(clearedRange);
            return clearedRange;
        }

        let range = parseDateRange(normalizedTokens);
        if (!range.from && !range.to && normalizedTokens.length === 1) {
            range = parseSimplifiedDateRange(normalizedTokens[0]);
        }

        if (!range.from && !range.to) {
            return getExistingChartRange();
        }
        setChartDateRange(range);
        updateContextYearFromRange(range);
        return range;
    };

    const getCompositionTokensAndMode = () => {
        let useAbsolute = isAbsoluteSubcommand(subcommand);
        let rangeTokens = [...rawArgs];
        if (!useAbsolute && rangeTokens.length > 0) {
            const maybeMode = rangeTokens[0].toLowerCase();
            if (maybeMode === 'abs' || maybeMode === 'absolute') {
                useAbsolute = true;
                rangeTokens = rangeTokens.slice(1);
            }
        }
        return { useAbsolute, rangeTokens };
    };

    const getSnapshotFn = (baseChartKey, useAbsolute) => {
        if (baseChartKey === 'drawdown') {
            return async () => {
                await ensureFilteredPricesLoaded();
                return getDrawdownSnapshotLine({ includeHidden: true, isAbsolute: useAbsolute });
            };
        }
        const snapshotFnMap = {
            composition: getCompositionSnapshotLine,
            sectors: getSectorsSnapshotLine,
            geography: getGeographySnapshotLine,
            marketcap: getMarketcapSnapshotLine,
        };
        return snapshotFnMap[baseChartKey];
    };

    const toggleCompositionChart = (targetChart) => {
        setActiveChart(targetChart);
        const section = showOnlyTerminalPane('plot');
        if (section) {
            chartManager.update();
        }
    };

    const buildCompositionResultMsg = (baseChartKey, useAbsolute, dateRange, typeName) => {
        const isAbs = useAbsolute ? ' (absolute)' : '';
        if (baseChartKey === 'drawdown') {
            return `Showing drawdown${isAbs} chart ${chartPeriod(dateRange)}.`;
        }
        return `Showing ${typeName}${isAbs} chart ${chartPeriod(dateRange)}.`;
    };

    const handleCompositionStyleChart = async (baseChartKey) => {
        const { useAbsolute, rangeTokens } = getCompositionTokensAndMode();
        const dateRange = applyDateArgs(rangeTokens);
        const targetChart = useAbsolute ? baseChartKey + 'Abs' : baseChartKey;
        const section = document.getElementById('runningAmountSection');
        const isActive = transactionState.activeChart === targetChart;
        const isVisible = section && !section.classList.contains('is-hidden');

        const typeNameMap = {
            sectors: 'sector allocation',
            geography: 'geography allocation',
            marketcap: 'market cap allocation',
        };
        const typeName = typeNameMap[baseChartKey] || baseChartKey;

        if (isActive && isVisible && rangeTokens.length === 0) {
            setActiveChart(null);
            if (section) {
                section.classList.add('is-hidden');
            }
            appendMessage(`Hidden ${typeName} chart.`);
            return;
        }

        toggleCompositionChart(targetChart);
        let result = buildCompositionResultMsg(baseChartKey, useAbsolute, dateRange, typeName);

        const suffix = useAbsolute ? ' Abs' : '';
        const labelPrefix = baseChartKey.charAt(0).toUpperCase() + baseChartKey.slice(1) + suffix;

        const snapshotFn = getSnapshotFn(baseChartKey, useAbsolute);
        const snapshot = await snapshotFn({ labelPrefix });
        if (snapshot) {
            result += `\n${snapshot}`;
        }

        appendMessage(result);
    };

    const handleNonCompositionStyleChart = async (subcmd, dateRange) => {
        const chartHandlers = {
            balance: {
                key: 'contribution',
                hiddenName: 'contribution chart.',
                getSummary: async () =>
                    await getContributionSummaryText(transactionState.chartDateRange),
                getBaseMsg: (dRange) => `Showing contribution chart ${chartPeriod(dRange)}.`,
                getSnap: async () => null,
            },
            performance: {
                key: 'performance',
                hiddenName: 'performance chart.',
                getSummary: async () => null,
                getBaseMsg: (dRange) =>
                    `Showing performance chart ${chartPeriod(dRange)}.\n\n${wrapTerminalText(TWRR_MESSAGE)}`,
                getSnap: async () => getPerformanceSnapshotLine({ includeHidden: true }),
                appendSnapDoubleNewline: true,
            },
            fx: {
                key: 'fx',
                hiddenName: 'FX rate chart.',
                getSummary: async () => null,
                getBaseMsg: (dRange) => `Showing FX rate chart ${chartPeriod(dRange)}.`,
                getSnap: async () => getFxSnapshotLine(),
            },
            concentration: {
                key: 'concentration',
                hiddenName: 'concentration chart.',
                getSummary: async () => null,
                getBaseMsg: (dRange) => `Showing concentration (HHI) chart ${chartPeriod(dRange)}.`,
                getSnap: async () => await getConcentrationSnapshotText(),
            },
            pe: {
                key: 'pe',
                hiddenName: 'P/E ratio chart.',
                getSummary: async () => null,
                getBaseMsg: (dRange) =>
                    `Showing weighted average P/E ratio chart ${chartPeriod(dRange)}.`,
                getSnap: async () => await getPESnapshotLine(),
            },
            rolling: {
                key: 'rolling',
                hiddenName: '1-Year rolling returns chart.',
                getSummary: async () => null,
                getBaseMsg: (dRange) =>
                    `Showing 1-Year rolling returns chart ${chartPeriod(dRange)}.\n\n${wrapTerminalText(ROLLING_EXPLANATION)}`,
                getSnap: async () => getRollingSnapshotLine(),
                appendSnapDoubleNewline: true,
            },
            volatility: {
                key: 'volatility',
                hiddenName: '90-session annualized rolling volatility chart.',
                getSummary: async () => null,
                getBaseMsg: (dRange) =>
                    `Showing 90-session annualized rolling volatility chart ${chartPeriod(dRange)}.\n\n${wrapTerminalText(VOLATILITY_EXPLANATION)}`,
                getSnap: async () => getVolatilitySnapshotLine(),
                appendSnapDoubleNewline: true,
            },
            beta: {
                key: 'beta',
                hiddenName: 'portfolio beta chart.',
                getSummary: async () => null,
                getBaseMsg: (dRange) =>
                    `Showing 6-Month rolling portfolio beta chart ${chartPeriod(dRange)}.\n\n${wrapTerminalText(BETA_EXPLANATION)}`,
                getSnap: async () => await getBetaSnapshotLine(),
                appendSnapDoubleNewline: true,
            },
            yield: {
                key: 'yield',
                hiddenName: 'dividend yield and income chart.',
                getSummary: async () => null,
                getBaseMsg: (dRange) =>
                    `Showing dividend yield and income chart ${chartPeriod(dRange)}.\n\n${wrapTerminalText(YIELD_EXPLANATION)}`,
                getSnap: async () => await getYieldSnapshotLine(),
                appendSnapDoubleNewline: true,
            },
        };

        const handler = chartHandlers[subcmd];
        if (!handler) {
            appendMessage(
                `Unknown plot subcommand: ${subcmd}\nAvailable: ${PLOT_SUBCOMMANDS.join(', ')}`
            );
            return;
        }

        const section = document.getElementById('runningAmountSection');
        const isAct = transactionState.activeChart === handler.key;
        const isVis = section && !section.classList.contains('is-hidden');

        if (isAct && isVis) {
            setActiveChart(null);
            if (section) {
                section.classList.add('is-hidden');
            }
            appendMessage(`Hidden ${handler.hiddenName}`);
        } else {
            setActiveChart(handler.key);
            if (showOnlyTerminalPane('plot')) {
                chartManager.update();
            }

            let result = handler.getBaseMsg(dateRange);
            const summary = await handler.getSummary();
            if (summary) {
                result += `\n${summary}`;
            }

            const snap = await handler.getSnap();
            if (snap) {
                result += handler.appendSnapDoubleNewline ? `\n\n${snap}` : `\n${snap}`;
            }
            appendMessage(result);
        }
    };

    if (['composition', 'sectors', 'geography', 'marketcap', 'drawdown'].includes(baseSubcommand)) {
        await handleCompositionStyleChart(baseSubcommand);
        return;
    }

    const dateRange = applyDateArgs(rawArgs);
    await handleNonCompositionStyleChart(subcommand, dateRange);
}
