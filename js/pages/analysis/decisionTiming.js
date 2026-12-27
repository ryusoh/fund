import { CHART_LABEL_BACKGROUND } from '../../transactions/chart/config.js';

const BUY = new Set(['BUY_INITIATE', 'STRONG_BUY_INITIATE', 'ADD', 'STRONG_BUY_ADD']);
const day = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });

export async function fetchPaperTiming(host = window.location.hostname) {
    if (host !== 'localhost' && host !== '127.0.0.1') {
        return null;
    }
    const controller = new window.AbortController();
    const timeout = setTimeout(() => controller.abort(), 1000);
    try {
        const response = await fetch('/__fund/timing', {
            signal: controller.signal,
            cache: 'no-store',
            mode: 'same-origin',
            redirect: 'error',
        });
        return response.ok ? await response.json() : null;
    } catch {
        return null;
    } finally {
        clearTimeout(timeout);
    }
}

// Read the plan only after the chart's own valuation has approved an increase.
export function timingCue(paper, symbol, decision) {
    const cue = paper?.cues?.[symbol];
    if (
        !cue ||
        !(Date.now() < Date.parse(paper.expires)) ||
        !BUY.has(decision?.verdictCode) ||
        decision.gate1Broken ||
        decision.kellyUnavailable
    ) {
        return null;
    }
    const entry = Date.parse(paper.entry);
    if (!Number.isFinite(entry) || !validSchedule(cue, entry)) {
        return null;
    }
    const action = describe(cue, entry);
    const start = Date.parse(cue.start);
    const through = Date.parse(cue.through);
    return Number.isFinite(cue.gap) && start < through && through < entry
        ? { ...action, comparison: { start, through, gap: cue.gap } }
        : action;
}

function validSchedule(cue, entry) {
    if (cue.kind === 'balance') {
        return true;
    }
    const review = Date.parse(cue.due) > entry;
    if (cue.kind === 'wait') {
        return review;
    }
    if (!Number.isFinite(cue.gap) || !cue.sector) {
        return false;
    }
    return cue.gap < 0 ? cue.kind === 'split' && review : cue.kind === 'full';
}

function describe(cue, entry) {
    const date = day.format(entry);
    if (cue.kind === 'wait') {
        return {
            portion: 0,
            description: 'Paper · Wait until review on ' + day.format(Date.parse(cue.due)),
        };
    }
    if (cue.kind === 'balance') {
        return { portion: 1, description: 'Paper · Remaining order on ' + date };
    }
    const split = cue.kind === 'split';
    const action = split
        ? 'Half on ' + date + ', review on ' + day.format(Date.parse(cue.due))
        : 'Full order on ' + date;
    const relative = cue.gap < 0 ? 'trailed' : 'led';
    const magnitude = Math.abs(cue.gap).toFixed(1);
    const reason =
        cue.gap === 0
            ? 'matched ' + cue.sector
            : relative + ' ' + cue.sector + ' by ' + magnitude + ' pp';
    return {
        portion: split ? 0.5 : 1,
        description: 'Paper · ' + action + ' · ' + reason + ' over 20 sessions',
    };
}

// These two halves form one order inside the price label, not points on the time axis.
export function paintSchedule(ctx, x, y, span, portion, colors) {
    const white = colors.current || '#fff';
    const accent = portion === 1 ? colors.greenDeep || '#81c995' : colors.gold || '#f0b90b';
    ctx.save();
    ctx.fillStyle = CHART_LABEL_BACKGROUND;
    ctx.beginPath();
    if (typeof ctx.roundRect === 'function') {
        ctx.roundRect(x - 7, y - 7, span + 14, 14, 7);
    } else {
        ctx.rect(x - 7, y - 7, span + 14, 14);
    }
    ctx.fill();
    const circle = (cx, color, part) => {
        ctx.beginPath();
        ctx.arc(cx, y, 4.6, 0, Math.PI * 2);
        // Mask the quote point under the unfilled part of the order.
        ctx.fillStyle = '#05070d';
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.25;
        ctx.stroke();
        if (part === 0) {
            return;
        }
        ctx.beginPath();
        const start = part < 0 ? -Math.PI / 2 : Math.PI / 2;
        ctx.arc(cx, y, 4.6, start, start + Math.PI * 2 * Math.abs(part));
        ctx.fillStyle = color;
        ctx.fill();
    };
    if (portion === 1) {
        circle(x, white, 1);
        ctx.beginPath();
        ctx.arc(x, y, 6.4, 0, Math.PI * 2);
        ctx.strokeStyle = accent;
        ctx.stroke();
    } else {
        circle(x, white, portion);
        ctx.fillStyle = accent;
        for (let i = 1; i <= 4; i++) {
            ctx.beginPath();
            ctx.arc(x + 5 + (i * (span - 10)) / 5, y, 0.9, 0, Math.PI * 2);
            ctx.fill();
        }
        circle(x + span, accent, -0.5);
    }
    ctx.restore();
}
