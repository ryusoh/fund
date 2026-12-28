// Evaluate the frozen publication with the selected revision's actual browser engine.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const { configs, weights, flags, nowMs } = JSON.parse(readFileSync(0, 'utf8'));
Date.now = () => nowMs;
const { computeMetrics, evaluateTickerDecision } = await import(
    pathToFileURL(resolve('js/pages/analysis/decision.js')).href
);
const result = {};
for (const config of configs) {
    const { symbol } = config;
    const metrics = computeMetrics(config);
    const decision = evaluateTickerDecision(config, metrics, {
        nowMs,
        currentWeight: weights[symbol],
        flagsGeneratedAt: flags.generatedAt,
        eventFlags: flags.flags.filter((f) => f.ticker?.toUpperCase() === symbol),
    });
    const {
        gate1Broken,
        gate1Reasons,
        zone,
        bands,
        nextTrigger,
        verdictCode,
        verdictLabel,
        currentWeight,
        targetWeight,
        richTargetWeight,
        maxWeight,
        deadband,
        tickerWarnings,
        kellyUnavailable,
        marketStale,
        marketAgeUnknown,
        flagsStale,
    } = decision;
    result[symbol] = {
        metrics,
        gates: {
            gate1Broken,
            gate1Reasons,
            zone,
            bands,
            nextTrigger,
            verdictCode,
            verdictLabel,
            currentWeight,
            targetWeight,
            richTargetWeight,
            maxWeight,
            deadband,
            tickerWarnings,
            kellyUnavailable,
            marketStale,
            marketAgeUnknown,
            flagsStale,
        },
    };
}
process.stdout.write(JSON.stringify(result));
