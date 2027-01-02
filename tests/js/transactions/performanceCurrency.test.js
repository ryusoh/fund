import { _parsePerformancePayload } from '../../../js/transactions/dataLoader.js';
import { performancePoints, liveWealth } from '../../../js/transactions/performanceCurrency.js';
import { sessionReturns } from '../../../js/transactions/sessionReturns.js';
import { transactionState } from '../../../js/transactions/state.js';

const series = [
    { date: '2026-01-05', value: 1, wealth: { CNY: 1 } },
    { date: '2026-01-06', value: 1, wealth: { CNY: 16 / 15 }, closingFx: { CNY: 8 } },
];

test('fund deposits cross currency boundaries without earning overnight FX', () => {
    const raw = _parsePerformancePayload({ '^LZ': series })['^LZ'];
    const points = performancePoints(raw, 'USD', 'CNY');
    expect(sessionReturns(points)[0].value).toBeCloseTo(1 / 15, 12);
    expect(performancePoints(raw, 'USD', 'USD').map((p) => p.value)).toEqual([1, 1]);
    expect(raw).toEqual(series);
    expect(liveWealth(raw.at(-1), 1.1, { CNY: 9 })).toEqual({
        wealth: { CNY: expect.closeTo(1.32, 10) },
    });
    expect(liveWealth({ value: 1 }, 1.1, {})).toEqual({});
    expect(liveWealth(raw.at(-1), 1.1, {})).toEqual({ wealth: {} });
    expect(
        performancePoints(
            [...series, { date: '2026-01-07', value: 1.1, provisional: true, wealth: {} }],
            'USD',
            'CNY'
        )
    ).toEqual(points);
    expect(performancePoints([{ ...series[0], wealth: { CNY: NaN } }], 'USD', 'CNY')).toEqual([]);
});

test('benchmarks still follow their own exchange rates', () => {
    transactionState.fxRatesByCurrency = {
        CNY: {
            map: new Map([
                ['2026-01-05', 7],
                ['2026-01-06', 8],
            ]),
            sorted: series.map(({ date }) => ({ date, ts: Date.parse(date) })),
        },
    };
    const prices = series.map(({ date, value }) => ({ date, value }));
    expect(sessionReturns(performancePoints(prices, 'USD', 'CNY'))[0].value).toBeCloseTo(1 / 7, 12);
});

describe('total loss and unavailable performance marks', () => {
    const pair = (value) => [series[0], { ...series[1], value }];

    test.each([null, false, true, '', '   ', [], ['0'], {}, NaN].map((value) => [value]))(
        'does not report invalid %j as a wealth observation',
        (value) => {
            const data = pair(value);
            const loaded = _parsePerformancePayload({ '^LZ': data })['^LZ'];
            expect(loaded).toEqual([series[0]]);
            expect(sessionReturns(loaded, undefined, true)).toEqual([]);
            expect(sessionReturns(performancePoints(data, 'USD', 'USD'), undefined, true)).toEqual(
                []
            );
            expect(
                liveWealth({ wealth: { CNY: value }, closingFx: { CNY: 7 } }, 1, { CNY: 7 })
            ).toEqual({ wealth: {} });
        }
    );
    test.each([0, '0', ' 0.0 '])('respects a genuine terminal zero %j', (value) => {
        const loaded = _parsePerformancePayload({ '^LZ': pair(value) })['^LZ'];
        expect(sessionReturns(performancePoints(loaded, 'USD', 'USD'), undefined, true)).toEqual([
            { date: '2026-01-06', value: -1, run: 1 },
        ]);
        expect(sessionReturns(loaded)).toEqual([]);
    });
});
