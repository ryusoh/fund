import { handleHelpCommand } from '../../../../../js/transactions/terminal/handlers/help.js';

jest.mock('../../../../../js/transactions/terminal/constants.js', () => ({
    HELP_SUBCOMMANDS: ['filter', 'other'],
}));

describe('handleHelpCommand', () => {
    let appendMessage;

    beforeEach(() => {
        appendMessage = jest.fn();
    });

    it('should display main help when no args provided', () => {
        handleHelpCommand([], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('Available commands:'));
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('stats (s)'));
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('plot (p)'));
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('valuation (val)'));
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('p val GOOG all'));
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('p val GOOG default'));
        expect(appendMessage).not.toHaveBeenCalledWith(expect.stringContaining('an <TICKER>'));
        expect(appendMessage).not.toHaveBeenCalledWith(expect.stringContaining('an close'));
        expect(appendMessage).not.toHaveBeenCalledWith(expect.stringContaining('Monte Carlo'));
    });

    it('should display filter help when filter subcommand is provided', () => {
        handleHelpCommand(['filter'], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('Available filters:'));
        expect(appendMessage).toHaveBeenCalledWith(
            expect.stringContaining('type     - Filter by order type')
        );
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('-<keyword>'));
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('type:buy -MSFT'));
    });

    it('should handle uppercase filter subcommand', () => {
        handleHelpCommand(['FILTER'], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith(expect.stringContaining('Available filters:'));
    });

    it('should handle unknown subcommand', () => {
        handleHelpCommand(['unknown'], { appendMessage });
        expect(appendMessage).toHaveBeenCalledWith(
            'Unknown help subcommand: unknown\nAvailable: filter, other'
        );
    });
});
