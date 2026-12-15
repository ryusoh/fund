import { renderAsciiTable } from '../stats/formatting.js';
import { logger } from '../../../utils/logger.js';

const HOLDINGS_DETAILS_URL = '../data/holdings_details.json';
const ANALYSIS_INDEX_URL = '../data/analysis/index.json';

function finiteOrNull(value) {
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

function buildHoldingLookthroughRow(rawSym, info, tickerConfigs) {
    const symbol = String(rawSym).toUpperCase();
    const shares = finiteOrNull(info?.shares);
    if (shares === null || shares <= 0) {
        return null;
    }
    const cfg = tickerConfigs?.[symbol] || {};
    const market = cfg.market || {};
    const overrides = cfg.model?.preferences?.overrides || {};

    const price = finiteOrNull(market.price);
    const marketCap = finiteOrNull(market.marketCap);
    const mv = price !== null ? shares * price : null;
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
    const coveredMv = { ltmEarnings: 0, fwdEarnings: 0, ebitda: 0, fcf: 0 };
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
        fmtUsd(totalMv),
        '-',
        fmtUsd(totals.ltmEarnings),
        fmtUsd(totals.fwdEarnings),
        fmtUsd(totals.ebitda),
        fmtUsd(totals.fcf),
    ]);

    const table = renderAsciiTable({
        title: 'LOOK-THROUGH HOLDING COMPANY (USD)',
        headers: ['Ticker', 'MV', 'Own (bp)', 'LTM Earn', 'Fwd Earn', 'EBITDA', 'FCF'],
        rows: tableRows,
        alignments: ['left', 'right', 'right', 'right', 'right', 'right', 'right'],
    });

    const earnYield =
        coveredMv.ltmEarnings > 0
            ? `${((totals.ltmEarnings / coveredMv.ltmEarnings) * 100).toFixed(2)}%`
            : 'n/a';
    const fcfYield =
        coveredMv.fcf > 0 ? `${((totals.fcf / coveredMv.fcf) * 100).toFixed(2)}%` : 'n/a';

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
