import {
    readRateSnapshot,
    rateComparison,
    percent,
    dollars,
} from '../../../utils/valuationRates.js';

const signed = (value) => `${value > 0 ? '+' : ''}${value}`;

function ratesHeader(rates) {
    const levels = `3m ${percent(rates.cash)}  10y ${percent(rates.ten)}  20y ${percent(rates.twenty)}`;
    const lines = [`US Treasury · ${rates.date}   ${levels}`];
    if (rates.changeBp) {
        const { cash, ten, twenty } = rates.changeBp;
        lines.push(
            `vs ${rates.previousDate} (bp)   3m ${signed(cash)}  10y ${signed(ten)}  20y ${signed(twenty)}`
        );
    }
    return lines;
}

function curveLines({ curve, price, fundamental, marketAdjusted }) {
    const point = (name, row) =>
        [
            name.padEnd(10),
            dollars(row.fair).padStart(9),
            percent(row.cagr).padStart(8),
            percent(row.kelly).padStart(9),
        ].join('  ');
    const shift = curve.breakEvenBp;
    return [
        'ANET · FY2033 research curve (#959) · 7y',
        `Reference 10y ${percent(curve.referenceTen)} · Market uses 10y and 3m yields`,
        'Parallel shift from market, including perpetuity',
        '                 Fair      CAGR   Scaled K',
        point('Policy', fundamental),
        point('Market', marketAdjusted),
        ...curve.parallel.map((row) => point(`${signed(row.bp)} bp`, row)),
        `Break-even vs ${dollars(price)}  ${shift === null ? 'outside ±300 bp' : signed(shift) + ' bp'}`,
    ];
}

function referenceLines({ auto, ratesOnly }) {
    if (!auto) {
        return [];
    }
    const { curve, consensus, probabilities } = auto;
    const lines = [];
    if (ratesOnly) {
        lines.push(
            `Rates alone · Fair ${dollars(ratesOnly.fair)} · Kelly ${percent(ratesOnly.kelly)}`
        );
    }
    if (curve) {
        lines.push(
            `Normalized Treasury ${percent(curve.rf)} · ERP ${percent(curve.startErp)} → ${percent(curve.erp)}`,
            `Operating beta ${curve.startBeta.toFixed(3)} → ${curve.beta.toFixed(3)}`
        );
    }
    if (consensus?.status) {
        const value = Number.isFinite(consensus.applied) ? ` ${percent(consensus.applied)}` : '';
        lines.push(`Base near-term growth${value} · ${consensus.status}`);
    }
    for (const [field, series] of Object.entries(auto.growth || {})) {
        lines.push(`${field} ${percent(series.prior)} → ${percent(series.applied)}`);
    }
    if (probabilities) {
        const odds = ['bull', 'base', 'bear']
            .map((k) => Math.round(probabilities.applied[k] * 100))
            .join('/');
        lines.push(`Bull/base/bear ${odds} · ${probabilities.groups} evidence groups`);
    }
    return lines;
}

function tickerLines(symbol, row, detail) {
    const { fundamental: base, marketAdjusted, benchmarkStress: stress } = row;
    const kelly = `${percent(base.kelly)} → ${percent(marketAdjusted.kelly)}`;
    if (!detail) {
        return [
            [
                (symbol + (Object.keys(row.auto?.alerts || {}).length ? '*' : '')).padEnd(6),
                dollars(base.fair).padStart(9),
                dollars(marketAdjusted.fair).padStart(9),
                dollars(stress[1].fair).padStart(9),
                dollars(stress[4].fair).padStart(9),
                kelly.padStart(16),
            ].join('  '),
        ];
    }
    return [
        `${symbol} · ${row.horizon}y · Cash ${percent(row.cash)} → 3m`,
        rateComparison(row),
        ...referenceLines(row),
        `Fixed exits · Benchmark ${percent(row.benchmark)} · Fair value by shift`,
        ...stress.slice(0, 3).map((v, i) => {
            const up = stress[5 - i];
            return `${String(v.bp).padStart(4)} bp ${dollars(v.fair).padStart(8)}   ${signed(up.bp).padStart(4)} bp ${dollars(up.fair).padStart(8)}`;
        }),
        ...(row.curve ? curveLines(row) : []),
    ];
}

function portfolioLines(symbols, rates) {
    const held = [];
    const watchlist = [];
    const excluded = [];
    for (const [ticker, row] of Object.entries(symbols)) {
        const reason =
            row.error ||
            (['date', 'cash', 'ten', 'twenty'].some((key) => row.rates[key] !== rates[key])
                ? 'Different Treasury snapshot'
                : '');
        if (reason) {
            excluded.push(`${ticker}  ${reason}`);
        } else {
            const group = row.held ? held : watchlist;
            group.push(...tickerLines(ticker, row, false));
        }
    }
    const lines = [];
    const columns = 'Policy     Market     −50 bp     +50 bp       Kelly P → M';
    if (held.length) {
        lines.push(`Held       ${columns}`, ...held);
    }
    if (watchlist.length) {
        lines.push(`Watchlist  ${columns}`, ...watchlist);
    }
    if (excluded.length) {
        lines.push('', ...excluded);
    }
    return lines;
}

async function fetchJson(path) {
    const response = await fetch(path, { cache: 'no-cache' });
    if (!response.ok) {
        throw new Error('Rate report unavailable');
    }
    return response.json();
}

function validShocks(points) {
    return (
        points?.length === 6 &&
        [-100, -50, -25, 25, 50, 100].every(
            (bp, i) => points[i]?.bp === bp && Number.isFinite(points[i].fair)
        )
    );
}

async function loadRow({ symbol, path }) {
    try {
        const config = await fetchJson(path);
        if (config.symbol === symbol) {
            const row = readRateSnapshot(config.derived);
            if (
                !('fundamental' in row) ||
                (validShocks(row.benchmarkStress) &&
                    (!row.curve || validShocks(row.curve.parallel)))
            ) {
                return [symbol, row];
            }
        }
    } catch {
        // Other tickers remain available when a single file fails to load.
    }
    return [symbol, { error: 'Rate snapshot unavailable' }];
}

export async function getRateSummary(args) {
    const tokens = args.filter(Boolean);
    if (tokens.length > 1) {
        return 'Usage: stats rates [ticker] | s rates [ticker]';
    }
    const symbol = tokens[0]?.toUpperCase();
    try {
        const { tickers } = await fetchJson('../data/analysis/index.json');
        const entries = tickers.filter((entry) => !symbol || entry.symbol === symbol);
        if (!entries.length) {
            return 'Unknown rate symbol. Run stats rates for coverage.';
        }
        const symbols = Object.fromEntries(await Promise.all(entries.map(loadRow)));
        const rates = Object.values(symbols)
            .map((row) => row.rates)
            .filter(Boolean)
            .sort((a, b) => b.date.localeCompare(a.date))[0];
        if (!rates) {
            return Object.entries(symbols)
                .map(([ticker, row]) => `${ticker}  ${row.error}`)
                .join('\n');
        }
        const lines = [
            ...ratesHeader(rates),
            Object.values(symbols).some((row) => row.auto)
                ? 'Market includes auto estimates · * divergence or data alert'
                : 'Rate sensitivity · Fixed thesis inputs',
        ];
        if (symbol) {
            lines.push(...tickerLines(symbol, symbols[symbol], true));
        } else {
            lines.push('Fair USD · Fixed exits at benchmark ±50 bp · Scaled Kelly before caps');
            lines.push(...portfolioLines(symbols, rates));
            lines.push('Detail  stats rates <ticker>  ·  s rates <ticker>');
        }
        return lines.join('\n');
    } catch {
        return 'Rate report unavailable.';
    }
}
