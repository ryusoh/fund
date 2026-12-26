const labels = new Map([
    ['earnings_release', 'Earnings release'],
    ['call', 'Earnings call'],
    ['10-Q', '10-Q filing'],
    ['10-K', '10-K filing'],
    ['20-F', '20-F filing'],
    ['AGM', 'Annual meeting'],
]);

function validDay(value) {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
        return false;
    }
    const day = new Date(value);
    return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === value;
}

function officialRow(symbol, event) {
    if (!labels.has(event?.type) || (event.date !== null && !validDay(event.date))) {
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
        title: labels.get(event.type),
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
            title: 'Earnings release',
            status: 'Vendor estimate',
        });
    }
    return rows;
}

async function getJson(path) {
    const response = await fetch(path);
    if (!response.ok) {
        throw new Error('Unavailable');
    }
    return response.json();
}

async function loadRows() {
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
            return disclosureRows(config);
        })
    );
    const rows = results.flatMap((item) => (item.status === 'fulfilled' ? item.value : []));
    rows.sort(
        (a, b) =>
            (a.day ?? '9999-12-31').localeCompare(b.day ?? '9999-12-31') ||
            a.symbol.localeCompare(b.symbol)
    );
    return { rows, missing: results.filter((item) => item.status === 'rejected').length };
}

function renderRow(row) {
    const item = document.createElement('li');
    const date = document.createElement('strong');
    date.textContent = row.day ?? 'Date TBD';
    const text = document.createElement('span');
    text.textContent = `${row.symbol} · ${row.title}${row.zone ? ' · ' + row.zone : ''}`;
    const status = document.createElement(row.link ? 'a' : 'span');
    if (row.link) {
        status.setAttribute('href', row.link);
        status.setAttribute('target', '_blank');
        status.setAttribute('rel', 'noopener noreferrer');
    }
    status.textContent = row.status;
    item.append(date, text, status);
    return item;
}

export async function renderDisclosures(dialog) {
    const status = dialog.querySelector('[role="status"]');
    const list = dialog.querySelector('ol');
    status.textContent = 'Loading dates…';
    list.replaceChildren();
    try {
        const { rows, missing } = await loadRows();
        const message = rows.length
            ? 'Issuer dates use local time where available.'
            : 'No dates published.';
        status.textContent = missing ? `Incomplete coverage · ${missing} unavailable` : message;
        list.replaceChildren(...rows.map(renderRow));
    } catch {
        status.textContent = 'Disclosure calendar unavailable.';
    }
}

const dialog = document.querySelector('#disclosures');
const trigger = document.querySelector('#open-disclosures');
if (trigger && dialog instanceof window.HTMLDialogElement) {
    dialog.addEventListener('keydown', (event) => event.stopPropagation());
    trigger.addEventListener('click', () => {
        dialog.showModal();
        void renderDisclosures(dialog);
    });
}
