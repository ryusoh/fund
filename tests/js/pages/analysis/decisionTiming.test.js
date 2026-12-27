import {
    fetchPaperTiming,
    timingCue,
    paintSchedule,
} from '../../../../js/pages/analysis/decisionTiming.js';

const split = { kind: 'split', due: '2026-01-20', gap: -12.25, sector: 'ETF' };
const paper = { entry: '2026-01-12', expires: '2026-01-12T16:00:00-05:00', cues: { AAA: split } };
const buy = { verdictCode: 'ADD' };

describe('paper schedule on a decision chart', () => {
    const original = global.fetch;
    beforeEach(() => {
        jest.spyOn(Date, 'now').mockReturnValue(Date.parse('2026-01-11T20:00:00Z'));
    });
    afterEach(() => {
        jest.restoreAllMocks();
        global.fetch = original;
    });

    it('never queries public or LAN hosts and degrades quietly without a local plan', async () => {
        const fetcher = jest
            .fn()
            .mockResolvedValueOnce({ ok: true, json: async () => paper })
            .mockResolvedValueOnce({ ok: false })
            .mockRejectedValueOnce(new Error('offline'));
        global.fetch = fetcher;
        for (const host of ['fund.example', '192.168.1.1', 'localhost.example']) {
            expect(await fetchPaperTiming(host)).toBeNull();
        }
        expect(fetcher).not.toHaveBeenCalled();
        expect(await fetchPaperTiming('127.0.0.1')).toBe(paper);
        expect(fetcher).toHaveBeenCalledWith('/__fund/timing', {
            signal: expect.anything(),
            cache: 'no-store',
            mode: 'same-origin',
            redirect: 'error',
        });
        expect(await fetchPaperTiming('localhost')).toBeNull();
        expect(await fetchPaperTiming('localhost')).toBeNull();
    });

    it('aborts a stalled optional response so the chart can load', async () => {
        jest.useFakeTimers();
        try {
            global.fetch = jest.fn(
                (url, options) =>
                    new Promise((resolve, reject) => {
                        options.signal.addEventListener('abort', () =>
                            reject(new Error('timeout'))
                        );
                    })
            );
            const request = fetchPaperTiming('localhost');
            jest.advanceTimersByTime(1001);
            expect(await request).toBeNull();
        } finally {
            jest.useRealTimers();
        }
    });

    it('requires an eligible increase and a current valid plan', () => {
        expect(timingCue(paper, 'OTHER', buy)).toBeNull();
        for (const decision of [
            { verdictCode: 'TRIM_TO_CAP' },
            { verdictCode: 'HOLD' },
            { ...buy, gate1Broken: true },
            { ...buy, kellyUnavailable: true },
        ]) {
            expect(timingCue(paper, 'AAA', decision)).toBeNull();
        }
        for (const invalid of [
            { ...split, gap: 0 },
            { ...split, due: paper.entry },
            { ...split, sector: null },
            { kind: 'wait' },
            { kind: 'full', gap: NaN },
        ]) {
            expect(timingCue({ ...paper, cues: { AAA: invalid } }, 'AAA', buy)).toBeNull();
        }
        jest.spyOn(Date, 'now').mockReturnValue(Date.parse(paper.expires));
        expect(timingCue(paper, 'AAA', buy)).toBeNull();
    });

    it('shows only the scheduled portion, keeps dates in exchange calendar days and preserves review', () => {
        const resolve = (row) => timingCue({ ...paper, cues: { AAA: row } }, 'AAA', buy);
        const window = { start: '2025-12-10', through: '2026-01-09' };
        expect(resolve({ ...split, ...window }).comparison).toEqual({
            start: Date.parse(window.start),
            through: Date.parse(window.through),
            gap: split.gap,
        });
        expect(resolve({ ...split, ...window, through: paper.entry }).comparison).toBeUndefined();
        expect(resolve(split)).toEqual({
            portion: 0.5,
            description:
                'Paper · Half on Jan 12, review on Jan 20 · trailed ETF by 12.3 pp over 20 sessions',
        });
        expect(resolve({ kind: 'full', gap: 0, sector: 'ETF' })).toEqual({
            portion: 1,
            description: 'Paper · Full order on Jan 12 · matched ETF over 20 sessions',
        });
        expect(resolve({ kind: 'full', gap: 2, sector: 'ETF' }).description).toContain(
            'led ETF by 2.0 pp'
        );
        expect(resolve({ kind: 'wait', due: split.due })).toEqual({
            portion: 0,
            description: 'Paper · Wait until review on Jan 20',
        });
        expect(resolve({ kind: 'balance' })).toEqual({
            portion: 1,
            description: 'Paper · Remaining order on Jan 12',
        });
    });
    it('draws complementary halves, four steps and a review marker with no words', () => {
        /** @type {string[]} */
        const fills = [];
        const ctx = {
            fillStyle: '',
            save: jest.fn(),
            restore: jest.fn(),
            fillText: jest.fn(),
            fill: jest.fn(() => fills.push(ctx.fillStyle)),
            rect: jest.fn(),
            stroke: jest.fn(),
            arc: jest.fn(),
            beginPath: jest.fn(),
        };
        paintSchedule(ctx, 20, 45, 38, 0.5, {});
        expect(fills.slice(0, 3)).toEqual(['rgba(0, 0, 0, 0.4)', '#05070d', '#fff']);
        expect(fills.slice(-2)).toEqual(['#05070d', '#f0b90b']);
        expect(ctx.arc).toHaveBeenCalledWith(20, 45, 4.6, Math.PI / 2, 1.5 * Math.PI);
        expect(ctx.arc).toHaveBeenLastCalledWith(58, 45, 4.6, -Math.PI / 2, Math.PI / 2);
        expect(ctx.arc.mock.calls.filter((call) => call[2] === 0.9)).toHaveLength(4);
        ctx.arc.mockClear();
        paintSchedule(ctx, 20, 45, 0, 1, {});
        expect(ctx.arc.mock.calls.every((call) => call[0] === 20)).toBe(true);
        ctx.arc.mockClear();
        fills.length = 0;
        paintSchedule(ctx, 20, 45, 38, 0, {});
        expect(fills.slice(0, 2)).toEqual(['rgba(0, 0, 0, 0.4)', '#05070d']);
        expect(ctx.arc.mock.calls.filter((call) => call[0] === 20)).toHaveLength(1);
        expect(ctx.fillText).not.toHaveBeenCalled();
    });
});
