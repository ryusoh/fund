describe('dashboard service worker', () => {
    const handlers = new Map();
    const match = jest.fn();
    const put = jest.fn();
    const fetchQuote = jest.fn();
    const originalFetch = global.fetch;
    const originalCaches = global.caches;

    beforeAll(() => {
        const spy = jest.spyOn(window, 'addEventListener').mockImplementation((name, handler) => {
            handlers.set(name, handler);
        });
        jest.requireActual('../../../sw.js');
        spy.mockRestore();
        global.fetch = fetchQuote;
        Object.defineProperty(global, 'caches', {
            configurable: true,
            value: { match, open: async () => ({ put }) },
        });
    });

    afterAll(() => {
        global.fetch = originalFetch;
        Object.defineProperty(global, 'caches', { configurable: true, value: originalCaches });
    });

    function request(path, range = false) {
        const respondWith = jest.fn();
        handlers.get('fetch')({
            request: {
                url: new URL(path, window.location.origin).href,
                method: 'GET',
                headers: { has: (name) => range && name === 'range' },
            },
            respondWith,
        });
        return respondWith.mock.calls[0]?.[0];
    }

    it('prefers the new close, caches it, then reuses it only on network failure', async () => {
        const fresh = {
            ok: true,
            status: 200,
            type: 'basic',
            headers: { get: () => null },
            clone: () => 'new',
        };
        match.mockResolvedValue('old');
        fetchQuote.mockResolvedValueOnce(fresh).mockRejectedValueOnce(new Error('offline'));
        expect(await request('/data/fund_data.json')).toBe(fresh);
        expect(match).not.toHaveBeenCalled();
        expect(put).toHaveBeenCalledWith(
            expect.objectContaining({ url: 'http://localhost/data/fund_data.json' }),
            'new'
        );
        match.mockResolvedValue('new');
        expect(await request('/data/fund_data.json')).toBe('new');
    });

    it('leaves range and external requests to the browser', () => {
        expect(request('/data/sample', true)).toBeUndefined();
        expect(request('https://example.org/data/sample')).toBeUndefined();
    });
});
