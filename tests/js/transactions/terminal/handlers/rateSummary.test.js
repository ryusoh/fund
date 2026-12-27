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
        rates,
        maxAgeDays: 4,
        price: 235,
        horizon: 7,
        priceDate: day,
        held: false,
        cash: 0.03,
        benchmark: 0.065,

        benchmarkStress: stress,
    };
    const curve = { referenceTen: 0.0496, breakEvenBp: 34.4, parallel: stress };
    const symbols = { ANET: { ...row, curve }, ABC: row, DEF: { error: 'Ineligible' } };

    async function run(command, payload, width = null) {
        const tickers = Object.keys(payload || {}).map((symbol) => ({
            symbol,
            path: `../data/analysis/${symbol}.json`,
        }));
        mockGlobalFetch(async (url) => {
            if (url === '../data/analysis/index.json') {
                return { ok: Boolean(payload), json: async () => ({ tickers }) };
            }
            const symbol = tickers.find((entry) => entry.path === url)?.symbol;
            const info = payload[symbol];
            return {
                ok: Boolean(info),
                json: async () => ({
                    symbol,
                    derived: {
                        fundamental: base,
                        marketAdjusted: { ...base, fair: 249, kelly: 0.01 },
                        rateSensitivity: info,
                    },
                }),
            };
        });
        const appendMessage = jest.fn();
        await executeCommand(command, { appendMessage });
        const [text, format] = appendMessage.mock.calls[0];
        return width ? format(width) : text;
    }

    afterEach(() => {
        global.fetch = original;
    });

    it('prints a dated overview and separates fixed exits from operating shocks', async () => {
        const report = symbols;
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
        expect(global.fetch).toHaveBeenCalledTimes(2);
        expect(detail).toContain('Fair $250.00 → $249.00');
        expect(detail).toContain('+34.4 bp');
        expect(detail).toContain('FY2033 research');
        expect(detail).toContain('-100 bp');
        expect(await run('stats rates ABC', report)).not.toContain('research');
        expect(await run('stats rates ABC extra', report)).toContain('Usage');
        expect(await run('s rates missing', report)).toContain('Unknown rate symbol');
    });

    it('reflows portfolio and detail rows from the loaded Treasury snapshot', async () => {
        const overview = await run('s rates', symbols, 38);
        expect(overview).toContain('Watchlist ANET');
        expect(overview).toContain('Kelly P → M 1.50% → 1.00%');
        expect(overview).toContain('DEF  Ineligible');
        const detail = await run('s rates anet', symbols, 34);
        expect(detail).toContain('$260.00');
        expect(detail).toContain('$240.00');
        expect(detail).toContain('Scaled K');
        expect(global.fetch).toHaveBeenCalledTimes(2);
        for (const [text, width] of [
            [overview, 38],
            [detail, 34],
        ]) {
            expect(Math.max(...text.split('\n').map((line) => line.length))).toBeLessThanOrEqual(
                width
            );
        }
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
        const text = await run('stats rates', mixed);
        expect(
            text
                .split('\n')
                .slice(4, 12)
                .map((line) => line.split(' ')[0])
        ).toEqual(['Held', 'ZZZ', 'MMM', 'Watchlist', 'AAA', 'BBB', '', 'CCC']);
        const onlyHeld = await run('s rates', { ZZZ: held });
        expect(onlyHeld).not.toContain('Watchlist');
    });

    it('keeps closed theses below all priced rows and available by ticker', async () => {
        const closed = { error: 'Thesis gate closed' };
        const report = { ABC: row, CBRS: closed, XYZ: row };
        const text = await run('s rates', report);
        expect(text).toMatch(/ABC .*\nXYZ .*\n\nCBRS  Thesis gate closed/);
        expect(await run('stats rates CBRS', report)).toContain('CBRS  Thesis gate closed');
    });

    it('withholds unavailable, malformed and stale observations', async () => {
        expect(await run('stats rates', null)).toContain('unavailable');
        expect(await run('stats rates', { ABC: null })).toContain('unavailable');
        expect(await run('s rates ABC', { ABC: { ...row, auto: { curve: {} } } })).toContain(
            'unavailable'
        );
        expect(await run('stats rates', { ABC: { error: 'No data' } })).toBe('ABC  No data');
        const old = '2000-01-01';
        expect(await run('stats rates', { ABC: { ...row, rates: { date: old } } })).toContain(
            'stale'
        );
        expect(await run('stats rates ABC', { ABC: { ...row, priceDate: old } })).toContain(
            'Stale price'
        );
        const outside = { ...row, curve: { ...curve, breakEvenBp: null } };
        expect(await run('stats rates ABC', { ABC: outside })).toContain('outside ±300 bp');
    });

    it('shows auto references and marks portfolio divergences without revaluing', async () => {
        const auto = {
            alerts: { growth: 'FY1 growth gap' },
            curve: { rf: 0.0288, erp: 0.05158, startErp: 0.0462, startBeta: 1.7, beta: 1.2 },
            probabilities: { applied: { bull: 0.2, base: 0.6, bear: 0.2 }, groups: 12 },
            consensus: { status: 'adopted', applied: 0.3 },
            growth: { baseEpsCagr: { prior: 0.15, applied: 0.16 } },
        };
        const payload = { ANET: { ...row, curve, auto, ratesOnly: base } };
        expect(await run('s rates', payload)).toContain('ANET*');
        const detail = await run('s rates ANET', payload);
        for (const expected of [
            'Policy → auto',
            'Rates alone · Fair $250.00',
            'Alert · FY1 growth gap',
            'Normalized Treasury 2.88%',
            '1.700 → 1.200',
            '30.00% · adopted',
            '20/60/20',
            '15.00% → 16.00%',
        ]) {
            expect(detail).toContain(expected);
        }
    });

    it('isolates failed ticker loads and mismatched observations after a scoped sync', async () => {
        const yesterday = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
        const text = await run('stats rates', {
            AAA: { ...row, rates: { ...rates, date: yesterday } },
            BBB: row,
            CCC: null,
            DDD: { ...row, rates: { ...rates, ten: 0.04 } },
            EEE: { ...row, benchmarkStress: [] },
        });
        expect(text).toContain('AAA  Different Treasury snapshot');
        expect(text).toContain('BBB   ');
        expect(text).toContain('CCC  Rate snapshot unavailable');
        expect(text).toContain('DDD  Different Treasury snapshot');
        expect(text).toContain('EEE  Rate snapshot unavailable');
    });
});
