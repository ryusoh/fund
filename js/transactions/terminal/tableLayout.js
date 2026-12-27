import { renderFittedGrid } from './stats/formatting.js';
import { displayWidth, wrapLine, wrapWordsOptimal } from './textWrap.js';

function wrap(text, width) {
    return wrapWordsOptimal(text.split(/\s+/), width, width).join('\n');
}

// Keep each label with its value when several fields share a line.
function stacked(headers, rows, width) {
    const rule = '-'.repeat(width);
    const lines = [rule];
    if (!rows.length) {
        return wrap(headers.join(' '), width);
    }
    for (const row of rows) {
        let line = '';
        row.forEach((cell, i) => {
            const field = [headers[i], cell].filter(Boolean).join(' ');
            if (line && displayWidth(line) + 3 + displayWidth(field) > width) {
                lines.push(line);
                line = '';
            }
            if (displayWidth(field) > width) {
                lines.push(wrap(field, width));
            } else {
                line = line ? line + '   ' + field : field;
            }
        });
        if (line) {
            lines.push(line);
        }
        lines.push(rule);
    }
    return lines.join('\n');
}

// Fold the headings and every data row at the same column. The first column
// identifies the record and stays blank on its continuation line.
function foldRow(cells) {
    const mid = Math.ceil((cells.length + 1) / 2);
    const second = ['', ...cells.slice(mid)];
    if (second.length < mid) {
        second.push('');
    }
    return [cells.slice(0, mid), second];
}

export function fitColumns(headers, rows, width) {
    return (
        renderFittedGrid([headers], rows, width) ||
        (headers.length > 2 && renderFittedGrid(foldRow(headers), rows.flatMap(foldRow), width)) ||
        stacked(headers, rows, width)
    );
}

function cells(line) {
    return line
        .slice(1, -1)
        .split('|')
        .map((cell) => cell.trim());
}

// Both generated reports and legacy .txt snapshots use the same ASCII
// borders. A snapshot may include title and key/value rows before the header.
function fitBox(lines, width) {
    if (lines.every((line) => displayWidth(line) <= width)) {
        return lines.join('\n');
    }
    const divider = lines.findIndex((line) => line.startsWith('+='));
    const prefix = lines
        .slice(0, divider < 0 ? lines.length : divider - 1)
        .filter((line) => line.startsWith('|'))
        .map((line) => {
            const [label, ...rest] = cells(line);
            const value = rest.join(' | ');
            if (!value) {
                return wrap(label, width);
            }
            const gap = width - displayWidth(label) - displayWidth(value);
            return gap > 0
                ? label + ' '.repeat(gap) + value
                : wrap(label, width) +
                      '\n' +
                      (displayWidth(value) + 2 <= width ? '  ' + value : wrap(value, width));
        });
    if (divider > 0) {
        const headers = cells(lines[divider - 1]);
        const rows = lines
            .slice(divider + 1)
            .filter((line) => line.startsWith('|'))
            .map(cells);
        if (rows.some((row) => row.length !== headers.length)) {
            return lines.map((line) => wrap(line, width)).join('\n');
        }
        prefix.push(fitColumns(headers, rows, width));
    }
    return prefix.join('\n');
}

export function fitReport(text, width) {
    const lines = text.split('\n');
    const result = [];
    for (let i = 0; i < lines.length; i++) {
        const line = lines[i];
        if (/^\+[-+]+\+$/.test(line)) {
            const start = i;
            while (/^(?:\|.*\||\+[-+=]+\+)$/.test(lines[i + 1])) {
                i++;
                if (lines[i].startsWith('+-') && lines[i + 1]?.startsWith('+-')) {
                    break;
                }
            }
            result.push(fitBox(lines.slice(start, i + 1), width));
        } else {
            result.push(wrapLine(line, width));
        }
    }
    return result.join('\n');
}
