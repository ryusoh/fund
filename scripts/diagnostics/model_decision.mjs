// Evaluate the frozen publication with the selected revision's actual browser engine.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const { configs, weights, flags, nowMs, sensitivity } = JSON.parse(readFileSync(0, 'utf8'));
Date.now = () => nowMs;
const { computeMetrics, evaluateTickerDecision, isRetiredScenario } = await import(
    pathToFileURL(resolve('js/pages/analysis/decision.js')).href
);
const result = {};
for (const config of configs) {
    const { symbol } = config;
    const metrics = computeMetrics(config);
    const options = {
        nowMs,
        currentWeight: weights[symbol],
        flagsGeneratedAt: flags.generatedAt,
        eventFlags: flags.flags.filter((f) => f.ticker?.toUpperCase() === symbol),
    };
    const decision = evaluateTickerDecision(config, metrics, options);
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
        ...(sensitivity ? { sensitivity: scan(config, metrics, decision, options) } : {}),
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

// Probe the same gates as the board. A finite grid cannot exclude narrow reversals.
function firstChange(evaluate, original, limit) {
    let same = 0;
    for (let i = 1; i <= 50; i++) {
        let changed = limit * (i / 50);
        let next = evaluate(changed);
        if (!next) return null;
        if (next.verdict === original) {
            same = changed;
            continue;
        }
        for (let j = 0; j < 18; j++) {
            const mid = (same + changed) / 2;
            const trial = evaluate(mid);
            if (!trial) return null;
            if (trial.verdict === original) {
                same = mid;
            } else {
                changed = mid;
                next = trial;
            }
        }
        return { same, changed, ...next };
    }
    return null;
}

function scenarioShock(scenarios, axis, delta, best, worst) {
    if (axis === 'probability') {
        scenarios[best].prob += delta;
        scenarios[worst].prob -= delta;
    } else if (axis === 'growth') {
        for (const { growth } of scenarios) {
            growth.epsCagr += delta;
            if (Number.isFinite(growth.nearTermCagr)) growth.nearTermCagr += delta;
        }
    } else if (axis === 'exitPe') {
        for (const { valuation } of scenarios) valuation.exitPe *= 1 + delta;
    }
}

function scan(config, metrics, decision, options) {
    if (
        config.eventForecast ||
        config.refresh?.eventHold ||
        metrics.eventHold ||
        decision.gate1Broken ||
        decision.kellyUnavailable ||
        metrics.scaledKelly === null
    ) {
        return { status: 'restricted' };
    }
    const active = config.scenarios.filter((s) => !isRetiredScenario(s));
    if (
        active.some(
            (s) =>
                !Number.isFinite(s.growth?.epsCagr) ||
                !Number.isFinite(s.valuation?.exitPe) ||
                s.precomputedMultiple > 0 ||
                s.multiple > 0
        )
    ) {
        return { status: 'unsupported_scenarios' };
    }
    const returns = metrics.outcomes.map((o) => o.totalReturnCagr);
    const best = returns.indexOf(Math.max(...returns));
    const worst = returns.indexOf(Math.min(...returns));
    const axes = { price: [-0.5, 0.5], growth: [-0.1, 0.1], exitPe: [-0.5, 0.5] };
    if (best !== worst)
        axes.probability = [-Math.min(active[best].prob, 0.25), Math.min(active[worst].prob, 0.25)];

    function evaluate(axis, delta) {
        const trial = structuredClone(config);
        const current = options.currentWeight;
        let currentWeight = current;
        if (axis === 'price') {
            const prefs = trial.model.preferences;
            prefs.overrides = { ...prefs.overrides, price: metrics.price * (1 + delta) };
            currentWeight = (current * (1 + delta)) / (1 + current * delta);
        } else {
            scenarioShock(
                trial.scenarios.filter((s) => !isRetiredScenario(s)),
                axis,
                delta,
                best,
                worst
            );
        }
        const values = computeMetrics(trial);
        const result = evaluateTickerDecision(trial, values, { ...options, currentWeight });
        if (result.kellyUnavailable || values.scaledKelly === null) return null;
        const target =
            result.verdictCode === 'TRIM_RICH' ? result.richTargetWeight : result.targetWeight;
        return { verdict: result.verdictCode, currentWeight, targetWeight: target };
    }

    const changes = {};
    for (const [axis, [low, high]] of Object.entries(axes)) {
        const probe = (delta) => evaluate(axis, delta);
        changes[axis] = {
            range: [low, high],
            down: firstChange(probe, decision.verdictCode, low),
            up: firstChange(probe, decision.verdictCode, high),
        };
    }
    return {
        status: 'diagnostic',
        method: 'One axis at a time, 50 steps per side then 18 bisections of the first detected change. Null means no verified switch within the scan. Narrow reversals can be missed.',
        units: 'Relative price and exit P/E shifts. Additive fractions for both growth stages and probability transferred from worst to best. Shares and other prices fixed.',
        evidence:
            'Hypothetical shifts. No independent probability or forecast evidence is inferred.',
        changes,
        adverseProbability:
            best !== worst
                ? {
                      from: metrics.outcomes[best].id,
                      to: metrics.outcomes[worst].id,
                      mass: Math.min(0.05, -axes.probability[0]),
                      result: evaluate('probability', Math.max(-0.05, axes.probability[0])),
                  }
                : null,
    };
}
