import { readFileSync } from 'fs';
import { join, resolve } from 'path';

/**
 * The fixed currency (left) and nav (right) docks define the page's canonical
 * horizontal gutter (`--dock-inset` in css/container.css). Mobile content panes
 * align their outer borders to that gutter, so the position table and the
 * terminal panes share the chrome's left/right lines instead of a second,
 * near-duplicate inset. These assertions pin the derivation, not the pixels:
 * a literal `15px`/`30px` creeping back into either wrapper re-introduces the
 * 5px misalignment.
 */
const ROOT_DIR = resolve(process.cwd());
const readRepoFile = (relativePath) => readFileSync(join(ROOT_DIR, relativePath), 'utf-8');

function dockAlignedRule(css, selector) {
    const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const rules = [...css.matchAll(new RegExp(`${escaped}\\s*\\{([^}]*)\\}`, 'gs'))];
    const rule = rules.find((match) => match[1].includes('var(--dock-inset)'));
    expect(rule).toBeDefined();
    return rule[1];
}

describe('dock-aligned mobile content', () => {
    const containerCss = readRepoFile('css/container.css');
    const toggleCss = readRepoFile('css/toggle.css');
    const layoutCss = readRepoFile('css/layout.css');
    const terminalCss = readRepoFile('css/terminal/responsive.css');

    it('defines one canonical gutter and uses it on both docks', () => {
        expect(containerCss).toMatch(/:root\s*\{[\s\S]*?--dock-inset:\s*20px;/);
        expect(containerCss).toMatch(
            /\.container,\s*\.nav-container\s*\{[\s\S]*?right:\s*var\(--dock-inset\);/
        );
        expect(toggleCss).toMatch(
            /#currencyToggleContainer\s*\{[\s\S]*?left:\s*var\(--dock-inset\);/
        );
    });

    it('aligns the position table wrapper to the dollar (left) and nav (right) docks', () => {
        const body = dockAlignedRule(layoutCss, '.content-block');
        expect(body).toMatch(/width:\s*calc\([\s\S]*?var\(--dock-inset\)/);
        expect(body).toMatch(
            /margin-left:\s*calc\(var\(--dock-inset\)\s*\+\s*env\(safe-area-inset-left/
        );
        expect(body).toMatch(
            /margin-right:\s*calc\(var\(--dock-inset\)\s*\+\s*env\(safe-area-inset-right/
        );
        expect(body).not.toMatch(/\b(?:15px|30px)\b/);
    });

    it('aligns the terminal page wrapper to the same gutter', () => {
        const body = dockAlignedRule(terminalCss, '.transaction-container');
        expect(body).toMatch(/width:\s*calc\([\s\S]*?var\(--dock-inset\)/);
        expect(body).toMatch(
            /margin-left:\s*calc\(var\(--dock-inset\)\s*\+\s*env\(safe-area-inset-left/
        );
        expect(body).toMatch(
            /margin-right:\s*calc\(var\(--dock-inset\)\s*\+\s*env\(safe-area-inset-right/
        );
        expect(body).not.toMatch(/\b(?:15px|30px)\b/);
    });
});
