import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { chromium } from 'playwright';
import { startDevServer } from '../../scripts/browser/browser_runtime.mjs';

test('the calendar and terminal link the same local return across external funding', async (t) => {
    const python = existsSync('venv/bin/python') ? 'venv/bin/python' : 'python3';
    const payload = JSON.parse(
        execFileSync(
            python,
            [
                '-c',
                `
import json
import pandas as pd
from scripts.pnl.update_daily_pnl import daily_report, attach_local_wealth
from scripts.portfolio.equity_ledger import equity_ledger
from scripts.twrr.step02_apply_splits import apply_split_adjustments
from scripts.twrr.step05_cashflows import compute_flow_legs
from scripts.twrr.step06_compute_twrr import compute_twrr

# A second buy on Monday, then a split and a cash distribution on Tuesday.
days = pd.date_range('2026-01-02', periods=5)
buys = pd.DataFrame(dict(trade_date=days[[0, 3]], order_type='Buy', security='VT',
                         quantity=1., executed_price=100., trade_value=100.))
splits = pd.DataFrame(dict(security=['VT'], split_date=[days[4]], split_factor=[2.]))
adjusted = apply_split_adjustments(buys, splits)
shares = adjusted.set_index('trade_date').adjusted_quantity.reindex(days, fill_value=0).cumsum()
quotes = pd.DataFrame({'VT': [49.5, 150., None, 49.5, 49.5]}, index=days)
dividends = pd.DataFrame({'VT': [0., 0., 0., 0., 0.5]}, index=days)
prices, income = equity_ledger(shares.to_frame('VT'), quotes, dividends)
marks = pd.DataFrame(dict(market_value=prices.VT * shares, income=income.VT))
flows = compute_flow_legs(buys).reindex(days, fill_value=0.)
rates = pd.DataFrame(dict(USD=1., CNY=[7.,7.,7.,8.,8.], JPY=150., KRW=1300.), index=days)
wealth = compute_twrr(marks.market_value, income=marks.income, **dict(flows.items()))
report = daily_report(marks, flows, rates, wealth)
series = [dict(date=str(d.date()), value=v) for d, v in wealth.items()]
attach_local_wealth(series, report, rates)
print(json.dumps(dict(series=series, csv=report.to_csv(date_format='%Y-%m-%d'),
                      values=marks.market_value.tolist(), income=marks.income.tolist())))
`,
            ],
            { encoding: 'utf8' }
        )
    );
    assert.deepEqual(payload.values, [100, 100, 100, 200, 198]);
    assert.deepEqual(payload.income, [0, 0, 0, 0, 2]);
    assert.deepEqual(
        payload.series.map((point) => point.value),
        [1, 1, 1, 1, 1]
    );
    const { server, base } = await startDevServer(process.cwd());
    t.after(() => server.kill());
    const browser = await chromium.launch();
    t.after(() => browser.close());
    const page = await browser.newPage({ serviceWorkers: 'block' });
    await page.clock.setFixedTime(new Date('2026-01-06T22:00:00Z'));
    await page.route('**/*', (route) => {
        const url = new URL(route.request().url());
        if (url.origin !== base) return route.abort();
        if (url.pathname === '/ledger.csv')
            return route.fulfill({ contentType: 'text/csv', body: payload.csv });
        return route.continue();
    });
    await page.goto(base + '/calendar/', { waitUntil: 'domcontentloaded' });
    const result = await page.evaluate(async ({ series, values }) => {
        const { getCalendarData } = await import('/js/services/dataService.js');
        const { transactionState: state } = await import('/js/transactions/state.js');
        const { _parsePerformancePayload } = await import('/js/transactions/dataLoader.js');
        const { getPerformanceSnapshotLine } =
            await import('/js/transactions/terminal/snapshots.js');
        const { byDate } = await getCalendarData({ closedLedger: true, historical: '/ledger.csv' });
        state.activeChart = 'performance';
        state.selectedCurrency = 'CNY';
        state.performanceSeries = _parsePerformancePayload({ '^LZ': series });
        const { performancePoints } = await import('/js/transactions/performanceCurrency.js');
        const { computeMetrics, evaluateTickerDecision } =
            await import('/js/pages/analysis/decision.js');
        const cfg = {
            market: { price: values[0], eps: 4, marketDataUpdatedAt: series[0].date },
            risk: { volatility: 0 },
            model: { preferences: { horizon: 1 } },
            scenarios: [
                { prob: 1, growth: { epsCagr: 0 }, valuation: { exitPe: 20 }, multiple: 1.5 },
            ],
        };
        const decision = evaluateTickerDecision(cfg, computeMetrics(cfg), {
            nowMs: Date.now(),
            currentWeight: 1,
        });
        return {
            label: decision.verdictDisplay,
            target: decision.targetWeight,
            chart: performancePoints(state.performanceSeries['^LZ'], 'USD', 'CNY').map(
                (p) => p.value
            ),
            calendar: byDate.get('2026-01-05').valueCNY,
            exDate: byDate.get('2026-01-06').valueCNY,
            terminal: getPerformanceSnapshotLine(),
        };
    }, payload);
    assert.equal(result.label, 'HOLD · DATA');
    assert.equal(result.target, null);
    assert.equal(result.exDate, 0);
    assert.deepEqual(result.chart, [1, 1, 1, 16 / 15, 16 / 15]);
    assert.ok(Math.abs(result.calendar - 100 / 1500) < 1e-12);
    assert.match(result.terminal, /\^LZ \+6\.67%/);
});

test('warm weekend quotes cross a Sunday reopen and recover without recycling the close', async (t) => {
    const { default: worker } = await import('../../worker/src/index.js');
    const { server, base } = await startDevServer(process.cwd());
    t.after(() => server.kill());
    const browser = await chromium.launch();
    t.after(() => browser.close());
    const page = await browser.newPage({ serviceWorkers: 'block', timezoneId: 'Asia/Shanghai' });
    const origin = base.replace('127.0.0.1', 'audit.localhost');
    const now = Date.parse('2026-01-04T20:59:50-05:00');
    t.mock.timers.enable({ apis: ['Date'], now });
    await page.clock.setFixedTime(new Date(now));
    const kv = new Map();
    const env = {
        PRICE_CACHE: {
            async get(k) {
                const e = kv.get(k);
                return e && e.until > Date.now() ? JSON.parse(e.value) : null;
            },
            async put(k, value, opts) {
                kv.set(k, { value, until: Date.now() + 1000 * opts.expirationTtl });
            },
        },
    };
    let failed = false;
    const feed = [];
    t.mock.method(globalThis, 'fetch', async (url) => {
        if (failed) return new Response(null, { status: 503 });
        const night = String(url).includes('feed=overnight');
        feed.push(night ? 'overnight' : 'default');
        return Response.json({
            snapshots: {
                VT: {
                    latestTrade: {
                        p: night ? 115 : 100,
                        t: new Date(Date.now() - 30000).toISOString(),
                    },
                },
            },
        });
    });
    const statuses = [];
    await page.route('**/*', async (route) => {
        const url = new URL(route.request().url());
        if (url.hostname === 'api.lyeutsaon.com' && url.pathname === '/prices') {
            const pending = [];
            const answer = await worker.fetch(
                new Request(url, { headers: { Origin: 'https://fund.lyeutsaon.com' } }),
                env,
                { waitUntil: (p) => pending.push(p) }
            );
            await Promise.all(pending);
            statuses.push(answer.headers.get('X-Cache') || answer.status);
            return route.fulfill({
                status: answer.status,
                headers: { 'Access-Control-Allow-Origin': '*' },
                json: await answer.json(),
            });
        }
        if (url.origin !== origin) return route.abort();
        if (url.pathname === '/data/holdings_details.json')
            return route.fulfill({ json: { VT: { shares: '10', average_price: '100' } } });
        if (url.pathname === '/data/fund_data.json') return route.fulfill({ json: { VT: 100 } });
        return route.continue();
    });
    await page.goto(origin + '/position/');
    const total = page.locator('#total-portfolio-value-in-table');
    await page.waitForFunction(
        () => document.querySelector('#total-portfolio-value-in-table')?.textContent === '$1,000.00'
    );
    const refresh = () =>
        page.evaluate(async () => {
            const svc = await import('/js/services/dataService.js');
            await svc.loadAndDisplayPortfolioData('USD', { USD: 1 }, { USD: '$' });
        });
    await refresh();
    assert.deepEqual(statuses, ['MISS', 'HIT']);
    t.mock.timers.tick(1800000);
    await page.clock.setFixedTime(new Date(Date.now()));
    failed = true;
    await refresh();
    assert.equal(statuses.at(-1), 502);
    failed = false;
    await refresh();
    assert.equal(statuses.at(-1), 'MISS');
    assert.deepEqual(feed, ['default', 'overnight']);
    assert.equal(await total.textContent(), '$1,150.00');
    assert.equal(await page.locator('.day-pnl-percent').first().textContent(), '+15.00%');
});
