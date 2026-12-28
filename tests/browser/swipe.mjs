/** Keep start and movement in the same CDP queue even if Chromium is busy. */
export async function swipe(page, viewport, left) {
    const cdp = await page.context().newCDPSession(page);
    const y = Math.round(viewport.height * 0.5);
    const start = Math.round(viewport.width * (left ? 0.87 : 0.15));
    const end = Math.round(viewport.width * (left ? 0.15 : 0.87));
    const send = (type, x) =>
        cdp.send('Input.dispatchTouchEvent', {
            type,
            touchPoints: x == null ? [] : [{ x, y, id: 1 }],
        });
    try {
        // Waiting for a round trip after touchStart can turn a swipe into a long press.
        await Promise.all([
            send('touchStart', start),
            send('touchMove', start + (end - start) / 6),
        ]);
        for (let step = 2; step <= 6; step++) {
            await send('touchMove', start + ((end - start) * step) / 6);
        }
        await send('touchEnd');
    } finally {
        await cdp.detach();
    }
}
