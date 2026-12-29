import {
    DEFAULT_TERMINAL_CHARS,
    displayWidth,
    formatDefinitionRows,
    measureTerminalChars,
    wrapLine,
    wrapTerminalText,
    wrapWordsOptimal,
} from '../../../../js/transactions/terminal/textWrap.js';
import { handleHelpCommand } from '../../../../js/transactions/terminal/handlers/help.js';

/**
 * Exhaustive brute-force solver minimizing `(lineCount, sum(slack^3))`
 * over all feasible partitions of `words`. Used as an oracle to prove
 * exact global optimality of `wrapWordsOptimal`.
 * @param {string[]} words
 * @param {number} firstCap
 * @param {number} contCap
 * @returns {{ lines: number, cost: number }}
 */
function bruteForceOptimal(words, firstCap, contCap) {
    const n = words.length;
    const widths = words.map((w) => displayWidth(w));
    let best = { lines: Infinity, cost: Infinity };

    /**
     * @param {number} idx
     * @param {number} lineCount
     * @param {number} costSoFar
     */
    function dfs(idx, lineCount, costSoFar) {
        if (idx === n) {
            if (lineCount < best.lines || (lineCount === best.lines && costSoFar < best.cost)) {
                best = { lines: lineCount, cost: costSoFar };
            }
            return;
        }
        if (lineCount >= best.lines) {
            return;
        }
        const cap = idx === 0 ? firstCap : contCap;
        let used = 0;
        for (let end = idx + 1; end <= n; end++) {
            used += widths[end - 1] + (end > idx + 1 ? 1 : 0);
            if (used > cap) {
                break;
            }
            const slack = cap - used;
            dfs(end, lineCount + 1, costSoFar + slack * slack * slack);
        }
    }

    dfs(0, 0, 0);
    return best;
}

/**
 * @param {string[]} words
 * @param {number} capacity
 * @returns {string[]}
 */
function greedyWrap(words, capacity) {
    const lines = [];
    let current = '';
    for (const word of words) {
        if (!current) {
            current = word;
        } else if (displayWidth(current) + 1 + displayWidth(word) <= capacity) {
            current += ` ${word}`;
        } else {
            lines.push(current);
            current = word;
        }
    }
    if (current) {
        lines.push(current);
    }
    return lines;
}

/**
 * @param {string[]} lines
 * @param {number} firstCap
 * @param {number} contCap
 * @returns {number}
 */
function cubicRaggedness(lines, firstCap, contCap) {
    return lines.reduce((sum, line, idx) => {
        const cap = idx === 0 ? firstCap : contCap;
        const slack = Math.max(0, cap - displayWidth(line));
        return sum + slack * slack * slack;
    }, 0);
}

describe('terminal textWrap', () => {
    afterEach(() => {
        document.body.innerHTML = '';
        jest.restoreAllMocks();
    });

    describe('displayWidth', () => {
        it('counts ASCII, combining marks, and East Asian wide code points accurately', () => {
            expect(displayWidth('abc')).toBe(3);
            expect(displayWidth('e\u0301')).toBe(1);
            expect(displayWidth('金融')).toBe(4);
            expect(displayWidth('a·b→c')).toBe(5);
            expect(displayWidth('')).toBe(0);
        });
    });

    describe('wrapWordsOptimal mathematical guarantees', () => {
        it('matches exhaustive brute-force minimum (lineCount, sum(slack^3))', () => {
            const sample =
                'When composition, sectors, geography, or marketcap chart is open, switch to absolute view.'.split(
                    ' '
                );
            for (const [firstCap, contCap] of [
                [40, 40],
                [50, 50],
                [60, 60],
                [87, 87],
                [35, 50],
                [50, 35],
            ]) {
                const optimal = wrapWordsOptimal(sample, firstCap, contCap);
                const oracle = bruteForceOptimal(sample, firstCap, contCap);
                expect(optimal.length).toBe(oracle.lines);
                expect(cubicRaggedness(optimal, firstCap, contCap)).toBe(oracle.cost);
                expect(optimal.join(' ')).toBe(sample.join(' '));
            }
        });

        it('strictly beats greedy wrapping on raggedness for the abs/a line at 100 cols', () => {
            const body =
                'When composition, sectors, geography, or marketcap chart is open, switch to absolute view.'.split(
                    ' '
                );
            const cap = 100 - '  abs/a    - '.length;
            const optimal = wrapWordsOptimal(body, cap, cap);
            const greedy = greedyWrap(body, cap);

            expect(optimal.length).toBe(greedy.length);
            expect(optimal.length).toBe(2);
            expect(cubicRaggedness(optimal, cap, cap)).toBeLessThan(
                cubicRaggedness(greedy, cap, cap)
            );
            expect(optimal).toEqual([
                'When composition, sectors, geography, or',
                'marketcap chart is open, switch to absolute view.',
            ]);
        });

        it('handles empty word lists and oversized tokens deterministically', () => {
            expect(wrapWordsOptimal([], 20, 20)).toEqual(['']);

            const longToken = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
            const wrapped = wrapWordsOptimal([longToken], 8, 8);
            expect(wrapped.every((l) => displayWidth(l) <= 8)).toBe(true);
            expect(wrapped.join('')).toBe(longToken);

            const wideWrapped = wrapWordsOptimal(['金融市场'], 3, 3);
            expect(wideWrapped.every((l) => displayWidth(l) <= 3)).toBe(true);
            expect(wideWrapped.join('')).toBe('金融市场');
        });
    });

    describe('wrapLine and hanging indentation', () => {
        const absLine =
            '  abs/a    - When composition, sectors, geography, or marketcap chart is open, switch to absolute view.';

        it('returns lines unchanged when they already fit', () => {
            expect(wrapLine(absLine, 120)).toBe(absLine);
            expect(wrapLine(absLine, displayWidth(absLine))).toBe(absLine);
        });

        it('aligns continuation lines directly under the description column', () => {
            const wrapped = wrapLine(absLine, 80).split('\n');
            const expectedIndent = ' '.repeat('  abs/a    - '.length);
            expect(wrapped.length).toBeGreaterThan(1);
            expect(wrapped[0].startsWith('  abs/a    - ')).toBe(true);
            for (const row of wrapped.slice(1)) {
                expect(row.startsWith(expectedIndent)).toBe(true);
                expect(displayWidth(row)).toBeLessThanOrEqual(80);
            }
            expect(wrapped.map((l) => l.trim()).join(' ')).toBe(absLine.trim());
        });

        it('aligns labeled subcommand lines and bullet notes', () => {
            const subLine =
                '                       Subcommands: transactions, holdings, financial, technical, duration, lifespan, concentration, cagr, return, ratio, geography, screen';
            const subWrapped = wrapLine(subLine, 90).split('\n');
            const subIndent = ' '.repeat('                       Subcommands: '.length);
            expect(subWrapped.length).toBeGreaterThan(1);
            for (const row of subWrapped.slice(1)) {
                expect(row.startsWith(subIndent)).toBe(true);
                expect(displayWidth(row)).toBeLessThanOrEqual(90);
            }

            const bullet =
                '  - Sortino: (Return - Risk-Free) / Full-Sample Downside Semi-Deviation vs. r_f(t)/252';
            const bulletWrapped = wrapLine(bullet, 60).split('\n');
            expect(bulletWrapped.length).toBeGreaterThan(1);
            for (const row of bulletWrapped.slice(1)) {
                expect(row.startsWith('    ')).toBe(true);
                expect(displayWidth(row)).toBeLessThanOrEqual(60);
            }
        });

        it('falls back cleanly on very narrow viewports without exceeding width', () => {
            for (const width of [1, 2, 10, 20, 32]) {
                const wrapped = wrapLine(absLine, width).split('\n');
                for (const row of wrapped) {
                    expect(displayWidth(row)).toBeLessThanOrEqual(width);
                }
            }

            const indented = '          supercalifragilisticexpialidocious';
            const narrowIndented = wrapLine(indented, 8).split('\n');
            expect(narrowIndented[0].length).toBeGreaterThan(0);
            for (const row of narrowIndented) {
                expect(displayWidth(row)).toBeLessThanOrEqual(8);
            }
        });

        it('leaves pre-formatted table borders, rows, and bar charts untouched', () => {
            const tableLines = [
                '+--------------------+--------------------+--------------------+',
                '| TICKER             | VERDICT            | VALUATION          |',
                '================================================================',
                '----------------------------------------------------------------',
                '  North America              73.84%  ███████████████████████',
            ];
            for (const line of tableLines) {
                expect(wrapLine(line, 30)).toBe(line);
            }
        });
    });

    describe('wrapTerminalText across real help output', () => {
        it('satisfies width <= W across wide and narrow viewports with lossless words', () => {
            const outputs = [];
            for (const args of [[], ['filter']]) {
                handleHelpCommand(args, { appendMessage: (msg) => outputs.push(msg) });
            }
            for (const raw of outputs) {
                const originalWords = raw.trim().split(/\s+/);
                for (const width of [40, 60, 72, 80, 90, 100, 120, 160]) {
                    const wrapped = wrapTerminalText(raw, width);
                    for (const row of wrapped.split('\n')) {
                        expect(displayWidth(row)).toBeLessThanOrEqual(width);
                    }
                    expect(wrapped.trim().split(/\s+/)).toEqual(originalWords);
                }
            }
        });

        it('returns falsy text unchanged and falls back for invalid widths', () => {
            expect(wrapTerminalText('', 80)).toBe('');
            const line = 'a '.repeat(60).trim();
            expect(wrapTerminalText(line, NaN).split('\n').length).toBeGreaterThan(1);
        });
    });

    describe('formatDefinitionRows', () => {
        it('aligns description start by display cell width for wide and combining labels', () => {
            /** @type {Array<[string, string]>} */
            const rows = [
                ['市場', 'Wide CJK label occupies 4 cells'],
                ['abcdef', 'ASCII label occupies 6 cells'],
                ['e\u0301', 'Combining accent label occupies 1 cell'],
            ];
            const { lines, descriptionColumn } = formatDefinitionRows(rows, {
                indent: '   ',
                separator: ' - ',
            });
            expect(descriptionColumn).toBe(3 + 6 + 3);
            lines.forEach((line, i) => {
                expect(line.startsWith('   ' + rows[i][0])).toBe(true);
                const descStart = line.indexOf(rows[i][1]);
                expect(displayWidth(line.slice(0, descStart))).toBe(descriptionColumn);
            });
        });

        it('uniformly shifts every row column when a longer label is added', () => {
            /** @type {Array<[string, string]>} */
            const baseRows = [
                ['stats concentration', 'Herfindahl'],
                ['stats rates [ticker]', 'Treasury yields'],
            ];
            /** @type {Array<[string, string]>} */
            const extendedRows = [
                ...baseRows,
                ['stats verylongsubcommand [option]', 'Newly added longer command description'],
            ];
            const base = formatDefinitionRows(baseRows);
            const extended = formatDefinitionRows(extendedRows);
            expect(extended.descriptionColumn).toBeGreaterThan(base.descriptionColumn);
            const baseCols = new Set(
                base.lines.map((l) => displayWidth(l.slice(0, l.indexOf(' - ') + 3)))
            );
            const extCols = new Set(
                extended.lines.map((l) => displayWidth(l.slice(0, l.indexOf(' - ') + 3)))
            );
            expect(baseCols.size).toBe(1);
            expect(extCols.size).toBe(1);
            expect([...extCols][0]).toBe(extended.descriptionColumn);
        });

        it('keeps wrapped continuation lines aligned under the description column', () => {
            /** @type {Array<[string, string]>} */
            const rows = [
                [
                    'stats rates [ticker]',
                    'Show Treasury yields and rate sensitivity with a long description that wraps on narrower terminals',
                ],
                [
                    'stats concentration',
                    'Show Herfindahl concentration and effective number of holdings across the entire portfolio',
                ],
            ];
            const { lines, descriptionColumn } = formatDefinitionRows(rows);
            for (const width of [60, 80, 100, 120, 200]) {
                const wrapped = wrapTerminalText(lines.join('\n'), width).split('\n');
                for (const line of wrapped) {
                    expect(displayWidth(line)).toBeLessThanOrEqual(width);
                    const leading = line.length - line.trimStart().length;
                    if (line.includes(' - ')) {
                        expect(leading).toBe(2);
                        expect(displayWidth(line.slice(0, line.indexOf(' - ') + 3))).toBe(
                            descriptionColumn
                        );
                    } else {
                        expect(leading).toBe(descriptionColumn);
                    }
                }
            }
        });
    });

    describe('measureTerminalChars', () => {
        it('returns fallback when #terminalOutput is absent or unmeasured', () => {
            expect(measureTerminalChars()).toBe(DEFAULT_TERMINAL_CHARS);
            expect(measureTerminalChars({ fallback: 72 })).toBe(72);

            const output = document.createElement('div');
            output.id = 'terminalOutput';
            document.body.appendChild(output);
            expect(measureTerminalChars({ fallback: 64 })).toBe(64);
        });

        it('computes columns from clientWidth minus horizontal padding with 1-col slack', () => {
            const output = document.createElement('div');
            output.id = 'terminalOutput';
            output.style.paddingLeft = '4px';
            output.style.paddingRight = '10px';
            Object.defineProperty(output, 'clientWidth', { value: 650, configurable: true });
            document.body.appendChild(output);

            const preProto = Object.getPrototypeOf(document.createElement('pre'));
            const originalGetRect = preProto.getBoundingClientRect;
            preProto.getBoundingClientRect = function () {
                if (this.tagName === 'PRE') {
                    return /** @type {DOMRect} */ ({ width: 720, height: 14 });
                }
                return originalGetRect.call(this);
            };
            try {
                // (650 - 14) / (720 / 100) = 636 / 7.2 = 88.33 -> floor = 88 -> minus 1 = 87
                expect(measureTerminalChars()).toBe(87);
                expect(measureTerminalChars({ minChars: 95 })).toBe(95);
            } finally {
                preProto.getBoundingClientRect = originalGetRect;
            }
        });
    });
});
