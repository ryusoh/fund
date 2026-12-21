// StrykerJS mutation testing (docs/agents/agentic-quality-gates.md §2).
// Manual/scheduled only — NEVER part of `make verify` / `make precommit-fix`.
// Run via `make mutate-js` (always diff-scoped via --mutate; a full run
// multiplies the jest suite by the mutant count).
/** @type {import('@stryker-mutator/api/core').PartialStrykerOptions} */
export default {
    testRunner: 'jest',
    // Jest config is read from package.json (jsdom env, moduleNameMapper
    // vendor mocks). TZ=UTC must be set by the caller (make mutate-js does),
    // matching `npm test`.
    // coverageAnalysis 'perTest' requires Jest tests to run under Stryker's
    // wrapped testEnvironment. Redundant `@jest-environment jsdom` docblocks
    // were removed (jsdom is the default in package.json); the remaining
    // docblock-pinned `@jest-environment node` suites and the raw-source
    // cursor timing test are excluded here so Stryker can collect per-test
    // coverage without touching unrelated unit tests.
    coverageAnalysis: 'perTest',
    jest: {
        config: {
            testPathIgnorePatterns: [
                '/node_modules/',
                '<rootDir>/tests/js/cursor/cursor_init_timing.test.js',
                '<rootDir>/tests/js/transactions/chart/coreMountainFill.test.js',
                '<rootDir>/tests/js/worker/index.test.js',
            ],
        },
    },
    reporters: ['clear-text', 'progress', 'html', 'json'],
    htmlReporter: { fileName: 'reports/mutation/mutation.html' },
    jsonReporter: { fileName: 'reports/mutation/mutation.json' },
    incremental: true,
    incrementalFile: 'reports/stryker-incremental.json',
    tempDirName: '.stryker-tmp',
    cleanTempDir: true,
    ignorePatterns: ['/venv', '/.claude', '/.agents', '/mutants'],
};
