/** Offline prerequisites for the chart gates on a newly provisioned checkout. */
import { readFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';

export async function browserProblems(load = () => import('playwright'), read = readFile) {
    const problems = [];
    try {
        const { chromium } = await load();
        try {
            const browser = await chromium.launch({ timeout: 15000 });
            await browser.close();
        } catch {
            problems.push(
                'Chromium cannot launch. Run make ensure-playwright and check host libraries.'
            );
        }
    } catch {
        problems.push('Cannot import Playwright. Run npm ci.');
    }
    for (const chart of ['composition', 'sectors', 'marketcap']) {
        const file = `data/output/figures/${chart}.json`;
        try {
            const { dates, series } = JSON.parse(await read(file, 'utf8'));
            if (
                Array.isArray(dates) &&
                dates.length &&
                series &&
                typeof series === 'object' &&
                !Array.isArray(series) &&
                Object.keys(series).length &&
                Object.values(series).every(
                    (points) => Array.isArray(points) && points.length === dates.length
                )
            )
                continue;
        } catch {
            // Report a missing, unreadable or truncated fixture with the same recovery command.
        }
        problems.push(`Missing or invalid ${file}. Run make chart-data-fixtures.`);
    }
    return problems;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
    const problems = await browserProblems();
    if (problems.length) {
        console.error(problems.join('\n'));
        process.exitCode = 1;
    } else {
        console.log('Playwright launched Chromium and found all three chart fixtures.');
    }
}
