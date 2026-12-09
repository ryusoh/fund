/* global __dirname, DOMParser */
import fs from 'fs';
import path from 'path';
import {
    showOnlyTerminalPane,
    hideAllTerminalPanes,
    TERMINAL_PANE_SELECTORS,
} from '../../../js/transactions/paneVisibility.js';
import { updateCrosshairUI } from '../../../js/transactions/chart/interaction.js';

jest.mock('../../../js/transactions/chart/interaction.js', () => ({
    updateCrosshairUI: jest.fn(),
}));

function listJsFiles(dirPath) {
    const entries = fs.readdirSync(dirPath, { withFileTypes: true });
    const files = [];
    for (const entry of entries) {
        const fullPath = path.join(dirPath, entry.name);
        if (entry.isDirectory()) {
            files.push(...listJsFiles(fullPath));
        } else if (entry.isFile() && entry.name.endsWith('.js')) {
            files.push(fullPath);
        }
    }
    return files;
}

describe('paneVisibility - showOnlyTerminalPane', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        document.body.innerHTML = `
            <section id="runningAmountSection" class="is-hidden"></section>
            <section id="analysisSection" class="is-hidden"></section>
            <div class="table-responsive-container is-hidden"></div>
        `;
    });

    it('shows only the requested pane and hides both siblings', () => {
        const plot = document.getElementById('runningAmountSection');
        const analysis = document.getElementById('analysisSection');
        const table = document.querySelector('.table-responsive-container');

        expect(showOnlyTerminalPane('analysis')).toBe(analysis);
        expect(analysis.classList.contains('is-hidden')).toBe(false);
        expect(plot.classList.contains('is-hidden')).toBe(true);
        expect(table.classList.contains('is-hidden')).toBe(true);

        expect(showOnlyTerminalPane('table')).toBe(table);
        expect(table.classList.contains('is-hidden')).toBe(false);
        expect(analysis.classList.contains('is-hidden')).toBe(true);
        expect(plot.classList.contains('is-hidden')).toBe(true);

        expect(showOnlyTerminalPane('plot')).toBe(plot);
        expect(plot.classList.contains('is-hidden')).toBe(false);
        expect(analysis.classList.contains('is-hidden')).toBe(true);
        expect(table.classList.contains('is-hidden')).toBe(true);
    });

    it('clears crosshair UI when hiding a visible plot or analysis pane', () => {
        const plot = document.getElementById('runningAmountSection');
        const analysis = document.getElementById('analysisSection');

        plot.classList.remove('is-hidden');
        showOnlyTerminalPane('table');
        expect(updateCrosshairUI).toHaveBeenCalledTimes(1);
        expect(updateCrosshairUI).toHaveBeenCalledWith(null, null);

        jest.clearAllMocks();
        analysis.classList.remove('is-hidden');
        showOnlyTerminalPane('table');
        expect(updateCrosshairUI).toHaveBeenCalledTimes(1);
        expect(updateCrosshairUI).toHaveBeenCalledWith(null, null);
    });

    it('does not clear crosshair UI when only table or nothing was visible', () => {
        const table = document.querySelector('.table-responsive-container');

        showOnlyTerminalPane('table');
        expect(updateCrosshairUI).not.toHaveBeenCalled();

        table.classList.remove('is-hidden');
        showOnlyTerminalPane('analysis');
        expect(updateCrosshairUI).not.toHaveBeenCalled();
    });

    it('handles missing DOM elements gracefully and returns null when target is absent', () => {
        document.body.innerHTML = '';
        expect(() => showOnlyTerminalPane('table')).not.toThrow();
        expect(showOnlyTerminalPane('table')).toBeNull();
        expect(updateCrosshairUI).not.toHaveBeenCalled();
    });
});

describe('paneVisibility - hideAllTerminalPanes', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        document.body.innerHTML = `
            <section id="runningAmountSection" class="is-hidden"></section>
            <section id="analysisSection" class="is-hidden"></section>
            <div class="table-responsive-container is-hidden"></div>
        `;
    });

    it('hides all panes and clears crosshair UI when plot or analysis was visible', () => {
        const plot = document.getElementById('runningAmountSection');
        const analysis = document.getElementById('analysisSection');
        const table = document.querySelector('.table-responsive-container');

        plot.classList.remove('is-hidden');
        hideAllTerminalPanes();
        expect(plot.classList.contains('is-hidden')).toBe(true);
        expect(analysis.classList.contains('is-hidden')).toBe(true);
        expect(table.classList.contains('is-hidden')).toBe(true);
        expect(updateCrosshairUI).toHaveBeenCalledTimes(1);
        expect(updateCrosshairUI).toHaveBeenCalledWith(null, null);

        jest.clearAllMocks();
        analysis.classList.remove('is-hidden');
        hideAllTerminalPanes();
        expect(analysis.classList.contains('is-hidden')).toBe(true);
        expect(updateCrosshairUI).toHaveBeenCalledTimes(1);
        expect(updateCrosshairUI).toHaveBeenCalledWith(null, null);
    });

    it('does not clear crosshair UI when only table or nothing was visible', () => {
        const table = document.querySelector('.table-responsive-container');

        hideAllTerminalPanes();
        expect(updateCrosshairUI).not.toHaveBeenCalled();

        table.classList.remove('is-hidden');
        hideAllTerminalPanes();
        expect(table.classList.contains('is-hidden')).toBe(true);
        expect(updateCrosshairUI).not.toHaveBeenCalled();
    });

    it('handles missing DOM elements gracefully', () => {
        document.body.innerHTML = '';
        expect(() => hideAllTerminalPanes()).not.toThrow();
        expect(updateCrosshairUI).not.toHaveBeenCalled();
    });
});

describe('pane exclusivity structural invariants', () => {
    const repoRoot = path.resolve(__dirname, '../../..');

    it('routes all terminal pane reveals through showOnlyTerminalPane (no direct is-hidden removal)', () => {
        const paneVisibilityPath = path.join(repoRoot, 'js/transactions/paneVisibility.js');
        const jsFiles = [
            ...listJsFiles(path.join(repoRoot, 'js/transactions')),
            ...listJsFiles(path.join(repoRoot, 'js/pages/terminal')),
        ].filter((filePath) => filePath !== paneVisibilityPath);

        const offenders = [];
        for (const filePath of jsFiles) {
            const content = fs.readFileSync(filePath, 'utf8');
            if (/\.classList\.(?:remove|toggle)\(\s*['"]is-hidden['"]/.test(content)) {
                offenders.push(path.relative(repoRoot, filePath));
            }
        }
        expect(offenders).toEqual([]);
    });

    it('keeps TERMINAL_PANE_SELECTORS in parity with terminal/index.html panes', () => {
        const html = fs.readFileSync(path.join(repoRoot, 'terminal/index.html'), 'utf8');
        const doc = new DOMParser().parseFromString(html, 'text/html');
        const container = doc.querySelector('.transaction-container');
        expect(container).not.toBeNull();

        const hiddenChildren = Array.from(
            doc.querySelectorAll('.transaction-container > .is-hidden')
        );
        const registrySelectors = Object.values(TERMINAL_PANE_SELECTORS);

        expect(hiddenChildren.length).toBeGreaterThanOrEqual(3);
        for (const el of hiddenChildren) {
            expect(registrySelectors.some((selector) => el.matches(selector))).toBe(true);
        }
        for (const selector of registrySelectors) {
            expect(container.querySelector(selector)).not.toBeNull();
        }
    });
});
