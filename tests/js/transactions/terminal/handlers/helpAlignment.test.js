import { handleHelpCommand } from '../../../../../js/transactions/terminal/handlers/help.js';
import { handleStatsCommand } from '../../../../../js/transactions/terminal/handlers/stats.js';
import { handlePlotCommand } from '../../../../../js/transactions/terminal/handlers/plot.js';
import { displayWidth } from '../../../../../js/transactions/terminal/textWrap.js';

/** @param {string} text */
function definitionBlocks(text) {
    const blocks = [];
    /** @type {Array<{ label: string, hyphenCol: number, descCol: number, line: string }>} */
    let current = [];
    for (const line of text.split('\n')) {
        const match = /^( +)(\S.*?\S|\S)( +)- (\S.*)$/.exec(line);
        if (match) {
            const [, indent, label, gap] = match;
            current.push({
                label,
                hyphenCol: displayWidth(indent) + displayWidth(label) + displayWidth(gap),
                descCol: displayWidth(indent) + displayWidth(label) + displayWidth(gap) + 2,
                line,
            });
        } else {
            if (current.length) {
                blocks.push(current);
            }
            current = [];
        }
    }
    if (current.length) {
        blocks.push(current);
    }
    return blocks;
}

/**
 * Assert every row in a definition block shares the exact hyphen and description
 * cell columns, and that labels are padded tightly to the widest label.
 * @param {Array<{ label: string, hyphenCol: number, descCol: number, line: string }>} block
 */
function expectBlockAligned(block) {
    const maxLabelWidth = Math.max(...block.map((row) => displayWidth(row.label)));
    const expectedHyphenCol = 2 + maxLabelWidth + 1;
    for (const row of block) {
        expect(row.hyphenCol).toBe(expectedHyphenCol);
        expect(row.descCol).toBe(expectedHyphenCol + 2);
    }
}

describe('terminal help table alignment', () => {
    it('aligns every row of the stats help table to the exact same column', async () => {
        let output = '';
        await handleStatsCommand([], { appendMessage: (msg) => (output = msg) });
        const blocks = definitionBlocks(output);
        expect(blocks.length).toBe(1);
        expect(blocks[0].length).toBe(14);
        expectBlockAligned(blocks[0]);
        expect(blocks[0].map((r) => r.label)).toContain('stats rates [ticker]');
    });

    it('aligns every row and description column of plot help tables', async () => {
        let output = '';
        await handlePlotCommand([], { appendMessage: (msg) => (output = msg), chartManager: {} });
        const blocks = definitionBlocks(output);
        expect(blocks.length).toBe(1);
        expect(blocks[0].length).toBe(20);
        expectBlockAligned(blocks[0]);

        const usageSection = output.split('Usage: plot <subcommand> or p <subcommand>\n')[1];
        const syntaxLines = usageSection.split('\n').filter((line) => line.startsWith('  '));
        expect(syntaxLines.length).toBe(14);
        const bracketColumns = new Set(
            syntaxLines.map((line) => displayWidth(line.slice(0, line.indexOf('['))))
        );
        expect(bracketColumns.size).toBe(1);
    });

    it('aligns main help rows globally despite interleaved note lines', () => {
        let output = '';
        handleHelpCommand([], { appendMessage: (msg) => (output = msg) });
        const allRows = definitionBlocks(output).flat();
        expect(allRows.length).toBe(9);
        expectBlockAligned(allRows);
    });

    it('aligns filter help section tables and their example notes', () => {
        let output = '';
        handleHelpCommand(['filter'], { appendMessage: (msg) => (output = msg) });
        const sectionHeaders = [
            'Available filters:',
            'Date filters (when chart is active):',
            'Chart label toggle:',
            'Exclusions:',
        ];
        const sections = output.split('\n');
        for (let h = 0; h < sectionHeaders.length; h++) {
            const start = sections.indexOf(sectionHeaders[h]);
            expect(start).toBeGreaterThanOrEqual(0);
            const nextHeader =
                h + 1 < sectionHeaders.length
                    ? sections.indexOf(sectionHeaders[h + 1])
                    : sections.length;
            // First lines of rows start with exactly 2 spaces; wrapped continuations
            // are indented to the description column (>= 12 spaces).
            const firstRowLines = sections
                .slice(start + 1, nextHeader)
                .filter((line) => /^ {2}\S/.test(line));
            const rows = [];
            for (const line of firstRowLines) {
                const m = /^( +)(\S.*?\S|\S)( +)- (\S.*)$/.exec(line);
                expect(m).not.toBeNull();
                if (m) {
                    rows.push({
                        label: m[2],
                        hyphenCol: displayWidth(m[1] + m[2] + m[3]),
                        descCol: displayWidth(m[1] + m[2] + m[3]) + 2,
                        line,
                    });
                }
            }
            expect(rows.length).toBeGreaterThan(0);
            expectBlockAligned(rows);
        }

        // Every standalone Example:/Examples: label line begins at the exact
        // description column of the table row above it.
        let lastDescCol = -1;
        for (const line of output.split('\n')) {
            const rowMatch = /^( +)(\S.*?\S|\S)( +)- (\S.*)$/.exec(line);
            if (rowMatch && !rowMatch[1].startsWith('   ')) {
                lastDescCol = displayWidth(rowMatch[1] + rowMatch[2] + rowMatch[3]) + 2;
            } else if (/^ +Examples?: /.test(line)) {
                expect(line.length - line.trimStart().length).toBe(lastDescCol);
            }
        }
    });
});
