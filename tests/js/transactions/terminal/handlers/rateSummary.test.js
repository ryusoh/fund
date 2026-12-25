import { executeCommand } from '../../../../../js/transactions/terminal/commands.js';
import { mockGlobalFetch } from '@tests/helpers/mockGlobalFetch.js';

describe('Treasury sensitivity reports', () => {
    const original = global.fetch;
    const day = new Date().toISOString().slice(0, 10);
    const rates = {
        date: day,
        cash: 0.04,
        ten: 0.05,
        twenty: 0.054,
        previousDate: '2026-01-01',
        changeBp: { cash: 0, ten: 1, twenty: -1 },
    };
    const base = { fair: 250, cagr: 0.074, kelly: 0.015 };
    const stress = [-100, -50, -25, 25, 50, 100].map((bp) => ({ ...base, bp, fair: 250 - bp / 5 }));
    const row = {
        base,
        price: 235,
        horizon: 7,
        priceDate: day,
        held: false,
        cash: 0.03,
        benchmark: 0.065,
        dailyKelly: 0.01,
        benchmarkStress: stress,
    };
    const curve = { reference: base, market: base, breakEvenBp: 34.4, parallel: stress };
    const symbols = { ANET: { ...row, curve }, ABC: row, DEF: { error: 'Ineligible' } };

    async function run(command, payload) {
        mockGlobalFetch(async () => ({ ok: Boolean(payload), json: async () => payload }));
        const appendMessage = jest.fn();
        await executeCommand(command, { appendMessage });
        return appendMessage.mock.calls[0][0];
    }

    afterEach(() => {
        global.fetch = original;
    });

    it('prints a dated overview and separates fixed exits from operating shocks', async () => {
        const report = { rates, symbols, maxAgeDays: 4 };
        const text = await run('stats rates', report);
        expect(await run('s rates', report)).toBe(text);
        expect(text).toContain('stats rates <ticker>');
        expect(text).toContain('ANET');
        expect(text).toContain('1.50% → 1.00%');
        expect(text).toContain('Ineligible');
        expect(text).toContain('10y +1');
        expect(text).toContain('$260.00');
        const detail = await run('s RATES anet', report);
        expect(await run('stats rates ANET', report)).toBe(detail);
        expect(detail).toContain('+34.4 bp');
        expect(detail).toContain('FY2033 research');
        expect(detail).toContain('-100 bp');
        expect(await run('stats rates ABC', report)).not.toContain('research');
        expect(await run('stats rates ABC extra', report)).toContain('Usage');
        expect(await run('s rates missing', report)).toContain('Unknown rate symbol');
    });

    it('shows holdings before the watchlist in index order, with exclusions last', async () => {
        const held = { ...row, held: true };
        const mixed = {
            AAA: row,
            ZZZ: held,
            CCC: { held: true, error: 'Thesis gate closed' },
            BBB: row,
            MMM: held,
        };
        const text = await run('stats rates', { rates, maxAgeDays: 4, symbols: mixed });
        expect(
            text
                .split('\n')
                .slice(4, 12)
                .map((line) => line.split(' ')[0])
        ).toEqual(['Held', 'ZZZ', 'MMM', 'Watchlist', 'AAA', 'BBB', '', 'CCC']);
        const onlyHeld = await run('s rates', { rates, maxAgeDays: 4, symbols: { ZZZ: held } });
        expect(onlyHeld).not.toContain('Watchlist');
    });

    it('keeps closed theses below all priced rows and available by ticker', async () => {
        const closed = { error: 'Thesis gate closed' };
        const report = { rates, maxAgeDays: 4, symbols: { ABC: row, CBRS: closed, XYZ: row } };
        const text = await run('s rates', report);
        expect(text).toMatch(/ABC .*\nXYZ .*\n\nCBRS  Thesis gate closed/);
        expect(await run('stats rates CBRS', report)).toContain('CBRS  Thesis gate closed');
    });

    it('withholds unavailable, malformed and stale observations', async () => {
        expect(await run('stats rates', null)).toContain('unavailable');
        expect(await run('stats rates', {})).toContain('unavailable');
        expect(await run('stats rates', { error: 'No data' })).toBe('No data');
        const old = '2000-01-01';
        expect(await run('stats rates', { rates: { date: old }, maxAgeDays: 4 })).toContain(
            'stale'
        );
        const stale = { rates, maxAgeDays: 4, symbols: { ABC: { ...row, priceDate: old } } };
        expect(await run('stats rates ABC', stale)).toContain('Stale price');
        const outside = { ...row, curve: { ...curve, breakEvenBp: null } };
        expect(
            await run('stats rates ABC', { rates, maxAgeDays: 4, symbols: { ABC: outside } })
        ).toContain('outside ±300 bp');
    });
});
