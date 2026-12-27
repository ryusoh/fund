import { fitReport, fitColumns } from '../../../../js/transactions/terminal/tableLayout.js';
import { renderAsciiTable } from '../../../../js/transactions/terminal/stats/formatting.js';
import { displayWidth } from '../../../../js/transactions/terminal/textWrap.js';
import { fitGeography } from '../../../../js/transactions/terminal/handlers/geographySummary.js';
import { formatPublicScreenerText } from '../../../../js/transactions/terminal/handlers/screenerSummary.js';

function expectFits(report, width) {
    expect(Math.max(...report.split('\n').map(displayWidth))).toBeLessThanOrEqual(width);
}

describe('terminal report layout', () => {
    const headers = ['Ticker', 'Price', '52W Range', '50D Avg', 'Beta'];
    const rows = [
        ['ABC', '$145.00', '$72.33 – $168.30', '$135.40', '1.15'],
        ['東京', '$300.00', '$120.00 – $350.00', '$299.98', '–'],
    ];
    const report = renderAsciiTable({ title: 'TECHNICAL SNAPSHOT', headers, rows });

    it('keeps a fitting table intact and uses the same break for every heading and record', () => {
        expect(fitReport(report, 100)).toBe(report);
        const folded = fitReport(report, 43);
        expectFits(folded, 43);
        const lines = folded.split('\n').filter((line) => line.startsWith('|'));
        expect(lines).toHaveLength(6);
        expect(new Set(lines.map(displayWidth)).size).toBe(1);
        expect(lines[0]).toMatch(/Ticker.*Price.*52W Range/);
        expect(lines[1]).toMatch(/50D Avg.*Beta/);
        expect(lines[2]).toMatch(/ABC.*\$145.00.*\$72.33 – \$168.30/);
        expect(lines[3]).toMatch(/\$135.40.*1.15/);
        expect(lines[4]).toContain('東京');
    });

    it('keeps headings, long values, totals, and notes across multiple tables', () => {
        const summary = renderAsciiTable({
            title: 'PORTFOLIO SUMMARY',
            rows: [
                ['Date', '2026-01-01'],
                ['Weighted Median Age (Open)', '123 days (4.1 mos)'],
            ],
        });
        const source =
            summary +
            '\n' +
            report +
            '\n\n' +
            renderAsciiTable({
                title: 'LONG TITLE FOR THE SECOND TABLE',
                headers: ['Ticker', 'Market value', 'Coverage', 'Reported'],
                rows: [['TOTAL', '$345,678.90', '4/5', 'n/a']],
            }) +
            '\nReported totals exclude ETFs and pre-IPO holdings.';
        for (const width of [26, 32, 38, 48, 55, 60, 70]) {
            const fitted = fitReport(source, width);
            expectFits(fitted, width);
            for (const text of [
                '2026-01-01',
                '123 days (4.1 mos)',
                'ABC',
                '$168.30',
                '東京',
                'TOTAL',
                '$345,678.90',
                '4/5',
                'n/a',
                'exclude ETFs',
            ]) {
                expect(fitted.replace(/\s+/g, ' ')).toContain(text);
            }
        }
        expect(fitReport(report, 26)).toContain('52W Range $72.33 – $168.30');
    });

    it('handles empty screens, long flags and separator characters without dropping text', () => {
        const payload = {
            candidates: [
                {
                    symbol: 'XYZ',
                    screenBucket: 'REJECT',
                    trackingStatus: 'NEW',
                    disqualifiers: ['NEG_OCF', 'NO_DATA', 'LOW_SCORE', 'REVIEW_REQUIRED'],
                },
            ],
        };
        const screen = fitReport(formatPublicScreenerText(payload, 'all'), 38);
        expectFits(screen, 38);
        expect(screen).toContain('SYM XYZ');
        expect(screen.replace(/\n/g, '')).toContain('NEG_OCF,NO_DATA,LOW_SCORE,REVIEW_REQUIRED');
        expect(fitReport(formatPublicScreenerText(payload, 'fat'), 38)).toContain(
            '(no FAT candidates)'
        );
        const unusual = renderAsciiTable({
            headers: ['Security', 'Value'],
            rows: [['A|B', '$123.45']],
        });
        const text = fitReport(unusual, 14);
        expectFits(text, 14);
        expect(text).toContain('A|B');
        expect(text).toContain('$123.45');
        expectFits(fitColumns(headers, [], 12), 12);
    });

    it('rescales geography bars together, preserving ranks, names and exact shares', () => {
        const geo = [
            '='.repeat(70),
            'ALL COUNTRIES (Ranked)',
            '-'.repeat(70),
            '  1. United States           60.00%  ' + '█'.repeat(20),
            '  2. Canada                  30.00%  ' + '█'.repeat(10),
        ].join('\n');
        expect(fitGeography(geo, 80)).toBe(geo);
        const fit = fitGeography(geo, 37);
        expectFits(fit, 37);
        expect(fit).toMatch(/1\. United States +60.00% █{12}\n/);
        expect(fit).toMatch(/2\. Canada +30.00% █{6}$/);
        const tiny = fitGeography(geo, 19);
        expectFits(tiny, 19);
        expect(tiny).toContain('60.00%');
        expect(tiny).not.toContain('█');
    });
});
