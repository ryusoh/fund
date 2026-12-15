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
 *   node scripts/agents/check_js_test_types.js                  # check
 *   node scripts/agents/check_js_test_types.js --files a.js ... # also fail if listed files have errors
 *   node scripts/agents/check_js_test_types.js --update         # record new baseline
 *
 * Exit 1 when:
 *   - total errors exceed the committed baseline, OR
 *   - any touched/listed JS file under js/ or tests/js/ still has `error TS...` diagnostics.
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

function runTscOutput() {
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
    try {
        return execFileSync(bin, args, {
            cwd: ROOT,
            encoding: 'utf8',
            stdio: ['ignore', 'pipe', 'pipe'],
        });
    } catch (error) {
        // tsc exits 2 (or 1) when it reports errors; the diagnostics we
        // count are on stdout in both cases.
        return `${error.stdout ?? ''}${error.stderr ?? ''}`;
    }
}

function isCheckableJs(filePath) {
    const norm = filePath.replace(/\\/g, '/');
    return (
        norm.endsWith('.js') &&
        (norm.startsWith('js/') || norm.startsWith('tests/js/')) &&
        !norm.startsWith('js/vendor/')
    );
}

function parseExplicitFiles(argv) {
    const idx = argv.indexOf('--files');
    if (idx === -1) {
        return [];
    }
    const files = [];
    for (let i = idx + 1; i < argv.length; i++) {
        if (argv[i].startsWith('--')) {
            break;
        }
        if (isCheckableJs(argv[i])) {
            files.push(argv[i].replace(/\\/g, '/'));
        }
    }
    return files;
}

function getTouchedJsFiles(argv) {
    const explicit = parseExplicitFiles(argv);
    if (explicit.length > 0) {
        return explicit;
    }
    const files = new Set();
    try {
        const status = execFileSync('git', ['status', '--porcelain=v1', '-z'], {
            cwd: ROOT,
            encoding: 'utf8',
            stdio: ['ignore', 'pipe', 'ignore'],
        });
        for (const entry of status.split('\0')) {
            if (entry.length < 4) {
                continue;
            }
            const code = entry.slice(0, 2);
            if (code.includes('D')) {
                continue;
            }
            const rel = entry.slice(3);
            if (isCheckableJs(rel)) {
                files.add(rel.replace(/\\/g, '/'));
            }
        }
        const baseRef = process.env.GITHUB_BASE_REF;
        if (baseRef) {
            const diff = execFileSync(
                'git',
                ['diff', '--name-only', '--diff-filter=ACMR', `origin/${baseRef}...HEAD`],
                { cwd: ROOT, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }
            );
            for (const line of diff.split(/\r?\n/)) {
                if (isCheckableJs(line.trim())) {
                    files.add(line.trim().replace(/\\/g, '/'));
                }
            }
        }
    } catch {
        // Non-git environment: skip touched-file scan and rely on global baseline.
    }
    return [...files].sort();
}

function main() {
    const output = runTscOutput();
    const lines = output.split(/\r?\n/);
    const errorLines = lines.filter((line) => /error TS\d+/.test(line));
    const count = errorLines.length;

    if (process.argv.includes('--update')) {
        fs.writeFileSync(BASELINE_PATH, `${count}\n`);
        console.log(`baseline updated: ${count}`);
        return;
    }

    const touched = getTouchedJsFiles(process.argv);
    if (touched.length > 0) {
        const touchedErrors = errorLines.filter((line) =>
            touched.some((file) => line.startsWith(`${file}(`))
        );
        if (touchedErrors.length > 0) {
            console.error(
                `Touched JS file(s) have ${touchedErrors.length} tsc diagnostic(s) — ` +
                    'fix every error in files you edit and run ' +
                    '`node scripts/agents/check_js_test_types.js --update`:'
            );
            console.error(touchedErrors.join('\n'));
            process.exit(1);
        }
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
