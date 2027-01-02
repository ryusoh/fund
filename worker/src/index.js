const ALPACA_SNAPSHOTS_URL = 'https://data.alpaca.markets/v2/stocks/snapshots';
const ALLOWED_ORIGIN = 'https://fund.lyeutsaon.com';

function scrubSecrets(text, secrets) {
    let scrubbed = String(text);
    for (const secret of secrets) {
        if (secret) {
            scrubbed = scrubbed.split(secret).join('***');
            scrubbed = scrubbed.split(encodeURIComponent(secret)).join('***');
            // Also scrub form-encoded variants (spaces as +)
            const formEncoded = encodeURIComponent(secret).replace(/%20/g, '+');
            scrubbed = scrubbed.split(formEncoded).join('***');
        }
    }
    return scrubbed;
}

// TTL in seconds per trading session
const TTL = {
    regular: 60, // 09:30–16:00 ET Mon–Fri
    extended: 300, // 04:00–09:30 and 16:00–20:00 ET Mon–Fri
    overnight: 300, // 21:00–04:00 ET Sun–Thu nights (into Mon–Fri 04:00)
    pause: 300, // 20:00–21:00 ET Mon–Thu daily maintenance pause
    closed: 3600, // Fri 20:00–Sun 21:00 ET weekend
};

// Returns 'regular', 'extended', 'overnight', 'pause', or 'closed'
function getTradingSession(et) {
    const day = et.getDay(); // 0=Sun, 6=Sat
    const t = et.getHours() * 60 + et.getMinutes();
    if (day === 6) {
        return 'closed';
    }
    // Sunday: 23/5 trading week opens at 21:00 ET (beginning of Monday's session)
    if (day === 0) {
        return t >= 21 * 60 ? 'overnight' : 'closed';
    }
    if (t < 4 * 60) {
        return 'overnight';
    }
    if (t >= 9 * 60 + 30 && t < 16 * 60) {
        return 'regular';
    }
    if (t >= 4 * 60 && t < 20 * 60) {
        return 'extended';
    }
    if (day === 5) {
        return 'closed';
    }
    return t < 21 * 60 ? 'pause' : 'overnight';
}

// A KV entry can physically outlive a market transition. Both the normal
// cache and its last-known-good sibling belong to one dated trading window.
function getCacheWindow() {
    const et = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
    const session = getTradingSession(et);
    const hour = et.getHours();
    if (session === 'overnight' && hour >= 21) {
        et.setDate(et.getDate() + 1);
    } else if (session === 'closed') {
        // The weekend closure starts on Friday and spans two midnights.
        const daysSinceFriday = et.getDay() === 0 ? 2 : et.getDay() - 5;
        et.setDate(et.getDate() - daysSinceFriday);
    }
    const date = Date.UTC(et.getFullYear(), et.getMonth(), et.getDate());
    const period = session === 'extended' ? (hour < 12 ? 'pre' : 'post') : session;
    return { session, scope: `${new Date(date).toISOString().slice(0, 10)}:${period}` };
}

async function getCacheKey(endpoint, scope, symbols) {
    const prefix = `${endpoint}:${scope}:`;
    const key = prefix + symbols.sort().join(',');
    // Reserve the fallback suffix under KV's 512-byte limit. Each UTF-16
    // code unit needs at most three UTF-8 bytes, so small baskets always fit.
    const limit = 512 - ':lkg'.length;
    if (key.length * 3 <= limit) {
        return key;
    }
    const bytes = new globalThis.TextEncoder().encode(key);
    if (bytes.byteLength <= limit) {
        return key;
    }
    const digest = await globalThis.crypto.subtle.digest('SHA-256', bytes);
    const hex = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('');
    return `${prefix}sha256:${hex}`;
}

function corsHeaders(origin) {
    let isSubdomain = false;
    try {
        if (origin) {
            const url = new URL(origin);
            // Sentinel: Prevent permissive CORS subdomain bypass
            isSubdomain =
                url.protocol === 'https:' &&
                (url.hostname === 'lyeutsaon.com' || url.hostname === 'fund.lyeutsaon.com');
        }
    } catch (err) {
        // eslint-disable-next-line no-console
        console.warn('Invalid URL:', origin, err);
    }

    const allowed =
        origin === ALLOWED_ORIGIN ||
        isSubdomain ||
        origin === 'https://fund.zhuangliulz.workers.dev';
    return {
        'Access-Control-Allow-Origin': allowed ? origin : ALLOWED_ORIGIN,
        'Access-Control-Allow-Methods': 'GET, OPTIONS',
        'Access-Control-Max-Age': '86400',
    };
}

function jsonResponse(data, status, origin, extraHeaders = {}) {
    return new Response(JSON.stringify(data), {
        status,
        headers: {
            'Content-Type': 'application/json',
            'X-Content-Type-Options': 'nosniff',
            'Strict-Transport-Security': 'max-age=31536000; includeSubDomains; preload',
            'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'",
            'X-Frame-Options': 'DENY',
            'Referrer-Policy': 'strict-origin-when-cross-origin',
            'Permissions-Policy': 'geolocation=(), microphone=(), camera=(), payment=()',
            ...corsHeaders(origin),
            ...extraHeaders,
        },
    });
}

function _isValidAlpacaTradeDate(snapshot, todayUTC, isOvernight) {
    if (!isOvernight) {
        return true;
    }
    const tradeDate = snapshot?.latestTrade?.t
        ? new Date(snapshot.latestTrade.t).toISOString().slice(0, 10)
        : null;
    return tradeDate && tradeDate >= todayUTC;
}

function _processAlpacaSnapshots(snapshots, isOvernight) {
    const todayUTC = new Date().toISOString().slice(0, 10);
    const prices = {};
    for (const [ticker, snapshot] of Object.entries(snapshots)) {
        const price = snapshot?.latestTrade?.p ?? null;
        if (price !== null && _isValidAlpacaTradeDate(snapshot, todayUTC, isOvernight)) {
            prices[ticker] = price;
        }
    }
    return prices;
}

async function fetchFromAlpaca(symbols, env, session) {
    // During pre/post-market extended hours (04:00–09:30 and 16:00–20:00 ET)
    // and the 20:00–21:00 ET maintenance pause, the Alpaca free-tier IEX feed
    // only carries regular-session trades. latestTrade.p would be the stale
    // last close — skip Alpaca so Yahoo Finance can serve fresh
    // preMarketPrice / postMarketPrice instead.
    if (session === 'extended' || session === 'pause') {
        throw new Error(`Alpaca skipped: ${session} session, using Yahoo Finance`);
    }
    const isOvernight = session === 'overnight';
    const feedParam = isOvernight ? '&feed=overnight' : '';
    const url = `${ALPACA_SNAPSHOTS_URL}?symbols=${encodeURIComponent(symbols.join(','))}${feedParam}`;
    const response = await fetch(url, {
        headers: {
            'APCA-API-KEY-ID': env.ALPACA_API_KEY,
            'APCA-API-SECRET-KEY': env.ALPACA_API_SECRET,
            Accept: 'application/json',
        },
        signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) {
        throw new Error(`Alpaca API error: ${response.status} ${response.statusText}`);
    }
    const data = await response.json();
    // Transform { snapshots: { VT: { latestTrade: { p: 139.49, t: '...', ... }, ... }, ... } }
    // into { VT: 139.49, ... }
    // During overnight, skip tickers whose last trade predates today (UTC) — they didn't
    // trade in this overnight session and the caller will fill the gap via Yahoo Finance.
    const snapshots = data.snapshots ?? data; // API may return object directly
    return _processAlpacaSnapshots(snapshots, isOvernight);
}

const YAHOO_UA =
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36';
const YAHOO_CRUMB_KV_KEY = 'yahoo:crumb:v1';

// Fetches a Yahoo Finance session cookie + crumb, caching both in KV for 1 hour.
async function getYahooCrumb(env) {
    const cached = await env.PRICE_CACHE.get(YAHOO_CRUMB_KV_KEY);
    if (cached) {
        return JSON.parse(cached);
    }

    // Step 1 — obtain session cookies from the consent/identity endpoint
    const cookieRes = await fetch('https://fc.yahoo.com', {
        headers: { 'User-Agent': YAHOO_UA },
        redirect: 'follow',
        signal: AbortSignal.timeout(5000),
    });
    const rawCookie = cookieRes.headers.get('set-cookie') ?? '';
    // Keep only name=value pairs (strip attributes like Path, Domain, …)
    const cookie = rawCookie
        .split(',')
        .map((c) => c.split(';')[0].trim())
        .filter(Boolean)
        .join('; ');

    // Step 2 — exchange the cookie for a crumb
    const crumbRes = await fetch('https://query2.finance.yahoo.com/v1/test/getcrumb', {
        headers: { 'User-Agent': YAHOO_UA, Cookie: cookie },
        signal: AbortSignal.timeout(5000),
    });
    if (!crumbRes.ok) {
        throw new Error(`Yahoo crumb fetch failed: ${crumbRes.status}`);
    }
    const crumb = await crumbRes.text();
    if (!crumb || crumb.includes('<')) {
        throw new Error('Yahoo crumb fetch returned HTML (blocked)');
    }

    const result = { crumb, cookie };
    // Cache for 55 minutes — crumbs are valid for ~1 hour
    await env.PRICE_CACHE.put(YAHOO_CRUMB_KV_KEY, JSON.stringify(result), {
        expirationTtl: 3300,
    });
    return result;
}

function _formatDateInTimeZone(unixSeconds, timeZone) {
    if (!Number.isFinite(unixSeconds) || unixSeconds <= 0) {
        return null;
    }
    const ms = unixSeconds * 1000;
    try {
        return new Intl.DateTimeFormat('en-CA', {
            timeZone: timeZone || 'America/New_York',
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
        }).format(new Date(ms));
    } catch {
        return new Date(ms).toISOString().slice(0, 10);
    }
}

function _resolveYahooQuote(quote) {
    if (!quote) {
        return null;
    }

    let bestPrice = quote.regularMarketPrice ?? null;
    let bestTime = quote.regularMarketTime ?? 0;

    const candidates = [
        [quote.postMarketPrice, quote.postMarketTime],
        [quote.preMarketPrice, quote.preMarketTime],
        [quote.overnightMarketPrice, quote.overnightMarketTime],
    ];
    for (const [price, time] of candidates) {
        if (price != null && (time ?? 0) > bestTime) {
            bestPrice = price;
            bestTime = time ?? 0;
        }
    }

    if (bestPrice === null) {
        return null;
    }

    const prevClose = quote.regularMarketPreviousClose ?? quote.chartPreviousClose ?? null;
    const date = _formatDateInTimeZone(bestTime, quote.exchangeTimezoneName);

    return {
        price: bestPrice,
        prevClose: Number.isFinite(prevClose) && prevClose > 0 ? prevClose : null,
        date,
        marketTime: bestTime || null,
    };
}

function _resolveYahooPrice(quote) {
    return _resolveYahooQuote(quote)?.price ?? null;
}

function _parseYahooPrices(results) {
    const prices = {};
    for (const quote of results) {
        const price = _resolveYahooPrice(quote);
        if (quote?.symbol && price !== null) {
            prices[quote.symbol] = price;
        }
    }
    return prices;
}

function _parseYahooQuotes(results) {
    const quotes = {};
    for (const quote of results) {
        const resolved = _resolveYahooQuote(quote);
        if (quote?.symbol && resolved) {
            quotes[quote.symbol] = resolved;
        }
    }
    return quotes;
}

async function _fetchYahooRawQuotes(symbols, env) {
    const { crumb, cookie } = await getYahooCrumb(env);
    const url = `https://query2.finance.yahoo.com/v7/finance/quote?symbols=${encodeURIComponent(symbols.join(','))}&crumb=${encodeURIComponent(crumb)}`;
    const response = await fetch(url, {
        headers: { 'User-Agent': YAHOO_UA, Cookie: cookie, Accept: 'application/json' },
        signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) {
        // Crumb may have expired mid-session — evict cache so next request re-fetches
        if (response.status === 401) {
            await env.PRICE_CACHE.delete(YAHOO_CRUMB_KV_KEY);
        }
        throw new Error(`Yahoo Finance API error: ${response.status} ${response.statusText}`);
    }
    const data = await response.json();
    const results = data?.quoteResponse?.result ?? [];
    if (results.length === 0) {
        throw new Error('Yahoo Finance returned no results');
    }
    return results;
}

async function fetchFromYahoo(symbols, env) {
    const results = await _fetchYahooRawQuotes(symbols, env);
    return _parseYahooPrices(results);
}

async function fetchYahooQuotes(symbols, env) {
    try {
        const results = await _fetchYahooRawQuotes(symbols, env);
        return _parseYahooQuotes(results);
    } catch (err) {
        const safeMsg = scrubSecrets(err.message || String(err), [
            env.ALPACA_API_KEY,
            env.ALPACA_API_SECRET,
        ]);
        // eslint-disable-next-line no-console
        console.error('Error fetching quotes from Yahoo:', safeMsg);
        return { error: 'Failed to fetch quotes', detail: safeMsg };
    }
}

async function _resolvePricesFallback(env, missingFromAlpaca, prices) {
    if (missingFromAlpaca.length > 0) {
        try {
            const yahooPrices = await fetchFromYahoo(missingFromAlpaca, env);
            Object.assign(prices, yahooPrices);
        } catch (yahooErr) {
            const safeYahooMsg = scrubSecrets(yahooErr.message || String(yahooErr), [
                env.ALPACA_API_KEY,
                env.ALPACA_API_SECRET,
            ]);
            // eslint-disable-next-line no-console
            console.error('Error fetching from Yahoo:', safeYahooMsg);
            if (Object.keys(prices).length === 0) {
                return { error: 'Failed to fetch prices', detail: safeYahooMsg };
            }
            // Partial: Alpaca got some tickers, Yahoo failed for the rest — serve what we have
        }
    }
    return prices;
}

function _parseSymbols(symbolsParam) {
    return [
        ...new Set(
            symbolsParam
                .split(',')
                .map((s) => s.trim().toUpperCase())
                .filter(Boolean)
        ),
    ];
}

async function _fetchPricesWithFallback(symbols, env, session) {
    let prices = {};
    try {
        prices = await fetchFromAlpaca(symbols, env, session);
    } catch (err) {
        const safeMsg = scrubSecrets(err.message || String(err), [
            env.ALPACA_API_KEY,
            env.ALPACA_API_SECRET,
        ]);
        // eslint-disable-next-line no-console
        console.error('Error fetching from Alpaca:', safeMsg);
        // Alpaca failed or was skipped (extended/pause session) — Yahoo handles everything
    }

    const missingFromAlpaca = symbols.filter((s) => !(s in prices));
    return _resolvePricesFallback(env, missingFromAlpaca, prices);
}

function _validateRequest(request, origin, url) {
    if (request.method !== 'GET') {
        return jsonResponse({ error: 'Method not allowed' }, 405, origin);
    }
    if (url.pathname !== '/prices' && url.pathname !== '/quotes') {
        return jsonResponse({ error: 'Not found' }, 404, origin);
    }
    const symbolsParam = url.searchParams.get('symbols');
    if (!symbolsParam) {
        return jsonResponse({ error: 'Missing required query param: symbols' }, 400, origin);
    }
    if (symbolsParam.length > 1000) {
        return jsonResponse(
            { error: 'Symbols parameter exceeds maximum length of 1000' },
            400,
            origin
        );
    }
    return null; // Valid
}

function _handleCorsPreflight(origin) {
    return new Response(null, {
        status: 204,
        headers: {
            ...corsHeaders(origin),
            'X-Content-Type-Options': 'nosniff',
            'Strict-Transport-Security': 'max-age=31536000; includeSubDomains; preload',
            'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'",
            'X-Frame-Options': 'DENY',
            'Referrer-Policy': 'strict-origin-when-cross-origin',
            'Permissions-Policy': 'geolocation=(), microphone=(), camera=(), payment=()',
        },
    });
}

function _parseAndValidateSymbols(symbolsParam, origin) {
    const symbols = _parseSymbols(symbolsParam);
    if (symbols.length === 0) {
        return { errorResponse: jsonResponse({ error: 'No valid symbols provided' }, 400, origin) };
    }
    if (symbols.length > 100) {
        return {
            errorResponse: jsonResponse(
                { error: 'Maximum of 100 symbols allowed per request' },
                400,
                origin
            ),
        };
    }
    return { symbols };
}

const LKG_TTL = 3600;

async function _fallbackResponse(result, missing, env, cacheKey, scope, origin) {
    const stale = await env.PRICE_CACHE.get(`${cacheKey}:lkg`, { type: 'json' });
    const age = Date.now() - stale?.storedAt;
    if (!stale?.data || !Number.isFinite(stale.storedAt) || age < 0 || age >= LKG_TTL * 1000) {
        return result.error
            ? jsonResponse(result, 502, origin)
            : jsonResponse(result, 200, origin, { 'X-Cache': 'MISS' });
    }

    // Only complete baskets are saved. Keep any fresh symbols and report
    // the original fallback time without renewing its TTL on partial data.
    const data = result.error ? {} : { ...result };
    for (const symbol of missing) {
        data[symbol] = stale.data[symbol];
    }
    return jsonResponse(data, 200, origin, {
        'X-Cache': 'STALE',
        'X-Cache-Session': scope,
        'X-Cache-Stored-At': new Date(stale.storedAt).toISOString(),
    });
}

function _updateCache(ctx, env, cacheKey, data, ttl) {
    const storedAt = Date.now();
    const lkgKey = `${cacheKey}:lkg`;
    ctx.waitUntil(
        Promise.all([
            env.PRICE_CACHE.put(cacheKey, JSON.stringify(data), { expirationTtl: ttl }),
            // Last-known-good: only write when expired (1h TTL).
            env.PRICE_CACHE.get(lkgKey).then((existing) => {
                if (!existing) {
                    return env.PRICE_CACHE.put(lkgKey, JSON.stringify({ storedAt, data }), {
                        expirationTtl: LKG_TTL,
                    });
                }
            }),
        ])
    );
}

export default {
    async fetch(request, env, ctx) {
        const origin = request.headers.get('Origin') ?? '';

        // Handle CORS preflight
        if (request.method === 'OPTIONS') {
            return _handleCorsPreflight(origin);
        }

        const url = new URL(request.url);
        const validationResponse = _validateRequest(request, origin, url);
        if (validationResponse) {
            return validationResponse;
        }

        const symbolsParam = url.searchParams.get('symbols');
        // Normalise and deduplicate symbols
        const parsed = _parseAndValidateSymbols(symbolsParam, origin);
        if (parsed.errorResponse) {
            return parsed.errorResponse;
        }
        const symbols = parsed.symbols;

        const { session, scope } = getCacheWindow();
        const cacheKey = await getCacheKey(url.pathname.slice(1), scope, symbols);
        const cached = await env.PRICE_CACHE.get(cacheKey, { type: 'json' });
        if (cached) {
            return jsonResponse(cached, 200, origin, { 'X-Cache': 'HIT' });
        }

        const quotes = url.pathname === '/quotes';
        const result = quotes
            ? await fetchYahooQuotes(symbols, env)
            : await _fetchPricesWithFallback(symbols, env, session);
        const missing = symbols.filter((s) => !(quotes ? result[s]?.price > 0 : result[s] > 0));
        if (result.error || missing.length) {
            return _fallbackResponse(result, missing, env, cacheKey, scope, origin);
        }

        _updateCache(ctx, env, cacheKey, result, TTL[session]);
        return jsonResponse(result, 200, origin, { 'X-Cache': 'MISS' });
    },
};
