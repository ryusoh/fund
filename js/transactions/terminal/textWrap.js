/* global getComputedStyle */

export const DEFAULT_TERMINAL_CHARS = 100;

/** @type {Array<[number, number]>} */
const ZERO_WIDTH_RANGES = [
    [0x0300, 0x036f],
    [0x1ab0, 0x1aff],
    [0x1dc0, 0x1dff],
    [0x20d0, 0x20ff],
    [0xfe00, 0xfe0f],
    [0xfe20, 0xfe2f],
];

/** @type {Array<[number, number]>} */
const WIDE_RANGES = [
    [0x1100, 0x115f],
    [0x2e80, 0xa4cf],
    [0xac00, 0xd7a3],
    [0xf900, 0xfaff],
    [0xfe10, 0xfe19],
    [0xfe30, 0xfe6f],
    [0xff00, 0xff60],
    [0xffe0, 0xffe6],
    [0x20000, 0x2fffd],
    [0x30000, 0x3fffd],
];

/**
 * @param {number} codePoint
 * @param {Array<[number, number]>} ranges
 * @returns {boolean}
 */
function inRanges(codePoint, ranges) {
    return ranges.some(([start, end]) => codePoint >= start && codePoint <= end);
}

/**
 * Compute monospace display cell width for a single Unicode code point.
 * Combining marks and variation selectors occupy 0 cells; East Asian Wide /
 * Fullwidth characters occupy 2 cells; everything else occupies 1 cell.
 * @param {number} codePoint
 * @returns {0 | 1 | 2}
 */
function charCellWidth(codePoint) {
    if (inRanges(codePoint, ZERO_WIDTH_RANGES)) {
        return 0;
    }
    if (inRanges(codePoint, WIDE_RANGES)) {
        return 2;
    }
    return 1;
}

/**
 * Return the total monospace cell width of a string.
 * @param {string} text
 * @returns {number}
 */
export function displayWidth(text) {
    let width = 0;
    for (const ch of text) {
        const cp = ch.codePointAt(0);
        if (cp !== undefined) {
            width += charCellWidth(cp);
        }
    }
    return width;
}

/**
 * Measure the available monospace column count inside `#terminalOutput`.
 * Uses a hidden `<pre>` probe so the measurement inherits exact font metrics
 * and subtracts 1 column for sub-pixel rounding slack.
 * @param {{ fallback?: number, minChars?: number }} [options]
 * @returns {number}
 */
export function measureTerminalChars({ fallback = DEFAULT_TERMINAL_CHARS, minChars = 1 } = {}) {
    if (typeof document === 'undefined') {
        return fallback;
    }
    const output = document.getElementById('terminalOutput');
    if (!output) {
        return fallback;
    }
    const probe = document.createElement('pre');
    probe.textContent = '0'.repeat(100);
    probe.style.cssText = 'position:absolute;visibility:hidden;margin:0;padding:0;white-space:pre;';
    output.appendChild(probe);
    const probeWidth = probe.getBoundingClientRect().width;
    probe.remove();
    if (!(probeWidth > 0)) {
        return fallback;
    }
    const style = getComputedStyle(output);
    const horizontalPadding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
    const availablePx = output.clientWidth - horizontalPadding;
    const charWidth = probeWidth / 100;
    return Math.max(minChars, Math.floor(availablePx / charWidth) - 1);
}

/**
 * Hard-split a single indivisible token into chunks that each fit within
 * `maxWidth` cells (guaranteeing at least one code point per chunk so the
 * loop always terminates).
 * @param {string} token
 * @param {number} maxWidth
 * @returns {string[]}
 */
function splitTokenToWidth(token, maxWidth) {
    const budget = Math.max(1, maxWidth);
    const chunks = [];
    let current = '';
    let currentWidth = 0;
    for (const ch of token) {
        const cp = ch.codePointAt(0);
        const w = cp !== undefined ? charCellWidth(cp) : 1;
        if (current && currentWidth + w > budget) {
            chunks.push(current);
            current = ch;
            currentWidth = w;
        } else {
            current += ch;
            currentWidth += w;
        }
    }
    if (current) {
        chunks.push(current);
    }
    return chunks;
}

/**
 * Choose the optimal break index for starting a line at `startIdx` under
 * `capacity` cells, minimizing `(totalLines, sum(slack^3))` lexicographically.
 * On exact ties, prefers packing slightly more onto the earlier line.
 * @param {number} startIdx
 * @param {number} n
 * @param {number[]} prefixSums
 * @param {number} capacity
 * @param {number[]} dpLines
 * @param {number[]} dpCost
 * @returns {{ lines: number, cost: number, next: number }}
 */
function pickBestBreak(startIdx, n, prefixSums, capacity, dpLines, dpCost) {
    let bestLines = Infinity;
    let bestCost = Infinity;
    let bestNext = startIdx + 1;
    for (let j = startIdx + 1; j <= n; j++) {
        const lineLen = prefixSums[j] - prefixSums[startIdx] + (j - startIdx - 1);
        if (j > startIdx + 1 && lineLen > capacity) {
            break;
        }
        const slack = Math.max(0, capacity - lineLen);
        const lines = 1 + dpLines[j];
        const cost = slack * slack * slack + dpCost[j];
        if (lines < bestLines || (lines === bestLines && cost <= bestCost)) {
            bestLines = lines;
            bestCost = cost;
            bestNext = j;
        }
    }
    return { lines: bestLines, cost: bestCost, next: bestNext };
}

/**
 * Exact Knuth–Plass-style DP word wrapper minimizing line count first and
 * sum of cubic trailing slacks second (eliminating orphan lines by Jensen's
 * inequality). Supports inhomogeneous first-line and continuation capacities.
 * @param {string[]} words
 * @param {number} firstCapacity
 * @param {number} contCapacity
 * @returns {string[]}
 */
export function wrapWordsOptimal(words, firstCapacity, contCapacity) {
    if (words.length === 0) {
        return [''];
    }
    const safeContCap = Math.max(1, contCapacity);
    const expanded = [];
    for (const word of words) {
        if (displayWidth(word) > safeContCap) {
            expanded.push(...splitTokenToWidth(word, safeContCap));
        } else {
            expanded.push(word);
        }
    }

    const n = expanded.length;
    const prefixSums = new Array(n + 1).fill(0);
    for (let i = 0; i < n; i++) {
        prefixSums[i + 1] = prefixSums[i] + displayWidth(expanded[i]);
    }

    const dpLines = new Array(n + 1).fill(0);
    const dpCost = new Array(n + 1).fill(0);
    const nextBreak = new Array(n).fill(n);

    for (let i = n - 1; i >= 1; i--) {
        const best = pickBestBreak(i, n, prefixSums, safeContCap, dpLines, dpCost);
        dpLines[i] = best.lines;
        dpCost[i] = best.cost;
        nextBreak[i] = best.next;
    }

    const firstBest = pickBestBreak(0, n, prefixSums, Math.max(1, firstCapacity), dpLines, dpCost);
    nextBreak[0] = firstBest.next;

    const lines = [];
    let cursor = 0;
    while (cursor < n) {
        const end = nextBreak[cursor];
        lines.push(expanded.slice(cursor, end).join(' '));
        cursor = end;
    }
    return lines;
}

const PREFORMATTED_RE = /^\s*(?:[+|─═]|-{3,}|={3,})/;
const DEFINITION_PREFIX_RE = /^(\s+\S.*?\s+-\s+)(.+)$/;
const LABELED_PREFIX_RE = /^(\s+(?:Subcommands|Examples?|Usage|Note):\s+)(.+)$/;
const BULLET_PREFIX_RE = /^(\s*[-*•]\s+)(.+)$/;
const INDENT_PREFIX_RE = /^(\s*)(.+)$/;

/**
 * Determine whether a line is pre-formatted tabular/border/bar-chart output
 * that must not be reflowed.
 * @param {string} line
 * @returns {boolean}
 */
function isPreformattedLine(line) {
    return PREFORMATTED_RE.test(line) || line.includes('█');
}

/**
 * Split a prose/help line into its hanging-indent prefix and wrap-able body.
 * @param {string} line
 * @returns {{ prefix: string, body: string } | null}
 */
function splitLinePrefix(line) {
    if (!line.trim() || isPreformattedLine(line)) {
        return null;
    }
    const match =
        DEFINITION_PREFIX_RE.exec(line) ||
        LABELED_PREFIX_RE.exec(line) ||
        BULLET_PREFIX_RE.exec(line) ||
        INDENT_PREFIX_RE.exec(line);
    if (!match) {
        return null;
    }
    return { prefix: match[1], body: match[2] };
}

/**
 * Wrap a single logical terminal line to fit within `maxChars` columns while
 * preserving hanging indentation for command/filter/bullet definitions.
 * @param {string} line
 * @param {number} maxChars
 * @returns {string}
 */
export function wrapLine(line, maxChars) {
    if (displayWidth(line) <= maxChars) {
        return line;
    }
    const parts = splitLinePrefix(line);
    if (!parts) {
        return line;
    }

    const { prefix, body } = parts;
    const words = body.trim().split(/\s+/).filter(Boolean);
    if (words.length === 0) {
        return line;
    }

    const width = Math.max(1, maxChars);
    const prefixWidth = displayWidth(prefix);
    const minContentWidth = Math.max(1, Math.min(width - 1, Math.max(12, Math.floor(width / 3))));

    const firstCapacity = width - prefixWidth;
    const canKeepFullHang = firstCapacity >= minContentWidth;
    const contIndentWidth = canKeepFullHang
        ? prefixWidth
        : Math.min(4, Math.max(0, width - minContentWidth));
    const contIndent = ' '.repeat(contIndentWidth);
    const contCapacity = Math.max(1, width - contIndentWidth);

    // On very narrow viewports (or when the first token exceeds the remaining
    // first-line budget), break after the trimmed prefix so words do not get
    // unnecessarily shattered and every output line stays within `width`.
    const firstWordWidth = displayWidth(words[0]);
    const shouldBreakAfterPrefix = firstCapacity < 1 || firstCapacity < firstWordWidth;

    if (shouldBreakAfterPrefix) {
        const trimmedPrefix = prefix.trimEnd();
        const wrappedBody = wrapWordsOptimal(words, contCapacity, contCapacity);
        const bodyLines = wrappedBody.map((row) => `${contIndent}${row}`);
        if (!trimmedPrefix) {
            return bodyLines.join('\n');
        }
        const headerLine =
            displayWidth(trimmedPrefix) <= width
                ? trimmedPrefix
                : splitTokenToWidth(trimmedPrefix, width).join('\n');
        return [headerLine, ...bodyLines].join('\n');
    }

    const wrapped = wrapWordsOptimal(words, firstCapacity, contCapacity);
    return wrapped
        .map((row, idx) => (idx === 0 ? `${prefix}${row}` : `${contIndent}${row}`))
        .join('\n');
}

/**
 * Format label/description pairs into aligned two-column rows. Every label is
 * padded by display cell width to the widest label in the group, so the column
 * where `separator` (and the description after it) begins is identical for all
 * rows by construction, including when labels contain wide/combining characters
 * or a new longer label is added.
 * @param {Array<[string, string]>} rows
 * @param {{ indent?: string, separator?: string }} [options]
 * @returns {{ lines: string[], descriptionColumn: number }}
 */
export function formatDefinitionRows(rows, { indent = '  ', separator = ' - ' } = {}) {
    const labelWidth = rows.reduce((max, [label]) => Math.max(max, displayWidth(label)), 0);
    const descriptionColumn = displayWidth(indent) + labelWidth + displayWidth(separator);
    const lines = rows.map(([label, description]) => {
        const padding = ' '.repeat(Math.max(0, labelWidth - displayWidth(label)));
        return `${indent}${label}${padding}${separator}${description}`;
    });
    return { lines, descriptionColumn };
}

/**
 * Wrap multi-line terminal text to fit within `maxChars` columns using exact
 * minimum-line-count, minimum-cubic-raggedness DP with hanging indents.
 * @param {string} text
 * @param {number} [maxChars]
 * @returns {string}
 */
export function wrapTerminalText(text, maxChars = measureTerminalChars()) {
    if (!text) {
        return text;
    }
    const width =
        Number.isFinite(maxChars) && maxChars > 0 ? Math.floor(maxChars) : DEFAULT_TERMINAL_CHARS;
    return text
        .split('\n')
        .map((line) => wrapLine(line, width))
        .join('\n');
}
