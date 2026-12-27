// Run the same three gates as the Decision Board, with each paper book's own holdings.
import { readFileSync } from 'node:fs';
import { computeMetrics, evaluateTickerDecision } from '../../js/pages/analysis/decision.js';

const { configs, weights, flags, nowMs } = JSON.parse(readFileSync(0, 'utf8'));
// computeMetrics checks refresh deadlines with Date.now(). Pin this isolated process to capture.
Date.now = () => nowMs;
const rows = {};
for (const config of configs) {
    const { symbol } = config;
    const metrics = computeMetrics(config);
    const decisions = {};
    for (const [book, positions] of Object.entries(weights)) {
        const d = evaluateTickerDecision(config, metrics, {
            currentWeight: positions[symbol] ?? 0,
            nowMs,
            flagsGeneratedAt: flags.generatedAt,
            eventFlags: flags.flags.filter((flag) => flag.ticker?.toUpperCase() === symbol),
        });
        decisions[book] = {
            code: d.verdictCode,
            zone: d.zone,
            weight: d.currentWeight,
            target: d.verdictCode === 'TRIM_RICH' ? d.richTargetWeight : d.targetWeight,
            cap: d.maxWeight,
            deadband: d.deadband,
            buyBoundary: d.bands?.buy ?? null,
        };
    }
    rows[symbol] = decisions;
}
process.stdout.write(JSON.stringify(rows));
