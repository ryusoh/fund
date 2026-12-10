/**
 * Test helper: replace `global.fetch` with a jest mock.
 *
 * SUTs in this repo call `fetch(urlString)` and read only `res.ok` /
 * `res.json()`, so the implementation contract is the fixture-responder
 * shape, not the full ambient `typeof fetch` surface. The assignment casts
 * through `unknown` because the mock parameter (`string`) is deliberately
 * narrower than the ambient fetch input (`RequestInfo | URL`).
 *
 * @param {(url: string) => Promise<{ ok: boolean, json?: () => Promise<any> }>} [impl]
 *   Fixture responder; omit when the test drives responses via
 *   `mockResolvedValueOnce` / `mockImplementation` on the returned mock.
 * @returns {jest.Mock} the installed mock, for `mockResolvedValueOnce` /
 *   `mockImplementation` / `mock.calls` style follow-ups.
 */
export function mockGlobalFetch(impl) {
    const mock = jest.fn(impl);
    global.fetch = /** @type {typeof fetch} */ (/** @type {unknown} */ (mock));
    return /** @type {jest.Mock} */ (/** @type {unknown} */ (mock));
}
