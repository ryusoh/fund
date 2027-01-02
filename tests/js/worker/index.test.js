/**
 * @jest-environment @stryker-mutator/jest-runner/jest-env/node
 */

/**
 * Tests for worker/src/index.js
 *
 * Covers:
 *  - Yahoo fallback extended-hours price selection (post/pre vs regular)
 *  - Alpaca uses feed=overnight during overnight window, no feed param otherwise
 *  - KV cache hit / miss
 *  - Error handling
 */

import worker from '../../../worker/src/index.js';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const CACHED_CRUMB = JSON.stringify({ crumb: 'test-crumb', cookie: 'A=B' });

function makeEnv({ cacheGet = null, lkgGet = null } = {}) {
    return {
        ALPACA_API_KEY: 'test-key',
        ALPACA_API_SECRET: 'test-secret',
        PRICE_CACHE: {
            get: jest.fn().mockImplementation((key) => {
                // Return a pre-seeded crumb so Yahoo Finance tests don't need to mock
                // the fc.yahoo.com + getcrumb round-trip.
                if (key === 'yahoo:crumb:v1') {
                    return Promise.resolve(CACHED_CRUMB);
                }
                if (key.endsWith(':lkg')) {
                    return Promise.resolve(lkgGet && { storedAt: Date.now(), data: lkgGet });
                }
                return Promise.resolve(cacheGet);
            }),
            put: jest.fn().mockResolvedValue(undefined),
            delete: jest.fn().mockResolvedValue(undefined),
        },
    };
}

const makeCtx = () => ({ waitUntil: jest.fn() });

const makeReq = (symbols = 'VT', origin = 'https://fund.lyeutsaon.com') =>
    new Request(`https://api.lyeutsaon.com/prices?symbols=${symbols}`, {
        headers: { Origin: origin },
    });

const alpacaOk = (prices) => ({
    ok: true,
    json: async () => ({
        snapshots: Object.fromEntries(
            Object.entries(prices).map(([sym, p]) => [sym, { latestTrade: { p } }])
        ),
    }),
});

const alpacaFail = (status = 403) => ({ ok: false, status, statusText: 'Error' });

const yahooOk = (quotes) => ({
    ok: true,
    json: async () => ({ quoteResponse: { result: quotes } }),
});

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------

let mockFetch;
beforeEach(() => {
    mockFetch = jest.fn();
    global.fetch = mockFetch;
    jest.restoreAllMocks();
    // Default to regular market hours so tests are not sensitive to when they run.
    // Individual tests that check time-dependent behaviour override this spy.
    jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('3/23/2026, 2:00:00 PM');
});

// ---------------------------------------------------------------------------
// CORS validation
// ---------------------------------------------------------------------------

describe('CORS validation', () => {
    it('allows allowed exact subdomains', async () => {
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 139.49 }));
        const req = makeReq('VT', 'https://fund.lyeutsaon.com');
        const res = await worker.fetch(req, makeEnv(), makeCtx());
        expect(res.headers.get('Access-Control-Allow-Origin')).toBe('https://fund.lyeutsaon.com');
    });

    it('rejects suffix matches that are not exact subdomains', async () => {
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 139.49 }));
        const req = makeReq('VT', 'https://evil-lyeutsaon.com');
        const res = await worker.fetch(req, makeEnv(), makeCtx());
        expect(res.headers.get('Access-Control-Allow-Origin')).toBe('https://fund.lyeutsaon.com');
    });

    it('rejects subdomains that are not explicitly allowed', async () => {
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 139.49 }));
        const req = makeReq('VT', 'https://evil.lyeutsaon.com');
        const res = await worker.fetch(req, makeEnv(), makeCtx());
        expect(res.headers.get('Access-Control-Allow-Origin')).toBe('https://fund.lyeutsaon.com');
    });
});

// ---------------------------------------------------------------------------
// Yahoo Finance — extended-hours price selection
// ---------------------------------------------------------------------------

describe('Yahoo Finance extended-hours price selection', () => {
    // Alpaca always fails in these tests so Yahoo is used as the fallback
    async function priceViaYahoo(quote) {
        mockFetch.mockResolvedValueOnce(alpacaFail()).mockResolvedValueOnce(yahooOk([quote]));
        const res = await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());
        return (await res.json()).VT;
    }

    it('uses postMarketPrice when newer than regularMarketTime', async () => {
        const price = await priceViaYahoo({
            symbol: 'VT',
            regularMarketPrice: 100.0,
            regularMarketTime: 1000,
            postMarketPrice: 105.5,
            postMarketTime: 2000, // newer
        });
        expect(price).toBe(105.5);
    });

    it('uses preMarketPrice when newer than regularMarketTime', async () => {
        const price = await priceViaYahoo({
            symbol: 'VT',
            regularMarketPrice: 100.0,
            regularMarketTime: 1000,
            preMarketPrice: 98.0,
            preMarketTime: 2000, // newer
            postMarketPrice: 97.0,
            postMarketTime: 500, // older — ignored
        });
        expect(price).toBe(98.0);
    });

    it('uses regularMarketPrice when no extended-hours data is fresher', async () => {
        const price = await priceViaYahoo({
            symbol: 'VT',
            regularMarketPrice: 100.0,
            regularMarketTime: 3000,
            postMarketPrice: 102.0,
            postMarketTime: 1000,
            preMarketPrice: 99.0,
            preMarketTime: 500,
        });
        expect(price).toBe(100.0);
    });

    it('uses regularMarketPrice when extended-hours fields are absent', async () => {
        const price = await priceViaYahoo({
            symbol: 'VT',
            regularMarketPrice: 100.0,
            regularMarketTime: 1000,
        });
        expect(price).toBe(100.0);
    });

    it('does not prefer postMarketPrice when timestamp equals regularMarketTime', async () => {
        const price = await priceViaYahoo({
            symbol: 'VT',
            regularMarketPrice: 100.0,
            regularMarketTime: 1000,
            postMarketPrice: 105.0,
            postMarketTime: 1000, // equal — not strictly newer
        });
        expect(price).toBe(100.0);
    });

    it('uses overnightMarketPrice when newer than regularMarketTime and postMarketTime', async () => {
        const price = await priceViaYahoo({
            symbol: 'VT',
            regularMarketPrice: 100.0,
            regularMarketTime: 1000,
            postMarketPrice: 101.0,
            postMarketTime: 1500,
            overnightMarketPrice: 103.25,
            overnightMarketTime: 2000, // newer than both
        });
        expect(price).toBe(103.25);
    });

    it('prefers newer preMarketPrice over older postMarketPrice and overnightMarketPrice', async () => {
        const price = await priceViaYahoo({
            symbol: 'VT',
            regularMarketPrice: 100.0,
            regularMarketTime: 1000,
            postMarketPrice: 101.0,
            postMarketTime: 1500,
            overnightMarketPrice: 102.0,
            overnightMarketTime: 2000,
            preMarketPrice: 104.5,
            preMarketTime: 2500,
        });
        expect(price).toBe(104.5);
    });

    it('ignores overnightMarketPrice when older than regularMarketTime', async () => {
        const price = await priceViaYahoo({
            symbol: 'VT',
            regularMarketPrice: 100.0,
            regularMarketTime: 3000,
            overnightMarketPrice: 98.5,
            overnightMarketTime: 2000,
        });
        expect(price).toBe(100.0);
    });
});

// ---------------------------------------------------------------------------
// Alpaca — feed parameter
// ---------------------------------------------------------------------------

describe('Alpaca feed parameter', () => {
    it('adds feed=overnight during overnight hours (21:00–04:00 ET)', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('3/23/2026, 10:00:00 PM');
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 139.49 }));

        await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());

        const url = mockFetch.mock.calls[0][0];
        expect(url).toContain('feed=overnight');
    });

    it('omits feed param during regular market hours', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('3/23/2026, 2:00:00 PM');
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 139.49 }));

        await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());

        const url = mockFetch.mock.calls[0][0];
        expect(url).not.toContain('feed=');
    });

    it('skips Alpaca entirely during pre-market (07:00 ET) and calls Yahoo Finance', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('3/23/2026, 7:00:00 AM');
        // Only one fetch call expected — Yahoo Finance, not Alpaca
        mockFetch.mockResolvedValueOnce(
            yahooOk([
                {
                    symbol: 'VT',
                    regularMarketPrice: 139.49,
                    regularMarketTime: 1000,
                    preMarketPrice: 140.0,
                    preMarketTime: 2000,
                },
            ])
        );

        const res = await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());

        expect(mockFetch).toHaveBeenCalledTimes(1);
        const url = mockFetch.mock.calls[0][0];
        expect(url).toContain('yahoo.com');
        expect(url).toContain('crumb=');
        expect((await res.json()).VT).toBe(140.0); // fresh pre-market price
    });

    it('skips Alpaca entirely during post-market (17:00 ET) and calls Yahoo Finance', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('3/23/2026, 5:00:00 PM');
        mockFetch.mockResolvedValueOnce(
            yahooOk([
                {
                    symbol: 'VT',
                    regularMarketPrice: 139.49,
                    regularMarketTime: 1000,
                    postMarketPrice: 141.0,
                    postMarketTime: 2000,
                },
            ])
        );

        const res = await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());

        expect(mockFetch).toHaveBeenCalledTimes(1);
        const url = mockFetch.mock.calls[0][0];
        expect(url).toContain('yahoo.com');
        expect(url).toContain('crumb=');
        expect((await res.json()).VT).toBe(141.0); // fresh post-market price
    });

    it('uses latestTrade.p as the price from Alpaca', async () => {
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 139.49 }));

        const res = await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());
        expect((await res.json()).VT).toBe(139.49);
    });

    it('skips stale overnight tickers from Alpaca and fills them via Yahoo Finance', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('3/24/2026, 12:00:00 AM');
        // VT has a fresh trade today; ANET's last trade is from yesterday → stale
        const todayISO = new Date().toISOString().slice(0, 10);
        const yesterdayISO = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
        mockFetch
            .mockResolvedValueOnce({
                ok: true,
                json: async () => ({
                    snapshots: {
                        VT: { latestTrade: { p: 137.8, t: `${todayISO}T03:00:00Z` } },
                        ANET: { latestTrade: { p: 128.14, t: `${yesterdayISO}T07:59:00Z` } },
                    },
                }),
            })
            .mockResolvedValueOnce(
                yahooOk([{ symbol: 'ANET', regularMarketPrice: 135.88, regularMarketTime: 1000 }])
            );

        const res = await worker.fetch(makeReq('VT,ANET'), makeEnv(), makeCtx());
        const json = await res.json();

        expect(json.VT).toBe(137.8); // fresh overnight trade from Alpaca
        expect(json.ANET).toBe(135.88); // stale on Alpaca → Yahoo fallback
        const yahooUrl = mockFetch.mock.calls[1][0];
        expect(yahooUrl).toContain('ANET');
        expect(yahooUrl).not.toContain('VT');
    });

    it('keeps fresh overnight tickers from Alpaca and does not call Yahoo for them', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('3/24/2026, 12:00:00 AM');
        const todayISO = new Date().toISOString().slice(0, 10);
        mockFetch.mockResolvedValueOnce({
            ok: true,
            json: async () => ({
                snapshots: {
                    VT: { latestTrade: { p: 137.8, t: `${todayISO}T03:00:00Z` } },
                },
            }),
        });

        const res = await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());

        expect(mockFetch).toHaveBeenCalledTimes(1); // no Yahoo call
        expect((await res.json()).VT).toBe(137.8);
    });

    it('authenticates with APCA header auth, not Basic auth', async () => {
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 139.49 }));

        await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());

        const [, options] = mockFetch.mock.calls[0];
        expect(options.headers['APCA-API-KEY-ID']).toBe('test-key');
        expect(options.headers['APCA-API-SECRET-KEY']).toBe('test-secret');
        expect(options.headers['Authorization']).toBeUndefined();
    });
});

// ---------------------------------------------------------------------------
// KV cache
// ---------------------------------------------------------------------------

describe('KV cache', () => {
    it('returns cached price and skips fetch on cache hit', async () => {
        const cached = { VT: 139.49 };
        const res = await worker.fetch(makeReq('VT'), makeEnv({ cacheGet: cached }), makeCtx());

        expect(mockFetch).not.toHaveBeenCalled();
        expect(await res.json()).toEqual(cached);
        expect(res.headers.get('X-Cache')).toBe('HIT');
    });

    it('calls Alpaca and writes KV on cache miss', async () => {
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 139.49 }));
        const ctx = makeCtx();

        const res = await worker.fetch(makeReq('VT'), makeEnv(), ctx);

        expect(mockFetch).toHaveBeenCalledTimes(1);
        expect(res.headers.get('X-Cache')).toBe('MISS');
        expect(ctx.waitUntil).toHaveBeenCalledTimes(1);
    });
});

// Reuse one expiring KV across requests, including waitUntil writes.
function sessionClient(endpoint) {
    const env = makeEnv();
    const entries = new Map();
    const checkKey = (key) => {
        const bytes = new globalThis.TextEncoder().encode(key).byteLength;
        if (bytes > 512) {
            throw new Error(`KV key exceeds 512 bytes (${bytes})`);
        }
    };
    env.PRICE_CACHE.get.mockImplementation(async (key, options) => {
        checkKey(key);
        if (key === 'yahoo:crumb:v1') {
            return CACHED_CRUMB;
        }
        const entry = entries.get(key);
        if (!entry || entry.expires <= Date.now()) {
            return null;
        }
        return options?.type === 'json' ? JSON.parse(entry.value) : entry.value;
    });
    env.PRICE_CACHE.put.mockImplementation(async (key, value, { expirationTtl }) => {
        checkKey(key);
        entries.set(key, { value, expires: Date.now() + expirationTtl * 1000 });
    });
    return async (time, symbols = 'VT') => {
        jest.setSystemTime(new Date(time));
        const ctx = makeCtx();
        const url = `https://api.lyeutsaon.com/${endpoint}?symbols=${symbols}&t=${Date.now()}`;
        const response = await worker.fetch(new Request(url), env, ctx);
        await Promise.all(ctx.waitUntil.mock.calls.map(([promise]) => promise));
        const body = await response.json();
        return {
            status: response.status,
            cache: response.headers.get('X-Cache'),
            session: response.headers.get('X-Cache-Session'),
            storedAt: response.headers.get('X-Cache-Stored-At'),
            price: endpoint === 'prices' ? body.VT : body.VT?.price,
            other: endpoint === 'prices' ? body.ANET : body.ANET?.price,
            body,
        };
    };
}

function servePrices(prices, tradeTime = null) {
    mockFetch.mockImplementation(async (url) => {
        const observed = tradeTime ? new Date(tradeTime) : new Date();
        if (url.includes('alpaca.markets')) {
            const snapshots = {};
            for (const [symbol, p] of Object.entries(prices)) {
                snapshots[symbol] = { latestTrade: { p, t: observed.toISOString() } };
            }
            return { ok: true, json: async () => ({ snapshots }) };
        }
        const symbols = new URL(url).searchParams.get('symbols').split(',');
        return yahooOk(
            symbols
                .filter((symbol) => prices[symbol])
                .map((symbol) => ({
                    symbol,
                    regularMarketPrice: prices[symbol],
                    regularMarketTime: observed.getTime() / 1000,
                }))
        );
    });
}

describe.each(['prices', 'quotes'])('/%s across trading sessions', (endpoint) => {
    beforeEach(() => {
        jest.restoreAllMocks();
        jest.useFakeTimers();
    });

    afterEach(() => {
        jest.useRealTimers();
    });

    it.each([96, 97, 100])('fits both KV keys for %i four-letter symbols', async (count) => {
        const request = sessionClient(endpoint);
        const symbols = Array.from(
            { length: count },
            (_, i) => 'AB' + String.fromCharCode(65 + Math.floor(i / 10), 65 + (i % 10))
        );
        servePrices(Object.fromEntries(symbols.map((symbol, i) => [symbol, i + 1])));
        const live = await request('2026-01-05T11:00:00-05:00', symbols.join(','));
        expect(live.cache).toBe('MISS');
        expect(Object.keys(live.body)).toHaveLength(count);
        mockFetch.mockRejectedValue(new Error('timeout'));
        const reversed = symbols.reverse().join(',');
        const cached = await request('2026-01-05T11:00:01-05:00', reversed);
        expect(cached.cache).toBe('HIT');
        expect(cached.body).toEqual(live.body);
        const fallback = await request('2026-01-05T11:01:01-05:00', reversed);
        expect(fallback.cache).toBe('STALE');
        expect(fallback.body).toEqual(live.body);
    });

    it.each([
        ['2026-01-02', '2026-01-03'],
        ['2026-01-03', '2026-01-04'],
    ])('keeps the same weekend closure across midnight after %s', async (from, to) => {
        const request = sessionClient(endpoint);
        servePrices({ VT: 100 }, '2026-01-02T16:00:00-05:00');
        await request(`${from}T23:59:58-05:00`);
        mockFetch.mockRejectedValue(new Error('timeout'));
        expect(await request(`${to}T00:00:01-05:00`)).toMatchObject({
            status: 200,
            cache: 'HIT',
            price: 100,
        });
        expect(mockFetch).toHaveBeenCalledTimes(1);
    });

    it('replaces the Friday close on Sunday reopening while the old TTL is still live', async () => {
        const request = sessionClient(endpoint);
        servePrices({ VT: 100 }, '2026-01-02T16:00:00-05:00');
        expect(await request('2026-01-04T20:59:50-05:00')).toMatchObject({
            cache: 'MISS',
            price: 100,
        });
        expect(await request('2026-01-04T20:59:59-05:00')).toMatchObject({
            cache: 'HIT',
            price: 100,
        });

        servePrices({ VT: 115 }, '2026-01-04T21:29:20-05:00');
        const live = await request('2026-01-04T21:29:50-05:00');
        expect(live).toMatchObject({ cache: 'MISS', price: 115 });
        expect(live.price * 10).toBe(1150);
        expect((live.price - 100) * 10).toBe(150);
        if (endpoint === 'prices') {
            expect(mockFetch.mock.calls[1][0]).toContain('feed=overnight');
        } else {
            expect(live.body.VT).toMatchObject({
                date: '2026-01-04',
                marketTime: Date.parse('2026-01-05T02:29:20Z') / 1000,
            });
        }
        expect((await request('2026-01-04T21:30:00-05:00')).cache).toBe('HIT');
        expect(mockFetch).toHaveBeenCalledTimes(2);
    });

    it('rejects prior-session fallback, preserves same-session age and recovers after errors', async () => {
        const request = sessionClient(endpoint);
        servePrices({ VT: 100 });
        await request('2026-07-06T09:29:50-04:00');
        mockFetch.mockRejectedValue(new Error('timeout'));
        expect((await request('2026-07-06T09:30:00-04:00')).status).toBe(502);
        servePrices({ VT: 112 });
        expect(await request('2026-07-06T09:30:01-04:00')).toMatchObject({
            cache: 'MISS',
            price: 112,
        });
        mockFetch.mockRejectedValue(new Error('timeout'));
        expect(await request('2026-07-06T09:31:02-04:00')).toMatchObject({
            cache: 'STALE',
            price: 112,
            session: '2026-07-06:regular',
            storedAt: '2026-07-06T13:30:01.000Z',
        });
        servePrices({ VT: 117 });
        expect(await request('2026-07-06T09:31:03-04:00')).toMatchObject({
            cache: 'MISS',
            price: 117,
        });
    });

    it('does not backfill across sessions or recache a partially stale basket', async () => {
        const request = sessionClient(endpoint);
        servePrices({ VT: 100, ANET: 80 });
        await request('2026-01-05T15:59:55-05:00', 'ANET,VT');
        servePrices({ VT: 105 });
        const partial = await request('2026-01-05T16:00:00-05:00', 'VT,ANET');
        expect(partial.price).toBe(105);
        expect(partial.other).toBeUndefined();

        servePrices({ VT: 110, ANET: 85 });
        await request('2026-01-05T16:00:10-05:00', 'VT,ANET');
        servePrices({ VT: 115 });
        expect(await request('2026-01-05T16:05:11-05:00', 'ANET,VT')).toMatchObject({
            cache: 'STALE',
            price: 115,
            other: 85,
            session: '2026-01-05:post',
            storedAt: '2026-01-05T21:00:10.000Z',
        });
        servePrices({ VT: 115, ANET: 88 });
        expect(await request('2026-01-05T16:05:12-05:00', 'VT,ANET')).toMatchObject({
            cache: 'MISS',
            price: 115,
            other: 88,
        });
    });

    it('keeps the same overnight session across ET midnight', async () => {
        const request = sessionClient(endpoint);
        servePrices({ VT: 99 });
        await request('2026-07-06T23:59:59-04:00');
        expect(await request('2026-07-07T00:00:01-04:00')).toMatchObject({
            cache: 'HIT',
            price: 99,
        });
        expect(mockFetch).toHaveBeenCalledTimes(1);
        mockFetch.mockRejectedValue(new Error('timeout'));
        expect(await request('2026-07-07T00:05:00-04:00')).toMatchObject({
            cache: 'STALE',
            session: '2026-07-07:overnight',
            storedAt: '2026-07-07T03:59:59.000Z',
        });
        expect((await request('2026-07-07T00:59:59-04:00')).status).toBe(502);
    });
});

// ---------------------------------------------------------------------------
// 23/5 trading schedule & session TTLs
// ---------------------------------------------------------------------------

describe('23/5 trading schedule & session TTLs', () => {
    const cachePutTtl = (env) => {
        const shortPut = env.PRICE_CACHE.put.mock.calls.find(([key]) => !key.endsWith(':lkg'));
        return shortPut?.[2]?.expirationTtl;
    };

    it('treats Sunday 20:30 ET as closed (TTL 3600, no feed=overnight)', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('12/6/2026, 8:30:00 PM');
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 150.83 }));
        const env = makeEnv();

        await worker.fetch(makeReq('VT'), env, makeCtx());

        expect(mockFetch.mock.calls[0][0]).not.toContain('feed=');
        expect(cachePutTtl(env)).toBe(3600);
    });

    it('treats Sunday 21:00 ET as overnight (TTL 300, calls Alpaca with feed=overnight)', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('12/6/2026, 9:00:00 PM');
        const todayISO = new Date().toISOString().slice(0, 10);
        mockFetch.mockResolvedValueOnce({
            ok: true,
            json: async () => ({
                snapshots: { VT: { latestTrade: { p: 151.1, t: `${todayISO}T02:05:00Z` } } },
            }),
        });
        const env = makeEnv();

        const res = await worker.fetch(makeReq('VT'), env, makeCtx());

        expect(mockFetch).toHaveBeenCalledTimes(1);
        expect(mockFetch.mock.calls[0][0]).toContain('feed=overnight');
        expect((await res.json()).VT).toBe(151.1);
        expect(cachePutTtl(env)).toBe(300);
    });

    it('treats Mon–Thu 20:30 ET maintenance pause as pause (TTL 300, skips Alpaca for Yahoo)', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('12/7/2026, 8:30:00 PM');
        mockFetch.mockResolvedValueOnce(
            yahooOk([
                {
                    symbol: 'VT',
                    regularMarketPrice: 150.83,
                    regularMarketTime: 1000,
                    postMarketPrice: 151.25,
                    postMarketTime: 2000,
                },
            ])
        );
        const env = makeEnv();

        const res = await worker.fetch(makeReq('VT'), env, makeCtx());

        expect(mockFetch).toHaveBeenCalledTimes(1);
        expect(mockFetch.mock.calls[0][0]).toContain('yahoo.com');
        expect((await res.json()).VT).toBe(151.25);
        expect(cachePutTtl(env)).toBe(300);
    });

    it('treats Mon–Thu 21:30 ET as overnight (TTL 300, calls Alpaca with feed=overnight)', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('12/7/2026, 9:30:00 PM');
        const todayISO = new Date().toISOString().slice(0, 10);
        mockFetch.mockResolvedValueOnce({
            ok: true,
            json: async () => ({
                snapshots: { VT: { latestTrade: { p: 151.5, t: `${todayISO}T02:35:00Z` } } },
            }),
        });
        const env = makeEnv();

        const res = await worker.fetch(makeReq('VT'), env, makeCtx());

        expect(mockFetch.mock.calls[0][0]).toContain('feed=overnight');
        expect((await res.json()).VT).toBe(151.5);
        expect(cachePutTtl(env)).toBe(300);
    });

    it('treats Tue 01:00 ET as overnight (TTL 300, calls Alpaca with feed=overnight)', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('12/8/2026, 1:00:00 AM');
        const todayISO = new Date().toISOString().slice(0, 10);
        mockFetch.mockResolvedValueOnce({
            ok: true,
            json: async () => ({
                snapshots: { VT: { latestTrade: { p: 151.8, t: `${todayISO}T06:00:00Z` } } },
            }),
        });
        const env = makeEnv();

        await worker.fetch(makeReq('VT'), env, makeCtx());

        expect(mockFetch.mock.calls[0][0]).toContain('feed=overnight');
        expect(cachePutTtl(env)).toBe(300);
    });

    it('switches from overnight to extended hours at exactly 04:00 ET', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('12/8/2026, 4:00:00 AM');
        mockFetch.mockResolvedValueOnce(
            yahooOk([
                {
                    symbol: 'VT',
                    regularMarketPrice: 150.83,
                    regularMarketTime: 1000,
                    preMarketPrice: 151.25,
                    preMarketTime: 2000,
                },
            ])
        );
        const env = makeEnv();

        const res = await worker.fetch(makeReq('VT'), env, makeCtx());

        expect(mockFetch).toHaveBeenCalledTimes(1);
        expect(mockFetch.mock.calls[0][0]).toContain('yahoo.com');
        expect(mockFetch.mock.calls[0][0]).not.toContain('feed=overnight');
        expect((await res.json()).VT).toBe(151.25);
        expect(cachePutTtl(env)).toBe(300);
    });

    it('switches to the regular-session Alpaca feed at exactly 09:30 ET', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('12/8/2026, 9:30:00 AM');
        mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 151.75 }));
        const env = makeEnv();

        const res = await worker.fetch(makeReq('VT'), env, makeCtx());

        expect(mockFetch).toHaveBeenCalledTimes(1);
        expect(mockFetch.mock.calls[0][0]).toContain('alpaca.markets');
        expect(mockFetch.mock.calls[0][0]).not.toContain('feed=');
        expect((await res.json()).VT).toBe(151.75);
        expect(cachePutTtl(env)).toBe(60);
    });

    it('switches to Yahoo post-market pricing at exactly 16:00 ET', async () => {
        jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('12/8/2026, 4:00:00 PM');
        mockFetch.mockResolvedValueOnce(
            yahooOk([
                {
                    symbol: 'VT',
                    regularMarketPrice: 151.75,
                    regularMarketTime: 1000,
                    postMarketPrice: 152.25,
                    postMarketTime: 2000,
                },
            ])
        );
        const env = makeEnv();

        const res = await worker.fetch(makeReq('VT'), env, makeCtx());

        expect(mockFetch).toHaveBeenCalledTimes(1);
        expect(mockFetch.mock.calls[0][0]).toContain('yahoo.com');
        expect((await res.json()).VT).toBe(152.25);
        expect(cachePutTtl(env)).toBe(300);
    });

    it('treats Friday 20:30 ET and Saturday 02:00 ET as closed (TTL 3600, no feed=overnight)', async () => {
        for (const etTime of ['12/11/2026, 8:30:00 PM', '12/12/2026, 2:00:00 AM']) {
            jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue(etTime);
            mockFetch.mockResolvedValueOnce(alpacaOk({ VT: 150.83 }));
            const env = makeEnv();

            await worker.fetch(makeReq('VT'), env, makeCtx());

            expect(mockFetch.mock.calls.at(-1)[0]).not.toContain('feed=');
            expect(cachePutTtl(env)).toBe(3600);
        }
    });
});

// ---------------------------------------------------------------------------
// Partial upstream data — last-known-good backfill
// ---------------------------------------------------------------------------

describe('partial upstream data — LKG backfill', () => {
    it('backfills missing symbols from the LKG entry instead of omitting them', async () => {
        // Alpaca has 3 of 4 tickers; Yahoo (the gap-fill) is rate-limited.
        mockFetch
            .mockResolvedValueOnce(alpacaOk({ ANET: 199.98, GOOG: 337.91, PDD: 84.65 }))
            .mockResolvedValueOnce({ ok: false, status: 429, statusText: 'Too Many Requests' });
        const env = makeEnv({ lkgGet: { VT: 161.17, ANET: 199.0, GOOG: 337.0, PDD: 84.0 } });

        const res = await worker.fetch(makeReq('VT,ANET,GOOG,PDD'), env, makeCtx());

        expect(res.status).toBe(200);
        const json = await res.json();
        expect(json.VT).toBe(161.17); // stale last-known-good, not missing
        expect(json.ANET).toBe(199.98); // fresh Alpaca value still wins
    });

    it('does not cache a still-incomplete map as if complete', async () => {
        mockFetch
            .mockResolvedValueOnce(alpacaOk({ ANET: 199.98 }))
            .mockResolvedValueOnce({ ok: false, status: 429, statusText: 'Too Many Requests' });
        const ctx = makeCtx();

        const res = await worker.fetch(makeReq('VT,ANET'), makeEnv(), ctx);

        expect(res.status).toBe(200);
        expect((await res.json()).VT).toBeUndefined(); // genuinely unknown
        expect(ctx.waitUntil).not.toHaveBeenCalled(); // partial map not cached
    });
});

// ---------------------------------------------------------------------------
// Error handling
// ---------------------------------------------------------------------------

describe('error handling', () => {
    it('returns 502 when both Alpaca and Yahoo fail and no stale cache', async () => {
        mockFetch
            .mockResolvedValueOnce(alpacaFail())
            .mockResolvedValueOnce({ ok: false, status: 500, statusText: 'Error' });

        const res = await worker.fetch(makeReq('VT'), makeEnv(), makeCtx());
        expect(res.status).toBe(502);
    });

    it('returns 400 when symbols param is missing', async () => {
        const req = new Request('https://api.lyeutsaon.com/prices');
        const res = await worker.fetch(req, makeEnv(), makeCtx());
        expect(res.status).toBe(400);
    });

    it('returns 404 for unknown path', async () => {
        const req = new Request('https://api.lyeutsaon.com/unknown');
        const res = await worker.fetch(req, makeEnv(), makeCtx());
        expect(res.status).toBe(404);
    });

    it('scrubs API keys from error messages', async () => {
        const env = makeEnv();
        mockFetch.mockRejectedValueOnce(
            new Error(`Failed with key ${env.ALPACA_API_KEY} and secret ${env.ALPACA_API_SECRET}`)
        );
        mockFetch.mockRejectedValueOnce(new Error('Yahoo fail'));

        const res = await worker.fetch(makeReq('VT'), env, makeCtx());
        const json = await res.json();
        expect(json.detail).not.toContain(env.ALPACA_API_KEY);
        expect(json.detail).not.toContain(env.ALPACA_API_SECRET);
    });
});

// ---------------------------------------------------------------------------
// /quotes endpoint (benchmark indices via Yahoo Finance)
// ---------------------------------------------------------------------------

describe('/quotes endpoint', () => {
    const makeQuotesReq = (symbols = '^GSPC,000001.SS', origin = 'https://fund.lyeutsaon.com') =>
        new Request(`https://api.lyeutsaon.com/quotes?symbols=${encodeURIComponent(symbols)}`, {
            headers: { Origin: origin },
        });

    it('returns price, prevClose, exchange-local date, and marketTime from Yahoo', async () => {
        mockFetch.mockResolvedValueOnce(
            yahooOk([
                {
                    symbol: '^GSPC',
                    regularMarketPrice: 6060,
                    regularMarketPreviousClose: 6000,
                    regularMarketTime: Math.floor(Date.parse('2026-12-21T18:00:00Z') / 1000),
                    exchangeTimezoneName: 'America/New_York',
                },
                {
                    symbol: '000001.SS',
                    regularMarketPrice: 3434,
                    regularMarketPreviousClose: 3400,
                    regularMarketTime: Math.floor(Date.parse('2026-12-21T07:00:00Z') / 1000),
                    exchangeTimezoneName: 'Asia/Shanghai',
                },
            ])
        );

        const ctx = makeCtx();
        const res = await worker.fetch(makeQuotesReq(), makeEnv(), ctx);
        expect(res.status).toBe(200);
        expect(res.headers.get('X-Cache')).toBe('MISS');
        const body = await res.json();
        expect(body['^GSPC']).toEqual({
            price: 6060,
            prevClose: 6000,
            date: '2026-12-21',
            marketTime: Math.floor(Date.parse('2026-12-21T18:00:00Z') / 1000),
        });
        expect(body['000001.SS']).toEqual({
            price: 3434,
            prevClose: 3400,
            date: '2026-12-21',
            marketTime: Math.floor(Date.parse('2026-12-21T07:00:00Z') / 1000),
        });
        expect(ctx.waitUntil).toHaveBeenCalledTimes(1);
    });

    it('returns cached quotes on KV HIT without calling fetch', async () => {
        const cached = {
            '^GSPC': { price: 6000, prevClose: 5950, date: '2026-12-21', marketTime: 1700000000 },
        };
        const res = await worker.fetch(
            makeQuotesReq('^GSPC'),
            makeEnv({ cacheGet: cached }),
            makeCtx()
        );
        expect(res.status).toBe(200);
        expect(res.headers.get('X-Cache')).toBe('HIT');
        expect(mockFetch).not.toHaveBeenCalled();
    });

    it('backfills missing quote from LKG and falls back to stale on Yahoo error', async () => {
        const lkg = {
            '^GSPC': { price: 5990, prevClose: 5950, date: '2026-12-18', marketTime: 1700000000 },
            '000001.SS': {
                price: 3400,
                prevClose: 3390,
                date: '2026-12-18',
                marketTime: 1700000000,
            },
        };
        mockFetch.mockResolvedValueOnce(
            yahooOk([
                {
                    symbol: '^GSPC',
                    regularMarketPrice: 6060,
                    regularMarketPreviousClose: 6000,
                    regularMarketTime: Math.floor(Date.parse('2026-12-21T18:00:00Z') / 1000),
                    exchangeTimezoneName: 'America/New_York',
                },
            ])
        );
        const partialRes = await worker.fetch(makeQuotesReq(), makeEnv({ lkgGet: lkg }), makeCtx());
        expect(partialRes.status).toBe(200);
        const partialBody = await partialRes.json();
        expect(partialBody['^GSPC'].price).toBe(6060);
        expect(partialBody['000001.SS'].price).toBe(3400);

        mockFetch.mockResolvedValueOnce({ ok: false, status: 500, statusText: 'Error' });
        const staleRes = await worker.fetch(makeQuotesReq(), makeEnv({ lkgGet: lkg }), makeCtx());
        expect(staleRes.status).toBe(200);
        expect(staleRes.headers.get('X-Cache')).toBe('STALE');
    });

    it('returns 502 when Yahoo fails and no LKG cache exists', async () => {
        mockFetch.mockResolvedValueOnce({ ok: false, status: 500, statusText: 'Error' });
        const res = await worker.fetch(makeQuotesReq('^GSPC'), makeEnv(), makeCtx());
        expect(res.status).toBe(502);
    });
});
