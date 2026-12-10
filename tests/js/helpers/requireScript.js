/**
 * Test helper: require a classic-script app file for its side effects.
 *
 * Several app files (js/ambient/*.js, some js/ui/*.js) are plain IIFE
 * scripts loaded via <script> tags at runtime, deliberately not ES
 * modules. tsc's checkJs resolves a bare `require('<literal>')` and
 * reports TS2306 ("not a module") for such targets. Routing through this
 * helper keeps the specifier opaque to the type checker; runtime
 * behaviour — including interplay with jest.resetModules() — is
 * identical to the bare require.
 *
 * @param {string} path Repo-root-relative path to the classic-script file
 *   (e.g. 'js/ambient/ambient.js'), or a jest alias specifier ('@ui/…')
 *   which the resolver maps from any module.
 * @returns {unknown} the required module namespace (empty for scripts).
 */
export function requireScript(path) {
    return path.startsWith('@') ? require(path) : require(`../../../${path}`);
}
