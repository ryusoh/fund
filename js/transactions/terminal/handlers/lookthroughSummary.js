import { renderAsciiTable } from '../stats/formatting.js';
import { logger } from '../../../utils/logger.js';

const HOLDINGS_DETAILS_URL = '../data/holdings_details.json';
const ANALYSIS_INDEX_URL = '../data/analysis/index.json';

function finiteOrNull(value) {
    if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) {
        return null;
    }
    const num = Number(value);
    return value !== null && value !== undefined && Number.isFinite(num) ? num : null;
}

function fmtUsd(value) {
    if (value === null || !Number.isFinite(value)) {
        return 'n/a';
    }
    const sign = value < 0 ? '-' : '';
    const abs = Math.abs(value);
    if (abs >= 1e6) {
        return `${sign}$${(abs / 1e6).toFixed(2)}M`;
    }
    if (abs >= 1e3) {
        return `${sign}$${(abs / 1e3).toFixed(1)}K`;
    }
    return `${sign}$${abs.toFixed(0)}`;
}

function fmtOwnPct(fraction) {
    if (fraction === null || !Number.isFinite(fraction)) {
        return 'n/a';
    }
    const bps = fraction * 10000;
    if (bps < 0.01) {
        return '<0.01bp';
    }
    return `${bps.toFixed(2)}bp`;
}

const flows = ['revenue', 'operatingIncome', 'netIncome', 'operatingCashFlow', 'freeCashFlow'];

function reportedResults(symbol, shares, market, info) {
    const report = market.lookthrough;
    const category = String(info.assetType ?? market.quoteType ?? '').toUpperCase();
    const excluded = symbol === 'VT' || ['ETF', 'PRE-IPO', 'PRE_IPO'].includes(category);
    const eligible =
        !excluded &&
        market.currency === 'USD' &&
        report?.currency === 'USD' &&
        Number.isFinite(report.dilutedShares) &&
        report.dilutedShares >= shares;
    const fraction = eligible ? shares / report.dilutedShares : null;
    const results = flows.map((key) => {
        const value = report?.[key];
        return [key, fraction !== null && Number.isFinite(value) ? fraction * value : null];
    });
    return {
        fraction,
        periodEnd: eligible ? report.periodEnd : null,
        ...Object.fromEntries(results),
    };
}

function reportedTable(rows) {
    const total = (key) => {
        const covered = rows.filter((row) => row.reported[key] !== null);
        return covered.length
            ? fmtUsd(covered.reduce((sum, row) => sum + row.reported[key], 0))
            : 'n/a';
    };
    const coverage = (key) => rows.filter((row) => row.reported[key] !== null).length;
    const body = rows
        .filter((row) => row.reported.fraction !== null)
        .map((row) => [
            row.symbol,
            row.reported.periodEnd,
            fmtOwnPct(row.reported.fraction),
            ...flows.map((key) => fmtUsd(row.reported[key])),
        ]);
    const missing = rows.filter((row) => row.reported.fraction === null).map((row) => row.symbol);
    const lines = [];
    if (body.length) {
        body.push(['TOTAL', '-', '-', ...flows.map(total)]);
        body.push(['COVERED', '-', '-', ...flows.map((key) => `${coverage(key)}/${rows.length}`)]);
        lines.push(
            renderAsciiTable({
                title: 'REPORTED LTM · USD · HELD SHARES / REPORTED DILUTED SHARES',
                headers: [
                    'Ticker',
                    'Period end',
                    'Own (bp)',
                    'Revenue',
                    'Op profit',
                    'Net income',
                    'OCF',
                    'FCF',
                ],
                rows: body,
                alignments: ['left', 'left', ...Array(6).fill('right')],
                compact: true,
            })
        );
    } else {
        lines.push('Reported LTM (USD) unavailable for all holdings.');
    }
    lines.push(
        'Reported totals exclude ETFs and pre-IPO holdings. Coverage counts holdings per metric.'
    );
    if (missing.length) {
        lines.push(`No eligible XBRL report: ${missing.join(', ')}`);
    }
    return lines;
}

function usdInputs(config) {
    const market = config?.market || {};
    if (market.currency && market.currency !== 'USD') {
        return { market: {}, overrides: {} };
    }
    return { market, overrides: config?.model?.preferences?.overrides || {} };
}

function buildHoldingLookthroughRow(rawSym, info, tickerConfigs) {
    const symbol = String(rawSym).toUpperCase();
    const shares = finiteOrNull(info?.shares);
    if (shares === null || shares <= 0) {
        return null;
    }
    const { market, overrides } = usdInputs(tickerConfigs?.[symbol]);

    const price = finiteOrNull(market.price);
    const marketCap = finiteOrNull(market.marketCap);
    const mv = price !== null && price > 0 ? shares * price : null;
    const ownershipFrac =
        mv !== null && marketCap !== null && marketCap > 0 ? mv / marketCap : null;

    const effEps = finiteOrNull(overrides.eps) ?? finiteOrNull(market.eps);
    const fwdEps = finiteOrNull(market.forwardEps);
    const ebitdaTotal = finiteOrNull(market.ebitda);
    const fcfPerShare = finiteOrNull(market.fcfPerShare);

    return {
        symbol,
        shares,
        mv,
        ownershipFrac,
        reported: reportedResults(symbol, shares, market, info),
        ltmEarnings: effEps !== null ? shares * effEps : null,
        fwdEarnings: fwdEps !== null ? shares * fwdEps : null,
        ebitda: ownershipFrac !== null && ebitdaTotal !== null ? ownershipFrac * ebitdaTotal : null,
        fcf: fcfPerShare !== null ? shares * fcfPerShare : null,
    };
}

export function buildLookthroughRows(holdingsDetails, tickerConfigs) {
    if (!holdingsDetails || typeof holdingsDetails !== 'object') {
        return [];
    }
    const rows = Object.entries(holdingsDetails)
        .map(([rawSym, info]) => buildHoldingLookthroughRow(rawSym, info, tickerConfigs))
        .filter(Boolean);
    rows.sort((a, b) => (b.mv ?? -1) - (a.mv ?? -1));
    return rows;
}

export function formatLookthroughSummaryText(holdingsDetails, tickerConfigs) {
    const rows = buildLookthroughRows(holdingsDetails, tickerConfigs);
    if (rows.length === 0) {
        return 'No active holdings found for look-through analysis.';
    }

    let totalMv = 0;
    const totals = { ltmEarnings: 0, fwdEarnings: 0, ebitda: 0, fcf: 0 };
    const coveredMv = { ...totals };
    const coveredAmounts = { ...totals };
    const missingByMetric = { ltmEarnings: [], fwdEarnings: [], ebitda: [], fcf: [] };

    for (const r of rows) {
        if (r.mv !== null) {
            totalMv += r.mv;
        }
        for (const key of ['ltmEarnings', 'fwdEarnings', 'ebitda', 'fcf']) {
            if (r[key] !== null) {
                totals[key] += r[key];
                if (r.mv !== null) {
                    coveredMv[key] += r.mv;
                    coveredAmounts[key] += r[key];
                }
            } else {
                missingByMetric[key].push(r.symbol);
            }
        }
    }

    const tableRows = rows.map((r) => [
        r.symbol,
        fmtUsd(r.mv),
        fmtOwnPct(r.ownershipFrac),
        fmtUsd(r.ltmEarnings),
        fmtUsd(r.fwdEarnings),
        fmtUsd(r.ebitda),
        fmtUsd(r.fcf),
    ]);

    const covPct = (key) =>
        totalMv > 0 ? `${((coveredMv[key] / totalMv) * 100).toFixed(0)}%` : '0%';
    tableRows.push([
        'TOTAL',
        fmtUsd(totalMv || null),
        '-',
        fmtUsd(rows.some((r) => r.ltmEarnings !== null) ? totals.ltmEarnings : null),
        fmtUsd(rows.some((r) => r.fwdEarnings !== null) ? totals.fwdEarnings : null),
        fmtUsd(rows.some((r) => r.ebitda !== null) ? totals.ebitda : null),
        fmtUsd(rows.some((r) => r.fcf !== null) ? totals.fcf : null),
    ]);

    const table = renderAsciiTable({
        title: 'LOOK-THROUGH HOLDING COMPANY (USD) · MARKET AND MODEL ESTIMATES',
        headers: ['Ticker', 'MV', 'Own (bp)', 'LTM Earn', 'Fwd Earn', 'EBITDA', 'FCF'],
        rows: tableRows,
        alignments: ['left', 'right', 'right', 'right', 'right', 'right', 'right'],
    });

    const earnYield =
        coveredMv.ltmEarnings > 0
            ? `${((coveredAmounts.ltmEarnings / coveredMv.ltmEarnings) * 100).toFixed(2)}%`
            : 'n/a';
    const fcfYield =
        coveredMv.fcf > 0 ? `${((coveredAmounts.fcf / coveredMv.fcf) * 100).toFixed(2)}%` : 'n/a';

    const lines = [
        table,
        `Coverage: LTM Earn ${covPct('ltmEarnings')} | Fwd Earn ${covPct('fwdEarnings')} | EBITDA ${covPct('ebitda')} | FCF ${covPct('fcf')}`,
        `Look-Through Yields (on covered MV): Earnings ${earnYield} | FCF ${fcfYield}`,
    ];
    if (missingByMetric.fcf.length > 0) {
        lines.push(`Missing FCF: ${missingByMetric.fcf.join(', ')}`);
    }
    if (missingByMetric.ebitda.length > 0) {
        lines.push(`Missing EBITDA: ${missingByMetric.ebitda.join(', ')}`);
    }
    lines.push('', ...reportedTable(rows));
    return `\n${lines.join('\n')}\n`;
}

export async function getLookthroughSummaryText() {
    try {
        const [holdingsResp, indexResp] = await Promise.all([
            fetch(HOLDINGS_DETAILS_URL),
            fetch(ANALYSIS_INDEX_URL),
        ]);
        if (!holdingsResp.ok) {
            throw new Error(`Failed to fetch holdings details: ${holdingsResp.status}`);
        }
        const holdingsDetails = await holdingsResp.json();
        const indexPayload = indexResp.ok ? await indexResp.json() : { tickers: [] };
        const pathBySymbol = new Map(
            (indexPayload.tickers || []).map((t) => [String(t.symbol).toUpperCase(), t.path])
        );

        const symbols = Object.keys(holdingsDetails || {}).map((s) => s.toUpperCase());
        const tickerConfigs = {};
        await Promise.all(
            symbols.map(async (sym) => {
                const path = pathBySymbol.get(sym) || `../data/analysis/${sym}.json`;
                try {
                    const resp = await fetch(path);
                    if (resp.ok) {
                        tickerConfigs[sym] = await resp.json();
                    }
                } catch {
                    // Individual ticker config missing; covered as n/a
                }
            })
        );

        return formatLookthroughSummaryText(holdingsDetails, tickerConfigs);
    } catch (error) {
        logger.warn('Look-through stats processing failed:', error);
        return 'Error: Unable to load look-through holding-company data.';
    }
}
