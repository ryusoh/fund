import { previewExpiresAt } from './decisionTechnicals.js';

// Keep a single visible ticker current. Invalidating a request also prevents
// a delayed response from overwriting the next ticker or a resumed tab.
const PERIOD_MS = 60000;

export function watchQuotes(root, checkedAt, load, apply, config = null) {
    let expiryTimer;
    let timer;
    let generation = 0;
    let disposed = false;
    const visible = () =>
        !disposed && root.isConnected && !document.hidden && !root.classList.contains('is-hidden');

    function schedule(delay) {
        clearTimeout(timer);
        timer = setTimeout(refresh, delay);
    }

    // Quote freshness and exchange closing times are independent of the poll clock.
    function expireOnTime() {
        clearTimeout(expiryTimer);
        const delay = previewExpiresAt(config?.history?.daily, config?.priceAsOf) - Date.now();
        if (delay > 0) {
            expiryTimer = setTimeout(() => {
                if (visible()) {
                    apply(null);
                }
            }, delay);
        }
    }

    async function refresh() {
        if (!visible()) {
            return;
        }
        const request = ++generation;
        schedule(PERIOD_MS);
        const quotes = await load().catch(() => null);
        if (visible() && request === generation) {
            apply(quotes);
            expireOnTime();
        }
    }

    function resume() {
        generation++;
        clearTimeout(timer);
        clearTimeout(expiryTimer);
        if (visible()) {
            apply(null);
            expireOnTime();
            schedule(0);
        }
    }
    const observer = new window.MutationObserver(resume);
    observer.observe(root, { attributes: true, attributeFilter: ['class'] });
    document.addEventListener('visibilitychange', resume);
    if (visible()) {
        expireOnTime();
        schedule(Math.max(0, PERIOD_MS - (Date.now() - checkedAt)));
    }
    return () => {
        disposed = true;
        clearTimeout(timer);
        clearTimeout(expiryTimer);
        observer.disconnect();
        document.removeEventListener('visibilitychange', resume);
    };
}
