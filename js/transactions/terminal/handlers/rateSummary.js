const percent = (value) => (Number.isFinite(value) ? `${(value * 100).toFixed(2)}%` : 'n/a');
const dollars = (value) => `$${value.toFixed(2)}`;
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

function curveLines(curve, price) {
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
        `Reference 10y ${percent(curve.referenceTen)} · Market uses 10y and 3m`,
        'Parallel shift from market, including perpetuity',
        '                 Fair      CAGR     Scaled K',
        point('Reference', curve.reference),
        point('Market', curve.market),
        ...curve.parallel.map((row) => point(`${signed(row.bp)} bp`, row)),
        `Break-even vs ${dollars(price)}  ${shift === null ? 'outside ±300 bp' : signed(shift) + ' bp'}`,
    ];
}

function fresh(day, maxAge) {
    const age = Date.parse(new Date().toISOString().slice(0, 10)) - Date.parse(day);
    return age >= 0 && age <= maxAge * 86400000;
}

function unavailableReason(row, maxAge) {
    return row.error || (fresh(row.priceDate, maxAge) ? '' : 'Stale price');
}

function tickerLines(symbol, row, detail) {
    const { base, benchmarkStress: stress } = row;
    const kelly = `${percent(base.kelly)} → ${percent(row.dailyKelly)}`;
    if (!detail) {
        return [
            [
                symbol.padEnd(6),
                dollars(base.fair).padStart(9),
                dollars(stress[1].fair).padStart(9),
                dollars(stress[4].fair).padStart(9),
                kelly.padStart(16),
            ].join('  '),
        ];
    }
    return [
        `${symbol} · ${row.horizon}y · ${dollars(row.price)} on ${row.priceDate}`,
        `Fixed exits · Fair ${dollars(base.fair)} · CAGR ${percent(base.cagr)}`,
        `Scaled Kelly (${percent(row.cash)} → 3m)  ${kelly}`,
        `Benchmark ${percent(row.benchmark)} · Fair value by shift`,
        ...stress.slice(0, 3).map((v, i) => {
            const up = stress[5 - i];
            return `${v.bp} bp ${dollars(v.fair)}   +${up.bp} bp ${dollars(up.fair)}`;
        }),
        ...(row.curve ? curveLines(row.curve, row.price) : []),
    ];
}

function portfolioLines(symbols, maxAgeDays) {
    const held = [];
    const watchlist = [];
    const excluded = [];
    for (const [ticker, row] of Object.entries(symbols)) {
        const reason = unavailableReason(row, maxAgeDays);
        if (reason) {
            excluded.push(`${ticker}  ${reason}`);
        } else {
            const group = row.held ? held : watchlist;
            group.push(...tickerLines(ticker, row, false));
        }
    }
    const lines = [];
    const columns = 'Fair     −50 bp     +50 bp     Policy → 3m';
    if (held.length) {
        lines.push(`Held         ${columns}`, ...held);
    }
    if (watchlist.length) {
        lines.push(`Watchlist    ${columns}`, ...watchlist);
    }
    if (excluded.length) {
        lines.push('', ...excluded);
    }
    return lines;
}

export async function getRateSummary(args) {
    const tokens = args.filter(Boolean);
    if (tokens.length > 1) {
        return 'Usage: stats rates [ticker] | s rates [ticker]';
    }
    const symbol = tokens[0]?.toUpperCase();
    try {
        const response = await fetch('../data/rate_sensitivity.json', { cache: 'no-cache' });
        if (!response.ok) {
            return 'Rate report unavailable.';
        }
        const { rates, symbols, error, maxAgeDays } = await response.json();
        if (error || !fresh(rates.date, maxAgeDays)) {
            return error || 'Treasury data stale. Awaiting refresh.';
        }
        const lines = [
            ...ratesHeader(rates),
            'Sensitivity only · Long-term assumptions held fixed',
        ];
        if (symbol) {
            if (!Object.prototype.hasOwnProperty.call(symbols, symbol)) {
                return 'Unknown rate symbol. Run stats rates for coverage.';
            }
            const row = symbols[symbol];
            const reason = unavailableReason(row, maxAgeDays);
            lines.push(...(reason ? [`${symbol}  ${reason}`] : tickerLines(symbol, row, true)));
        } else {
            lines.push('Fixed exits · Benchmark ±50 bp · Scaled Kelly before caps');
            lines.push(...portfolioLines(symbols, maxAgeDays));
            lines.push('Detail  stats rates <ticker>  ·  s rates <ticker>');
        }
        return lines.join('\n');
    } catch {
        return 'Rate report unavailable.';
    }
}
