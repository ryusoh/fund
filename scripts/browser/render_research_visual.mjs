#!/usr/bin/env node
/**
 * Render an inline HTML/SVG research visual to an IEEE-spec PNG (or vector PDF)
 * via Playwright Chromium and verify dimensions, DPI, and viewport overflow.
 *
 * Usage:
 *   node scripts/browser/render_research_visual.mjs <input.html> <output.png|pdf>
 *     [--width-in 7.16] [--height-in <auto>] [--dpi 300] [--allow-overflow]
 */
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const CSS_DPI = 96;

function parseArgs(argv) {
    const positional = [];
    const opts = { widthIn: null, heightIn: null, dpi: 300, allowOverflow: false };
    for (let i = 0; i < argv.length; i += 1) {
        const arg = argv[i];
        if (arg === '--width-in') opts.widthIn = Number(argv[++i]);
        else if (arg === '--height-in') opts.heightIn = Number(argv[++i]);
        else if (arg === '--dpi') opts.dpi = Number(argv[++i]);
        else if (arg === '--allow-overflow') opts.allowOverflow = true;
        else if (arg.startsWith('--')) throw new Error(`Unknown flag: ${arg}`);
        else positional.push(arg);
    }
    if (positional.length !== 2) {
        throw new Error(
            'Usage: node scripts/browser/render_research_visual.mjs <input.html> <output.png|pdf> [--width-in 7.16] [--height-in <auto>] [--dpi 300]'
        );
    }
    if (!Number.isFinite(opts.dpi) || opts.dpi <= 0) {
        throw new Error(`Invalid --dpi value: ${opts.dpi}`);
    }
    for (const [name, val] of [
        ['--width-in', opts.widthIn],
        ['--height-in', opts.heightIn],
    ]) {
        if (val !== null && (!Number.isFinite(val) || val <= 0)) {
            throw new Error(`Invalid ${name} value: ${val}`);
        }
    }
    return { src: positional[0], dst: positional[1], ...opts };
}

function readPngDimensions(filePath) {
    const buf = fs.readFileSync(filePath);
    if (buf.length < 24 || buf.toString('ascii', 12, 16) !== 'IHDR') {
        return null;
    }
    return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20), bytes: buf.length };
}

async function main() {
    const { src, dst, widthIn, heightIn, dpi, allowOverflow } = parseArgs(process.argv.slice(2));
    const srcPath = path.resolve(src);
    const dstPath = path.resolve(dst);
    if (!fs.existsSync(srcPath)) {
        throw new Error(`Input HTML not found: ${srcPath}`);
    }
    fs.mkdirSync(path.dirname(dstPath), { recursive: true });

    const isPdf = dstPath.toLowerCase().endsWith('.pdf');
    const dsf = dpi / CSS_DPI;
    const browser = await chromium.launch();
    try {
        const ctx = await browser.newContext({ deviceScaleFactor: dsf });
        const page = await ctx.newPage();
        await page.goto(`file://${srcPath}`, { waitUntil: 'load' });

        // Measure body box when explicit inch overrides are omitted.
        const measured = await page.evaluate(() => {
            const body = document.body.getBoundingClientRect();
            return { w: body.width, h: body.height };
        });
        const finalWidthPx =
            widthIn !== null ? Math.ceil(widthIn * CSS_DPI) : Math.ceil(measured.w);
        const finalHeightPx =
            heightIn !== null ? Math.ceil(heightIn * CSS_DPI) : Math.ceil(measured.h);
        const finalWidthIn = widthIn !== null ? widthIn : finalWidthPx / CSS_DPI;
        const finalHeightIn = heightIn !== null ? heightIn : finalHeightPx / CSS_DPI;

        await page.setViewportSize({ width: finalWidthPx, height: finalHeightPx });

        const overflow = await page.evaluate(() => {
            const docEl = document.documentElement;
            const body = document.body;
            return {
                x: Math.max(
                    docEl.scrollWidth - docEl.clientWidth,
                    body.scrollWidth - body.clientWidth
                ),
                y: Math.max(
                    docEl.scrollHeight - docEl.clientHeight,
                    body.scrollHeight - body.clientHeight
                ),
            };
        });
        if (!allowOverflow && (overflow.x > 1 || overflow.y > 1)) {
            throw new Error(
                `Viewport overflow detected (x=${overflow.x}px, y=${overflow.y}px) at ${finalWidthPx}x${finalHeightPx}px. Fix layout or pass --allow-overflow.`
            );
        }

        if (isPdf) {
            await page.pdf({
                path: dstPath,
                width: `${finalWidthIn}in`,
                height: `${finalHeightIn}in`,
                printBackground: true,
                margin: { top: 0, right: 0, bottom: 0, left: 0 },
            });
            const bytes = fs.statSync(dstPath).size;
            console.log(
                `${path.basename(dstPath)} PDF ${finalWidthIn.toFixed(2)}x${finalHeightIn.toFixed(2)}in ${(bytes / 1024).toFixed(1)} KB`
            );
        } else {
            await page.screenshot({ path: dstPath, fullPage: false });
            const info = readPngDimensions(dstPath);
            if (!info) throw new Error(`Failed to read PNG header: ${dstPath}`);
            const effDpi = Math.round(info.width / finalWidthIn);
            console.log(
                `${path.basename(dstPath)} ${info.width}x${info.height} px ${(info.bytes / 1024).toFixed(1)} KB ${effDpi} DPI`
            );
        }
        await ctx.close();
    } finally {
        await browser.close();
    }
}

main().catch((err) => {
    console.error(`render_research_visual: ${err.message}`);
    process.exit(1);
});
