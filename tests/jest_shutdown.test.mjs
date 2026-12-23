import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { Worker } from 'jest-worker';

const { jest } = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8'));

async function stop(t, delay) {
    const dir = await mkdtemp(join(tmpdir(), 'jest-drain-'));
    t.after(() => rm(dir, { recursive: true, force: true }));
    const path = join(dir, 'worker.cjs');
    await writeFile(
        path,
        `exports.ready = () => true;
exports.teardown = () => new Promise(resolve => setTimeout(resolve, ${delay}));`
    );
    const worker = new Worker(path, {
        numWorkers: 1,
        exposedMethods: ['ready'],
        workerGracefulExitTimeout: jest.workerGracefulExitTimeout,
    });
    assert.equal(await worker.ready(), true);
    return worker.end();
}

test('a worker draining past the default half second can exit normally', async (t) => {
    assert.equal((await stop(t, 750)).forceExited, false);
});

test('an unresponsive worker still gets terminated', async (t) => {
    assert.ok(jest.workerGracefulExitTimeout <= 5000);
    assert.equal((await stop(t, 60000)).forceExited, true);
});
