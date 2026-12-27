export const COMMAND_ALIASES = [
    'help',
    'h',
    'label',
    'l',
    'reset',
    'clear',
    'all',
    'alltime',
    'allstock',
    'stats',
    's',
    'transaction',
    't',
    'plot',
    'p',
    'abs',
    'absolute',
    'a',
    'percentage',
    'percent',
    'per',
    'stock',
    'etf',
    'from',
    'to',
    'zoom',
    'z',
    'summary',
    'beta',
    'yield',
    'rolling',
    'cumulative',
    'composition',
    'sectors',
    'geography',
    'marketcap',
];

export const STATS_SUBCOMMANDS = [
    'transactions',
    'holdings',
    'holdings-debug',
    'financial',
    'technical',
    'duration',
    'lifespan',
    'concentration',
    'cagr',
    'return',
    'ratio',
    'geography',
    'rates',
    'screen',
    'lookthrough',
];

export const PLOT_SUBCOMMANDS = [
    'balance',
    'performance',
    'composition',
    'composition-abs',
    'concentration',
    'pe',
    'fx',
    'drawdown',
    'rolling',
    'volatility',
    'beta',
    'yield',
    'sectors',
    'sectors-abs',
    'geography',
    'geography-abs',
    'marketcap',
    'marketcap-abs',
    'decision',
];

export const HELP_SUBCOMMANDS = ['filter'];

export const DECISION_COMMANDS = ['decision', 'dec'];

export const VALUATION_HORIZON_FLAG_MAP = {
    all: 'full',
    default: '2y',
};

export const VALUATION_HORIZON_FLAGS = Object.keys(VALUATION_HORIZON_FLAG_MAP);
