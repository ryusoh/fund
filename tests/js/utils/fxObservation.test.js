import { liveFxRates } from '@utils/fxObservation.js';

const day = '2026-03-10';
const rates = { USD: 1, CNY: 7 };

test('a legacy timestamp uses UTC calendar days across daylight saving time', () => {
    expect(liveFxRates({ rates, last_updated: '2026-03-06T00:00:00Z' }, day)).toEqual(rates);
    expect(liveFxRates({ rates, last_updated: '2026-03-05T23:59:59Z' }, day)).toEqual({ USD: 1 });
});

test.each(['2026-03-05', '2026-03-11', '2026-02-31', 'invalid', undefined])(
    'does not renew a bad original observation (%s) from the snapshot timestamps',
    (date) => {
        const snapshot = {
            rates,
            observations: { CNY: { date } },
            last_updated: '2026-03-10T00:00:00Z',
            retrievedAt: '2026-03-10T10:00:00Z',
        };
        expect(liveFxRates(snapshot, day)).toEqual({ USD: 1 });
    }
);

test.each([
    null,
    { rates },
    { rates, last_updated: 'invalid' },
    { rates, last_updated: day, base: 'EUR' },
    { rates: { USD: 2, CNY: 7 }, last_updated: day },
    { rates: { CNY: 0, JPY: -5, KRW: Infinity }, last_updated: day },
])('retains USD alone for unusable snapshots %j', (snapshot) => {
    expect(liveFxRates(snapshot, day)).toEqual({ USD: 1 });
});

test('ignores the oldest date when a particular currency has newer evidence', () => {
    expect(
        liveFxRates(
            {
                base: 'USD',
                rates: { ...rates, JPY: 150, KRW: 1300 },
                observations: { CNY: { date: day }, JPY: { date: '2026-03-05' } },
                last_updated: '2026-03-05T00:00:00Z',
            },
            day
        )
    ).toEqual(rates);
});
