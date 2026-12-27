/** Private browser diagnostics for one page in one checkout. */
import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { createInterface } from 'node:readline';

const routes = new Set([
    '/',
    '/terminal/',
    '/position/',
    '/calendar/',
    '/data/output/figures/twrr.html',
]);

// A successful fetch on a fixed port can come from a different worktree.
export async function startDevServer(root, port = 0) {
    const server = spawn('python3', ['-u', 'scripts/dev/dev_server.py', String(port)], {
        cwd: root,
        stdio: ['ignore', 'pipe', 'ignore'],
    });
    try {
        const base = await new Promise((resolve, reject) => {
            const lines = createInterface({ input: server.stdout });
            const timer = setTimeout(() => {
                reject(new Error('Dev server startup timed out'));
                lines.close();
            }, 15000);
            lines.once('line', (line) => {
                const match = /^Dev server at (http:\/\/127\.0\.0\.1:[1-9]\d*) /.exec(line);
                if (match) resolve(match[1]);
                else reject(new Error('Invalid dev server address'));
                lines.close();
            });
            lines.once('close', () => {
                clearTimeout(timer);
                reject(new Error('Dev server failed to bind its port'));
            });
            server.once('error', reject);
        });
        return { base, server, runId: randomUUID() };
    } catch (error) {
        server.kill();
        throw error;
    }
}

async function readTimings(page) {
    let timer;
    try {
        const deadline = new Promise((resolve) => {
            timer = setTimeout(() => resolve(null), 1000);
        });
        return await Promise.race([
            deadline,
            page.evaluate(() => {
                const navigation = performance.getEntriesByType('navigation')[0];
                const paint = performance.getEntriesByName('first-contentful-paint')[0];
                return {
                    domReadyMs: navigation?.domContentLoadedEventEnd ?? null,
                    firstPaintMs: paint?.startTime ?? null,
                };
            }),
        ]);
    } catch {
        return null;
    } finally {
        clearTimeout(timer);
    }
}

export function observePage(page, base, path, tool, runId = randomUUID()) {
    const start = performance.now();
    const route = path.split(/[?#]/)[0];
    const record = {
        tool,
        runId,
        route: routes.has(route) ? route : 'other',
        started: new Date().toISOString(),
        port: Number(new URL(base).port),
        localFailures: 0,
        consoleErrors: 0,
        exceptions: 0,
        events: [],
        dropped: 0,
    };
    function event(kind, fields = {}) {
        const item = { ms: Math.round(performance.now() - start), kind, ...fields };
        if (record.events.length < 200) record.events.push(item);
        else {
            record.dropped++;
            if (kind !== 'resource') {
                const index = record.events.findIndex((e) => e.kind === 'resource');
                if (index >= 0) record.events[index] = item;
                else if (
                    kind === 'navigation-error' &&
                    !record.events.some((e) => e.kind === kind)
                ) {
                    // Navigation failure has no aggregate counter. Keep its first occurrence.
                    record.events[record.events.length - 1] = item;
                }
            }
        }
    }
    const recordedErrors = new WeakSet();
    function resource(request, status) {
        if (recordedErrors.has(request)) return;
        const url = new URL(request.url());
        const local = url.origin === base;
        const failed = status === 'failed' || status >= 400;
        if (failed) recordedErrors.add(request);
        if (local && failed) record.localFailures++;
        const duration = request.timing().responseEnd;
        const area = local
            ? (/^\/(js|css|assets|data|worker)\//.exec(url.pathname)?.[1] ?? 'page')
            : 'external';
        event(failed ? 'request-error' : 'resource', {
            area,
            type: request.resourceType(),
            status,
            durationMs: duration < 0 ? null : Math.round(duration),
        });
    }
    page.on('requestfinished', (request) => resource(request, 'finished'));
    page.on('response', (response) => {
        if (response.status() >= 400) resource(response.request(), response.status());
    });
    page.on('requestfailed', (request) => resource(request, 'failed'));
    page.on('domcontentloaded', () => event('dom-ready'));
    page.on('load', () => event('load'));
    page.on('pageerror', () => {
        record.exceptions++;
        event('exception');
    });
    page.on('console', (message) => {
        if (message.type() === 'error') {
            record.consoleErrors++;
            event('console-error');
        }
    });
    return {
        navigationError() {
            event('navigation-error');
        },
        get localFailures() {
            return record.localFailures;
        },
        async save(dir, failed = false) {
            const timing = await readTimings(page);
            const dest = join(dir, tool + '-' + randomUUID() + '.json');
            await mkdir(dir, { recursive: true, mode: 0o700 });
            record.events.sort((a, b) => a.ms - b.ms);
            await writeFile(
                dest,
                JSON.stringify({
                    ...record,
                    failed,
                    timing,
                    elapsedMs: Math.round(performance.now() - start),
                }) + '\n',
                { mode: 0o600, flag: 'wx' }
            );
            return dest;
        },
    };
}
