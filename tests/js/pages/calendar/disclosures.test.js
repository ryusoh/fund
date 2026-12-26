import { disclosureRows, renderDisclosures } from '../../../../js/pages/calendar/disclosures.js';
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

test('renders disclosures in date order and reports incomplete coverage', async () => {
    const dialog = document.createElement('dialog');
    dialog.innerHTML = '<p role="status"></p><ol></ol>';
    const tickers = ['TEST', 'MISS'].map((symbol) => ({
        symbol,
        path: `../data/analysis/${symbol}.json`,
    }));
    const fetchMock = mockGlobalFetch(async (path) => ({
        ok: !path.includes('MISS'),
        json: async () => (path.includes('index') ? { tickers } : config),
    }));
    await renderDisclosures(dialog);
    expect(dialog.querySelector('p').textContent).toContain('1 unavailable');
    expect(dialog.querySelector('li').textContent).toContain('Vendor estimate');
    expect(dialog.querySelector('a').href).toBe(event.source_url);
    expect(dialog.querySelector('li:last-child').textContent).toContain('Date TBD');
    expect(dialog.textContent).toContain('Asia/Taipei');
    fetchMock.mockRejectedValue(new Error('offline'));
    await renderDisclosures(dialog);
    expect(dialog.textContent).toContain('unavailable');
    expect(dialog.querySelectorAll('li')).toHaveLength(0);
});

test('opens on demand and isolates the calendar navigation keys', async () => {
    document.body.innerHTML =
        '<button id="open-disclosures">Open</button><dialog id="disclosures"><p role="status"></p><ol></ol></dialog>';
    const dialog = document.querySelector('dialog');
    dialog.showModal = jest.fn();
    const loader = mockGlobalFetch(async () => ({ ok: true, json: async () => ({ tickers: [] }) }));
    jest.isolateModules(() => {
        require('../../../../js/pages/calendar/disclosures.js');
    });
    expect(loader).not.toHaveBeenCalled();
    document.getElementById('open-disclosures').click();
    expect(dialog.showModal).toHaveBeenCalled();
    const handler = jest.fn();
    window.addEventListener('keydown', handler);
    dialog.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'ArrowLeft' }));
    window.removeEventListener('keydown', handler);
    expect(handler).not.toHaveBeenCalled();
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(dialog.textContent).toContain('No dates published');
    document.body.replaceChildren();
});
