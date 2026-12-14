import fs from 'node:fs';
import path from 'node:path';
import {
    BENCHMARK_GRADIENTS,
    CHART_PADDING_DESKTOP,
    CHART_PADDING_MOBILE,
    getChartPadding,
} from '../../../js/transactions/chart/config.js';

describe('Chart Configuration Color Consistency', () => {
    test('major benchmarks should use consistent color schemes', () => {
        const gspc = BENCHMARK_GRADIENTS['^GSPC'];
        const ixic = BENCHMARK_GRADIENTS['^IXIC'];
        const dji = BENCHMARK_GRADIENTS['^DJI'];

        // Core benchmarks should exist
        expect(gspc).toBeDefined();
        expect(ixic).toBeDefined();
        expect(dji).toBeDefined();

        // GSPC and IXIC should match for consistency as requested
        expect(ixic).toEqual(gspc);

        // DJI should at least be in a similar blue family based on the first stop
        // (Checking first character '#' and general blue-ish start)
        expect(dji[0].startsWith('#1')).toBe(true);
        expect(dji[1].endsWith('fc')).toBe(true);
    });

    test('all benchmarks should have two-stop gradients', () => {
        Object.keys(BENCHMARK_GRADIENTS).forEach((key) => {
            const gradient = BENCHMARK_GRADIENTS[key];
            expect(Array.isArray(gradient)).toBe(true);
            expect(gradient.length).toBe(2);
            expect(typeof gradient[0]).toBe('string');
            expect(typeof gradient[1]).toBe('string');
            expect(gradient[0].startsWith('#')).toBe(true);
            expect(gradient[1].startsWith('#')).toBe(true);
        });
    });
});

describe('Shared Chart Padding Contract', () => {
    test('exports frozen mobile and desktop paddings via getChartPadding', () => {
        expect(Object.isFrozen(CHART_PADDING_MOBILE)).toBe(true);
        expect(Object.isFrozen(CHART_PADDING_DESKTOP)).toBe(true);
        expect(getChartPadding(true)).toBe(CHART_PADDING_MOBILE);
        expect(getChartPadding(false)).toBe(CHART_PADDING_DESKTOP);
    });

    test('all chart renderers and decisionChart import getChartPadding instead of hardcoding paddings', () => {
        const repoRoot = process.cwd();
        const renderersDir = path.join(repoRoot, 'js/transactions/chart/renderers');
        const rendererFiles = fs
            .readdirSync(renderersDir)
            .filter((f) => f.endsWith('.js') && f !== 'contributionComponents.js')
            .map((f) => path.join(renderersDir, f));
        const targets = [
            ...rendererFiles,
            path.join(repoRoot, 'js/pages/analysis/decisionChart.js'),
        ];

        targets.forEach((filePath) => {
            const source = fs.readFileSync(filePath, 'utf8');
            expect(source).toContain('getChartPadding');
            expect(source).not.toMatch(/const\s+padding\s*=\s*isMobile\s*\?/);
        });
    });
});
