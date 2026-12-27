import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { readFile, mkdtemp, rm, stat } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { observePage, startDevServer } from '../../scripts/browser/browser_runtime.mjs';

test('parallel sessions cannot attach to an existing development server', async (t) => {
    const first = await startDevServer(process.cwd());
    t.after(() => first.server.kill());
    const second = await startDevServer(process.cwd());
    t.after(() => second.server.kill());
    assert.notEqual(first.base, second.base);
    const res = await fetch(second.base + '/index.html');
    assert.equal(res.status, 200);
    assert.match(res.headers.get('cache-control'), /no-store/);
    await assert.rejects(startDevServer(process.cwd(), Number(new URL(first.base).port)), /bind/);
    assert.equal((await fetch(first.base)).status, 200);
});

function request(url) {
    return { url: () => url, resourceType: () => 'fetch', timing: () => ({ responseEnd: 13 }) };
}

test('private evidence keeps timings and failures, never request parameters or console bodies', async (t) => {
    const dir = await mkdtemp(join(tmpdir(), 'fund-runtime-'));
    t.after(() => rm(dir, { recursive: true, force: true }));
    const base = 'http://127.0.0.1:8125';
    const page = new EventEmitter();
    page.evaluate = async () => ({ domReadyMs: 8, firstPaintMs: 6 });
    const report = observePage(page, base, '/terminal/?token=private', 'smoke');
    const external = request('https://private.example/record');
    page.emit('requestfailed', external);
    assert.equal(report.localFailures, 0);
    const local = request(base + '/data/private.json?token=private');
    page.emit('requestfailed', request(base + '/other'));
    page.emit('response', { request: () => local, status: () => 503 });
    page.emit('requestfinished', local);
    page.emit('domcontentloaded');
    page.emit('load');
    report.navigationError();
    page.emit('console', { type: () => 'error', text: () => 'private' });
    page.emit('pageerror', new Error('private'));
    for (let i = 0; i < 500; i++)
        page.emit('requestfinished', request(base + '/js/main.js?private'));
    const path = await report.save(dir);
    const raw = await readFile(path, 'utf8');
    assert.doesNotMatch(raw, /private/);
    assert.equal((await stat(path)).mode & 0o777, 0o600);
    const data = JSON.parse(raw);
    assert.equal(data.events.filter((e) => e.kind === 'request-error').length, 3);
    assert.ok(data.events.some((e) => e.kind === 'navigation-error'));
    assert.equal(data.route, '/terminal/');
    assert.equal(data.localFailures, 2);
    assert.equal(data.consoleErrors, 1);
    assert.equal(data.exceptions, 1);
    assert.equal(data.timing.domReadyMs, 8);
    assert.ok(data.events.length <= 200);
    assert.ok(data.dropped > 0);
    assert.ok(data.events.some((e) => e.status === 503));
});

test('unknown paths and navigation failures produce separate safe records', async (t) => {
    const dir = await mkdtemp(join(tmpdir(), 'fund-runtime-'));
    t.after(() => rm(dir, { recursive: true, force: true }));
    const page = new EventEmitter();
    page.evaluate = async () => {
        throw new Error('private');
    };
    const paths = await Promise.all(
        [1, 2].map(() =>
            observePage(page, 'http://localhost:8000', '/private', 'screenshot').save(dir, true)
        )
    );
    assert.notEqual(...paths);
    const data = JSON.parse(await readFile(paths[0], 'utf8'));
    assert.deepEqual(data.events, []);
    assert.equal(data.route, 'other');
    assert.equal(data.timing, null);
    assert.equal(data.failed, true);
});

test(
    'a stalled renderer cannot block recording navigation failures',
    { timeout: 4000 },
    async (t) => {
        const dir = await mkdtemp(join(tmpdir(), 'fund-runtime-'));
        t.after(() => rm(dir, { recursive: true, force: true }));
        const page = new EventEmitter();
        page.evaluate = () => new Promise(() => {});
        const report = observePage(page, 'http://localhost:8000', '/', 'smoke');
        report.navigationError();
        const data = JSON.parse(await readFile(await report.save(dir, true), 'utf8'));
        assert.equal(data.failed, true);
        assert.equal(data.timing, null);
        assert.equal(data.events[0].kind, 'navigation-error');
    }
);

test('navigation failure survives a full buffer of errors', async (t) => {
    const dir = await mkdtemp(join(tmpdir(), 'fund-runtime-'));
    t.after(() => rm(dir, { recursive: true, force: true }));
    const page = new EventEmitter();
    page.evaluate = async () => null;
    const report = observePage(page, 'http://localhost:8000', '/', 'smoke');
    for (let i = 0; i < 200; i++) page.emit('console', { type: () => 'error' });
    report.navigationError();
    page.emit('pageerror', new Error('private'));
    const data = JSON.parse(await readFile(await report.save(dir, true), 'utf8'));
    assert.equal(data.events.length, 200);
    assert.equal(data.events.filter((e) => e.kind === 'navigation-error').length, 1);
    assert.equal(data.dropped, 2);
    assert.equal(data.consoleErrors, 200);
    assert.equal(data.exceptions, 1);
});
