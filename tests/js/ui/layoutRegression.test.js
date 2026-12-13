/* global __dirname */
import fs from 'fs';
import path from 'path';

describe('CSS Layout Regression Tests', () => {
    // Define __dirname for JSDOM compatibility
    const layoutCssPath = path.resolve(__dirname, '../../../css/layout.css');
    let layoutCssContent;

    beforeAll(() => {
        try {
            layoutCssContent = fs.readFileSync(layoutCssPath, 'utf8');
        } catch (error) {
            console.error('Failed to read css/layout.css:', error);
            layoutCssContent = '';
        }
    });

    it('should exist and be readable', () => {
        expect(layoutCssContent).toBeTruthy();
        expect(layoutCssContent.length).toBeGreaterThan(0);
    });

    describe('Mobile Content Block', () => {
        it('should enforce display: block and dock-aligned width for .content-block on mobile', () => {
            const expectedRuleRegex =
                /\.content-block\s*\{[^}]*width:\s*calc\([^}]*var\(--dock-inset\)[^}]*\);[^}]*display:\s*block;[^}]*max-width:\s*none;[^}]*\}/s;

            expect(layoutCssContent).toMatch(expectedRuleRegex);

            const match = layoutCssContent.match(expectedRuleRegex);
            if (match) {
                const index = match.index;
                const precedingText = layoutCssContent.substring(0, index);
                const lastMediaQuery = precedingText.lastIndexOf('@media (max-width: 768px)');

                expect(lastMediaQuery).toBeGreaterThan(-1);
            }
        });

        it('should align the mobile content-block borders to the dock gutter', () => {
            // The base `.content-block` rule is the desktop block; pick the
            // mobile override, the one that derives from the dock gutter.
            const rules = [...layoutCssContent.matchAll(/\.content-block\s*\{([^}]*)\}/gs)];
            const mobile = rules.find((rule) => rule[1].includes('var(--dock-inset)'));
            expect(mobile).toBeDefined();
            const body = mobile[1];

            // Width drops one dock gutter per side; both margins sit on the gutter
            // the currency/nav docks are fixed at.
            expect(body).toMatch(/width:\s*calc\([^)]*var\(--dock-inset\)/);
            expect(body).toMatch(
                /margin-left:\s*calc\(var\(--dock-inset\)\s*\+\s*env\(safe-area-inset-left/
            );
            expect(body).toMatch(
                /margin-right:\s*calc\(var\(--dock-inset\)\s*\+\s*env\(safe-area-inset-right/
            );
        });
    });
});
