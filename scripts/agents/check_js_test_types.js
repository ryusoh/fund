#!/usr/bin/env node
/**
 * Ratchet gate for the jest-side JS type-check error count.
 *
 * `npx tsc -p jsconfig.test.json` currently reports a legacy backlog of
 * checkJs errors in tests/js (see docs/frontend/js-typing-strategy.md,
 * Phase 3). This script counts them and fails when the count rises above
 * the committed baseline, so new or edited code cannot add errors while
 * the backlog is worked down on edit.
 *
 *   node scripts/agents/check_js_test_types.js           # check
 *   node scripts/agents/check_js_test_types.js --update  # record new baseline
 *
 * Exit 1 when the count exceeds the baseline; exit 0 otherwise (a lower
 * count also passes — refresh the baseline with --update after landing
 * intentional fixes).
 */
const { execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..');
const BASELINE_PATH = path.join(ROOT, 'tests', 'js', '.typecheck-baseline');
// Pinned to the typescript5 alias (5.9.x): the repo also ships the
// `typescript` 7.x preview, and BOTH claim the node_modules/.bin/tsc
// symlink — fresh installs may resolve it to either. The baseline and all
// gates are calibrated on 5.9, so the explicit binary is used everywhere.
const TSC = path.join(ROOT, 'node_modules', 'typescript5', 'bin', 'tsc');

function currentCount() {
    const bin = fs.existsSync(TSC) ? TSC : 'npx';
    const args = fs.existsSync(TSC)
        ? ['-p', 'jsconfig.test.json', '--noEmit']
        : ['--yes', 'typescript@5.9', '-p', 'jsconfig.test.json', '--noEmit'];
    const versionArgs = fs.existsSync(TSC)
        ? ['--version']
        : ['--yes', 'typescript@5.9', '--version'];
    const version = execFileSync(bin, versionArgs, { cwd: ROOT, encoding: 'utf8' });
    if (!/Version 5\.9/.test(version)) {
        throw new Error(
            `tsc toolchain drift: expected typescript 5.9.x (the typescript5 alias), got "${version.trim()}". ` +
                'The .bin/tsc symlink is contested between `typescript` 7.x and `typescript5`; ' +
                'gates must call node_modules/typescript5/bin/tsc explicitly.'
        );
    }
    let output;
    try {
        output = execFileSync(bin, args, {
            cwd: ROOT,
            encoding: 'utf8',
            stdio: ['ignore', 'pipe', 'pipe'],
        });
    } catch (error) {
        // tsc exits 2 (or 1) when it reports errors; the diagnostics we
        // count are on stdout in both cases.
        output = `${error.stdout ?? ''}${error.stderr ?? ''}`;
    }
    const matches = output.match(/^.*error TS\d+.*/gm);
    return matches ? matches.length : 0;
}

function main() {
    const count = currentCount();
    if (process.argv.includes('--update')) {
        fs.writeFileSync(BASELINE_PATH, `${count}\n`);
        console.log(`baseline updated: ${count}`);
        return;
    }
    const baseline = Number(fs.readFileSync(BASELINE_PATH, 'utf8').trim());
    if (count > baseline) {
        console.error(
            `jsconfig.test.json type errors: ${count} > baseline ${baseline}. ` +
                'Fix the new errors, or run ' +
                '`node scripts/agents/check_js_test_types.js --update` after landing fixes.'
        );
        process.exit(1);
    }
    console.log(`jsconfig.test.json type errors: ${count} <= baseline ${baseline}`);
}

main();
