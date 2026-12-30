// Chart studies use only observations available through each bar.
const DAY = 86_400_000;
const PERIOD = 20;
const RSI_PERIOD = 14;
const MIN_RSI_DIVERGENCE = 1;

function bollinger(closes) {
    if (closes.length < PERIOD) {
        return null;
    }
    const sample = closes.slice(-PERIOD);
    const mean = sample.reduce((sum, value) => sum + value, 0) / PERIOD;
    const variance = sample.reduce((sum, value) => sum + (value - mean) ** 2, 0) / PERIOD;
    const width = 2 * Math.sqrt(variance);
    return { lower: mean - width, mean, upper: mean + width };
}

function updateRsi(state, change, count) {
    // Seed with 14 changes, then use Wilder smoothing. Flat prices are neutral.
    const weight = 1 / Math.min(count, RSI_PERIOD);
    state.gain += (Math.max(0, change) - state.gain) * weight;
    state.loss += (Math.max(0, -change) - state.loss) * weight;
    if (count < RSI_PERIOD) {
        return null;
    }
    const sum = state.gain + state.loss;
    return sum > 0 ? (100 * state.gain) / sum : 50;
}

// Setup only. A price flip starts a run of closes above or below four bars earlier.
function setupCount(closes, run) {
    const i = closes.length - 1;
    if (i < 5) {
        return 0;
    }
    const direction = Math.sign(closes[i] - closes[i - 4]);
    const prior = Math.sign(closes[i - 1] - closes[i - 5]);
    if (direction * prior < 0) {
        return direction;
    }
    return direction * run > 0 ? run + direction : 0;
}

// Compare RSI at consecutive price pivots of the same kind. A pivot becomes
// available two completed weeks later, even when the daily trace is displayed.
function confirmSwing(state) {
    const { closes, highs, lows } = state;
    const i = closes.length - 3;
    if (i < 2) {
        return null;
    }
    const price = closes[i];
    const neighbors = [closes[i - 2], closes[i - 1], closes[i + 1], closes[i + 2]];
    const high = price > Math.max(...neighbors);
    if (!high && price >= Math.min(...neighbors)) {
        return null;
    }
    const swings = high ? highs : lows;
    const from = swings[swings.length - 1];
    const to = { price, dMs: state.dates[i], rsi: state.rsis[i] };
    swings.push(to);
    state[high ? 'high' : 'low'] = price;
    if (!Number.isFinite(from?.rsi) || !Number.isFinite(to.rsi)) {
        return null;
    }
    const direction = high ? 1 : -1;
    if (
        direction * (price - from.price) <= 0 ||
        direction * (from.rsi - to.rsi) < MIN_RSI_DIVERGENCE
    ) {
        return null;
    }
    return { side: high ? 'Bearish' : 'Bullish', from, to };
}

function updateStructure(state, point) {
    const { closes, highs, lows } = state;
    if (point.close > state.high) {
        state.high = null;
    }
    if (point.close < state.low) {
        state.low = null;
    }
    if (highs.length < 2 || lows.length < 2) {
        return null;
    }
    const [priorHigh, high] = highs.slice(-2);
    const [priorLow, low] = lows.slice(-2);
    const prior = closes[closes.length - 2];
    const rising = high.price > priorHigh.price && low.price > priorLow.price;
    const falling = high.price < priorHigh.price && low.price < priorLow.price;
    if (rising && prior >= low.price && point.close < low.price && state.broken !== low) {
        state.broken = low;
        return { side: 'Top', price: low.price, dMs: low.dMs };
    }
    if (falling && prior <= high.price && point.close > high.price && state.broken !== high) {
        state.broken = high;
        return { side: 'Bottom', price: high.price, dMs: high.dMs };
    }
    return null;
}

// In unscaled USD each half turn changes the square root of price by one.
// Start strictly beyond the quote and stop before a descending root crosses zero.
function nextTurns(anchor, price, direction) {
    if (
        !(anchor > 0) ||
        !(price > 0) ||
        !Number.isFinite(price) ||
        direction * (price - anchor) < 0
    ) {
        return [];
    }
    const root = Math.sqrt(anchor);
    const distance = direction * (Math.sqrt(price) - root);
    const tolerance = 4 * Number.EPSILON * Math.max(root, Math.sqrt(price));
    const first = Math.floor(distance + tolerance) + 1;
    const levels = [];
    for (const step of [first, first + 1]) {
        const target = root + direction * step;
        if (target > 0) {
            levels.push({ anchor, turns: step / 2, level: target ** 2 });
        }
    }
    return levels;
}

function emptyWindow() {
    return {
        closes: [],
        dates: [],
        rsis: [],
        highs: [],
        lows: [],
        broken: null,
        gain: 0,
        loss: 0,
        run: 0,
        low: null,
        high: null,
    };
}

// Yahoo timestamps a weekly close with the Monday of its week. Wait until Saturday UTC.
export function availableDay(dMs) {
    return new Date(dMs).getUTCDay() === 1 ? dMs + 5 * DAY : dMs;
}

export function weeklyStudies(prices, todayMs, price, asOfMs = todayMs) {
    let state = emptyWindow();
    let previous;
    for (const point of prices) {
        if ((point.daily ? point.dMs : availableDay(point.dMs)) > Math.min(asOfMs, todayMs)) {
            continue;
        }
        const days = (point.dMs - previous?.dMs) / DAY;
        if (!(days >= 4 && days <= 10)) {
            state = emptyWindow();
        }
        const count = state.closes.length;
        state.closes.push(point.close);
        state.run = setupCount(state.closes, state.run);
        state.dates.push(point.dMs);
        const rsi = count ? updateRsi(state, point.close - previous.close, count) : null;
        state.rsis.push(rsi);
        point.study = {
            divergence: confirmSwing(state),
            structure: updateStructure(state, point),
            bands: bollinger(state.closes),
            rsi,
            setup: Math.abs(state.run) === 9 ? Math.sign(state.run) : 0,
        };
        previous = point;
    }
    if (
        !previous ||
        todayMs - (previous.daily ? previous.dMs : availableDay(previous.dMs)) > 10 * DAY
    ) {
        return null;
    }
    return {
        rsi: previous.study.rsi,
        divergence: previous.study.divergence,
        up: nextTurns(state.low, price, 1),
        down: nextTurns(state.high, price, -1),
    };
}

export function previewExpiresAt(daily, priceAsOf) {
    return Math.min(Date.parse(daily?.closeAt), Date.parse(priceAsOf) + 120000);
}

function preview(daily, config, todayMs, price) {
    const stamp = Date.parse(config?.priceAsOf);
    const open = Date.parse(daily.openAt);
    const expires = previewExpiresAt(daily, config?.priceAsOf);
    const now = Date.now();
    if (
        config?.priceSource !== 'realtime_feed' ||
        !Number.isFinite(price) ||
        price <= 0 ||
        !(open <= stamp && stamp <= now && now < expires) ||
        Math.floor(open / DAY) * DAY !== todayMs
    ) {
        return null;
    }
    return { d: daily.openAt.slice(0, 10), dMs: todayMs, close: price, provisional: true };
}

function addDailyStudies(prices) {
    const state = emptyWindow();
    let bands = null;
    for (const point of prices) {
        // Carry only completed weeks forward. A live tick cannot move the envelope.
        if (point.weekly) {
            bands = point.weekly.bands;
        }
        const count = state.closes.length;
        const last = state.closes[count - 1];
        state.closes.push(point.close);
        state.run = setupCount(state.closes, state.run);
        point.study = {
            daily: true,
            bands,
            rsi: count ? updateRsi(state, point.close - last, count) : null,
            setup: point.weekly?.setup || 0,
            daySetup: Math.abs(state.run) === 9 ? Math.sign(state.run) : 0,
            provisional: Boolean(point.provisional),
            structure: point.weekly?.structure || null,
            divergence: point.weekly?.divergence || null,
        };
    }
}

// A fresh calculation always starts with the last published close. The temporary
// quote is never written to history or counted as another completed session.
export function dailyStudies(history, config, todayMs, price) {
    const daily = history.daily;
    if (!Array.isArray(daily?.bars) || !daily.bars.length || history.symbol !== config?.symbol) {
        return null;
    }
    const cutoff = Math.min(todayMs, Date.parse(history.asOf));
    /** @typedef {{d:string, dMs:number, close:number, daily:boolean, provisional?:boolean, weekly?:object, study?:object}} SessionPoint */
    /** @type {SessionPoint[]} */
    const prices = [];
    /** @type {(SessionPoint & {source: SessionPoint})[]} */
    const weeks = [];
    for (const bar of daily.bars) {
        const dMs = Date.parse(bar?.d);
        if (!(
            dMs <= cutoff &&
            dMs > (prices[prices.length - 1]?.dMs ?? 0) &&
            Number.isFinite(bar.c) &&
            bar.c > 0
        )) {
            return null;
        }
        const point = { d: bar.d, dMs, close: bar.c, daily: true };
        prices.push(point);
        if (bar.weekEnd) {
            weeks.push({ ...point, source: point });
        }
    }
    const weekly = weeklyStudies(weeks, todayMs, price);
    for (const week of weeks) {
        week.source.weekly = week.study;
    }
    const live = preview(daily, config, todayMs, price);
    if (live && live.dMs > prices[prices.length - 1].dMs) {
        prices.push({ ...live, daily: true });
    }
    addDailyStudies(prices);
    const last = prices[prices.length - 1];
    const latest =
        todayMs - last.dMs <= 5 * DAY ? { ...weekly, daily: last.study, through: last.d } : weekly;
    return { prices, latest };
}

export function watchLevels(latest) {
    return [...(latest?.up || []), ...(latest?.down || [])];
}

export function studyDescription(latest, formatPrice) {
    const fields = [];
    if (Number.isFinite(latest?.rsi)) {
        fields.push('RSI ' + latest.rsi.toFixed(1));
    }
    if (latest?.divergence) {
        fields.push(divergenceLabel(latest.divergence));
    }
    for (const [arrow, levels] of [
        ['↑', latest?.up],
        ['↓', latest?.down],
    ]) {
        if (levels?.length) {
            const prices = levels.map(
                ({ turns, level }) => turns * 360 + '° ' + formatPrice(level)
            );
            fields.push(
                'Gann ' +
                    arrow +
                    ' ' +
                    prices.join(' · ') +
                    ' from ' +
                    formatPrice(levels[0].anchor)
            );
        }
    }
    const weekly = fields.length ? 'Weekly · ' + fields.join(' · ') : '';
    const d = latest?.daily;
    if (!Number.isFinite(d?.rsi)) {
        return weekly;
    }
    const label = d.provisional ? 'Live' : latest.through;
    const setup = d.daySetup ? ' · ' + (d.daySetup > 0 ? 'Up 9' : 'Down 9') : '';
    const reading = label + ' · RSI 14D ' + d.rsi.toFixed(1) + setup;
    return [reading, weekly].filter(Boolean).join(' · ');
}

export function divergenceLabel({ side, from, to }) {
    return side + ' RSI divergence ' + from.rsi.toFixed(1) + ' → ' + to.rsi.toFixed(1);
}

// Use the longest complete window through the inspected week, without
// bridging data gaps or fitting a partial window.
export function logChannel(points, endX, maxWeeks = 104) {
    const rows = points.filter((p) => p.x <= endX && p.study).slice(-maxWeeks);
    return (
        (rows.length === 104 && fitChannel(rows)) ||
        (rows.length >= 52 ? fitChannel(rows.slice(-52)) : null)
    );
}

function fitChannel(rows) {
    const count = rows.length;
    const first = rows[0];
    const last = rows[count - 1];
    let sum = 0;
    let sumXY = 0;
    let sumXX = 0;
    const center = (count - 1) / 2;
    const logs = [];
    for (let i = 0; i < count; i++) {
        const gap = i ? (rows[i].dMs - rows[i - 1].dMs) / DAY : 7;
        if (gap < 4 || gap > 10) {
            return null;
        }
        const y = Math.log(rows[i].close);
        logs.push(y);
        sum += y;
        sumXY += (i - center) * y;
        sumXX += (i - center) ** 2;
    }
    const mean = sum / count;
    const slope = sumXY / sumXX;
    const variance =
        logs.reduce((total, log, i) => total + (log - mean - (i - center) * slope) ** 2, 0) / count;
    const deviation = Math.sqrt(variance);
    const start = mean - center * slope;
    const end = mean + center * slope;
    // An exact exponential trend can leave only floating-point noise in the residuals.
    const hasWidth = deviation > 1e-12;
    const offsets = hasWidth ? [-2, -1, 0, 1, 2] : [0];
    return {
        weeks: count,
        x1: first.x,
        x2: last.x,
        position: hasWidth ? (logs[count - 1] - end) / deviation : null,
        levels: offsets.map((sigma) => ({
            sigma,
            start: Math.exp(start + sigma * deviation),
            end: Math.exp(end + sigma * deviation),
        })),
    };
}
