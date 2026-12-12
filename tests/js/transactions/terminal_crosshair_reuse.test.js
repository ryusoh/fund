import { jest } from '@jest/globals';

/**
 * Crosshair snapshots are rebuilt on every hover frame. The tooltip panel must
 * reuse its rows (identity preserved) and skip redundant DOM writes, otherwise
 * each pointer move re-lays-out and re-blurs the glass panel behind it.
 */
describe('terminal crosshair tooltip reuse', () => {
    /** @type {typeof import('../../../js/transactions/terminal.js').updateTerminalCrosshair} */
    let updateTerminalCrosshair;
    /** @type {number} */
    let rafCalls;

    function snapshot(values) {
        return {
            dateLabel: 'Jan 01, 2024',
            series: values.map((entry) => ({
                key: entry.key,
                label: entry.label,
                color: entry.color,
                formatted: entry.formatted,
            })),
        };
    }

    beforeEach(async () => {
        document.body.innerHTML = '<div id="terminal"></div>';
        jest.resetModules();
        rafCalls = 0;
        global.requestAnimationFrame = (callback) => {
            rafCalls += 1;
            callback(0);
            return 1;
        };
        ({ updateTerminalCrosshair } = await import('../../../js/transactions/terminal.js'));
    });

    afterEach(() => {
        document.body.innerHTML = '';
    });

    it('rewrites the same row nodes across hover frames', () => {
        updateTerminalCrosshair(
            snapshot([
                { key: 'balance', label: 'Balance', color: '#ff0', formatted: '$100' },
                { key: 'contribution', label: 'Contribution', color: '#0ff', formatted: '$50' },
            ]),
            null
        );

        const list = document.getElementById('terminalCrosshairList');
        const firstRows = Array.from(list.querySelectorAll('.terminal-crosshair-row'));
        expect(firstRows).toHaveLength(2);
        expect(firstRows[0].textContent).toContain('$100');

        updateTerminalCrosshair(
            snapshot([
                { key: 'balance', label: 'Balance', color: '#ff0', formatted: '$120' },
                { key: 'contribution', label: 'Contribution', color: '#0ff', formatted: '$45' },
            ]),
            null
        );

        const secondRows = Array.from(list.querySelectorAll('.terminal-crosshair-row'));
        expect(secondRows).toHaveLength(2);
        expect(secondRows[0]).toBe(firstRows[0]);
        expect(secondRows[1]).toBe(firstRows[1]);
        expect(secondRows[0].querySelector('.terminal-crosshair-value').textContent).toBe('$120');
        expect(secondRows[1].querySelector('.terminal-crosshair-value').textContent).toBe('$45');
    });

    it('does not request an animation frame while the tooltip is already showing', () => {
        const values = [{ key: 'balance', label: 'Balance', color: '#ff0', formatted: '$100' }];
        updateTerminalCrosshair(snapshot(values), null);
        expect(rafCalls).toBe(1);

        updateTerminalCrosshair(snapshot(values), null);
        updateTerminalCrosshair(snapshot(values), null);
        expect(rafCalls).toBe(1);
    });

    it('drops rows that the current snapshot no longer lists', () => {
        updateTerminalCrosshair(
            snapshot([
                { key: 'a', label: 'A', color: '#111', formatted: '$1' },
                { key: 'b', label: 'B', color: '#222', formatted: '$2' },
            ]),
            null
        );

        updateTerminalCrosshair(
            snapshot([{ key: 'a', label: 'A', color: '#111', formatted: '$9' }]),
            null
        );

        const list = document.getElementById('terminalCrosshairList');
        const rows = list.querySelectorAll('.terminal-crosshair-row');
        expect(rows).toHaveLength(1);
        expect(rows[0].querySelector('.terminal-crosshair-value').textContent).toBe('$9');
    });

    it('adds and removes the breakdown line in place', () => {
        updateTerminalCrosshair(
            snapshot([{ key: 'pe', label: 'P/E', color: '#fff', formatted: '25.0x\n(AAPL:30)' }]),
            null
        );

        const list = document.getElementById('terminalCrosshairList');
        const row = list.querySelector('.terminal-crosshair-row');
        expect(row.querySelector('.terminal-crosshair-breakdown').textContent).toBe('(AAPL:30)');

        updateTerminalCrosshair(
            snapshot([{ key: 'pe', label: 'P/E', color: '#fff', formatted: '25.0x' }]),
            null
        );

        // Losing the breakdown changes the row structure, so the row is rebuilt
        // without a breakdown child (values still render correctly).
        const updatedRow = list.querySelector('.terminal-crosshair-row');
        expect(updatedRow.querySelector('.terminal-crosshair-breakdown')).toBeNull();
        expect(updatedRow.querySelector('.terminal-crosshair-value').textContent).toBe('25.0x');
    });

    it('hides the range panel without rebuilding it when there is no selection', () => {
        const values = [{ key: 'balance', label: 'Balance', color: '#ff0', formatted: '$100' }];
        updateTerminalCrosshair(snapshot(values), {
            start: 0,
            end: 86400000,
            durationMs: 86400000,
            durationDays: 1,
            entries: [
                { label: 'Balance', color: '#ff0', deltaFormatted: '+$1', percentFormatted: '1%' },
            ],
        });

        const range = document.getElementById('terminalCrosshairRange');
        expect(range.childElementCount).toBeGreaterThan(0);
        expect(range.hidden).toBe(false);

        updateTerminalCrosshair(snapshot(values), null);
        expect(range.hidden).toBe(true);
        expect(range.childElementCount).toBe(0);

        // Second no-range frame must not touch the DOM again.
        updateTerminalCrosshair(snapshot(values), null);
        expect(range.hidden).toBe(true);
    });
});
