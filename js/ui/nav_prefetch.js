(function () {
    'use strict';

    const PREFETCH_DELAY = 1800;
    const IDLE_TIMEOUT = 2000;
    // Media the CURRENT page still needs after load. Only list assets that the
    // page's own render will consume; assets of other routes are never
    // prefetched (see schedulePrefetch) and the home page's video is driven by
    // js/ui/video_warmup.js instead of a 5 MB speculative fetch.
    const MEDIA_MANIFEST = {
        home: [],
        position: [
            { url: 'assets/logos/anet.png', type: 'image' },
            { url: 'assets/logos/brk.png', type: 'image' },
            { url: 'assets/logos/geo.png', type: 'image' },
            { url: 'assets/logos/goog.png', type: 'image' },
            { url: 'assets/logos/oxy.png', type: 'image' },
            { url: 'assets/logos/pdd.png', type: 'image' },
            { url: 'assets/logos/vt.png', type: 'image' },
        ],
        calendar: [],
        terminal: [],
    };
    const ROUTE_SLUGS = {
        home: '',
        position: 'position/',
        calendar: 'calendar/',
        terminal: 'terminal/',
    };

    function normalizePath(pathname) {
        if (!pathname) {
            return '/';
        }
        let normalized = pathname.replace(/index\.html$/i, '');
        if (!normalized.endsWith('/')) {
            normalized += '/';
        }
        return normalized;
    }

    function getConnectionProfile() {
        const navConnection =
            navigator.connection || navigator.mozConnection || navigator.webkitConnection;
        const effectiveType = navConnection && navConnection.effectiveType;
        return {
            saveData: Boolean(navConnection && navConnection.saveData),
            slow: effectiveType === 'slow-2g' || effectiveType === '2g',
            fast: effectiveType === '4g',
        };
    }

    function findAppBase() {
        const manifestLink = document.querySelector('link[rel="manifest"]');
        if (manifestLink) {
            try {
                const manifestUrl = new window.URL(
                    manifestLink.getAttribute('href'),
                    window.location.href
                );
                const manifestPath = manifestUrl.pathname;
                const marker = '/assets/manifest.webmanifest';
                const markerIndex = manifestPath.lastIndexOf(marker);
                if (markerIndex !== -1) {
                    return normalizePath(manifestPath.slice(0, markerIndex + 1));
                }
            } catch (error) {
                // eslint-disable-next-line no-console
                console.warn(
                    'Caught exception parsing manifest URL, falling back to window location:',
                    error
                );
            }
        }

        return normalizePath(window.location.pathname.replace(/[^/]*$/, ''));
    }

    function buildRoutePaths(appBase) {
        const paths = {};
        Object.keys(ROUTE_SLUGS).forEach((key) => {
            const slug = ROUTE_SLUGS[key];
            if (!slug) {
                paths[key] = normalizePath(appBase);
            } else {
                const base = appBase.endsWith('/') ? appBase : `${appBase}/`;
                paths[key] = normalizePath(`${base}${slug}`);
            }
        });
        return paths;
    }

    function determineCurrentRoute(routePaths) {
        const current = normalizePath(window.location.pathname);
        return (
            Object.keys(routePaths).find((key) => routePaths[key] === current) ||
            (current === '/' ? 'home' : undefined)
        );
    }

    function resolveAssetUrl(appBase, asset) {
        if (!asset || !asset.url) {
            return undefined;
        }

        if (/^https?:\/\//i.test(asset.url)) {
            return asset.url;
        }

        const sanitized = asset.url.replace(/^\//, '');
        const base = appBase.endsWith('/') ? appBase : `${appBase}/`;
        return new window.URL(sanitized, `${window.location.origin}${base}`).href;
    }

    function queueFetchTask(url, queue, seen) {
        if (seen.has(url)) {
            return;
        }
        seen.add(url);
        queue.push(() => {
            let fetchUrl;
            try {
                fetchUrl = new window.URL(url);
            } catch (error) {
                // eslint-disable-next-line no-console
                console.warn('Navigation prefetch failed:', error);
                return undefined;
            }

            const isCrossOrigin = fetchUrl.origin !== window.location.origin;

            const options = {
                credentials: isCrossOrigin ? 'omit' : 'same-origin',
                cache: 'force-cache',
                redirect: 'follow',
            };

            if (isCrossOrigin) {
                options.mode = 'no-cors';
            }

            return fetch(fetchUrl.href, options).catch((error) => {
                // eslint-disable-next-line no-console
                console.warn('Prefetch request failed:', error);
                return undefined;
            });
        });
    }

    function drainQueue(queue) {
        if (!queue.length) {
            return;
        }

        const runNext = () => {
            if (!queue.length) {
                return;
            }
            const task = queue.shift();
            Promise.resolve()
                .then(task)
                .catch((error) => {
                    // eslint-disable-next-line no-console
                    console.warn('Prefetch task failed:', error);
                    return undefined;
                })
                .finally(() => {
                    if (queue.length) {
                        if ('requestIdleCallback' in window) {
                            window.requestIdleCallback(runNext, { timeout: IDLE_TIMEOUT });
                        } else {
                            window.setTimeout(runNext, IDLE_TIMEOUT);
                        }
                    }
                });
        };

        if ('requestIdleCallback' in window) {
            window.requestIdleCallback(runNext, { timeout: IDLE_TIMEOUT });
        } else {
            window.setTimeout(runNext, PREFETCH_DELAY);
        }
    }

    function shouldSkipAsset(asset, connection) {
        if (!asset) {
            return true;
        }
        if (asset.type === 'video' && connection.slow) {
            return true;
        }
        if (asset.skipOnSlow && connection.slow) {
            return true;
        }
        return false;
    }

    function schedulePrefetch() {
        if (document.visibilityState === 'hidden') {
            return;
        }

        const connection = getConnectionProfile();
        if (connection.saveData || !connection.fast) {
            return;
        }

        const appBase = findAppBase();
        const routePaths = buildRoutePaths(appBase);
        const currentRoute = determineCurrentRoute(routePaths);

        if (!currentRoute) {
            return;
        }

        const queue = [];
        const seen = new Set();
        const normalizedCurrentPath =
            routePaths[currentRoute] || normalizePath(window.location.pathname);

        const navLinks = document.querySelectorAll('.container a[href], .nav-container a[href]');
        navLinks.forEach((link) => {
            const href = link.getAttribute('href');
            if (!href || href.startsWith('#')) {
                return;
            }
            let resolved;
            try {
                resolved = new window.URL(href, window.location.href);
            } catch (error) {
                // eslint-disable-next-line no-console
                console.warn('Navigation prefetch failed:', error);
                return;
            }
            if (resolved.origin !== window.location.origin) {
                return;
            }
            if (normalizePath(resolved.pathname) === normalizedCurrentPath) {
                return;
            }
            queueFetchTask(resolved.href, queue, seen);
        });

        const assets = MEDIA_MANIFEST[currentRoute] || [];
        assets.forEach((asset) => {
            if (!asset || !asset.url) {
                return;
            }
            if (shouldSkipAsset(asset, connection)) {
                return;
            }
            const assetUrl = resolveAssetUrl(appBase, asset);
            if (assetUrl) {
                queueFetchTask(assetUrl, queue, seen);
            }
        });

        if (!queue.length) {
            return;
        }

        window.setTimeout(() => {
            drainQueue(queue);
        }, PREFETCH_DELAY);
    }

    if (document.readyState === 'complete') {
        schedulePrefetch();
    } else {
        window.addEventListener('load', schedulePrefetch, { once: true });
    }
})();
