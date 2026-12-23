import { json } from 'node:stream/consumers';
import { DecompressionStream, ReadableStream } from 'node:stream/web';
import { gzipSync } from 'node:zlib';
import { fetchSeriesJson } from '@js/transactions/seriesTransport.js';

describe('terminal series transport', () => {
    const originalResponse = globalThis.Response;
    const originalFetch = globalThis.fetch;
    const originalDecompress = globalThis.DecompressionStream;
    const url = '../data/output/series/balance_series-USD.json';
    const data = [{ date: '2026-01-07', value: 1.123456789012345 }];
    const plain = JSON.stringify(data);
    const request = jest.fn();

    function responseFor(bytes) {
        return {
            ok: true,
            body: new ReadableStream({
                start(controller) {
                    controller.enqueue(bytes);
                    controller.close();
                },
            }),
        };
    }

    beforeEach(() => {
        Object.defineProperty(globalThis, 'DecompressionStream', {
            configurable: true,
            writable: true,
            value: DecompressionStream,
        });
        Object.defineProperty(globalThis, 'Response', {
            configurable: true,
            writable: true,
            value: class {
                constructor(stream) {
                    this.json = () => json(stream);
                }
            },
        });
        request.mockReset();
        globalThis.fetch = request;
    });
    afterEach(() => {
        globalThis.Response = originalResponse;
        globalThis.fetch = originalFetch;
        globalThis.DecompressionStream = originalDecompress;
    });

    it('decodes the original numbers from a single compressed response', async () => {
        request.mockResolvedValueOnce(responseFor(gzipSync(plain)));
        await expect(fetchSeriesJson(url)).resolves.toEqual(data);
        expect(request).toHaveBeenCalledTimes(1);
        expect(request).toHaveBeenCalledWith(url + '.gz');
    });

    it.each([
        ['missing', () => ({ ok: false })],
        ['damaged', () => responseFor(gzipSync(plain).subarray(0, 7))],
        ['invalid JSON', () => responseFor(gzipSync('['))],
        [
            'network error',
            () => {
                throw new Error('offline');
            },
        ],
    ])('retries the ordinary URL when the companion is %s', async (_, response) => {
        request
            .mockImplementationOnce(response)
            .mockResolvedValueOnce({ ok: true, json: async () => data });
        await expect(fetchSeriesJson(url)).resolves.toEqual(data);
        expect(request.mock.calls).toEqual([[url + '.gz'], [url]]);
    });

    it('keeps the original URL and missing response behavior without native decoding', async () => {
        globalThis.DecompressionStream = undefined;
        request.mockResolvedValueOnce({ ok: false });
        await expect(fetchSeriesJson(url)).resolves.toBeNull();
        expect(request.mock.calls).toEqual([[url]]);
    });
});
