import { ensurePerformanceSeries } from '../dataLoader.js';
import { whenPerformanceDataReady } from '../state.js';

// Renderers for these charts read `transactionState.performanceSeries`, which is
// loaded lazily to keep it off the boot path (see `ensurePerformanceSeries`).
// Every code path that activates one of them must pass through this gate, or the
// renderer finds an empty series, clears the canvas and draws nothing.
const PERFORMANCE_SERIES_CHART_KEYS = ['performance', 'drawdown', 'rolling', 'volatility', 'beta'];

export function chartNeedsPerformanceSeries(chartKey) {
    return PERFORMANCE_SERIES_CHART_KEYS.includes(chartKey);
}

/**
 * Resolve once the data a chart's renderer reads has been loaded. Charts with no
 * lazy-loaded dependency resolve immediately.
 */
export function ensureChartData(chartKey) {
    if (!chartNeedsPerformanceSeries(chartKey)) {
        return Promise.resolve();
    }
    ensurePerformanceSeries();
    return whenPerformanceDataReady();
}
