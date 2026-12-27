/** End-to-end isolation checks for the CLI clients, including their Python server. */
import assert from 'node:assert/strict';
import { execFile, spawn } from 'node:child_process';
import { once } from 'node:events';
import { copyFile, mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import { test } from 'node:test';
import { promisify } from 'node:util';

const execute = promisify(execFile);

async function checkout(t, html) {
    await mkdir('scratch', { recursive: true });
    const root = await mkdtemp('scratch/browser-checkout-');
    t.after(() => rm(root, { recursive: true, force: true }));
    for (const file of [
        'scripts/dev/dev_server.py',
        'tests/browser/page_smoke.mjs',
        'scripts/browser/screenshot.mjs',
        'scripts/browser/browser_runtime.mjs',
    ]) {
        await mkdir(dirname(join(root, file)), { recursive: true });
        await copyFile(file, join(root, file));
    }
    await writeFile(join(root, 'index.html'), '<link rel="icon" href="data:,">' + html);
    return root;
}

function run(cwd, script, ...args) {
    return execute(process.execPath, [script, '/', ...args], { cwd, timeout: 45000 });
}

test('the Python CLI publishes its assigned port before returning a response', async (t) => {
    const cwd = await checkout(t, 'unique checkout');
    const server = spawn('python3', ['scripts/dev/dev_server.py', '0'], {
        cwd,
        env: { ...process.env, PYTHONUNBUFFERED: '' },
        stdio: ['ignore', 'pipe', 'inherit'],
    });
    t.after(() => server.kill());
    const lines = createInterface({ input: server.stdout });
    t.after(() => lines.close());
    const [line] = await once(lines, 'line', { signal: AbortSignal.timeout(5000) });
    const base = line.match(/http:\/\/127\.0\.0\.1:[1-9]\d*/)?.[0];
    assert.ok(base, line);
    const response = await fetch(base, { signal: AbortSignal.timeout(5000) });
    assert.match(response.headers.get('cache-control'), /no-store/);
    assert.match(await response.text(), /unique checkout/);
});

test('parallel smoke clients report the result of their own checkout', async (t) => {
    const good = await checkout(t, 'healthy');
    const broken = await checkout(t, '<script>throw new Error("wrong-checkout-sentinel")</script>');
    const [pass, fail] = await Promise.allSettled([
        run(good, 'tests/browser/page_smoke.mjs'),
        run(broken, 'tests/browser/page_smoke.mjs'),
    ]);
    assert.equal(pass.status, 'fulfilled', pass.reason?.message);
    assert.match(pass.value.stdout, /PASS \//);
    assert.equal(fail.status, 'rejected');
    assert.equal(fail.reason.code, 1);
    assert.match(fail.reason.stderr, /wrong-checkout-sentinel/);
});

test('parallel screenshot clients capture their respective page and emit PNGs', async (t) => {
    const results = await Promise.allSettled(
        ['first', 'second'].map(async (id) => {
            const root = await checkout(t, '<main id="' + id + '"></main>');
            await run(
                root,
                'scripts/browser/screenshot.mjs',
                '--wait',
                '50',
                '--gl',
                'plain',
                '--out',
                'shot.png',
                '--eval',
                'if (!document.getElementById("' + id + '")) throw new Error("wrong checkout")'
            );
            const bytes = await readFile(join(root, 'shot.png'));
            assert.equal(bytes.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
        })
    );
    for (const result of results) assert.equal(result.status, 'fulfilled', result.reason?.message);
});

test('explicit busy screenshot port fails without contacting the other server', async (t) => {
    const root = await checkout(t, 'local');
    let requests = 0;
    const other = createServer((_, response) => {
        requests++;
        response.end('other');
    });
    other.listen(0, '127.0.0.1');
    await once(other, 'listening');
    t.after(() => other.close());
    const port = String(other.address().port);
    await assert.rejects(
        run(root, 'scripts/browser/screenshot.mjs', '--port', port, '--out', 'collision.png'),
        {
            code: 1,
        }
    );
    assert.equal(requests, 0);
    assert.ok(other.listening);
    await assert.rejects(readFile(join(root, 'collision.png')), { code: 'ENOENT' });
});
