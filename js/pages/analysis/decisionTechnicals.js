// Display-only studies. Each sample uses verified weekly closes through that bar.
const DAY = 86_400_000;
const PERIOD = 20;
const RSI_PERIOD = 14;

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

// A pivot becomes available two completed bars later. Never annotate the pivot retroactively.
function updateSwings(state, point) {
    const { closes, highs, lows } = state;
    const i = closes.length - 3;
    if (i >= 2) {
        const pivot = closes[i];
        const neighbors = [closes[i - 2], closes[i - 1], closes[i + 1], closes[i + 2]];
        if (pivot < Math.min(...neighbors)) {
            lows.push({ price: pivot, dMs: state.dates[i] });
            state.low = pivot;
        }
        if (pivot > Math.max(...neighbors)) {
            highs.push({ price: pivot, dMs: state.dates[i] });
            state.high = pivot;
        }
    }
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
        return { side: 'Top', ...low };
    }
    if (falling && prior <= high.price && point.close > high.price && state.broken !== high) {
        state.broken = high;
        return { side: 'Bottom', ...high };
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
        if (availableDay(point.dMs) > Math.min(asOfMs, todayMs)) {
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
        point.study = {
            structure: updateSwings(state, point),
            bands: bollinger(state.closes),
            rsi: count ? updateRsi(state, point.close - previous.close, count) : null,
            setup: Math.abs(state.run) === 9 ? Math.sign(state.run) : 0,
        };
        previous = point;
    }
    if (!previous || todayMs - availableDay(previous.dMs) > 10 * DAY) {
        return null;
    }
    return {
        rsi: previous.study.rsi,
        up: nextTurns(state.low, price, 1),
        down: nextTurns(state.high, price, -1),
    };
}

export function watchLevels(latest) {
    return [...(latest?.up || []), ...(latest?.down || [])];
}

export function studyDescription(latest, formatPrice) {
    const fields = [];
    if (Number.isFinite(latest?.rsi)) {
        fields.push('RSI ' + latest.rsi.toFixed(1));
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
    return fields.length ? 'Weekly · ' + fields.join(' · ') : '';
}

// Least-squares fit to 52 contiguous weekly log closes. Only the displayed endpoint
// or an earlier completed week under the cursor may determine the window.
export function logChannel(points, endX) {
    const count = 52;
    const rows = points.filter((p) => p.x <= endX && p.study).slice(-count);
    if (rows.length !== count) {
        return null;
    }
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
