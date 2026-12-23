/* global __dirname */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..', '..');
const JS_DIR = path.join(ROOT, 'js');

// Third-party canvas wrapper retained for ambient.js (2D mode only; never called with WEBGL).
const ALLOWLIST = new Set(['js/ambient/sketch.js']);

function collectJsFiles(dir) {
    const results = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const fullPath = path.join(dir, entry.name);
        const relPath = path.relative(ROOT, fullPath).replace(/\\/g, '/');
        if (entry.isDirectory()) {
            if (relPath === 'js/vendor') {
                continue;
            }
            results.push(...collectJsFiles(fullPath));
        } else if (entry.isFile() && entry.name.endsWith('.js')) {
            results.push(relPath);
        }
    }
    return results;
}

describe('WebGL context-loss recovery guard', () => {
    const webglCreatePattern =
        /getContext\(\s*['"](?:experimental-)?webgl2?['"]|WebGLRenderer\s*\(/;

    it('requires every first-party WebGL module to handle context loss and restoration', () => {
        const offenders = [];
        const matched = [];

        for (const relPath of collectJsFiles(JS_DIR)) {
            if (ALLOWLIST.has(relPath)) {
                continue;
            }
            const source = fs.readFileSync(path.join(ROOT, relPath), 'utf8');
            if (!webglCreatePattern.test(source)) {
                continue;
            }
            matched.push(relPath);
            const missing = [];
            if (!source.includes('webglcontextlost')) {
                missing.push('webglcontextlost');
            }
            if (!source.includes('preventDefault')) {
                missing.push('preventDefault');
            }
            if (!source.includes('webglcontextrestored')) {
                missing.push('webglcontextrestored');
            }
            if (!source.includes('isContextLost')) {
                missing.push('isContextLost');
            }
            if (missing.length > 0) {
                offenders.push(`${relPath}: missing ${missing.join(', ')}`);
            }
        }

        expect(matched.sort()).toEqual([
            'js/ambient/quantum_renderer.js',
            'js/plugins/thinFilmPlugin.js',
            'js/ui/tableGlassWebGL.js',
        ]);
        expect(offenders).toEqual([]);
    });
});
