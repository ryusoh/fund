import {
    nextSessionAfter,
    publishedPoints,
    sessionReturns,
    rollingVolatility,
} from '../../../js/transactions/sessionReturns.js';

const observations = (...values) => values.map(([date, value]) => ({ date, value }));

test('returns bridge scheduled closures, never missing quotes or provisional prices', () => {
    const levels = observations(
        ['2026-01-22', 110],
        ['2026-01-16', 100],
        ['2026-01-19', 1],
        ['2026-01-20', 105],
        ['2026-01-23', 121],
        ['2026-01-26', 133.1],
        ['2026-01-27', 0],
        ['2026-01-28', 200]
    );
    const returns = sessionReturns([
        ...levels,
        { date: '2026-01-29', value: 300, provisional: true },
    ]);
    expect(returns.map(({ date, run }) => [date, run])).toEqual([
        ['2026-01-20', 1],
        ['2026-01-23', 1],
        ['2026-01-26', 2],
    ]);
    expect(returns[0].value).toBeCloseTo(0.05, 12);
    expect(returns[2].value).toBeCloseTo(0.1, 12);
    expect(sessionReturns([...levels, levels[0]])).toEqual([]);
    expect(sessionReturns(null)).toEqual([]);
    expect(sessionReturns(observations([null, 1], ['2026-02-30', 1], ['2026-01-22', 5]))).toEqual(
        []
    );
});

test('restores same-date published index levels and never rolls live-only data into history', () => {
    const original = observations(['2026-01-20', 10], ['2026-01-21', 11]);
    const live = [
        original[0],
        { date: '2026-01-21', value: 31, provisional: true, settledValue: 11 },
        { date: '2026-01-22', value: 33, provisional: true },
    ];
    expect(publishedPoints(live)).toEqual(original);
    expect(sessionReturns(live)).toEqual(sessionReturns(original));
    expect(live[1].value).toBe(31);
    expect(publishedPoints(original)).toBe(original);
});

test('observes special closures and the actual first Juneteenth closing', () => {
    expect(nextSessionAfter('2018-12-04')).toBe('2018-12-06');
    expect(nextSessionAfter('2025-01-08')).toBe('2025-01-10');
    expect(nextSessionAfter('2021-06-17')).toBe('2021-06-18');
    expect(nextSessionAfter('2021-12-30')).toBe('2021-12-31');
    expect(nextSessionAfter('2022-06-17')).toBe('2022-06-21');
    expect(nextSessionAfter('invalid')).toBeNull();
});

test('volatility requires 90 consecutive session returns and annualizes sample dispersion', () => {
    const points = [{ date: '2025-01-02', value: 100 }];
    for (let i = 0; i < 90; i++) {
        const last = points[points.length - 1];
        points.push({
            date: nextSessionAfter(last.date),
            value: last.value * (i % 2 === 0 ? 1.01 : 0.99),
        });
    }
    const vol = rollingVolatility(points, (value) => value);
    expect(vol).toHaveLength(1);
    expect(vol[0].value).toBeCloseTo(Math.sqrt((252 * 90) / 89), 10);
    points[45].value = NaN;
    expect(rollingVolatility(points, (value) => value)).toEqual([]);
});

test('a forward-filled display level invalidates both adjacent session changes', () => {
    const data = [
        { date: '2026-01-20', value: 1 },
        { date: '2026-01-21', value: 1.2, carried: true, provisional: true, settledValue: 1 },
        { date: '2026-01-22', value: 1.3 },
        { date: '2026-01-23', value: 1.4 },
    ];
    expect(publishedPoints(data)[1]).toEqual({ date: '2026-01-21', value: 1, carried: true });
    expect(sessionReturns(data).map((p) => p.date)).toEqual(['2026-01-23']);
});

test('only wealth can lose 100%, and zero cannot start the following return', () => {
    const days = observations(['2026-01-05', 1], ['2026-01-06', 0], ['2026-01-07', 1]);
    expect(sessionReturns(days, undefined, true)).toEqual([
        { date: '2026-01-06', value: -1, run: 1 },
    ]);
    expect(sessionReturns(days)).toEqual([]);
    for (const value of [false, null, -1, NaN]) {
        expect(sessionReturns([days[0], { date: '2026-01-06', value }], undefined, true)).toEqual(
            []
        );
    }
});
