import assert from 'node:assert/strict';
import { test } from 'node:test';
import { chromium } from 'playwright';
import { startDevServer } from '../../scripts/browser/browser_runtime.mjs';

test('a cached close from the previous basket cannot stand in for the new basket', async (t) => {
    const { server, base } = await startDevServer(process.cwd());
    t.after(() => server.kill());
    const browser = await chromium.launch();
    t.after(() => browser.close());
    const context = await browser.newContext({ timezoneId: 'Asia/Shanghai' });
    // A secure loopback origin that exercises the same worker branches as the live site.
    const origin = base.replace('127.0.0.1', 'audit.localhost');
    const holding = { shares: '1', average_price: '100' };
    let phase = 'initial';
    let dropped = 0;
    await context.route('**/*', (route) => {
        const url = new URL(route.request().url());
        if (url.hostname === 'api.lyeutsaon.com' && url.pathname === '/prices') {
            return route.fulfill({
                json: { AAA: 110, BBB: 80 },
                headers: { 'Access-Control-Allow-Origin': '*' },
            });
        }
        if (url.origin !== origin) return route.abort();
        if (url.pathname === '/data/holdings_details.json') {
            return route.fulfill({
                json: phase === 'initial' ? { AAA: holding } : { AAA: holding, BBB: holding },
            });
        }
        if (url.pathname === '/data/fund_data.json') {
            if (phase === 'outage') {
                dropped++;
                return route.abort();
            }
            return route.fulfill({
                json: phase === 'initial' ? { AAA: 100 } : { AAA: 100, BBB: 100 },
            });
        }
        return route.continue();
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (err) => errors.push(err.message));
    await page.clock.setFixedTime(new Date('2026-01-05T16:30:00Z'));
    await page.goto(origin + '/position/');
    await page.waitForFunction(
        () => navigator.serviceWorker.controller && document.querySelector('.day-pnl-amount')
    );
    await page.keyboard.press('ArrowDown');
    const footer = page.locator('#table-footer-summary');
    await footer.waitFor({ state: 'visible' });
    await page.evaluate(() => fetch('/data/fund_data.json').then((r) => r.json()));
    await page.waitForFunction(async () => Boolean(await caches.match('/data/fund_data.json')));
    async function refresh() {
        await page.evaluate(async () => {
            const { loadAndDisplayPortfolioData } = await import('/js/services/dataService.js');
            await loadAndDisplayPortfolioData('USD', { USD: 1 }, { USD: '$' });
        });
        assert.equal(
            await footer.locator('#total-portfolio-value-in-table').textContent(),
            '$190.00'
        );
    }
    phase = 'outage';
    await refresh();
    assert.ok(dropped);
    assert.equal(await page.locator('td.price .day-change-stack').count(), 1);
    assert.equal(await footer.locator('.day-pnl-stack').count(), 0);
    phase = 'recovered';
    await refresh();
    assert.equal(await footer.locator('.day-pnl-percent').textContent(), '-5.00%');
    assert.equal(await footer.locator('.day-pnl-amount').textContent(), '-$10.00');
    assert.deepEqual(errors, []);
});
