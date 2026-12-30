import {
    logChannel,
    weeklyStudies,
    dailyStudies,
    watchLevels,
    studyDescription,
} from '../../../../js/pages/analysis/decisionTechnicals.js';

const WEEK = 7 * 86400000;
function study(closes, quote = closes[closes.length - 1]) {
    const prices = closes.map((close, i) => ({ dMs: i * WEEK, close, study: null }));
    const latest = weeklyStudies(prices, (prices.length - 1) * WEEK, quote);
    return { prices, latest };
}

describe('weekly technical context', () => {
    it('uses only 20 trailing closes with population deviation and no forward values', () => {
        const closes = Array.from({ length: 21 }, (_, i) => 100 + i);
        const { prices } = study(closes);
        expect(prices[18].study.bands).toBeNull();
        expect(prices[19].study.bands).toEqual({
            mean: 109.5,
            upper: 109.5 + 2 * Math.sqrt(33.25),
            lower: 109.5 - 2 * Math.sqrt(33.25),
        });
        expect(prices[20].study.bands.mean).toBe(110.5);
        expect(study([...closes.slice(0, 20), 1]).prices[19].study).toEqual(prices[19].study);
    });
    it('seeds Wilder RSI with fourteen changes then smooths each new change', () => {
        const { prices, latest } = study([...Array.from({ length: 15 }, (_, i) => 100 + i), 101]);
        expect(prices[13].study.rsi).toBeNull();
        expect(prices[14].study.rsi).toBe(100);
        expect(latest.rsi).toBeCloseTo(50);
        expect(study(new Array(15).fill(100)).latest.rsi).toBe(50);
        expect(study(prices.map((p) => 200 - p.close)).prices[14].study.rsi).toBe(0);
    });
    it('marks a completed setup once after a price flip, in either direction', () => {
        const closes = [105, 104, 103, 102, 101, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115];
        const completions = (rows) =>
            study(rows)
                .prices.map((row) => row.study.setup)
                .filter(Boolean);
        expect(completions(closes)).toEqual([1]);
        expect(completions(closes.map((close) => 210 - close))).toEqual([-1]);
        expect(completions(closes.slice(0, 13))).toEqual([]);
        expect(completions([...closes.slice(0, 12), 90, 114, 115])).toEqual([]);
        expect(completions(Array.from({ length: 20 }, (_, i) => 100 + i))).toEqual([]);
    });
    it('requires two later closes to confirm a low and skips reached turns in USD', () => {
        const closes = [120, 110, 100, 115, 130];
        expect(study(closes.slice(0, 4)).latest.up).toEqual([]);
        const { latest } = study(closes);
        expect(latest.up).toEqual([
            { anchor: 100, turns: 1, level: 144 },
            { anchor: 100, turns: 1.5, level: 169 },
        ]);
        expect(study(closes, 115).latest.up[0]).toEqual({ anchor: 100, turns: 0.5, level: 121 });
        expect(study(closes, 121).latest.up[0].level).toBe(144);
        expect(study(closes, 144).latest.up[1]).toEqual({ anchor: 100, turns: 2, level: 196 });
        expect(study([16, 15, 12.96, 18, 20], 31.36).latest.up[1].level).toBeCloseTo(57.76);
        expect(study(closes, 99).latest.up).toEqual([]);
        expect(study([...closes, 99, 110]).latest.up).toEqual([]);
        expect(study([...closes, 99, 110, 112]).latest.up[0].anchor).toBe(99);
        expect(study([120, 110, 100, 100, 130]).latest.up).toEqual([]);
        expect(studyDescription(latest, String)).toBe(
            'Weekly · Gann ↑ 360° 144 · 540° 169 from 100'
        );
        expect(studyDescription({ rsi: 50 }, String)).toBe('Weekly · RSI 50.0');
    });
    it('projects down from a confirmed high and invalidates it on a higher close', () => {
        const closes = [122, 130, 144, 135, 125];
        expect(study(closes.slice(0, 4)).latest.down).toEqual([]);
        const { latest } = study(closes);
        expect(latest.down).toEqual([
            { anchor: 144, turns: 0.5, level: 121 },
            { anchor: 144, turns: 1, level: 100 },
        ]);
        expect(studyDescription(latest, String)).toBe(
            'Weekly · Gann ↓ 180° 121 · 360° 100 from 144'
        );
        expect(study(closes, 121).latest.down[0].level).toBe(100);
        expect(study(closes, 100).latest.down[0].level).toBe(81);
        expect(study(closes, 145).latest.down).toEqual([]);
        expect(study([...closes, 145, 130]).latest.down).toEqual([]);
        expect(study([2, 3, 4, 3, 2]).latest.down).toEqual([{ anchor: 4, turns: 0.5, level: 1 }]);
        expect(study([2, 3, 4, 3, 1]).latest.down).toEqual([]);
    });
    it('includes the next half and whole turn from each confirmed anchor', () => {
        const { latest } = study([110, 125, 196, 140, 130, 100, 125, 135]);
        expect(watchLevels(latest).map(({ level }) => level)).toEqual([144, 169, 121, 100]);
        expect(studyDescription(latest, String)).toContain('Gann ↓ 540° 121 · 720° 100 from 196');
        expect(watchLevels(null)).toEqual([]);
    });
    it('resets across missing weeks and suppresses stale summaries', () => {
        const { prices } = study([...new Array(20).fill(120), 110, 100, 105, 110]);
        const end = prices.length * WEEK;
        const final = { dMs: end + WEEK, close: 115, study: null };
        const latest = weeklyStudies([...prices, final], final.dMs, 115);
        expect(final.study).toEqual({
            bands: null,
            rsi: null,
            setup: 0,
            structure: null,
            divergence: null,
        });
        expect(latest.up).toEqual([]);
        expect(weeklyStudies(prices, end + WEEK, 120)).toBeNull();
        expect(weeklyStudies([], end, 120)).toBeNull();
        expect(studyDescription(latest, String)).toBe('');
    });

    it('never counts an in-progress Monday bar or a price captured before the week ended', () => {
        const first = Date.parse('2026-10-05');
        const monday = first + 4 * WEEK;
        const saturday = monday + 5 * 86400000;
        const bars = () =>
            [120, 110, 100, 115, 130].map((close, i) => ({ close, dMs: first + i * WEEK }));
        const current = bars();
        expect(weeklyStudies(current, monday, 130, saturday).up).toEqual([]);
        expect(current[4]).not.toHaveProperty('study');
        expect(weeklyStudies(bars(), saturday, 130, monday).up).toEqual([]);
        expect(weeklyStudies(bars(), saturday, 130, saturday).up[0].level).toBe(144);
    });
    it('confirms structure only on a closing breach following rising or falling swing pairs', () => {
        const closes = [
            100, 110, 120, 110, 100, 105, 110, 120, 130, 120, 110, 115, 121, 105, 111, 108,
        ];
        const tops = study(closes).prices;
        expect(tops.filter((p) => p.study.structure)).toEqual([tops[13]]);
        expect(tops[13].study.structure).toEqual({ side: 'Top', price: 110, dMs: 10 * WEEK });
        const bottom = study(closes.map((close) => 210 - close)).prices;
        expect(bottom[13].study.structure).toEqual({ side: 'Bottom', price: 100, dMs: 10 * WEEK });
        expect(study(closes.slice(0, 13)).prices.every((p) => !p.study.structure)).toBe(true);
        expect(study([...closes.slice(0, 13), 110]).prices[13].study.structure).toBeNull();
    });
    it.each(['Bearish', 'Bullish'])('confirms %s divergence only after two later weeks', (side) => {
        const values = [...new Array(14).fill(100), 120, 110, 100, 110, 125, 117, 115];
        const closes = side === 'Bearish' ? values : values.map((v) => 200 - v);
        const { prices, latest } = study(closes);
        expect(prices.slice(0, 20).every((p) => !p.study.divergence)).toBe(true);
        expect(prices[20].study.divergence).toEqual({
            side,
            from: { price: closes[14], dMs: 14 * WEEK, rsi: prices[14].study.rsi },
            to: { price: closes[18], dMs: 18 * WEEK, rsi: prices[18].study.rsi },
        });
        expect(studyDescription(latest, String)).toContain(side + ' RSI divergence');
        expect(study([...closes, 100]).latest.divergence).toBeNull();
        expect(study(closes.slice(1)).latest.divergence).toBeNull();
        const gap = prices.map(({ dMs, close }, i) => ({ dMs: dMs + (i >= 17 ? WEEK : 0), close }));
        expect(weeklyStudies(gap, 21 * WEEK, 100).divergence).toBeNull();
    });
    it('ignores equal price highs and sub-point RSI differences', () => {
        const base = new Array(14).fill(100);
        expect(study([...base, 120, 110, 100, 110, 120, 117, 115]).latest.divergence).toBeNull();
        expect(
            study([...base, 120, 119.99, 119.98, 119.99, 121, 117, 115]).latest.divergence
        ).toBeNull();
    });
    it('prefers 104 contiguous weeks and falls back to a complete 52-week fit', () => {
        const points = study(Array.from({ length: 106 }, (_, i) => 50 * 1.01 ** i)).prices.map(
            (p, x) => ({ ...p, x })
        );
        points[105].close = 3000;
        expect(logChannel(points, 102)).toMatchObject({ weeks: 52, x1: 51 });
        const fit = logChannel(points, 104);
        expect(fit).toMatchObject({ weeks: 104, x1: 1, x2: 104, position: null });
        expect(fit.levels[0].end).toBeCloseTo(points[104].close, 9);
        expect(logChannel(points, 105).position).toBeGreaterThan(2);
        expect(logChannel(points, 104, 52)).toMatchObject({ weeks: 52, x1: 53 });
        points.splice(30, 1);
        expect(logChannel(points, 104)).toMatchObject({ weeks: 52, x1: 53 });
    });
    it('fits a trailing log channel ending at the inspected close and rejects gaps', () => {
        const closes = Array.from({ length: 53 }, (_, i) => 50 * 1.01 ** i);
        closes[52] = 3000;
        const points = study(closes).prices.map((point, x) => ({ ...point, x }));
        expect(logChannel(points, 50)).toBeNull();
        const channel = logChannel(points, 51);
        expect(channel.levels).toHaveLength(1);
        expect(channel.levels[0].start).toBeCloseTo(50, 9);
        expect(channel.levels[0].end).toBeCloseTo(closes[51], 9);
        expect(channel.position).toBeNull();
        expect(logChannel(points, 52).position).toBeGreaterThan(2);
        points.splice(30, 1);
        expect(logChannel(points, 52)).toBeNull();
    });
    it('spaces the five log levels by one residual deviation and locates the last close', () => {
        const points = study(new Array(52).fill(100)).prices;
        // Symmetric residual pairs leave the fitted slope and intercept unchanged.
        const alternating = points.map((point, i) => ({
            ...point,
            x: i,
            close: 100 * 1.01 ** i * Math.exp(i % 4 === 0 || i % 4 === 3 ? 0.1 : -0.1),
        }));
        const { levels, position } = logChannel(alternating, 51);
        expect(levels.map((level) => level.sigma)).toEqual([-2, -1, 0, 1, 2]);
        for (const { sigma, start, end } of levels) {
            expect(start).toBeCloseTo(100 * Math.exp(sigma * 0.1), 9);
            expect(end).toBeCloseTo(100 * 1.01 ** 51 * Math.exp(sigma * 0.1), 9);
        }
        expect(position).toBeCloseTo(1, 9);
    });
});

describe('daily studies at the close and during a regular session', () => {
    const ms = Date.parse('2026-11-27T16:12:00Z');
    const today = Date.parse('2026-11-27');
    const values = [105, 104, 103, 102, 101, 106, 107, 108, 109, 110, 111, 112, 113];
    const bars = values.map((c, i) => ({
        d: new Date(Date.UTC(2026, 10, 9 + i)).toISOString().slice(0, 10),
        c,
    }));
    const config = {
        symbol: 'X',
        priceSource: 'realtime_feed',
        priceAsOf: new Date(ms).toISOString(),
    };
    const daily = {
        openAt: '2026-11-27T09:30:00-05:00',
        closeAt: '2026-11-27T13:00:00-05:00',
        bars,
    };
    const history = { symbol: 'X', asOf: '2026-11-27T10:00Z', daily };

    beforeEach(() => jest.spyOn(Date, 'now').mockReturnValue(ms));
    afterEach(() => jest.restoreAllMocks());

    it('replaces the same unfinished session and retracts a provisional nine', () => {
        const first = dailyStudies(history, config, today, 114);
        expect(first.latest.daily).toMatchObject({ provisional: true, daySetup: 1, setup: 0 });
        const next = dailyStudies(history, config, today, 105);
        expect(next.latest.daily.daySetup).toBe(0);
        expect(next.prices).toHaveLength(14);
        expect(bars).toHaveLength(13);
        expect(first.prices.slice(0, -1)).toEqual(next.prices.slice(0, -1));
    });

    it('rejects provisional prices outside regular hours, stale, future or overridden', () => {
        for (const priceAsOf of [ms - 120000, ms + 1, ms - 36000000]) {
            const quote = { ...config, priceAsOf: new Date(priceAsOf).toISOString() };
            expect(dailyStudies(history, quote, today, 115).prices).toHaveLength(13);
        }
        expect(
            dailyStudies(history, { ...config, priceSource: 'override' }, today, 114).prices
        ).toHaveLength(13);
        const stamp = '2026-11-27T18:01:00Z';
        jest.spyOn(Date, 'now').mockReturnValue(Date.parse(stamp));
        expect(
            dailyStudies(history, { ...config, priceAsOf: stamp }, today, 112).prices
        ).toHaveLength(13);
    });

    it('rejects wrong symbols, future and duplicate daily bars', () => {
        expect(dailyStudies(history, { ...config, symbol: 'Y' }, today, 125)).toBeNull();
        for (const d of ['2026-11-28', bars[12].d]) {
            const h = { ...history, daily: { ...daily, bars: [...bars, { d, c: 10 }] } };
            expect(dailyStudies(h, config, today, 121)).toBeNull();
        }
    });

    it('uses the last 20 completed weeks for every daily point including the live preview', () => {
        const series = Array.from({ length: 280 }, (_, i) => ({
            d: new Date(Date.UTC(2025, 9, 27 + 7 * Math.floor(i / 5) + (i % 5)))
                .toISOString()
                .slice(0, 10),
            c: 100 + i,
            weekEnd: i % 5 === 4,
        }));
        const h = { ...history, daily: { ...daily, bars: series } };
        const result = dailyStudies(h, config, today, 380);
        const last = result.latest.daily;
        expect(last.rsi).toBe(100);
        expect(result.prices[98].study.bands).toBeNull();
        expect(result.prices[99].study.bands.mean).toBeCloseTo(151.5);
        expect(result.prices[103].study.bands).toEqual(result.prices[99].study.bands);
        expect(result.prices[104].study.bands.mean).toBeCloseTo(156.5);
        expect(last.bands.mean).toBe(331.5);
        expect(last.bands.upper).toBeCloseTo(331.5 + 10 * Math.sqrt(33.25));
        const shock = dailyStudies(h, config, today, 220);
        expect(shock.latest.daily.rsi).toBeLessThan(last.rsi);
        expect(shock.latest.daily.bands).toEqual(last.bands);
        expect(shock.prices[279].study.bands).toEqual(last.bands);
        expect(studyDescription(result.latest, String)).toContain('Live · RSI 14D 100.0');
        expect(result.prices.filter((p) => p.weekly)).toHaveLength(56);
    });
});
