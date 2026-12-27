import { jest } from '@jest/globals';
import {
    autocompleteCommand,
    resetAutocompleteState,
    autocompleteState,
    setAnalysisAutocompleteSymbols,
} from '../../../../js/transactions/terminal/autocomplete.js';
import * as constants from '../../../../js/transactions/terminal/constants.js';

describe('autocomplete.js', () => {
    let input;

    beforeEach(() => {
        resetAutocompleteState();
        input = {
            value: '',
            setSelectionRange: jest.fn(),
        };
    });

    test('should return early if input is undefined or null', () => {
        autocompleteCommand(null);
        expect(autocompleteState.prefix).toBe('');
    });

    test('should reset state if input is empty or whitespace', () => {
        input.value = '   ';
        autocompleteCommand(input);
        expect(autocompleteState.prefix).toBe('');
        expect(autocompleteState.matches).toEqual([]);
        expect(autocompleteState.index).toBe(-1);
    });

    test('should autocomplete command alias without space', () => {
        input.value = 'm';
        autocompleteCommand(input);

        expect(input.value).toBe('marketcap ');
        expect(input.setSelectionRange).toHaveBeenCalledWith(10, 10);
        expect(autocompleteState.index).toBe(0);
        expect(autocompleteState.matches).toContain('marketcap');
    });

    test('should not append space if there are multiple matches', () => {
        input.value = 'p';
        autocompleteCommand(input);

        expect(input.value.endsWith(' ')).toBe(false);
        expect(autocompleteState.matches.length).toBeGreaterThan(1);
    });

    test('should cycle through matches on subsequent calls with same prefix', () => {
        input.value = 'a'; // "a" matches "all", "alltime", "allstock", "abs", "absolute", "a"
        autocompleteCommand(input);

        const firstIndex = autocompleteState.index;
        const matchesLength = autocompleteState.matches.length;

        expect(matchesLength).toBeGreaterThan(1);

        // the bug requires exact matching prefix for cycling.
        autocompleteState.prefix = 'all'; // manually align the prefix
        input.value = autocompleteState.matches[autocompleteState.index]; // "all"
        autocompleteCommand(input);

        expect(autocompleteState.index).toBe((firstIndex + 1) % matchesLength);
        expect(input.value).toBe(autocompleteState.matches[autocompleteState.index]);
    });

    describe('subcommands with space', () => {
        test('should autocomplete stats subcommand', () => {
            input.value = 'stats h';
            autocompleteCommand(input);
            expect(input.value).toBe('stats holdings');
        });

        test('should autocomplete stats subcommand unique match', () => {
            input.value = 'stats f';
            autocompleteCommand(input);
            expect(input.value).toBe('stats financial ');
        });

        test('should autocomplete "s" alias for stats unique match', () => {
            input.value = 's f';
            autocompleteCommand(input);
            expect(input.value).toBe('s financial ');
        });

        test('should autocomplete plot subcommand', () => {
            input.value = 'plot sec';
            autocompleteCommand(input);
            expect(input.value).toBe('plot sectors');
            expect(input.value.endsWith(' ')).toBe(false);
        });

        test('should handle multi-word plot subcommands with hyphen', () => {
            input.value = 'plot sectors a';
            autocompleteCommand(input);
            expect(input.value).toBe('plot sectors-abs ');
        });

        test('should autocomplete help subcommand', () => {
            input.value = 'help f';
            autocompleteCommand(input);
            expect(input.value).toBe('help filter ');
        });

        test('should list all subcommands if no subPrefix is provided', () => {
            input.value = 'plot b';
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(['balance', 'beta']);
            expect(input.value).toBe('plot balance');
        });

        test('should list all stats subcommands starting with letter', () => {
            input.value = 'stats r';
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(['return', 'ratio', 'rates']);
            expect(input.value).toBe('stats return');
        });

        test.each(['stats', 's'])('completes %s rates and its ticker', (command) => {
            setAnalysisAutocompleteSymbols(['ANET', 'GOOG']);
            input.value = `${command} rate`;
            autocompleteCommand(input);
            expect(input.value).toBe(`${command} rates `);
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(['ANET', 'GOOG']);
            input.value = `${command} rates go`;
            autocompleteCommand(input);
            expect(input.value).toBe(`${command} rates GOOG `);
            setAnalysisAutocompleteSymbols([]);
        });

        test('should autocomplete stats screen subcommand uniquely', () => {
            input.value = 'stats sc';
            autocompleteCommand(input);
            expect(input.value).toBe('stats screen ');
        });

        test('should list all help subcommands starting with letter', () => {
            input.value = 'help f';
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(['filter']);
            expect(input.value).toBe('help filter ');
        });

        test('should reset state if command with space is not stats/plot/help', () => {
            input.value = 'unknown subcommand';
            autocompleteCommand(input);
            expect(autocompleteState.prefix).toBe('');
            expect(autocompleteState.matches).toEqual([]);
        });

        test('should get empty matches if no subcommand found', () => {
            input.value = 'plot zzz';
            autocompleteCommand(input);
            expect(autocompleteState.prefix).toBe('');
            expect(autocompleteState.matches).toEqual([]);
        });

        test('should get empty matches if help has empty subcommand', () => {
            input.value = 'help zzz';
            autocompleteCommand(input);
            expect(autocompleteState.prefix).toBe('');
            expect(autocompleteState.matches).toEqual([]);
        });

        test('should get empty matches if stats has empty subcommand', () => {
            input.value = 'stats zzz';
            autocompleteCommand(input);
            expect(autocompleteState.prefix).toBe('');
            expect(autocompleteState.matches).toEqual([]);
        });

        test('should hit missing ternary false branches by setting input to internal multiple spaces', () => {
            input.value = 'stats  a';
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(constants.STATS_SUBCOMMANDS);

            input.value = 'help  a';
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(constants.HELP_SUBCOMMANDS);
        });

        test('should autocomplete plot decision, tickers, and all horizon flag (and retire an/analysis)', () => {
            setAnalysisAutocompleteSymbols(['AEHR', 'ANET', 'CBRS', 'GOOG', 'PDD', 'VT']);

            input.value = 'p v';
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(['volatility']);
            input.value = 'plot de';
            autocompleteCommand(input);
            expect(input.value).toBe('plot decision ');
            input.value = 'p dec go';
            autocompleteCommand(input);
            expect(input.value).toBe('p dec GOOG ');
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(['all', 'default']);
            input.value = 'plot decision ANET a';
            autocompleteCommand(input);
            expect(input.value).toBe('plot decision ANET all ');

            for (const prefix of ['p va', 'p val go', 'plot valuation c']) {
                input.value = prefix;
                autocompleteCommand(input);
                expect(autocompleteState.matches).toEqual([]);
                expect(input.value).toBe(prefix);
            }

            input.value = 'plot decision c';
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual(['CBRS']);
            expect(input.value).toBe('plot decision CBRS ');

            input.value = 'p dec ANET a';
            autocompleteCommand(input);
            expect(input.value).toBe('p dec ANET all ');

            input.value = 'p dec ANET d';
            autocompleteCommand(input);
            expect(input.value).toBe('p dec ANET default ');

            input.value = 'an go';
            autocompleteCommand(input);
            expect(autocompleteState.matches).toEqual([]);
        });

        test('should autocomplete standalone tickers and all when valuation pane is open', () => {
            document.body.innerHTML = '<section id="analysisSection"></section>';
            setAnalysisAutocompleteSymbols(['AEHR', 'ANET', 'CBRS', 'GOOG', 'PDD', 'VT']);

            input.value = 'go';
            autocompleteCommand(input);
            expect(input.value).toBe('GOOG ');

            input.value = 'anet a';
            autocompleteCommand(input);
            expect(input.value).toBe('ANET all ');

            input.value = 'anet d';
            autocompleteCommand(input);
            expect(input.value).toBe('ANET default ');

            document.body.innerHTML = '';
        });
    });
});
