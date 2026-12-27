import { watchQuotes } from '../../../../js/pages/analysis/decisionRefresh.js';

describe('visible-only ticker updates', () => {
    let root;
    let stop;
    beforeEach(() => {
        jest.useFakeTimers();
        root = document.createElement('section');
        document.body.appendChild(root);
    });
    afterEach(() => {
        stop?.();
        root.remove();
        jest.restoreAllMocks();
        jest.useRealTimers();
    });
    it('suspends hidden panes, refreshes on return and drops late responses', async () => {
        /** @type {(value: object) => void} */
        let resolve = (value) => {
            throw new Error(String(value));
        };
        const pending = new Promise((r) => {
            resolve = r;
        });
        const load = jest.fn().mockReturnValueOnce(pending).mockResolvedValue({ price: 22 });
        const apply = jest.fn();
        stop = watchQuotes(root, Date.now(), load, apply);
        await jest.advanceTimersByTimeAsync(59999);
        expect(load).not.toHaveBeenCalled();
        await jest.advanceTimersByTimeAsync(1);
        root.classList.add('is-hidden');
        await Promise.resolve();
        resolve({ price: 10 });
        await jest.advanceTimersByTimeAsync(125000);
        expect(load).toHaveBeenCalledTimes(1);
        expect(apply).not.toHaveBeenCalledWith({ price: 10 });
        root.classList.remove('is-hidden');
        await Promise.resolve();
        await jest.advanceTimersByTimeAsync(5);
        expect(apply).toHaveBeenCalledWith({ price: 22 });
        stop();
        await jest.advanceTimersByTimeAsync(60001);
        expect(load).toHaveBeenCalledTimes(2);
    });
    it.each([
        [119000, 60000, 1000],
        [0, 9750, 9750],
    ])(
        'expires off the poll cadence even if the feed stalls (%i ms old)',
        async (age, closeIn, delay) => {
            const now = Date.now();
            const config = {
                priceAsOf: new Date(now - age).toISOString(),
                history: { daily: { closeAt: new Date(now + closeIn).toISOString() } },
            };
            const apply = jest.fn();
            const load = jest.fn(() => new Promise(() => {}));
            stop = watchQuotes(root, now - 60000, load, apply, config);
            await jest.advanceTimersByTimeAsync(delay - 1);
            expect(load).toHaveBeenCalledTimes(1);
            expect(apply).not.toHaveBeenCalled();
            await jest.advanceTimersByTimeAsync(1);
            expect(apply).toHaveBeenCalledWith(null);
        }
    );
    it('moves the deadline to the new quote and cancels it on disposal', async () => {
        const now = Date.now();
        const config = {
            priceAsOf: new Date(now - 119000).toISOString(),
            history: { daily: { closeAt: new Date(now + 15000).toISOString() } },
        };
        const load = jest.fn().mockResolvedValue({ price: 40 });
        const apply = jest.fn(() => {
            config.priceAsOf = new Date().toISOString();
        });
        stop = watchQuotes(root, now - 60000, load, apply, config);
        await jest.advanceTimersByTimeAsync(1200);
        expect(apply).toHaveBeenCalledTimes(1);
        stop();
        await jest.advanceTimersByTimeAsync(15000);
        expect(apply).toHaveBeenCalledTimes(1);
    });
    it('retries failures and expires provisional readings even without a response', async () => {
        const load = jest
            .fn()
            .mockRejectedValueOnce(new Error('offline'))
            .mockResolvedValue({ price: 30 });
        const apply = jest.fn();
        stop = watchQuotes(root, Date.now() - 65000, load, apply);
        await jest.advanceTimersByTimeAsync(1);
        expect(apply).toHaveBeenCalledWith(null);
        await jest.advanceTimersByTimeAsync(60000);
        expect(apply).toHaveBeenLastCalledWith({ price: 30 });
        root.remove();
        await jest.advanceTimersByTimeAsync(60000);
        expect(load).toHaveBeenCalledTimes(2);
    });
    it('does not load in the background and invalidates a superseded request', async () => {
        const hidden = jest.spyOn(document, 'hidden', 'get').mockReturnValue(true);
        /** @type {(value: object) => void} */
        let resolve = (value) => {
            throw new Error(String(value));
        };
        const pending = new Promise((r) => {
            resolve = r;
        });
        const load = jest.fn().mockReturnValueOnce(pending).mockResolvedValue({ price: 40 });
        const apply = jest.fn();
        stop = watchQuotes(root, Date.now(), load, apply);
        await jest.advanceTimersByTimeAsync(120000);
        expect(load).not.toHaveBeenCalled();
        hidden.mockReturnValue(false);
        document.dispatchEvent(new Event('visibilitychange'));
        await jest.advanceTimersByTimeAsync(60005);
        resolve({ price: 10 });
        await Promise.resolve();
        expect(apply).toHaveBeenLastCalledWith({ price: 40 });
    });
});
