#!/usr/bin/env node
/**
 * probe-latency — measures where the time goes between this machine and the
 * deployed origin (DNS / TCP / TLS / TTFB / throughput), and optionally runs an
 * HTTP reachability check from mainland-China probes via Globalping.
 *
 * Adapted from ryusoh.github.io/scripts/probe-china.mjs (DNS + Globalping
 * pattern) for a site whose problem turned out to be latency, not DNS.
 *
 * Usage:
 *   node scripts/diagnostics/probe_latency.mjs [--host H] [--path P] [--runs N]
 *                                  [--globalping] [--limit N]
 *
 *   --runs N          cold-connection samples (default 3)
 *   --globalping      also measure from CN probes (needs network access to
 *                     api.globalping.io; the run prints a notice if unreachable)
 *   --limit N         CN probe locations (default 3)
 *
 * Exit code is 0 for a completed measurement; the printed verdict is the
 * finding, not the exit status.
 */
import { spawnSync } from 'node:child_process';

const DEFAULT_HOST = 'fund.lyeutsaon.com';
const DEFAULT_PATH = '/terminal/';
/** A TLS handshake slower than this (seconds) is network-path cost, not app cost. */
const TLS_BUDGET_S = 0.6;
/** Below this (bytes/sec) even a tiny payload feels slow. */
const THROUGHPUT_FLOOR_BPS = 200 * 1024;

function parseArgs(argv) {
    const opts = {
        host: DEFAULT_HOST,
        path: DEFAULT_PATH,
        runs: 3,
        globalping: false,
        limit: 3,
    };
    for (let i = 0; i < argv.length; i += 1) {
        const arg = argv[i];
        if (arg === '--host' && argv[i + 1]) {
            opts.host = argv[++i];
        } else if (arg === '--path' && argv[i + 1]) {
            opts.path = argv[++i];
        } else if (arg === '--runs' && argv[i + 1]) {
            opts.runs = Math.max(1, Number.parseInt(argv[++i], 10) || 3);
        } else if (arg === '--globalping') {
            opts.globalping = true;
        } else if (arg === '--limit' && argv[i + 1]) {
            opts.limit = Math.max(1, Number.parseInt(argv[++i], 10) || 3);
        }
    }
    return opts;
}

function curlOnce(url) {
    const format = [
        'dns=%{time_namelookup}',
        'tcp=%{time_connect}',
        'tls=%{time_appconnect}',
        'ttfb=%{time_starttransfer}',
        'total=%{time_total}',
        'bytes=%{size_download}',
        'code=%{http_code}',
    ].join(' ');
    const res = spawnSync(
        'curl',
        ['-s', '-o', '/dev/null', '--max-time', '60', '-w', format, url],
        { encoding: 'utf8' }
    );
    if (res.status !== 0 || !res.stdout) {
        throw new Error(`curl failed for ${url}: ${res.stderr || res.status}`);
    }
    /** @type {Record<string, number>} */
    const out = {};
    for (const pair of res.stdout.trim().split(/\s+/)) {
        const [key, value] = pair.split('=');
        out[key] = Number(value);
    }
    return out;
}

function measureCold(url, runs) {
    const samples = [];
    for (let i = 0; i < runs; i += 1) {
        samples.push(curlOnce(url));
    }
    const median = (values) => {
        const sorted = [...values].sort((a, b) => a - b);
        return sorted[Math.floor(sorted.length / 2)];
    };
    return {
        tls: median(samples.map((s) => s.tls)),
        ttfb: median(samples.map((s) => s.ttfb)),
        total: median(samples.map((s) => s.total)),
        samples,
    };
}

function measureWarmTransfer(url) {
    // One curl invocation with repeated URLs reuses the connection after the
    // first transfer, so this isolates throughput from the handshake.
    const format = 'ttfb=%{time_starttransfer} total=%{time_total} bytes=%{size_download}';
    const res = spawnSync(
        'curl',
        ['-s', '-o', '/dev/null', '-o', '/dev/null', '--max-time', '120', '-w', format, url, url],
        { encoding: 'utf8' }
    );
    if (res.status !== 0 || !res.stdout) {
        throw new Error(`curl warm transfer failed: ${res.stderr || res.status}`);
    }
    const lines = res.stdout.trim().split('\n').filter(Boolean);
    const parsed = lines.map((line) => {
        /** @type {Record<string, number>} */
        const out = {};
        for (const pair of line.trim().split(/\s+/)) {
            const [key, value] = pair.split('=');
            out[key] = Number(value);
        }
        return out;
    });
    const warm = parsed[parsed.length - 1] || parsed[0];
    return {
        seconds: warm.total,
        bytes: warm.bytes,
        bytesPerSecond: warm.total > 0 ? warm.bytes / warm.total : 0,
    };
}

async function runGlobalping(host, path, limit) {
    try {
        const create = await fetch('https://api.globalping.io/v1/measurements', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'User-Agent': 'fund-latency-probe/1.0' },
            body: JSON.stringify({
                type: 'http',
                target: host,
                locations: [{ country: 'CN', limit }],
                measurementOptions: {
                    protocol: 'HTTPS',
                    port: 443,
                    request: { path, method: 'HEAD' },
                },
            }),
            signal: AbortSignal.timeout(20000),
        });
        if (!create.ok) {
            console.log(`  globalping unavailable (HTTP ${create.status}); skipping CN probe`);
            return;
        }
        const { id } = await create.json();
        for (let attempt = 0; attempt < 20; attempt += 1) {
            await new Promise((resolve) => setTimeout(resolve, 1500));
            const res = await fetch(`https://api.globalping.io/v1/measurements/${id}`, {
                signal: AbortSignal.timeout(20000),
            });
            if (!res.ok) continue;
            const data = await res.json();
            if (data.status !== 'finished') continue;
            console.log('=== Mainland-China probes (HTTP HEAD) ===');
            for (const result of data.results || []) {
                const city = result.probe?.city || result.probe?.country || '?';
                const net = result.result?.timings?.total;
                const status = result.result?.statusCode;
                const tls = result.result?.tls?.total;
                console.log(
                    `  ${city.padEnd(16)} status=${status} total=${net}ms${
                        tls === undefined ? '' : ` tls=${Math.round(tls)}ms`
                    }`
                );
            }
            return;
        }
        console.log('  globalping measurement did not finish in time; skipping CN probe');
    } catch (error) {
        console.log(`  globalping unavailable (${error.message}); skipping CN probe`);
    }
}

async function main() {
    const opts = parseArgs(process.argv.slice(2));
    const pageUrl = `https://${opts.host}${opts.path}`;
    const assetUrl = `https://${opts.host}/data/output/contribution_series.json`;

    console.log(`=== Cold connection x${opts.runs}: ${pageUrl} ===`);
    const cold = measureCold(pageUrl, opts.runs);
    for (const [i, s] of cold.samples.entries()) {
        console.log(
            `  #${i + 1} dns=${s.dns.toFixed(3)}s tcp=${s.tcp.toFixed(3)}s ` +
                `tls=${s.tls.toFixed(3)}s ttfb=${s.ttfb.toFixed(3)}s total=${s.total.toFixed(3)}s`
        );
    }
    console.log(
        `  median: tls=${cold.tls.toFixed(3)}s ttfb=${cold.ttfb.toFixed(3)}s total=${cold.total.toFixed(3)}s`
    );

    console.log(`\n=== Warm-connection transfer: ${assetUrl} ===`);
    const warm = measureWarmTransfer(assetUrl);
    console.log(
        `  ${(warm.bytes / 1024).toFixed(0)} KB in ${warm.seconds.toFixed(2)}s ` +
            `= ${(warm.bytesPerSecond / 1024).toFixed(0)} KB/s`
    );

    if (opts.globalping) {
        console.log('');
        await runGlobalping(opts.host, opts.path, opts.limit);
    }

    console.log('\n=== Verdict ===');
    const findings = [];
    if (cold.tls > TLS_BUDGET_S) {
        findings.push(
            `TLS handshake is ${cold.tls.toFixed(2)}s (budget ${TLS_BUDGET_S}s) — the cost is the ` +
                'network path to the origin, which no frontend change can remove.'
        );
    }
    if (warm.bytesPerSecond < THROUGHPUT_FLOOR_BPS) {
        findings.push(
            `Warm throughput is ${(warm.bytesPerSecond / 1024).toFixed(0)} KB/s (floor ` +
                `${(THROUGHPUT_FLOOR_BPS / 1024).toFixed(0)} KB/s) — payload size matters far more ` +
                'here than parse or render time.'
        );
    }
    if (!findings.length) {
        findings.push(
            'Handshake and throughput are both within budget: the remaining cost is origin-side ' +
                'response time or the number of serial requests.'
        );
    }
    for (const finding of findings) {
        console.log(`  - ${finding}`);
    }
    console.log(
        '  Next lever: an edge in front of the origin (CDN or mirror). Re-run this probe against ' +
            'the CDN hostname to compare before switching anything over.'
    );
}

main().catch((error) => {
    console.error(error);
    process.exit(1);
});
