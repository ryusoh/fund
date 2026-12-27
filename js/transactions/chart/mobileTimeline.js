import { INITIAL_CHART_DATE_RANGE } from '../../config.js';
import { setChartDateRange, transactionState } from '../state.js';
import { updateContextYearFromRange } from '../terminal/dateUtils.js';

function ytdStart() {
    return `${new Date().getFullYear()}-01-01`;
}

// The short step shows YTD on a portfolio plot and ±1 year on a ticker.
export function currentPlotHorizon() {
    const { chartDateRange: range, chartDateRangeIsPreset } = transactionState;
    if (!range?.from && !range?.to) {
        return 'full';
    }
    if (!chartDateRangeIsPreset) {
        return null;
    }
    return range.from === ytdStart() && !range.to ? '1y' : '2y';
}

// A custom date filter has no step. The first gesture selects either endpoint.
export function pinchHorizon(current, ratio) {
    if (ratio >= 1.2) {
        return current === 'full' ? '2y' : '1y';
    }
    if (ratio <= 0.8) {
        return current === '1y' ? '2y' : 'full';
    }
    return null;
}

export function selectMobileHorizon(horizon) {
    const range =
        horizon === '1y'
            ? { from: ytdStart(), to: null }
            : horizon === '2y'
              ? INITIAL_CHART_DATE_RANGE
              : { from: null, to: null };
    setChartDateRange(range, { preset: true });
    updateContextYearFromRange(range);
}
