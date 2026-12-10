/**
 * Test helper: replace `global.gsap` with a jest-mock stand-in.
 *
 * The zoom animation under test drives GSAP through
 * `gsap.timeline({ onUpdate, onComplete })`, chained `.to(...)`, and
 * `gsap.set(...)`; tests capture callbacks and trigger completion
 * manually. The assignment casts through `unknown` because the mock
 * timeline exposes only the small surface the SUT chains, not the full
 * `GsapTimeline` fluent interface declared for the real global.
 *
 * @param {{ timeline?: jest.Mock, to?: jest.Mock, set?: jest.Mock }} [parts]
 *   Mock parts to install; omitted parts fall back to plain `jest.fn()`.
 * @returns {{ timeline: jest.Mock, to: jest.Mock, set: jest.Mock }} the
 *   installed mocks, for per-test `timeline = jest.fn(...)` overrides and
 *   `expect(...).toHaveBeenCalledTimes` assertions.
 */
export function mockGlobalGsap(parts = {}) {
    const mocks = {
        timeline: parts.timeline ?? jest.fn(),
        to: parts.to ?? jest.fn(),
        set: parts.set ?? jest.fn(),
    };
    global.gsap = /** @type {typeof gsap} */ (/** @type {unknown} */ (mocks));
    return mocks;
}
