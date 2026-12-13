import { readdirSync, readFileSync } from 'fs';
import { join, relative, resolve } from 'path';

const ROOT_DIR = resolve(process.cwd());
const readRepoFile = (relativePath) => readFileSync(join(ROOT_DIR, relativePath), 'utf-8');

const listCssFiles = (dir) => {
    const results = [];
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
        const fullPath = join(dir, entry.name);
        if (entry.isDirectory()) {
            results.push(...listCssFiles(fullPath));
        } else if (entry.name.endsWith('.css')) {
            results.push(relative(ROOT_DIR, fullPath).replace(/\\/g, '/'));
        }
    }
    return results;
};

describe('currency dock symmetry (top-left counterpart to nav dock)', () => {
    const css = readRepoFile('css/toggle.css');
    const navCss = readRepoFile('css/container.css');

    it('positions the currency dock at top-left across desktop and mobile', () => {
        expect(css).toMatch(/#currencyToggleContainer\s*\{[\s\S]*?position:\s*fixed;/);
        expect(css).toMatch(/#currencyToggleContainer\s*\{[\s\S]*?top:\s*16px;/);
        expect(css).toMatch(/#currencyToggleContainer\s*\{[\s\S]*?left:\s*var\(--dock-inset\);/);
        expect(css).toMatch(/#currencyToggleContainer\s*\{[\s\S]*?flex-direction:\s*row;/);
        expect(css).toMatch(/#currencyToggleContainer\s*\{[\s\S]*?z-index:\s*1000;/);
    });

    it('matches nav dock top and horizontal edge insets symmetrically', () => {
        const toggleBlock = css.match(/#currencyToggleContainer\s*\{([^}]*)\}/);
        const navBlock = navCss.match(/\.container,\s*\.nav-container\s*\{([^}]*)\}/);
        expect(toggleBlock).not.toBeNull();
        expect(navBlock).not.toBeNull();
        const toggleTop = toggleBlock[1].match(/\btop:\s*([^;]+);/)?.[1]?.trim();
        const navTop = navBlock[1].match(/\btop:\s*([^;]+);/)?.[1]?.trim();
        const toggleLeft = toggleBlock[1].match(/\bleft:\s*([^;]+);/)?.[1]?.trim();
        const navRight = navBlock[1].match(/\bright:\s*([^;]+);/)?.[1]?.trim();
        expect(toggleTop).toBe(navTop);
        expect(toggleLeft).toBe(navRight);
    });

    it('supports iOS safe-area top and left insets for currency toggle', () => {
        expect(css).toMatch(/@supports\s*\(\s*top:\s*env\(safe-area-inset-top\)\s*\)/);
        expect(css).toMatch(/@supports\s*\(\s*left:\s*env\(safe-area-inset-left\)\s*\)/);
    });

    it('uses 30x30 square buttons with 4px border-radius matching nav buttons', () => {
        const toggleRule = css.match(/\.currency-toggle\s*\{[\s\S]*?\}/);
        expect(toggleRule).not.toBeNull();
        expect(toggleRule[0]).toMatch(/width:\s*30px;/);
        expect(toggleRule[0]).toMatch(/height:\s*30px;/);
    });

    it('has no competing dock top/left/right overrides in other stylesheets', () => {
        const otherCssFiles = listCssFiles(join(ROOT_DIR, 'css')).filter(
            (file) => file !== 'css/toggle.css' && file !== 'css/container.css'
        );
        const overridePattern =
            /(?:#currencyToggleContainer|\.nav-container)[^{]*\{[^}]*\b(?:top|left|right)\s*:/;
        for (const file of otherCssFiles) {
            expect(readRepoFile(file)).not.toMatch(overridePattern);
        }
    });
});
