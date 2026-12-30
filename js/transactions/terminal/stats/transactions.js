import { getNumberFormatter } from '../../../utils/formatting.js';
import { formatCurrency } from '../../utils.js';
import { transactionState } from '../../state.js';
import { renderAsciiTable } from './formatting.js';
import { logger } from '../../../utils/logger.js';

let statsDataCache = null;

function statsCurrency(requested) {
    const fx = transactionState.fxRatesByCurrency?.[requested];
    const date = fx?.sorted?.[fx.sorted.length - 1]?.date;
    const rate = fx?.map?.get(date);
    return Number.isFinite(rate) && rate > 0
        ? { currency: requested, rate }
        : { currency: 'USD', rate: 1 };
}

function fundingRate(day, currency) {
    if (currency === 'USD') {
        return 1;
    }
    const date = String(day ?? '').replace(
        /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/,
        (_, m, d, y) => `${y}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`
    );
    const fx = transactionState.fxRatesByCurrency[currency];
    const time = Date.parse(date);
    for (let n = 0; n <= 4 && Number.isFinite(time); n++) {
        const iso = new Date(time - n * 86400000).toISOString().slice(0, 10);
        const rate = fx.map.get(iso);
        if (Number.isFinite(rate) && rate > 0) {
            return rate;
        }
    }
    return NaN;
}

export async function getDynamicStatsText(currency = 'USD') {
    const transactions = transactionState.filteredTransactions || [];
    if (transactions.length === 0) {
        return '';
    }

    const requested =
        typeof currency === 'string' && currency.trim() ? currency.trim().toUpperCase() : 'USD';
    // Match the latest-rate snapshot used by the unfiltered transaction report.
    const { currency: display, rate } = statsCurrency(requested);
    const money = (value) => formatCurrency(value * rate, { currency: display });

    let totalBuy = 0;
    let totalSell = 0;
    let netInvested = 0;

    for (const t of transactions) {
        const rawAmt = parseFloat(t.netAmount);
        if (!Number.isFinite(rawAmt)) {
            continue;
        }
        const sell = t.orderType?.toLowerCase() === 'sell';
        // Legacy inputs carry only a magnitude and a side. New fills distinguish
        // gross turnover from signed external funding, including fees.
        const gross = Number.isFinite(t.tradeValue) ? t.tradeValue : Math.abs(rawAmt);
        const external = Number.isFinite(t.tradeValue) ? rawAmt : sell ? -gross : gross;
        if (external) {
            netInvested += external * fundingRate(t.tradeDate, display);
        }
        if (sell) {
            totalSell += gross;
        } else {
            totalBuy += gross;
        }
    }

    const rows = [
        ['Transactions', getNumberFormatter(undefined, 0, 0).format(transactions.length)],
        ['Total Buy', money(totalBuy)],
        ['Total Sell', money(totalSell)],
        [
            'Net Invested',
            Number.isFinite(netInvested)
                ? formatCurrency(netInvested, { currency: display })
                : 'N/A',
        ],
    ];

    const table = renderAsciiTable({
        title: 'FILTERED STATS',
        headers: [],
        rows,
        alignments: ['left', 'right'],
    });

    return `\n${table}\n`;
}

function _buildStatsRows(counts, values, selectedCurrency) {
    return [
        [
            'Total Transactions',
            getNumberFormatter(undefined, 0, 0).format(Number(counts.total_transactions || 0)),
        ],
        ['Buy Orders', getNumberFormatter(undefined, 0, 0).format(Number(counts.buy_orders || 0))],
        [
            'Sell Orders',
            getNumberFormatter(undefined, 0, 0).format(Number(counts.sell_orders || 0)),
        ],
        [
            'Total Buy Amount',
            formatCurrency(values.total_buy_amount || 0, { currency: selectedCurrency }),
        ],
        [
            'Total Sell Amount',
            formatCurrency(values.total_sell_amount || 0, { currency: selectedCurrency }),
        ],
        [
            'Net Contributions',
            formatCurrency(values.net_contributions || 0, { currency: selectedCurrency }),
        ],
        [
            'Realized Gain',
            formatCurrency(values.realized_gain || 0, { currency: selectedCurrency }),
        ],
    ];
}

async function _fetchStatsData() {
    if (!statsDataCache) {
        const response = await fetch('../data/output/transaction_stats.json');
        if (response.ok) {
            statsDataCache = await response.json();
        }
    }
    return statsDataCache;
}

function _renderStatsTable(data, normalizedCurrency) {
    const availableCurrencies = data.currency_values || {};
    const selectedCurrency = availableCurrencies[normalizedCurrency] ? normalizedCurrency : 'USD';
    const counts = data.counts || {};
    const values = availableCurrencies[selectedCurrency] || {};
    const rows = _buildStatsRows(counts, values, selectedCurrency);
    const table = renderAsciiTable({
        title: 'TRANSACTION STATS',
        headers: ['Metric', 'Value'],
        rows,
        alignments: ['left', 'right'],
    });
    const note = data.accounting
        ? '\nNet contributions at trade-date FX. Other amounts at closing FX.\nRealized gain is a FIFO estimate. Unknown fees treated as zero.'
        : '';
    return `
${table}${note}
`;
}

async function _fetchLegacyStats() {
    const response = await fetch('../data/output/transaction_stats.txt');
    if (!response.ok) {
        return 'Error loading transaction stats.';
    }
    return await response.text();
}

export async function getStatsText(currency = 'USD') {
    const normalizedCurrency =
        typeof currency === 'string' && currency.trim() ? currency.trim().toUpperCase() : 'USD';
    try {
        const statsData = await _fetchStatsData();
        if (statsData) {
            return _renderStatsTable(statsData, normalizedCurrency);
        }
    } catch (error) {
        logger.warn('Transactions stats processing failed:', error);
        // Fall through to legacy text fallback
    }

    try {
        return await _fetchLegacyStats();
    } catch (error) {
        logger.warn('Transactions stats processing failed:', error);
        return 'Error loading transaction stats.';
    }
}
