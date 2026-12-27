import { renderAsciiTable } from '../stats/formatting.js';
import { logger } from '../../../utils/logger.js';

const SCREENER_PUBLIC_URL = '../data/analysis/screener_public.json';

const BUCKET_FILTERS = {
    all: null,
    fat: 'FAT_PITCH',
    fat_pitch: 'FAT_PITCH',
    watch: 'QUALITY_WATCH',
    quality_watch: 'QUALITY_WATCH',
    pass: 'PASS',
    reject: 'REJECT',
};

function fmtNum(value, decimals) {
    return typeof value === 'number' && Number.isFinite(value) ? value.toFixed(decimals) : 'n/a';
}

function fmtPct(value, signed = false) {
    if (typeof value !== 'number' || !Number.isFinite(value)) {
        return 'n/a';
    }
    const pct = (value * 100).toFixed(1);
    const prefix = signed && value > 0 ? '+' : '';
    return `${prefix}${pct}%`;
}

function formatTickerDetail(candidate, dateStr) {
    const metrics = candidate.metrics || {};
    const flags = (candidate.disqualifiers || []).join(', ') || 'none';
    const lines = [
        `Munger Screen — ${candidate.symbol} (${candidate.name || candidate.symbol}) [${dateStr}]`,
        `  Bucket:     ${candidate.screenBucket}  |  Status: ${candidate.trackingStatus}  |  Source: ${candidate.source}`,
        `  Competence: DD ${candidate.ddTier || 'N/A'}  |  Graph ${fmtNum(candidate.graphScore, 1)}`,
        `  Scores:     Quality ${fmtNum(candidate.qualityScore, 1)}  |  Valuation ${fmtNum(candidate.valuationScore, 1)}  |  Composite ${fmtNum(candidate.compositeScore, 1)}`,
        `  Valuation:  Fwd P/E ${fmtNum(metrics.forwardPE, 1)}  |  EV/EBITDA ${fmtNum(metrics.enterpriseToEbitda, 1)}  |  FCF Yield ${fmtPct(metrics.fcfYield)}  |  52W DD ${fmtPct(metrics.drawdownFrom52wHigh, true)}`,
        `  Quality:    Op Margin ${fmtPct(metrics.operatingMargins)}  |  Rev Growth ${fmtPct(metrics.revenueGrowth, true)}  |  Flags: ${flags}`,
    ];
    return lines.join('\n');
}

function filterCandidates(candidates, rawFilter) {
    const norm = String(rawFilter || '')
        .trim()
        .toLowerCase();
    if (!norm) {
        return candidates.filter(
            (c) => c.screenBucket === 'FAT_PITCH' || c.screenBucket === 'QUALITY_WATCH'
        );
    }
    if (Object.prototype.hasOwnProperty.call(BUCKET_FILTERS, norm)) {
        const target = BUCKET_FILTERS[norm];
        return target ? candidates.filter((c) => c.screenBucket === target) : candidates;
    }
    const sym = norm.toUpperCase();
    return candidates.filter((c) => String(c.symbol || '').toUpperCase() === sym);
}

function formatTableRow(candidate) {
    const metrics = candidate.metrics || {};
    const flags = (candidate.disqualifiers || []).join(',') || '-';
    return [
        candidate.symbol || '',
        candidate.screenBucket || '',
        candidate.trackingStatus || '',
        fmtNum(candidate.qualityScore, 1),
        fmtNum(candidate.valuationScore, 1),
        fmtNum(candidate.compositeScore, 1),
        candidate.ddTier || 'N/A',
        fmtNum(candidate.graphScore, 1),
        fmtNum(metrics.forwardPE, 1),
        fmtPct(metrics.fcfYield),
        fmtPct(metrics.drawdownFrom52wHigh, true),
        flags,
    ];
}

/**
 * Format public weekly Munger screener JSON into compact monospace terminal output.
 * @param {object} payload Parsed screener_public.json payload
 * @param {string} [filterArg=''] Optional filter: '', 'all', 'fat', 'watch', 'pass', 'reject', or ticker
 * @returns {string} Formatted screener output
 */
export function formatPublicScreenerText(payload, filterArg = '') {
    const candidates = Array.isArray(payload?.candidates) ? payload.candidates : [];
    const dateStr =
        typeof payload?.generatedAt === 'string' && payload.generatedAt.length >= 10
            ? payload.generatedAt.slice(0, 10)
            : 'n/a';
    if (candidates.length === 0) {
        return `Munger Public Screener [${dateStr}] — no candidates available.`;
    }

    const norm = String(filterArg || '').trim();
    const normLower = norm.toLowerCase();
    const isSymbolLookup =
        normLower !== '' && !Object.prototype.hasOwnProperty.call(BUCKET_FILTERS, normLower);
    const filtered = filterCandidates(candidates, norm);

    if (isSymbolLookup) {
        if (filtered.length === 0) {
            return `No screener entry found for ${norm.toUpperCase()} (${candidates.length} weekly candidates loaded).`;
        }
        return formatTickerDetail(filtered[0], dateStr);
    }

    const lines = [
        renderAsciiTable({
            compact: true,
            headers: [
                'SYM',
                'BUCKET',
                'STAT',
                'QUAL',
                'VAL',
                'COMP',
                'DD',
                'GRAPH',
                'FWD_PE',
                'FCF_Y',
                'DD_52W',
                'FLAGS',
            ],
            rows: filtered.map(formatTableRow),
            alignments: [
                'left',
                'left',
                'left',
                'right',
                'right',
                'right',
                'left',
                'right',
                'right',
                'right',
                'right',
                'left',
            ],
        }),
    ];

    if (!normLower) {
        const passCount = candidates.filter((c) => c.screenBucket === 'PASS').length;
        const rejectCount = candidates.filter((c) => c.screenBucket === 'REJECT').length;
        lines.push(
            `Hidden: ${passCount} PASS, ${rejectCount} REJECT. Use "stats screen all | fat | watch | <SYM>".`
        );
    } else if (filtered.length === 0) {
        lines.push(`(no ${norm.toUpperCase()} candidates)`);
    }
    return lines.join('\n');
}

/**
 * Fetch and format weekly public screener data for the terminal.
 * @param {string[]} [args=[]] Optional subcommand arguments
 * @returns {Promise<string>} Formatted screener summary text
 */
export async function getScreenerSummaryText(args = []) {
    try {
        const response = await fetch(SCREENER_PUBLIC_URL, { cache: 'no-cache' });
        if (!response.ok) {
            throw new Error(`Failed to fetch screener summary: ${response.status}`);
        }
        const payload = await response.json();
        return formatPublicScreenerText(payload, args[0] || '');
    } catch (error) {
        logger.warn('Public screener summary failed:', error);
        return 'Error: Unable to load screener data. Run make screen-public first.';
    }
}
