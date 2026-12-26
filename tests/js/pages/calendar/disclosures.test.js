import {
    disclosureRows,
    loadDisclosures,
    renderDisclosure,
} from '../../../../js/pages/calendar/disclosures.js';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';

const event = {
    type: 'earnings_release',
    date: '2027-01-23',
    timezone: 'Asia/Taipei',
    source_url: 'https://example.org/releases/q1',
};
const config = {
    symbol: 'TEST',
    market: { nextEarningsDate: '2027-01-21' },
    disclosures: [event, { type: 'call', date: null, timezone: null, source_url: null }],
};

test('keeps official local dates and unknowns separate from vendor estimates', () => {
    const rows = disclosureRows(config);
    expect(rows.map((row) => [row.status, row.day])).toEqual([
        ['Confirmed', '2027-01-23'],
        ['Unconfirmed', null],
        ['Vendor estimate', '2027-01-21'],
    ]);
    for (const change of [
        { date: '2027-02-31' },
        { source_url: 'javascript:void(0)' },
        { source_url: null },
        { type: 'other' },
        { timezone: 'invalid' },
    ]) {
        expect(() =>
            disclosureRows({ ...config, disclosures: [{ ...event, ...change }] })
        ).toThrow();
    }
});

function mockTickers(configs) {
    const tickers = Object.keys(configs).map((symbol) => ({
        symbol,
        path: `../data/analysis/${symbol}.json`,
    }));
    return mockGlobalFetch(async (path) => {
        const ticker = tickers.find((item) => item.path === path);
        const data = ticker ? configs[ticker.symbol] : { tickers };
        return { ok: Boolean(data), json: async () => data };
    });
}

test('loads future days in ticker order, skipping missing, duplicate, stale and undated events', async () => {
    const market = {
        nextEarningsDate: event.date,
        consensus: { fy0: { fiscalEnd: '2026-12-31' } },
    };
    const fetchMock = mockTickers({
        TEST: {
            ...config,
            disclosures: [...config.disclosures, { ...event, type: 'call' }],
            guidance_history: [{ period: 'Q', status: 'open', fiscalQuarter: 1 }],
        },
        TWO: { symbol: 'TWO', market },
        THREE: { symbol: 'THREE', disclosures: [{ ...event, type: 'AGM', date: '2027-03-04' }] },
        OLD: { symbol: 'OLD', market: { nextEarningsDate: '2027-01-19' } },
        MISS: null,
        MISMATCH: config,
        'bad/path': config,
    });
    const days = await loadDisclosures('2027-01-20');
    expect(fetchMock).toHaveBeenCalledTimes(7);
    expect([...days]).toEqual([
        [
            event.date,
            [
                { symbol: 'TEST', period: 'Q1' },
                { symbol: 'TWO', period: 'Q4' },
            ],
        ],
        ['2027-03-04', [{ symbol: 'THREE', period: 'AGM' }]],
    ]);
    expect(await loadDisclosures(event.date)).toEqual(days);
});

test.each([
    ['2027-02-24', '2026-10-31', 'Q1'],
    ['2027-02-04', '2027-06-25', 'Q2'],
    ['2027-11-05', '2027-12-31', 'Q3'],
    ['2027-02-24', '2027-01-31', 'Q4'],
    ['2027-02-24', null, 'ER'],
])('uses the completed fiscal quarter for %s with year end %s', (date, yearEnd, expected) => {
    const rows = disclosureRows({
        symbol: 'TEST',
        market: { nextEarningsDate: date },
        model: { preferences: { fiscalEnds: [yearEnd] } },
    });
    expect(rows[0].period).toEqual(expected);
});

test.each([1, 2, 3, 4])(
    'cycles %i ticker and quarter pairs in just two lines below the date',
    (count) => {
        const items = Array.from({ length: count }, (_, index) => ({
            symbol: 'TEST' + index,
            period: 'Q' + (index + 1),
        }));
        const cell = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        cell.innerHTML = '<tspan>23</tspan><tspan x="21"></tspan><tspan x="21"></tspan>';
        renderDisclosure(cell, event.date, items);
        expect(cell.children).toHaveLength(3);
        const [day, ticker, period] = Array.from(cell.children);
        expect(day.textContent).toBe('23');
        expect(ticker.getAttribute('x')).toBe('21');
        expect(ticker.classList.contains('disclosure-rotating')).toBe(count > 1);
        expect(cell.getAttribute('aria-label')).toContain(items[count - 1].symbol);
        for (const item of [...items, items[0]]) {
            expect([ticker.textContent, period.textContent]).toEqual([item.symbol, item.period]);
            ticker.dispatchEvent(new Event('animationiteration'));
        }
    }
);

test('toggles disclosures with P&L, skips empty future months and stops at the last report', async () => {
    jest.useFakeTimers();
    jest.setSystemTime(new Date('2027-01-21T15:00:00Z'));
    window.history.replaceState({}, '', '/calendar/?renderer=dom');
    document.body.innerHTML = `
        <div id="calendar-container"><div id="cal-heatmap"></div></div>
        <button id="cal-prev"></button><button id="cal-today"></button><button id="cal-next"></button>`;
    const entries = ['2026-11-02', '2026-12-01', '2027-01-21'].map((date) => ({
        date,
        dailyChange: 1,
        total: 101,
        valueUSD: 0.01,
    }));
    const getCalendarData = jest.fn(async () => ({
        processedData: entries,
        byDate: new Map(entries.map((entry) => [entry.date, entry])),
        rates: { USD: 1 },
    }));
    jest.doMock('@services/dataService.js', () => ({ getCalendarData }));
    jest.doMock('@ui/responsive.js', () => ({ initCalendarResponsiveHandlers: jest.fn() }));
    jest.doMock('@ui/currencyToggleManager.js', () => ({
        initCurrencyToggle: jest.fn(),
        getStoredCurrency: jest.fn(),
        applyCurrencySelection: jest.fn(),
    }));
    mockTickers({
        TEST: { symbol: 'TEST', market: { nextEarningsDate: '2027-01-21' } },
        LATE: { symbol: 'LATE', market: { nextEarningsDate: '2027-03-02' } },
        LAST: { symbol: 'LAST', market: { nextEarningsDate: '2027-04-04' } },
    });
    try {
        const { initCalendar } = require('@pages/calendar/index.js');
        await initCalendar();
        const click = (id) => {
            document.getElementById(id).click();
            jest.advanceTimersByTime(400);
        };
        const symbols = () =>
            Array.from(document.querySelectorAll('.disclosure-symbol'), (el) => el.textContent);
        const months = () =>
            Array.from(document.querySelectorAll('.domcal-month-label'), (el) => el.textContent);
        jest.advanceTimersByTime(100);
        expect(symbols()).toEqual([]);
        click('cal-today');
        expect(symbols()[0]).toContain('$');
        document.querySelector('.disclosure-symbol').dispatchEvent(new Event('animationiteration'));
        expect(symbols()).toEqual(['TEST']);
        click('cal-next');
        expect(months()).toEqual(['Mar 2027']);
        expect(symbols()).toEqual(['LATE']);
        click('cal-next');
        expect(months()).toEqual(['Mar 2027', 'Apr 2027']);
        expect(document.getElementById('cal-next').hasAttribute('disabled')).toBe(true);
        click('cal-prev');
        expect(months()).toEqual(['Mar 2027']);
        click('cal-prev');
        expect(months()).toEqual(['Nov 2026', 'Dec 2026', 'Jan 2027']);
        click('cal-today');
        expect(symbols()).toEqual([]);
        expect(getCalendarData).toHaveBeenCalledTimes(1);
    } finally {
        jest.useRealTimers();
        document.body.replaceChildren();
        window.history.replaceState({}, '', '/');
    }
});
