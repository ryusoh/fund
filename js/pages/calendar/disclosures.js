const types = new Set(['earnings_release', 'call', '10-Q', '10-K', '20-F', 'AGM']);

function validDay(value) {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
        return false;
    }
    const day = new Date(value);
    return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === value;
}

// Releases normally follow the close of the fiscal quarter. Prefer the
// issuer's open quarterly guidance when it is available for the next report.
function earningsQuarter(config, day) {
    const guidance = config.guidance_history?.find(
        (row) => row.period === 'Q' && row.status === 'open'
    );
    if ([1, 2, 3, 4].includes(guidance?.fiscalQuarter)) {
        return `Q${guidance.fiscalQuarter}`;
    }
    const fiscalEnd =
        config.model?.preferences?.fiscalEnds?.[0] ?? config.market?.consensus?.fy0?.fiscalEnd;
    if (!validDay(fiscalEnd)) {
        return 'ER';
    }
    const month = Number(day.slice(5, 7));
    const endMonth = Number(fiscalEnd.slice(5, 7));
    const elapsed = (month - endMonth + 11) % 12;
    return ['Q4', 'Q1', 'Q2', 'Q3'][Math.floor(elapsed / 3)];
}

function officialRow(symbol, event) {
    if (!types.has(event?.type) || (event.date !== null && !validDay(event.date))) {
        throw new Error('Invalid disclosure');
    }
    const source = event.source_url && new URL(event.source_url);
    if (
        (event.date && !source) ||
        (source && (source.protocol !== 'https:' || source.pathname === '/'))
    ) {
        throw new Error('Invalid disclosure source');
    }
    if (event.timezone !== null) {
        new Intl.DateTimeFormat('en', { timeZone: event.timezone }).resolvedOptions();
    }
    return {
        symbol,
        day: event.date,
        type: event.type,
        zone: event.timezone,
        link: source?.href,
        status: event.date ? 'Confirmed' : 'Unconfirmed',
    };
}

export function disclosureRows(config) {
    const rows = (config.disclosures ?? []).map((entry) => officialRow(config.symbol, entry));
    const estimate = config.market?.nextEarningsDate;
    if (validDay(estimate)) {
        rows.push({
            symbol: config.symbol,
            day: estimate,
            type: 'earnings_release',
            status: 'Vendor estimate',
        });
    }
    return rows.map((row) => ({
        ...row,
        period:
            row.day && ['earnings_release', 'call'].includes(row.type)
                ? earningsQuarter(config, row.day)
                : row.type,
    }));
}

async function getJson(path) {
    const response = await fetch(path, { signal: window.AbortSignal.timeout?.(5000) });
    if (!response.ok) {
        throw new Error('Unavailable');
    }
    return response.json();
}

export async function loadDisclosures(today) {
    const byDay = new Map();
    const { tickers } = await getJson('../data/analysis/index.json');
    const results = await Promise.allSettled(
        tickers.map(async ({ symbol, path }) => {
            if (path !== `../data/analysis/${symbol}.json` || !/^[A-Z0-9.-]+$/.test(symbol)) {
                throw new Error('Invalid ticker path');
            }
            const config = await getJson(path);
            if (config.symbol !== symbol) {
                throw new Error('Ticker mismatch');
            }
            const rows = disclosureRows(config).filter((row) => row.day && row.day >= today);
            const confirmed = rows.some((row) => row.type === 'earnings_release' && row.link);
            return rows.filter((row) => !confirmed || row.link);
        })
    );
    for (const result of results) {
        if (result.status !== 'fulfilled') {
            continue;
        }
        for (const { day, symbol, period } of result.value) {
            const items = byDay.get(day) ?? [];
            if (!items.some((item) => item.symbol === symbol && item.period === period)) {
                items.push({ symbol, period });
                byDay.set(day, items);
            }
        }
    }
    return byDay;
}

// Both renderers use the same pair of detail lines. Advancing on the CSS
// cycle keeps the two lines together and stops when the cell is removed.
export function renderDisclosure(cell, date, items, display = null) {
    const [, ticker, period] = cell.children;
    ticker.classList.add('disclosure-symbol');
    period.classList.add('disclosure-period');
    const frames = items.map(({ symbol, period }) => [symbol, period]);
    if (display?.showDetails) {
        frames.unshift([display.changeText, display.totalText]);
    }
    let index = 0;
    const show = () => {
        const [first, second] = frames[index];
        ticker.textContent = first;
        period.textContent = second;
    };
    show();
    if (frames.length > 1) {
        ticker.classList.add('disclosure-rotating');
        period.classList.add('disclosure-rotating');
        ticker.addEventListener('animationiteration', () => {
            index = (index + 1) % frames.length;
            show();
        });
    }
    const description = frames.map((frame) => frame.join(' ')).join(', ');
    cell.setAttribute('aria-label', `${date}, ${description}`);
}
