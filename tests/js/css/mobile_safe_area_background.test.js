import { readFileSync } from 'fs';
import { join, resolve } from 'path';

const ROOT_DIR = resolve(process.cwd());
const readCssFile = (relativePath) => readFileSync(join(ROOT_DIR, relativePath), 'utf-8');

function matchingRules(css, selector) {
    const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return [...css.matchAll(new RegExp(`${escaped}\\s*\\{([^}]*)\\}`, 'gs'))].map(
        (match) => match[1]
    );
}

function expectRootCanvasBackground(css, htmlSelector, bodySelector) {
    const htmlRules = matchingRules(css, htmlSelector);
    const rootRule = htmlRules.find((rule) => rule.includes('mobile_bg.jpg'));
    expect(rootRule).toBeDefined();
    expect(rootRule).toMatch(/background-image:\s*image-set\(/);
    expect(rootRule).toMatch(/background-size:\s*cover/);

    const bodyRules = matchingRules(css, bodySelector);
    const mobileBodyRule = bodyRules.find((rule) => rule.includes('position: fixed'));
    expect(mobileBodyRule).toBeDefined();
    expect(mobileBodyRule).toMatch(/background:\s*transparent\s*!important/);
}

describe('mobile safe-area background coverage', () => {
    it('paints the shared static background on the root canvas', () => {
        const css = readCssFile('css/layout.css');
        expectRootCanvasBackground(css, 'html', 'body');
    });

    it('paints the terminal static background on the root canvas', () => {
        const css = readCssFile('css/terminal/responsive.css');
        expectRootCanvasBackground(css, 'html', 'body');
    });

    it('extends the main video backdrop through both safe-area insets', () => {
        const css = readCssFile('css/main_index.css');
        const rules = matchingRules(css, '.video-background');
        const fallbackRule = rules.find((rule) => rule.includes('min-height: 100dvh'));
        const safeAreaRule = rules.find((rule) => rule.includes('safe-area-inset-bottom'));

        expect(fallbackRule).toBeDefined();
        expect(fallbackRule).toMatch(/height:\s*100vh/);
        expect(safeAreaRule).toBeDefined();
        expect(safeAreaRule).toMatch(/top:\s*calc\(-1 \* env\(safe-area-inset-top\)\)/);
        expect(safeAreaRule).toMatch(/bottom:\s*calc\(-1 \* env\(safe-area-inset-bottom\)\)/);
        expect(safeAreaRule).toMatch(/height:\s*auto/);
        expect(safeAreaRule).toMatch(/min-height:\s*0/);
    });
});
