import { showOnlyTerminalPane } from '../../../js/transactions/paneVisibility.js';
import { updateCrosshairUI } from '../../../js/transactions/chart/interaction.js';

jest.mock('../../../js/transactions/chart/interaction.js', () => ({
    updateCrosshairUI: jest.fn(),
}));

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
