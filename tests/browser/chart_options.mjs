export function parseArgs(argv, charts) {
    const opts = { port: 0, only: null, measure: false, requireData: false };
    for (let i = 0; i < argv.length; i += 1) {
        const [flag, inline] = argv[i].split(/=(.*)/s);
        if (flag === '--measure') {
            opts.measure = true;
        } else if (flag === '--require-data') {
            opts.requireData = true;
        } else if (flag === '--port') {
            opts.port = Number(inline ?? argv[++i]);
        } else if (flag === '--only') {
            if (opts.only) throw new Error('Use a single --only list');
            opts.only = String(inline ?? argv[++i] ?? '')
                .split(',')
                .map((name) => name.trim())
                .filter(Boolean);
            if (!opts.only.length) throw new Error('--only needs at least one chart');
            const unknown = opts.only.filter((chart) => !charts.includes(chart));
            if (unknown.length) {
                throw new Error(
                    `Unknown chart(s): ${unknown.join(', ')}. Choose from ${charts.join(', ')}`
                );
            }
            opts.only = [...new Set(opts.only)];
        } else {
            throw new Error(`Unknown chart option: ${flag}`);
        }
    }
    if (!Number.isFinite(opts.port)) {
        throw new Error('--port must be a number');
    }
    return opts;
}

export function requireCoverage(requested, exercised) {
    const missing = requested?.filter((key) => !exercised.has(key));
    if (missing?.length) throw new Error(`Chart(s) not checked: ${missing.join(', ')}`);
    if (!exercised.size) throw new Error('No charts checked');
}
