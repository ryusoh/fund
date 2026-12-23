// Static hosts may serve these series without HTTP compression. Keep the plain
// JSON URL for older clients and deployments without the companion files.
export async function fetchSeriesJson(url) {
    if (typeof globalThis.DecompressionStream === 'function') {
        try {
            const compressed = await fetch(url + '.gz');
            if (compressed.ok && compressed.body) {
                const stream = compressed.body.pipeThrough(
                    new globalThis.DecompressionStream('gzip')
                );
                return await new globalThis.Response(stream).json();
            }
        } catch {
            // A truncated stream or invalid payload also needs the canonical response.
        }
    }
    const response = await fetch(url);
    return response.ok ? response.json() : null;
}
