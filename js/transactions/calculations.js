import { parseCSVLine } from './utils.js';

// Cache for split adjustments to avoid O(N×M) Date object creation
const splitAdjustmentCache = new Map();
let cachedSplitHistory = null;

function tradeDay(value) {
    if (!value.includes('/')) {
        return value;
    }
    const [month, day, year] = value.split('/');
    return `${year}-${month.padStart(2, '0')}-${day.padStart(2, '0')}`;
}

function splitSymbol(symbol) {
    return symbol.replace(/[\s-]+/g, '').toUpperCase();
}

export function getSplitAdjustment(splitHistory, symbol, transactionDate) {
    if (splitHistory !== cachedSplitHistory) {
        splitAdjustmentCache.clear();
        cachedSplitHistory = splitHistory;
    }
    const cacheKey = `${symbol}|${transactionDate}`;
    if (splitAdjustmentCache.has(cacheKey)) {
        return splitAdjustmentCache.get(cacheKey);
    }

    const key = splitSymbol(symbol);
    const txYYYYMMDD = tradeDay(transactionDate);

    let result = 1.0;

    for (let i = 0; i < splitHistory.length; i++) {
        const split = splitHistory[i];
        if (splitSymbol(split.symbol) === key && split.splitDate > txYYYYMMDD) {
            result *= split.splitMultiplier;
        }
    }

    splitAdjustmentCache.set(cacheKey, result);
    return result;
}

export function clearSplitAdjustmentCache() {
    splitAdjustmentCache.clear();
    cachedSplitHistory = null;
}

export function applyTransactionFIFO(lots, transaction, splitHistory) {
    const newLots = new Array(lots.length);
    for (let i = 0; i < lots.length; i += 1) {
        newLots[i] = { ...lots[i] };
    }
    let realizedGainDelta = 0;

    const quantity = parseFloat(transaction.quantity);
    const price = parseFloat(transaction.price);
    if (!Number.isFinite(quantity) || !Number.isFinite(price) || quantity <= 0) {
        return { lots: newLots, realizedGainDelta: 0 };
    }

    const isBuy = transaction.orderType.toLowerCase() === 'buy';
    const adjustment = getSplitAdjustment(
        splitHistory,
        transaction.security,
        transaction.tradeDate
    );

    if (isBuy) {
        const adjustedQuantity = quantity * adjustment;
        const cost = Number.isFinite(transaction.internalCash)
            ? -transaction.internalCash
            : quantity * price + (transaction.fee ?? 0);
        const adjustedPrice = cost / adjustedQuantity;
        newLots.push({ qty: adjustedQuantity, price: adjustedPrice });
    } else {
        const adjustedSellQuantity = quantity * adjustment;
        let sellQty = adjustedSellQuantity;
        let costOfSoldShares = 0;

        while (sellQty > 0 && newLots.length > 0) {
            const lot = newLots[0];
            const qtyFromLot = Math.min(sellQty, lot.qty);

            costOfSoldShares += qtyFromLot * lot.price;
            lot.qty -= qtyFromLot;
            sellQty -= qtyFromLot;

            if (lot.qty < 1e-8) {
                newLots.shift();
            }
        }
        const proceeds = quantity * price - (transaction.fee ?? 0);
        realizedGainDelta = proceeds - costOfSoldShares;
    }

    return { lots: newLots, realizedGainDelta };
}

export function computeRunningTotals(transactions, splitHistory) {
    const securityStates = new Map();
    const runningTotalsById = new Map();
    let cumulativeNetAmount = 0;

    // Bolt: Cache parsed timestamps in a Map to avoid O(N log N) Date instantiations
    // and prevent mutating the original transaction objects
    const tsCache = new Map();
    const getTs = (t) => {
        let ts = tsCache.get(t);
        if (ts === undefined) {
            ts = new Date(t.tradeDate).getTime();
            tsCache.set(t, ts);
        }
        return ts;
    };

    const chronologicalTransactions = [...transactions].sort(
        (a, b) => getTs(a) - getTs(b) || a.transactionId - b.transactionId
    );

    // Use explicit index-based for loop instead of .forEach() to prevent closure allocation and reduce GC overhead
    for (let i = 0; i < chronologicalTransactions.length; i += 1) {
        const transaction = chronologicalTransactions[i];
        const security = transaction.security;
        const currentState = securityStates.get(security) || { lots: [], totalRealizedGain: 0 };

        const { lots: newLots, realizedGainDelta } = applyTransactionFIFO(
            currentState.lots,
            transaction,
            splitHistory
        );

        const newState = {
            lots: newLots,
            totalRealizedGain: currentState.totalRealizedGain + realizedGainDelta,
        };
        securityStates.set(security, newState);

        let totalShares = 0;
        for (let j = 0; j < newState.lots.length; j += 1) {
            totalShares += newState.lots[j].qty;
        }
        const netAmount = Number.parseFloat(transaction.netAmount);
        const normalizedNetAmount = Number.isFinite(netAmount) ? netAmount : 0;
        cumulativeNetAmount += normalizedNetAmount;

        runningTotalsById.set(transaction.transactionId, {
            shares: totalShares,
            amount: cumulativeNetAmount,
            portfolio: cumulativeNetAmount,
        });
    }

    // Use direct for...of loop over Map.values() instead of Array.from().reduce()
    // to avoid intermediate array allocation and reduce garbage collection overhead
    let totalRealizedGain = 0;
    for (const s of securityStates.values()) {
        totalRealizedGain += s.totalRealizedGain;
    }
    return Object.assign(runningTotalsById, { totalRealizedGain });
}

function tradePrincipal(values, columns, flow, quantity, price, row) {
    const source = values[columns.source]?.trim();
    const ex = values[columns.date]?.trim();
    const debit = values[columns.amount]?.trim();
    if (!source && !ex && !debit) {
        return quantity * price;
    }
    const amount = Number(debit);
    const validSource =
        source === 'Broker'
            ? Number.isFinite(amount) && amount > 0
            : source === 'Inferred' && !debit;
    if (
        !validSource ||
        flow !== 'internal' ||
        values[1].trim().toLowerCase() !== 'buy' ||
        !(price > 0 && quantity > 0 && Number.isFinite(price * quantity)) ||
        !validExDate(ex, values[0])
    ) {
        throw new Error(`Invalid reinvestment on trade row ${row}`);
    }
    return debit ? amount : quantity * price;
}

function validExDate(ex, trade) {
    return (
        ex &&
        Number.isFinite(Date.parse(ex)) &&
        new Date(ex).toISOString().slice(0, 10) === ex &&
        ex <= tradeDay(trade)
    );
}

export function parseCSV(csvText) {
    const lines = csvText.trim().split('\n');
    const headers = parseCSVLine(lines[0]).map((name) => name.trim().toLowerCase());
    const feeIndex = headers.indexOf('fee');
    const flowIndex = headers.indexOf('cashflow type');
    const columns = {
        amount: headers.indexOf('reinvestment amount'),
        source: headers.indexOf('reinvestment source'),
        date: headers.indexOf('reinvestment ex date'),
    };
    const transactions = [];
    for (let i = 1; i < lines.length; i += 1) {
        const values = parseCSVLine(lines[i]);
        if (values.length >= 5) {
            const quantity = parseFloat(values[3]) || 0;
            const price = parseFloat(values[4]) || 0;
            const fee = Number(values[feeIndex]?.trim() || 0);
            const flow = values[flowIndex]?.trim().toLowerCase() || 'external';
            if (!Number.isFinite(fee) || fee < 0 || !['internal', 'external'].includes(flow)) {
                throw new Error(`Invalid fee or cashflow type on trade row ${i + 1}`);
            }
            const side = values[1].trim().toLowerCase();
            const principal = tradePrincipal(values, columns, flow, quantity, price, i + 1);
            const settlement = principal * (side === 'sell' ? 1 : -1) - fee;
            transactions.push({
                tradeDate: values[0],
                orderType: values[1],
                security: values[2],
                quantity: values[3],
                price: values[4],
                tradeValue: principal,
                netAmount: (flow === 'internal' || price === 0 ? 0 : -settlement).toString(),
                ...(fee ? { fee } : {}),
                ...(flow === 'internal' ? { internalCash: settlement } : {}),
                transactionId: i - 1,
            });
        }
    }
    return transactions;
}
