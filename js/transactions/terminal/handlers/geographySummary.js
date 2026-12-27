import { displayWidth, wrapLine } from '../textWrap.js';
import { logger } from '../../../utils/logger.js';
/**
 * Fetch and display geographic allocation summary with continent/region breakdown
 * @returns {Promise<string>} Formatted geography summary text
 */
export async function getGeographySummaryText() {
    try {
        const response = await fetch('/data/output/figures/geography_summary.txt');
        if (!response.ok) {
            throw new Error(`Failed to fetch geography summary: ${response.status}`);
        }
        return await response.text();
    } catch (error) {
        logger.warn('Geography summary processing failed:', error);
        return 'Error: Unable to load geography summary. Run data generation first.';
    }
}

// Use one bar scale across continents, regions and countries. Keep the printed
// percentages even if a very small pane has no room for bars.
export function fitGeography(text, width) {
    const lines = text.split('\n');
    const rows = lines.map((line) => /^\s*(.+?)\s+([\d.]+%)\s*(█*)$/.exec(line));
    const labels = rows.filter(Boolean).map((row) => displayWidth(row[1]));
    const labelWidth = Math.max(...labels);
    const barWidth = Math.max(0, width - labelWidth - 9);
    const longest = Math.max(...rows.filter(Boolean).map((row) => row[3].length));
    if (lines.every((line) => displayWidth(line) <= width)) {
        return text;
    }
    return lines
        .map((line, i) => {
            const row = rows[i];
            if (!row) {
                return /^(?:-+|=+)$/.test(line) ? line.slice(0, width) : wrapLine(line, width);
            }
            const [, label, percent, bar] = row;
            if (labelWidth + 8 > width) {
                return wrapLine(label + ' ' + percent, width);
            }
            const count = Math.round(bar.length * Math.min(1, barWidth / (longest || 1)));
            return (
                label +
                ' '.repeat(labelWidth - displayWidth(label)) +
                percent.padStart(8) +
                ' ' +
                '█'.repeat(count)
            ).trimEnd();
        })
        .join('\n');
}
