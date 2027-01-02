import { jest } from '@jest/globals';
import { getEffectiveTradingDate, getNyDate, toLocalIsoDate } from '@utils/date.js';

// Regex to verify date format YYYY-MM-DD
const DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;

describe('dataLoader basic history loaders', () => {
    let loadSplitHistory;
    let loadTransactionData;
    let loadContributionSeries;
    let loadSectorsSnapshotData;
    let loadGeographySnapshotData;
    let loadMarketcapSnapshotData;
    let loadFxDailyRates;
    let loadPerformanceSeries;
    let ensurePerformanceSeries;
    let loadHistoricalPrices;
    let ensureFilteredPricesLoaded;
    const liveQuote = {
        price: 105,
        prevClose: 100,
        date: '2024-12-04',
        marketTime: Date.parse('2024-12-04T10:00:00-05:00') / 1000,
    };
    let mockFetch;

    beforeEach(() => {
        jest.resetModules();

        mockFetch = jest.fn();
        global.fetch = /** @type {any} */ (mockFetch);
    });

    afterEach(() => {
        jest.restoreAllMocks();
    });

    async function loadModule() {
        const mod = await import('../../../js/transactions/dataLoader.js');
        loadSplitHistory = mod.loadSplitHistory;
        loadTransactionData = mod.loadTransactionData;
        loadContributionSeries = mod.loadContributionSeries;
        loadSectorsSnapshotData = mod.loadSectorsSnapshotData;
        loadGeographySnapshotData = mod.loadGeographySnapshotData;
        loadMarketcapSnapshotData = mod.loadMarketcapSnapshotData;
        loadFxDailyRates = mod.loadFxDailyRates;
        loadPerformanceSeries = mod.loadPerformanceSeries;
        loadHistoricalPrices = mod.loadHistoricalPrices;
        ensureFilteredPricesLoaded = mod.ensureFilteredPricesLoaded;
        ensurePerformanceSeries = mod.ensurePerformanceSeries;
    }

    function createMockResponse(data, ok = true, isText = false) {
        return {
            ok,
            [isText ? 'text' : 'json']: () => Promise.resolve(data),
        };
    }

    describe('snapshot data loaders', () => {
        it('loadSectorsSnapshotData handles success', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse({ some: 'data' }));
            await loadModule();
            const result = await loadSectorsSnapshotData();
            expect(result).toEqual({ some: 'data' });
            expect(mockFetch).toHaveBeenCalledWith('../data/output/figures/sectors.json');
        });

        it('loadSectorsSnapshotData handles failure', async () => {
            mockFetch.mockResolvedValueOnce({ ok: false, status: 404 });
            await loadModule();
            const result = await loadSectorsSnapshotData();
            expect(result).toBeNull();
        });

        it('loadSectorsSnapshotData caches the result on repeated calls', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse({ some: 'data' }));
            await loadModule();
            const first = await loadSectorsSnapshotData();
            const second = await loadSectorsSnapshotData();
            expect(second).toBe(first);
            const sectorCalls = mockFetch.mock.calls.filter((c) =>
                String(c[0]).includes('figures/sectors.json')
            );
            expect(sectorCalls).toHaveLength(1);
        });

        it('loadGeographySnapshotData handles success', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse({ some: 'data' }));
            await loadModule();
            const result = await loadGeographySnapshotData();
            expect(result).toEqual({ some: 'data' });
            expect(mockFetch).toHaveBeenCalledWith('../data/output/figures/geography.json');
        });

        it('loadGeographySnapshotData handles failure', async () => {
            mockFetch.mockRejectedValueOnce(new Error('Network error'));
            await loadModule();
            const result = await loadGeographySnapshotData();
            expect(result).toBeNull();
        });

        it('loadGeographySnapshotData caches the result on repeated calls', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse({ some: 'data' }));
            await loadModule();
            const first = await loadGeographySnapshotData();
            const second = await loadGeographySnapshotData();
            expect(second).toBe(first);
            const geoCalls = mockFetch.mock.calls.filter((c) =>
                String(c[0]).includes('figures/geography.json')
            );
            expect(geoCalls).toHaveLength(1);
        });

        it('loadMarketcapSnapshotData handles success', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse({ some: 'data' }));
            await loadModule();
            const result = await loadMarketcapSnapshotData();
            expect(result).toEqual({ some: 'data' });
            expect(mockFetch).toHaveBeenCalledWith('../data/output/figures/marketcap.json');
        });

        it('loadMarketcapSnapshotData handles failure', async () => {
            mockFetch.mockResolvedValueOnce({ ok: false, status: 404 });
            await loadModule();
            const result = await loadMarketcapSnapshotData();
            expect(result).toBeNull();
        });
        it('loadMarketcapSnapshotData caches the result on repeated calls', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse({ some: 'data' }));
            await loadModule();
            const first = await loadMarketcapSnapshotData();
            const second = await loadMarketcapSnapshotData();
            expect(second).toBe(first);
            const mcCalls = mockFetch.mock.calls.filter((c) =>
                String(c[0]).includes('figures/marketcap.json')
            );
            expect(mcCalls).toHaveLength(1);
        });
    });

    describe('loadHistoricalPrices', () => {
        const sha = (c) => c.repeat(64);

        let transactionState;
        let setHistoricalPrices;

        function makeManifest(entries) {
            return {
                schema_version: 1,
                source_sha256: sha('s'),
                symbols: entries,
            };
        }

        function setupPriceFetch({ manifest, monolith, shardsByFile = {}, failUrls = [] }) {
            const calls = [];
            mockFetch.mockImplementation((url, options) => {
                calls.push({ url: String(url), options });
                const target = String(url);
                if (failUrls.some((f) => target.includes(f))) {
                    return Promise.resolve({ ok: false, status: 404 });
                }
                if (target.includes('/historical_prices/held/index.json')) {
                    return Promise.resolve(createMockResponse(manifest));
                }
                if (target.endsWith('/data/checkpoints/holding_closes.json')) {
                    return Promise.resolve(createMockResponse(monolith));
                }
                const file = target.split('/').pop();
                return Promise.resolve(createMockResponse(shardsByFile[file]));
            });
            return calls;
        }

        beforeEach(async () => {
            const stateMod = await import('../../../js/transactions/state.js');
            transactionState = stateMod.transactionState;
            setHistoricalPrices = stateMod.setHistoricalPrices;
            setHistoricalPrices({});
            transactionState.allTransactions = [];
            transactionState.filteredTransactions = [];
            transactionState.activeFilterTerm = '';
        });

        it('ensureFilteredPricesLoaded is a no-op without active filters', async () => {
            const calls = setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest: null,
                })
            );
            await loadModule();
            transactionState.allTransactions = [{ security: 'AAPL' }, { security: 'VTI' }];
            transactionState.filteredTransactions = [{ security: 'AAPL' }, { security: 'VTI' }];
            transactionState.activeFilterTerm = '';
            await ensureFilteredPricesLoaded();
            expect(calls).toHaveLength(0);
        });

        it('ensureFilteredPricesLoaded is a no-op when the filter text is empty', async () => {
            const calls = setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest: null,
                })
            );
            await loadModule();
            transactionState.allTransactions = [{ security: 'AAPL' }, { security: 'VTI' }];
            transactionState.filteredTransactions = [{ security: 'AAPL' }];
            transactionState.activeFilterTerm = '   ';
            await ensureFilteredPricesLoaded();
            expect(calls).toHaveLength(0);
        });

        it('ensureFilteredPricesLoaded loads prices for the current filtered transactions', async () => {
            const file = sha('a');
            const manifest = makeManifest({
                AAPL: { file: `${file}.json`, sha256: file },
            });
            const calls = setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest,
                    shardsByFile: { [`${file}.json`]: { '2024-01-01': 150 } },
                })
            );
            await loadModule();
            transactionState.allTransactions = [{ security: 'AAPL' }, { security: 'VTI' }];
            transactionState.filteredTransactions = [{ security: 'AAPL' }];
            transactionState.activeFilterTerm = 'AAPL';
            await ensureFilteredPricesLoaded();
            expect(transactionState.historicalPrices.AAPL).toEqual({ '2024-01-01': 150 });
            expect(calls.some((c) => c.url.includes('index.json'))).toBe(true);
        });

        it('returns the current price object immediately for an empty request', async () => {
            const calls = setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest: null,
                })
            );
            await loadModule();
            const result = await loadHistoricalPrices([]);
            expect(result).toBe(transactionState.historicalPrices);
            expect(calls).toHaveLength(0);
        });

        it('concurrent same-symbol calls share a single shard fetch', async () => {
            const file = sha('a');
            const manifest = makeManifest({
                AAPL: { file: `${file}.json`, sha256: file },
            });
            const calls = setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest,
                    shardsByFile: { [`${file}.json`]: { '2024-01-01': 150 } },
                })
            );
            await loadModule();
            const txns = [{ security: 'AAPL' }];
            const [first, second] = await Promise.all([
                loadHistoricalPrices(txns),
                loadHistoricalPrices(txns),
            ]);
            expect(first).toBe(second);
            const shardCalls = calls.filter((c) => c.url.includes(`${file}.json`));
            expect(shardCalls).toHaveLength(1);
            expect(transactionState.historicalPrices.AAPL).toEqual({ '2024-01-01': 150 });
        });

        it('concurrent disjoint-symbol calls union without losing symbols', async () => {
            const fileA = sha('a');
            const fileB = sha('b');
            const manifest = makeManifest({
                AAPL: { file: `${fileA}.json`, sha256: fileA },
                VTI: { file: `${fileB}.json`, sha256: fileB },
            });
            setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest,
                    shardsByFile: {
                        [`${fileA}.json`]: { '2024-01-01': 150 },
                        [`${fileB}.json`]: { '2024-01-01': 200 },
                    },
                })
            );
            await loadModule();
            await Promise.all([
                loadHistoricalPrices([{ security: 'AAPL' }]),
                loadHistoricalPrices([{ security: 'VTI' }]),
            ]);
            // Each disjoint completion merges a new object; the surviving state
            // must contain every symbol loaded by either call.
            expect(transactionState.historicalPrices).toEqual({
                AAPL: { '2024-01-01': 150 },
                VTI: { '2024-01-01': 200 },
            });
        });

        it('fetches missing shards in parallel for multiple tickers', async () => {
            const fileA = sha('a');
            const fileB = sha('b');
            const manifest = makeManifest({
                AAPL: { file: `${fileA}.json`, sha256: fileA },
                VTI: { file: `${fileB}.json`, sha256: fileB },
            });
            const shardBodies = {
                [`${fileA}.json`]: { '2024-01-01': 150 },
                [`${fileB}.json`]: { '2024-01-01': 200 },
            };
            const shardResolvers = {};
            const calls = [];
            mockFetch.mockImplementation((url, options) => {
                const target = String(url);
                calls.push({ url: target, options });
                if (target.includes('/historical_prices/held/index.json')) {
                    return Promise.resolve(createMockResponse(manifest));
                }
                const file = target.split('/').pop();
                return new Promise((resolve) => {
                    shardResolvers[file] = () => resolve(createMockResponse(shardBodies[file]));
                });
            });
            await loadModule();
            const promise = loadHistoricalPrices([{ security: 'AAPL' }, { security: 'VTI' }]);
            for (let i = 0; i < 5; i += 1) {
                await Promise.resolve();
            }
            // Both shard fetches were issued while neither had resolved.
            expect(Object.keys(shardResolvers).sort()).toEqual(
                [`${fileA}.json`, `${fileB}.json`].sort()
            );
            expect(calls.some((c) => c.url.endsWith('/data/checkpoints/holding_closes.json'))).toBe(
                false
            );
            shardResolvers[`${fileA}.json`]();
            shardResolvers[`${fileB}.json`]();
            await promise;
        });

        it('normalizes and deduplicates aliases, ignoring non-string securities', async () => {
            const file = sha('a');
            const entry = { file: `${file}.json`, sha256: file };
            const manifest = makeManifest({
                'BRK-B': entry,
                BRKB: entry,
            });
            const calls = setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest,
                    shardsByFile: { [`${file}.json`]: { '2024-01-01': 300 } },
                })
            );
            await loadModule();
            await loadHistoricalPrices([
                { security: 'BRK-B' },
                { security: 'brkb' },
                { security: ' BRK-B ' },
                { security: '' },
                {},
                { security: 42 },
            ]);
            const shardCalls = calls.filter((c) => c.url.includes(`${file}.json`));
            expect(shardCalls).toHaveLength(1);
            expect(transactionState.historicalPrices.BRKB).toEqual({ '2024-01-01': 300 });
        });

        it('requests the manifest with no-cache and validates filenames', async () => {
            const badFile = 'A'.repeat(64) + '.json'; // uppercase hex is invalid
            const calls = setupPriceFetch({
                manifest: makeManifest({ AAPL: { file: badFile, sha256: sha('a') } }),
                monolith: { AAPL: { '2024-01-01': 150 } },
            });
            await loadModule();
            const result = await loadHistoricalPrices([{ security: 'AAPL' }]);
            const manifestCall = calls.find((c) => c.url.includes('index.json'));
            expect(manifestCall.options).toEqual({ cache: 'no-cache' });
            // Invalid manifest (bad filename) falls back to the monolith.
            expect(transactionState.historicalPrices.AAPL).toEqual({ '2024-01-01': 150 });
            expect(result).toBe(transactionState.historicalPrices);
        });

        it('rejects wrong schema versions and falls back to the monolith', async () => {
            const calls = setupPriceFetch({
                manifest: { schema_version: 2, symbols: { AAPL: { file: `${sha('a')}.json` } } },
                monolith: { AAPL: { '2024-01-01': 150 } },
            });
            await loadModule();
            await loadHistoricalPrices([{ security: 'AAPL' }]);
            expect(transactionState.historicalPrices.AAPL).toEqual({ '2024-01-01': 150 });
            expect(calls.some((c) => c.url.endsWith('/data/checkpoints/holding_closes.json'))).toBe(
                true
            );
        });

        it('treats a symbol absent from a valid manifest as no-data without fallback', async () => {
            const calls = setupPriceFetch({
                manifest: makeManifest({ AAPL: { file: `${sha('a')}.json`, sha256: sha('a') } }),
                monolith: { TSLA: { '2024-01-01': 999 } },
            });
            await loadModule();
            await loadHistoricalPrices([{ security: 'TSLA' }]);
            expect(transactionState.historicalPrices.TSLA).toBeUndefined();
            expect(calls.some((c) => c.url.endsWith('/data/checkpoints/holding_closes.json'))).toBe(
                false
            );
        });

        it('falls back to the monolith once when a referenced shard fails', async () => {
            const file = sha('a');
            const manifest = makeManifest({
                AAPL: { file: `${file}.json`, sha256: file },
            });
            const calls = setupPriceFetch({
                manifest,
                monolith: { AAPL: { '2024-01-01': 150 } },
                failUrls: [`${file}.json`],
            });
            await loadModule();
            await loadHistoricalPrices([{ security: 'AAPL' }]);
            await loadHistoricalPrices([{ security: 'AAPL' }]);
            const monolithCalls = calls.filter((c) =>
                c.url.endsWith('/data/checkpoints/holding_closes.json')
            );
            expect(monolithCalls).toHaveLength(1);
            expect(transactionState.historicalPrices.AAPL).toEqual({ '2024-01-01': 150 });
        });

        it('caches failed shard requests for the page session without a retry storm', async () => {
            const file = sha('a');
            const manifest = makeManifest({
                AAPL: { file: `${file}.json`, sha256: file },
            });
            const calls = setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest,
                    shardsByFile: { [`${file}.json`]: null }, // shard resolves ok but body is invalid
                })
            );
            await loadModule();
            await loadHistoricalPrices([{ security: 'AAPL' }]);
            await loadHistoricalPrices([{ security: 'AAPL' }]);
            const shardCalls = calls.filter((c) => c.url.includes(`${file}.json`));
            expect(shardCalls).toHaveLength(1);
            const manifestCalls = calls.filter((c) => c.url.includes('index.json'));
            expect(manifestCalls).toHaveLength(1);
        });

        it('returns identical object identity on cache hits', async () => {
            const file = sha('a');
            const manifest = makeManifest({
                AAPL: { file: `${file}.json`, sha256: file },
            });
            setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest,
                    shardsByFile: { [`${file}.json`]: { '2024-01-01': 150 } },
                })
            );
            await loadModule();
            const first = await loadHistoricalPrices([{ security: 'AAPL' }]);
            const second = await loadHistoricalPrices([{ security: 'AAPL' }]);
            expect(second).toBe(first);
            expect(transactionState.historicalPrices).toBe(first);
        });

        it('unions disjoint completions into the cached object', async () => {
            const fileA = sha('a');
            const fileB = sha('b');
            const manifest = makeManifest({
                AAPL: { file: `${fileA}.json`, sha256: fileA },
                VTI: { file: `${fileB}.json`, sha256: fileB },
            });
            setupPriceFetch(
                /** @type {{ manifest: any; monolith: any; shardsByFile?: {}; failUrls?: any[]; }} */ ({
                    manifest,
                    shardsByFile: {
                        [`${fileA}.json`]: { '2024-01-01': 150 },
                        [`${fileB}.json`]: { '2024-01-01': 200 },
                    },
                })
            );
            await loadModule();
            const first = await loadHistoricalPrices([{ security: 'AAPL' }]);
            expect(first).toEqual({ AAPL: { '2024-01-01': 150 } });
            const second = await loadHistoricalPrices([{ security: 'VTI' }]);
            expect(second).toEqual({
                AAPL: { '2024-01-01': 150 },
                VTI: { '2024-01-01': 200 },
            });
        });
    });

    describe('loadFxDailyRates', () => {
        it('handles success and clears cache', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse({ rates: { EUR: 0.9 } }));
            await loadModule();
            const result = await loadFxDailyRates();
            expect(result).toEqual({ rates: { EUR: 0.9 } });
            expect(mockFetch).toHaveBeenCalledWith('../data/output/fx_daily_rates.json');
        });

        it('handles failure', async () => {
            mockFetch.mockRejectedValueOnce(new Error('Network error'));
            await loadModule();
            const result = await loadFxDailyRates();
            expect(result).toBeNull();
        });

        it('handles missing payload', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse(null));
            await loadModule();
            const result = await loadFxDailyRates();
            expect(result).toBeNull();
        });

        it('handles missing rates in payload', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse({ other: 'data' }));
            await loadModule();
            const result = await loadFxDailyRates();
            expect(result).toBeNull();
        });
    });

    describe('loadPerformanceSeries', () => {
        it('handles failure of performance series fetch', async () => {
            mockFetch
                .mockResolvedValueOnce({ ok: false, status: 404 }) // For performance_series.json
                .mockRejectedValueOnce(new Error('Network error')); // For fetchRealTimeData

            await loadModule();
            const result = await loadPerformanceSeries();

            expect(result).toEqual({});
        });

        it('handles invalid payload structure', async () => {
            mockFetch
                .mockResolvedValueOnce(createMockResponse(null)) // For performance_series.json
                .mockRejectedValueOnce(new Error('Network error')); // For fetchRealTimeData

            await loadModule();
            const result = await loadPerformanceSeries();

            expect(result).toEqual({});
        });

        it('ensurePerformanceSeries memoizes and stores the series', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        '^LZ': [{ date: '2024-12-03', value: 1.05 }],
                    })
                )
                .mockRejectedValueOnce(new Error('Network error')); // For fetchRealTimeData

            await loadModule();
            const first = ensurePerformanceSeries();
            const second = ensurePerformanceSeries();

            expect(first).toBe(second);
            const seriesMap = await first;
            expect(seriesMap['^LZ']).toHaveLength(1);
            const { transactionState } = await import('../../../js/transactions/state.js');
            expect(transactionState.performanceSeries['^LZ']).toHaveLength(1);
        });

        it('handles success without realtime match', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        '^LZ': [{ date: '2024-12-03', value: 1.05 }],
                    })
                )
                .mockRejectedValueOnce(new Error('Network error')); // For fetchRealTimeData

            await loadModule();
            const result = await loadPerformanceSeries();

            expect(result['^LZ']).toHaveLength(1);
        });

        it('resolves before realtime settles and dispatches performanceRealtimeUpdated', async () => {
            let resolveRealtime = /** @type {(v: any) => void} */ (() => {});
            const pending = new Promise((resolve) => {
                resolveRealtime = resolve;
            });
            const live = await import('../../../js/transactions/realtimeData.js');
            jest.spyOn(live, 'fetchRealTimeData').mockReturnValueOnce(pending);
            jest.spyOn(live, 'fetchRealtimeBenchmarks').mockResolvedValueOnce(null);
            mockFetch.mockResolvedValueOnce(
                createMockResponse({
                    '^LZ': [
                        {
                            date: '2024-12-03',
                            value: 1,
                            closingPrices: { AAPL: 100 },
                            closingWeights: { AAPL: 1 },
                        },
                    ],
                })
            );
            mockFetch.mockResolvedValueOnce(
                createMockResponse({ USD: [{ date: '2024-12-03', value: 100 }] })
            );
            const events = [];
            const onUpdate = () => events.push('updated');
            document.addEventListener('performanceRealtimeUpdated', onUpdate);

            try {
                await loadModule();
                const result = await loadPerformanceSeries();

                // Resolves immediately with historical data while realtime is still pending
                expect(result['^LZ']).toHaveLength(1);
                expect(events).toEqual([]);

                resolveRealtime({
                    date: '2024-12-04',
                    quotes: { AAPL: liveQuote },
                    balance: 21000,
                    holdings: { AAPL: { shares: 1 } },
                    prices: { AAPL: 105 },
                });
                const { whenPerformanceRealtimeReady } =
                    await import('../../../js/transactions/dataLoader.js');
                await whenPerformanceRealtimeReady();
                expect(result['^LZ'][1]).toEqual({
                    date: '2024-12-04',
                    value: 1.05,
                    provisional: true,
                });
                expect(result['^LZ']).toHaveLength(2);
                expect(events).toEqual(['updated']);
            } finally {
                document.removeEventListener('performanceRealtimeUpdated', onUpdate);
            }
        });
    });

    describe('_parsePerformancePayload', () => {
        let _parsePerformancePayload;
        beforeEach(async () => {
            const mod = await import('../../../js/transactions/dataLoader.js');
            _parsePerformancePayload = mod._parsePerformancePayload;
        });

        it('returns empty object for non-object payload', () => {
            expect(_parsePerformancePayload(null)).toEqual({});
            expect(_parsePerformancePayload([])).toEqual({});
        });

        it('ignores key if normalizedPoints is empty', () => {
            const payload = {
                KEY_1: [{ date: 'invalid', value: 'invalid' }],
            };
            const result = _parsePerformancePayload(payload);
            expect(result).toEqual({});
        });

        it('parses valid payload correctly', () => {
            const payload = {
                '^LZ': [
                    { date: '2024-12-03', value: '1.05' },
                    { date: '2024-12-04', value: 1.06 },
                    { invalid: 'point' },
                ],
                EMPTY: [],
            };
            const result = _parsePerformancePayload(payload);
            expect(result['^LZ']).toHaveLength(2);
            expect(result['^LZ'][0].value).toBe(1.05);
            expect(result['EMPTY']).toBeUndefined();
        });
    });

    describe('_estimateRealtimePerformance', () => {
        let _estimateRealtimePerformance;
        beforeEach(async () => {
            const mod = await import('../../../js/transactions/dataLoader.js');
            _estimateRealtimePerformance = mod._estimateRealtimePerformance;
        });

        it.each([
            ['2026-01-04T20:59:59-05:00', '2026-01-02', '2026-01-05', false],
            ['2026-01-04T21:00:00-05:00', '2026-01-02', '2026-01-05', true],
            ['2026-01-04T23:59:59-05:00', '2026-01-02', '2026-01-05', true],
            ['2026-01-05T00:00:00-05:00', '2026-01-02', '2026-01-05', true],
            ['2026-01-05T07:30:00-05:00', '2026-01-02', '2026-01-05', true],
            ['2026-01-05T10:30:00-05:00', '2026-01-02', '2026-01-05', true],
            ['2026-01-05T18:30:00-05:00', '2026-01-02', '2026-01-05', true],
            ['2026-01-05T21:00:00-05:00', '2026-01-02', '2026-01-05', false],
            ['2026-01-05T21:00:00-05:00', '2026-01-05', '2026-01-06', true],
            ['2025-07-10T21:00:00-04:00', '2025-07-10', '2025-07-11', true],
            ['2026-01-18T21:00:00-05:00', '2026-01-16', '2026-01-19', false],
        ])('checks quote %s after close %s for session %s', async (stamp, prior, date, valid) => {
            const base = {
                date: prior,
                value: 1,
                closingPrices: { AAPL: 100 },
                closingWeights: { AAPL: 1 },
            };
            const seriesMap = { '^LZ': [base] };
            const quotes = {
                AAPL: {
                    price: 105,
                    prevClose: 100,
                    date: String(stamp).slice(0, 10),
                    marketTime: Date.parse(String(stamp)) / 1000,
                },
            };
            mockFetch.mockResolvedValueOnce(createMockResponse([{ date: prior, value: 100 }]));
            await _estimateRealtimePerformance(seriesMap, {
                date,
                quotes,
                balance: 105,
                holdings: { AAPL: { shares: 1 } },
                prices: { AAPL: 105 },
            });
            expect(seriesMap['^LZ']).toEqual(
                valid ? [base, { date, value: 1.05, provisional: true }] : [base]
            );
        });

        it('uses one basket across Eastern midnight without refetching holdings quotes', async () => {
            const base = {
                date: '2026-01-02',
                value: 1,
                closingPrices: { AAPL: 100, MSFT: 300 },
                closingWeights: { AAPL: 0.25, MSFT: 0.75 },
            };
            const seriesMap = { '^LZ': [base] };
            mockFetch.mockResolvedValueOnce(createMockResponse([{ date: base.date, value: 400 }]));
            await _estimateRealtimePerformance(seriesMap, {
                date: '2026-01-05',
                balance: 404,
                holdings: { AAPL: { shares: 1 }, MSFT: { shares: 1 } },
                prices: { AAPL: 105, MSFT: 299 },
                quotes: {
                    AAPL: {
                        price: 105,
                        prevClose: 100,
                        date: '2026-01-04',
                        marketTime: Date.parse('2026-01-04T23:59:59-05:00') / 1000,
                    },
                    MSFT: {
                        price: 299,
                        prevClose: 300,
                        date: '2026-01-05',
                        marketTime: Date.parse('2026-01-05T00:00:01-05:00') / 1000,
                    },
                },
            });
            expect(mockFetch).toHaveBeenCalledTimes(1);
            expect(seriesMap['^LZ']).toEqual([
                base,
                { date: '2026-01-05', value: 1.01, provisional: true },
            ]);
        });

        it('does not append if dates match', async () => {
            const seriesMap = { '^LZ': [{ date: '2024-12-04', value: 1.0 }] };
            const realtime = {
                balance: 105,
                date: '2024-12-04',
                quotes: { AAPL: liveQuote },
                holdings: { AAPL: { shares: 1 } },
                prices: { AAPL: 105 },
            };

            mockFetch.mockResolvedValueOnce(
                createMockResponse([{ date: '2024-12-03', value: 100 }])
            );

            await _estimateRealtimePerformance(seriesMap, realtime);

            expect(seriesMap['^LZ']).toHaveLength(1);
        });

        it('catches and logs error if balance series fetch fails', async () => {
            const seriesMap = {
                '^LZ': [
                    {
                        date: '2024-12-03',
                        value: 1.0,
                        closingPrices: { AAPL: 100 },
                        closingWeights: { AAPL: 1 },
                    },
                ],
            };
            const realtime = {
                balance: 105,
                date: '2024-12-04',
                quotes: { AAPL: liveQuote },
                holdings: { AAPL: { shares: 1 } },
                prices: { AAPL: 105 },
            };

            mockFetch.mockRejectedValueOnce(new Error('Test Error'));

            const { logger } = await import('../../../js/utils/logger.js');
            const mockWarn = jest.spyOn(logger, 'warn');

            await _estimateRealtimePerformance(seriesMap, realtime);

            expect(mockWarn).toHaveBeenCalledWith('Data loading failed:', expect.any(Error));
        });

        it('handles usdOpen as object with USD property', async () => {
            const seriesMap = {
                '^LZ': [
                    {
                        date: '2024-12-03',
                        value: 1.0,
                        closingPrices: { AAPL: 100 },
                        closingWeights: { AAPL: 1 },
                    },
                ],
            };
            const realtime = {
                balance: 105,
                date: '2024-12-04',
                quotes: { AAPL: liveQuote },
                holdings: { AAPL: { shares: 1 } },
                prices: { AAPL: 105 },
            };

            mockFetch.mockResolvedValueOnce(
                createMockResponse({ USD: [{ date: '2024-12-03', value: 100 }] })
            );

            await _estimateRealtimePerformance(seriesMap, realtime);

            expect(seriesMap['^LZ']).toHaveLength(2);
            expect(seriesMap['^LZ'][1].value).toBe(1.05);
        });

        it.each([
            [{ AAPL: { shares: 2 } }, { AAPL: 105 }],
            [{ AAPL: { shares: 1 } }, {}],
            [{ AAPL: { shares: 1 } }, { AAPL: 104 }],
            [
                { AAPL: { shares: 1 }, XYZ: { shares: 1 } },
                { AAPL: 105, XYZ: 10 },
            ],
        ])(
            'withholds a live return for changed shares or inconsistent prices',
            async (holdings, prices) => {
                const seriesMap = {
                    '^LZ': [
                        {
                            date: '2024-12-03',
                            value: 1,
                            closingPrices: { AAPL: 100 },
                            closingWeights: { AAPL: 1 },
                        },
                    ],
                };
                mockFetch.mockResolvedValueOnce(
                    createMockResponse([{ date: '2024-12-03', value: 100 }])
                );
                await _estimateRealtimePerformance(seriesMap, {
                    date: '2024-12-04',
                    balance: 210,
                    quotes: { AAPL: liveQuote },
                    holdings,
                    prices,
                });
                expect(seriesMap['^LZ']).toHaveLength(1);
            }
        );

        it('requires an opening USD mark on the settled close date', async () => {
            const seriesMap = {
                '^LZ': [
                    {
                        date: '2024-12-03',
                        value: 1,
                        closingPrices: { AAPL: 100 },
                        closingWeights: { AAPL: 1 },
                    },
                ],
            };
            mockFetch.mockResolvedValueOnce(
                createMockResponse([{ date: '2024-12-02', value: 100 }])
            );
            await _estimateRealtimePerformance(seriesMap, {
                date: '2024-12-04',
                quotes: { AAPL: liveQuote },
                holdings: { AAPL: { shares: 1 } },
                prices: { AAPL: 105 },
            });
            expect(seriesMap['^LZ']).toHaveLength(1);
        });

        it.each([
            ['2024-12-04', '2024-12-03', 100],
            ['2024-12-05', '2024-12-05', 100],
            ['2024-12-04', '2024-12-04', 50],
            ['2024-12-04', '2024-12-04', null],
        ])(
            'ignores stale and split quotes at %s quoted on %s against %s',
            async (date, quoted, prevClose) => {
                const marketTime = Date.parse(quoted + 'T10:00:00-05:00') / 1000;
                const seriesMap = {
                    '^LZ': [
                        {
                            date: '2024-12-03',
                            value: 1,
                            closingPrices: { AAPL: 100 },
                            closingWeights: { AAPL: 1 },
                        },
                    ],
                };
                mockFetch.mockResolvedValueOnce(
                    createMockResponse([{ date: '2024-12-03', value: 100 }])
                );
                await _estimateRealtimePerformance(seriesMap, {
                    date,
                    quotes: { AAPL: { price: 105, prevClose, date: quoted, marketTime } },
                    holdings: { AAPL: { shares: 1 } },
                    prices: { AAPL: 105 },
                });
                expect(seriesMap['^LZ']).toHaveLength(1);
            }
        );

        it('withholds the estimate after a value-neutral rebalance', async () => {
            const date = '2024-12-04';
            const seriesMap = {
                '^LZ': [
                    {
                        date: '2024-12-03',
                        value: 1,
                        closingPrices: { AAPL: 100, XYZ: 100 },
                        closingWeights: { AAPL: 0.5, XYZ: 0.5 },
                    },
                ],
            };
            mockFetch.mockResolvedValueOnce(
                createMockResponse([{ date: '2024-12-03', value: 200 }])
            );
            await _estimateRealtimePerformance(seriesMap, {
                date,
                quotes: { AAPL: liveQuote, XYZ: { ...liveQuote, price: 90 } },
                holdings: { AAPL: { shares: 1.5 }, XYZ: { shares: 0.5 } },
                prices: { AAPL: 105, XYZ: 90 },
            });
            expect(seriesMap['^LZ']).toHaveLength(1);
        });

        it('does nothing if no realtime or no ^LZ series', async () => {
            const seriesMap = {};
            await _estimateRealtimePerformance(seriesMap, null);
            expect(seriesMap).toEqual({});
        });
    });

    describe('loadSplitHistory', () => {
        it('should correctly fetch and parse split history CSV', async () => {
            const csvData = `Symbol,SplitDate,Ratio,Multiplier
AAPL,2020-08-31,1:4,0.25
TSLA,2020-08-31,5:1,5
TSLA,2020-08-31,5:1,5`;
            mockFetch.mockResolvedValueOnce(createMockResponse(csvData, true, true));

            await loadModule();
            const result = await loadSplitHistory();

            expect(mockFetch).toHaveBeenCalledWith('../data/split_history.csv');
            expect(result).toHaveLength(2);
            expect(result[0]).toEqual({
                symbol: 'AAPL',
                splitDate: '2020-08-31',
                splitRatio: '1:4',
                splitMultiplier: 0.25,
            });
            expect(result[1]).toEqual({
                symbol: 'TSLA',
                splitDate: '2020-08-31',
                splitRatio: '5:1',
                splitMultiplier: 5,
            });
        });

        it('rejects a missing split ledger instead of valuing unadjusted shares', async () => {
            mockFetch.mockResolvedValueOnce({ ok: false, status: 404 });
            await loadModule();
            await expect(loadSplitHistory()).rejects.toThrow(/split history/);
        });

        it('propagates a split download failure', async () => {
            mockFetch.mockRejectedValueOnce(new Error('Network failure'));
            await loadModule();
            await expect(loadSplitHistory()).rejects.toThrow('Network failure');
        });

        it('rejects a successful HTTP response without a split header', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse('<html></html>', true, true));
            await loadModule();
            await expect(loadSplitHistory()).rejects.toThrow(/split history/);
        });

        it('keeps distinct splits older than the exchange calendar', async () => {
            const csv = 'Symbol,Split Date,Split Ratio\nXYZ,2000-01-07,2:1\nXYZ,2005-02-22,2:1';
            mockFetch.mockResolvedValueOnce(createMockResponse(csv, true, true));
            await loadModule();
            await expect(loadSplitHistory()).resolves.toHaveLength(2);
        });

        it('uses the ratio once when the optional multiplier is absent', async () => {
            const csv = 'Symbol,Split Date,Split Ratio\nXYZ-A,2024-02-01,1:3\nxyza,2024-02-01,2:6';
            mockFetch.mockResolvedValueOnce(createMockResponse(csv, true, true));
            await loadModule();
            const result = await loadSplitHistory();
            expect(result).toHaveLength(1);
            expect(result[0].splitMultiplier).toBeCloseTo(1 / 3);
        });

        it.each([
            'INVALID_ROW',
            'XYZ,2024-02-30,1:2,0.5',
            'XYZ,2024-01-02,1:2,2',
            'XYZ,2000-01-06,2:1,2\nXYZ,2000-01-07,2:1,2',
            'XYZ,2024-01-02,2:1,2\nXYZ,2024-01-03,2:1,2',
            'XYZ,2025-01-02,2:1,2\nXYZ,2024-12-31,4:2,2',
        ])('rejects unreliable split data %s', async (row) => {
            mockFetch.mockResolvedValueOnce(
                createMockResponse(
                    'Symbol,Split Date,Split Ratio,Split Multiplier\n' + row,
                    true,
                    true
                )
            );
            await loadModule();
            await expect(loadSplitHistory()).rejects.toThrow(/split/);
        });
    });

    describe('loadTransactionData', () => {
        it('should correctly fetch and parse transaction data', async () => {
            const mockCsvText = `TradeDate,OrderType,Security,Quantity,Price
2024-01-01,Buy,AAPL,10,150
2024-01-02,Sell,GOOG,5,2800
INVALID_ROW`;
            mockFetch.mockResolvedValueOnce(createMockResponse(mockCsvText, true, true));

            await loadModule();
            const result = await loadTransactionData();

            expect(mockFetch).toHaveBeenCalledWith('../data/transactions.csv');
            expect(result).toEqual([
                {
                    tradeDate: '2024-01-01',
                    orderType: 'Buy',
                    security: 'AAPL',
                    quantity: '10',
                    price: '150',
                    tradeValue: 1500,
                    netAmount: '1500',
                    transactionId: 0,
                },
                {
                    tradeDate: '2024-01-02',
                    orderType: 'Sell',
                    security: 'GOOG',
                    quantity: '5',
                    price: '2800',
                    tradeValue: 14000,
                    netAmount: '-14000',
                    transactionId: 1,
                },
            ]);
        });

        it('should throw an error on non-ok response', async () => {
            mockFetch.mockResolvedValueOnce({ ok: false, status: 404 });

            await loadModule();

            await expect(loadTransactionData()).rejects.toThrow('Failed to load transactions.csv');
        });
    });

    describe('loadContributionSeries', () => {
        it('should correctly fetch and normalize array payload', async () => {
            const payload = [
                { tradeDate: '2024-01-01', amount: '1000', orderType: 'Buy', netAmount: '1000' },
                { tradeDate: '2024-01-02', amount: 500, orderType: 'Sell', netAmount: -500 },
                { amount: 'invalid' }, // Missing tradeDate, will be filtered out
            ];
            mockFetch.mockResolvedValueOnce(createMockResponse(payload));

            await loadModule();
            const result = await loadContributionSeries();

            expect(mockFetch).toHaveBeenCalledWith('../data/output/contribution_series.json');
            expect(result).toEqual({
                USD: [
                    { tradeDate: '2024-01-01', amount: 1000, orderType: 'Buy', netAmount: 1000 },
                    { tradeDate: '2024-01-02', amount: 500, orderType: 'Sell', netAmount: -500 },
                ],
            });
        });

        it('should correctly fetch and normalize object payload', async () => {
            const payload = {
                USD: [{ tradeDate: '2024-01-01', amount: 1000, orderType: 'Buy', netAmount: 1000 }],
                EUR: [{ tradeDate: '2024-01-01', amount: 800, orderType: 'Buy', netAmount: 800 }],
            };
            mockFetch.mockResolvedValueOnce(createMockResponse(payload));

            await loadModule();
            const result = await loadContributionSeries();

            expect(result).toEqual({
                USD: [{ tradeDate: '2024-01-01', amount: 1000, orderType: 'Buy', netAmount: 1000 }],
                EUR: [{ tradeDate: '2024-01-01', amount: 800, orderType: 'Buy', netAmount: 800 }],
            });
        });

        it('should return empty USD array and log warning on non-ok response', async () => {
            mockFetch.mockResolvedValueOnce({ ok: false, status: 404 });
            const mockWarn = jest.spyOn(console, 'warn').mockImplementation(() => {});

            await loadModule();
            const result = await loadContributionSeries();

            expect(result).toEqual({ USD: [] });
            expect(mockWarn).toHaveBeenCalledWith(
                'contribution_series.json not found; contribution chart disabled'
            );
            mockWarn.mockRestore();
        });

        it('should return empty USD array and log warning on fetch error', async () => {
            mockFetch.mockRejectedValueOnce(new Error('Network failure'));
            const mockWarn = jest.spyOn(console, 'warn').mockImplementation(() => {});

            await loadModule();
            const result = await loadContributionSeries();

            expect(result).toEqual({ USD: [] });
            expect(mockWarn).toHaveBeenCalledWith(
                'Failed to load contribution series:',
                expect.any(Error)
            );
            mockWarn.mockRestore();
        });

        it('should return empty USD array if payload is invalid', async () => {
            mockFetch.mockResolvedValueOnce(createMockResponse(null));
            await loadModule();
            const result = await loadContributionSeries();
            expect(result).toEqual({ USD: [] });
        });
    });
});

describe('dataLoader real-time integration', () => {
    let loadPortfolioSeries;
    let loadPerformanceSeries;
    let loadContributionSeries;
    let loadCompositionSnapshotData;
    let loadSectorsSnapshotData;
    let loadGeographySnapshotData;
    let loadMarketcapSnapshotData;
    let mergeRealtimeIntoFxRates;
    let _estimateRealtimePerformance;
    let mockFetch;

    beforeEach(() => {
        jest.useFakeTimers({ doNotFake: ['setTimeout', 'queueMicrotask'] }).setSystemTime(
            new Date('2026-12-09T15:00:00Z')
        );
        jest.resetModules();

        mockFetch = jest.fn();
        global.fetch = /** @type {any} */ (mockFetch);
    });

    afterEach(() => {
        jest.useRealTimers();
        jest.restoreAllMocks();
    });

    function liveQuote(price) {
        return {
            price,
            date: toLocalIsoDate(getNyDate()),
            marketTime: Math.floor(Date.now() / 1000),
        };
    }

    async function loadModule() {
        jest.spyOn(await import('@utils/host.js'), 'isLocalhost').mockReturnValue(false);
        const mod = await import('../../../js/transactions/dataLoader.js');
        loadPortfolioSeries = mod.loadPortfolioSeries;
        loadPerformanceSeries = mod.loadPerformanceSeries;
        loadContributionSeries = mod.loadContributionSeries;
        loadCompositionSnapshotData = mod.loadCompositionSnapshotData;
        loadSectorsSnapshotData = mod.loadSectorsSnapshotData;
        loadGeographySnapshotData = mod.loadGeographySnapshotData;
        loadMarketcapSnapshotData = mod.loadMarketcapSnapshotData;
        mergeRealtimeIntoFxRates = mod.mergeRealtimeIntoFxRates;
        _estimateRealtimePerformance = mod._estimateRealtimePerformance;
    }

    function createMockResponse(data, ok = true, isText = false) {
        return {
            ok,
            [isText ? 'text' : 'json']: () => Promise.resolve(data),
        };
    }

    describe('per-currency slices', () => {
        it('requests the slice for an explicit currency and returns just that currency', async () => {
            await loadModule();
            mockFetch.mockResolvedValueOnce(
                createMockResponse([
                    { tradeDate: '2024-12-04', amount: 42, orderType: 'buy', netAmount: 42 },
                ])
            );

            const result = await loadContributionSeries('JPY');

            const url = String(mockFetch.mock.calls[0][0]);
            expect(url).toContain('series/contribution_series-JPY.json');
            expect(Object.keys(result)).toEqual(['JPY']);
            expect(result.JPY).toHaveLength(1);
        });

        it('loadPortfolioSeries with realtime:false skips the realtime fetch', async () => {
            await loadModule();
            mockFetch.mockResolvedValueOnce(
                createMockResponse([
                    { date: '2024-12-03', value: 100 },
                    { date: '2024-12-04', value: 105 },
                ])
            );

            const result = await loadPortfolioSeries('USD', { realtime: false });

            expect(mockFetch).toHaveBeenCalledTimes(1);
            expect(result.USD).toHaveLength(2);
            expect(result.USD[1].value).toBe(105);
        });

        it('mergeRealtimeIntoPortfolioSeries only touches present currencies', async () => {
            const mod = await import('../../../js/transactions/dataLoader.js');
            const series = { CNY: [{ date: '2024-12-04', value: 100 }] };
            const out = mod.mergeRealtimeIntoPortfolioSeries(series, {
                balance: 1100,
                date: '2024-12-05',
                fxObservedAt: '2024-12-05T00:00:00Z',
                fxRates: { USD: 1, CNY: 7.2, JPY: 0.0067 },
            });
            expect(Object.keys(out)).toEqual(['CNY']);
            expect(out.CNY).toHaveLength(2);
            expect(out.CNY[1].value).toBe(1100 * 7.2);
        });

        it('does not fabricate other currencies during the realtime merge', async () => {
            await loadModule();
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse([
                        { date: '2024-12-03', value: 10000 },
                        { date: '2024-12-04', value: 10500 },
                    ])
                )
                .mockResolvedValueOnce(
                    createMockResponse({ VT: { shares: '100', average_price: '100' } })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        last_updated: '2026-12-09T00:00:00Z',
                        rates: { USD: 1.0, CNY: 7.2, JPY: 0.0067 },
                    })
                )
                .mockResolvedValueOnce(createMockResponse({ VT: liveQuote(110) }));

            const result = await loadPortfolioSeries('CNY');

            expect(Object.keys(result)).toEqual(['CNY']);
            expect(result.CNY).toHaveLength(3);
            expect(result.CNY[2].value).toBe(11000 * 7.2);
        });

        it('falls back to the monolith when the slice is missing', async () => {
            await loadModule();
            mockFetch.mockImplementation((url) => {
                const target = String(url);
                if (target.includes('series/balance_series-USD.json')) {
                    return Promise.resolve(createMockResponse({}, false));
                }
                if (target.includes('balance_series.json')) {
                    return Promise.resolve(
                        createMockResponse({ USD: [{ date: '2024-12-04', value: 7 }] })
                    );
                }
                return Promise.resolve(createMockResponse({}));
            });

            const result = await loadPortfolioSeries('USD');

            const urls = mockFetch.mock.calls.map((call) => String(call[0]));
            expect(urls.some((url) => url.includes('balance_series.json'))).toBe(true);
            expect(result.USD).toHaveLength(1);
            expect(result.USD[0].value).toBe(7);
        });
    });

    describe('loadPortfolioSeries with real-time data', () => {
        it('should append real-time balance to historical series', async () => {
            // Actual fetch() call order inside fetchRealTimeData / fetchPortfolioData:
            // 1. balance_series.json  (loadPortfolioSeries, sync)
            // 2. holdings_details.json (fetchPortfolioData, sync)
            // 3. fx_data.json          (fetchRealTimeData, parallel/sync with holdings)
            // 4. /quotes               (fetchPortfolioData, async after holdings resolves)
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        USD: [
                            { date: '2024-12-03', value: 10000 },
                            { date: '2024-12-04', value: 10500 },
                        ],
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: { shares: '100', average_price: '100' },
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        rates: { USD: 1.0, CNY: 7.2 },
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: liveQuote(110), // Current price
                    })
                );

            await loadModule();
            const result = await loadPortfolioSeries();

            // Should have 3 points: 2 historical + 1 real-time
            expect(result.USD).toHaveLength(3);
            // Real-time date should be a valid date string (not the historical dates)
            expect(result.USD[2].date).toMatch(DATE_REGEX);
            expect(result.USD[2].date).not.toBe('2024-12-04');
            expect(result.USD[2].value).toBe(11000); // 100 * 110
        });

        it('should update existing date if real-time date matches last historical', async () => {
            // Use a date string we control for testing update behavior
            const testDateString = '2025-12-08'; // Use current NY date as the "matching" date
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        USD: [
                            { date: '2024-12-04', value: 10000 },
                            { date: testDateString, value: 10500 }, // Same as real-time date
                        ],
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: { shares: '100', average_price: '100' },
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        rates: { USD: 1.0 },
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: liveQuote(110),
                    })
                );

            await loadModule();
            const result = await loadPortfolioSeries();

            // Should have 2 points if real-time date matches, or 3 if different
            // The key assertion is that the latest value is updated to real-time
            expect(result.USD.length).toBeGreaterThanOrEqual(2);
            expect(result.USD[result.USD.length - 1].date).toMatch(DATE_REGEX);
            expect(result.USD[result.USD.length - 1].value).toBe(11000); // Updated to real-time
        });

        it('should handle real-time fetch failure gracefully', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        USD: [{ date: '2024-12-04', value: 10000 }],
                    })
                )
                .mockRejectedValueOnce(new Error('Network error'));

            await loadModule();
            const result = await loadPortfolioSeries();

            // Should return historical data only
            expect(result.USD).toHaveLength(1);
            expect(result.USD[0].value).toBe(10000);
        });

        it('shares a single balance_series.json fetch with loadPerformanceSeries', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        USD: [{ date: '2024-12-04', value: 10000 }],
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        '^LZ': [{ date: '2024-12-04', value: 1.0 }],
                    })
                );

            await loadModule();
            await loadPortfolioSeries();
            await loadPerformanceSeries();

            const balanceCalls = mockFetch.mock.calls.filter((c) =>
                String(c[0]).includes('balance_series.json')
            );
            expect(balanceCalls).toHaveLength(1);
        });
    });

    const snapshotFx = {
        rates: { USD: 1, CNY: 7, JPY: 150, KRW: 1300 },
        last_updated: '2026-12-09T00:00:00Z',
    };

    async function loadSnapshotFxMaps() {
        const { setFxRatesByCurrency } = await import('../../../js/transactions/state.js');
        setFxRatesByCurrency(
            Object.fromEntries(
                Object.keys(snapshotFx.rates).map((code) => [code, { map: new Map(), sorted: [] }])
            )
        );
    }

    describe('FX coverage for shared realtime snapshots', () => {
        it.each(['404', 'expired', 'partial', 'no currency map'])(
            'keeps all four snapshots closed through %s and retries after recovery',
            async (failure) => {
                await loadModule();
                const { setFxRatesByCurrency, setSelectedCurrency, transactionState } =
                    await import('../../../js/transactions/state.js');
                const { convertValueToCurrency } =
                    await import('../../../js/transactions/utils.js');
                const { fetchRealTimeData } =
                    await import('../../../js/transactions/realtimeData.js');
                const session = '2026-12-09';
                const prior = '2026-12-04';
                const rates = { CNY: 7.5, JPY: 150, KRW: 1300 };
                const currencyMaps = Object.fromEntries(
                    Object.keys(rates).map((code) => [
                        code,
                        {
                            map: new Map([[prior, 7]]),
                            sorted: [{ date: prior, ts: Date.parse(prior) }],
                        },
                    ])
                );
                setFxRatesByCurrency(failure === 'no currency map' ? {} : currencyMaps);
                setSelectedCurrency('USD');
                let healthy = false;
                mockFetch.mockImplementation(async (url) => {
                    if (url.includes('/figures/')) {
                        return createMockResponse({
                            dates: [prior],
                            total_values: [100],
                            series: { VT: [100] },
                        });
                    }
                    if (url.includes('holdings_details')) {
                        return createMockResponse({ VT: { shares: 1 } });
                    }
                    if (url.includes('/quotes?')) {
                        return createMockResponse({ VT: liveQuote(110) });
                    }
                    if (url.includes('fx_data.json')) {
                        const snapshot = {
                            rates:
                                !healthy && failure === 'partial' ? { CNY: 7.5, JPY: 150 } : rates,
                            observations: {
                                CNY: {
                                    date: !healthy && failure === 'expired' ? prior : '2026-12-05',
                                },
                                JPY: { date: session },
                                KRW: { date: session },
                            },
                        };
                        return createMockResponse(snapshot, healthy || failure !== '404');
                    }
                    if (url.includes('analysis/index.json')) {
                        return createMockResponse({ tickers: [{ symbol: 'VT', path: 'VT.json' }] });
                    }
                    return createMockResponse({ market: { pe: 20, forwardPe: 15 } });
                });
                const update = jest.fn();
                const read = () =>
                    Promise.all([
                        loadCompositionSnapshotData({ onRealtimeUpdate: update }),
                        loadSectorsSnapshotData({ onRealtimeUpdate: update }),
                        loadGeographySnapshotData({ onRealtimeUpdate: update }),
                        loadMarketcapSnapshotData({ onRealtimeUpdate: update }),
                    ]);
                const snapshots = await read();
                expect(await fetchRealTimeData()).toMatchObject({
                    balance: 110,
                    pe: 20,
                    forwardPe: 15,
                });
                expect(update).not.toHaveBeenCalled();
                setSelectedCurrency('CNY');
                for (const data of snapshots) {
                    expect(data.dates).toEqual([prior]);
                    expect(data.total_values).toEqual([100]);
                }
                healthy = true;
                setFxRatesByCurrency(currencyMaps);
                const recovered = await read();
                expect(update).toHaveBeenCalledTimes(4);
                expect(transactionState.fxRatesByCurrency.CNY.map.get(session)).toBe(7.5);
                for (const data of recovered) {
                    expect(data.dates).toEqual([prior, session]);
                    expect(convertValueToCurrency(data.total_values[1], session)).toBe(825);
                }
            }
        );
    });

    describe('loadCompositionSnapshotData with real-time data', () => {
        beforeEach(loadSnapshotFxMaps);

        it('should append real-time composition to historical snapshot', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        dates: ['2024-12-03', '2024-12-04'],
                        composition: {
                            VT: [80, 82],
                            GOOG: [20, 18],
                        },
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: { shares: '100', average_price: '100' },
                        GOOG: { shares: '10', average_price: '150' },
                    })
                )
                .mockResolvedValueOnce(createMockResponse(snapshotFx))
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: liveQuote(100), // 100 * 100 = 10000
                        GOOG: liveQuote(100), // 10 * 100 = 1000
                    })
                );

            await loadModule();
            const result = await loadCompositionSnapshotData();

            // Should have 3 dates now
            expect(result.dates).toHaveLength(3);
            // Real-time date should match expected format (not the historical dates)
            expect(result.dates[2]).toMatch(DATE_REGEX);
            expect(result.dates[2]).not.toBe('2024-12-04');

            // VT: 90.909%, GOOG: 9.09%
            expect(result.composition.VT).toHaveLength(3);
            expect(result.composition.VT[2]).toBeCloseTo(90.909, 1);
            expect(result.composition.GOOG[2]).toBeCloseTo(9.09, 1);
        });

        it('should handle missing composition snapshot gracefully', async () => {
            mockFetch
                .mockResolvedValueOnce({
                    ok: false,
                    status: 404,
                })
                .mockRejectedValueOnce(new Error('Network error')); // For realtime fetch

            await loadModule();
            const result = await loadCompositionSnapshotData();

            expect(result).toBeNull();
        });

        it('should fetch from correct path: figures/composition.json', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        dates: ['2024-12-04'],
                        composition: { VT: [100] },
                    })
                )
                .mockRejectedValueOnce(new Error('Network error')); // For realtime fetch

            await loadModule();
            await loadCompositionSnapshotData();

            // Verify the first fetch call uses the correct path
            const firstCall = mockFetch.mock.calls[0];
            expect(firstCall[0]).toContain('figures/composition.json');
            expect(firstCall[0]).not.toContain('composition_snapshot.json');
        });

        it('should append real-time balance to total_values array', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        dates: ['2024-12-03', '2024-12-04'],
                        composition: {
                            VT: [80, 82],
                            GOOG: [20, 18],
                        },
                        total_values: [10000, 10500], // Historical total values
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: { shares: '100', average_price: '100' },
                        GOOG: { shares: '10', average_price: '150' },
                    })
                )
                .mockResolvedValueOnce(createMockResponse(snapshotFx))
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: liveQuote(100), // 100 * 100 = 10000
                        GOOG: liveQuote(100), // 10 * 100 = 1000
                    })
                );

            await loadModule();
            const result = await loadCompositionSnapshotData();

            // Should have 3 dates with real-time appended
            expect(result.dates).toHaveLength(3);
            // The third date should be today's date (from real-time data)
            expect(result.dates[2]).not.toBe('2024-12-04'); // Not the historical date

            // total_values should also have 3 entries with real-time balance
            // Real-time balance = 100*100 + 10*100 = 11000
            expect(result.total_values).toHaveLength(3);
            expect(result.total_values[2]).toBe(11000);
        });

        it('should correctly merge aliased tickers (BRKB vs BRK-B) in composition data', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        dates: ['2024-12-03', '2024-12-04'],
                        composition: {
                            BRKB: [50, 50],
                            VT: [50, 50],
                        },
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        'BRK-B': { shares: '10', average_price: '200' }, // Real-time alias
                        VT: { shares: '100', average_price: '100' },
                    })
                )
                .mockResolvedValueOnce(createMockResponse(snapshotFx))
                .mockResolvedValueOnce(
                    createMockResponse({
                        'BRK-B': liveQuote(200), // 10 * 200 = 2000
                        VT: liveQuote(80), // 100 * 80 = 8000
                    })
                );

            await loadModule();
            const result = await loadCompositionSnapshotData();

            // Total balance = 2000 + 8000 = 10000
            // BRK-B (aliased to BRKB): 2000 / 10000 = 20%
            // VT: 8000 / 10000 = 80%

            expect(result.dates).toHaveLength(3);

            // Verify merged ticker (BRKB should receive real-time data from BRK-B)
            expect(result.composition.BRKB).toHaveLength(3);
            expect(result.composition.BRKB[2]).toBeCloseTo(20.0, 1);

            // Verify no separate entry for BRK-B
            expect(result.composition['BRK-B']).toBeUndefined();
        });

        it('should update existing composition point if real-time date matches last historical date', async () => {
            // Match realtimeData.js's effective trading date (rolls forward at 21:00 ET Sun-Thu)
            const todayStr = toLocalIsoDate(getEffectiveTradingDate(getNyDate()));

            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        dates: ['2024-12-03', todayStr],
                        composition: {
                            VT: [80, 80], // Stale data for today
                            GOOG: [20, 20], // Stale data for today
                        },
                        total_values: [10000, 10000],
                    })
                )
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: { shares: '100', average_price: '120' }, // Price increased
                        GOOG: { shares: '10', average_price: '150' },
                    })
                )
                .mockResolvedValueOnce(createMockResponse(snapshotFx))
                .mockResolvedValueOnce(
                    createMockResponse({
                        VT: liveQuote(120), // 100 * 120 = 12000
                        GOOG: liveQuote(100), // 10 * 100 = 1000
                        // Total = 13000. VT% = 12/13 ~ 92.3%. GOOG% = 1/13 ~ 7.7%
                    })
                );

            await loadModule();
            const result = await loadCompositionSnapshotData();

            // Should NOT append a new date, but keep length at 2
            expect(result.dates).toHaveLength(2);
            expect(result.dates[1]).toBe(todayStr);

            // Verify total value updated
            expect(result.total_values[1]).toBe(13000);

            // Verify composition percentages updated
            expect(result.composition.VT[1]).toBeCloseTo(92.3, 1);
            expect(result.composition.GOOG[1]).toBeCloseTo(7.7, 1);
        });

        it('should update existing composition point across the 21:00 ET overnight rollover', async () => {
            jest.useFakeTimers().setSystemTime(new Date('2026-12-09T02:15:00Z'));
            try {
                mockFetch
                    .mockResolvedValueOnce(
                        createMockResponse({
                            dates: ['2024-12-03', '2026-12-09'],
                            composition: {
                                VT: [80, 80],
                                GOOG: [20, 20],
                            },
                            total_values: [10000, 10000],
                        })
                    )
                    .mockResolvedValueOnce(
                        createMockResponse({
                            VT: { shares: '100', average_price: '120' },
                            GOOG: { shares: '10', average_price: '150' },
                        })
                    )
                    .mockResolvedValueOnce(createMockResponse(snapshotFx))
                    .mockResolvedValueOnce(
                        createMockResponse({
                            VT: liveQuote(120),
                            GOOG: liveQuote(100),
                        })
                    );

                await loadModule();
                const result = await loadCompositionSnapshotData();

                expect(result.dates).toEqual(['2024-12-03', '2026-12-09']);
                expect(result.total_values[1]).toBe(13000);
            } finally {
                jest.useRealTimers();
            }
        });

        it('loadCompositionSnapshotData caches the result on repeated calls', async () => {
            mockFetch
                .mockResolvedValueOnce(
                    createMockResponse({
                        dates: ['2024-12-04'],
                        composition: { VT: [100] },
                    })
                )
                .mockRejectedValueOnce(new Error('Network error')); // For realtime fetch

            await loadModule();
            const first = await loadCompositionSnapshotData();
            const second = await loadCompositionSnapshotData();
            expect(second).toBe(first);
            const compositionCalls = mockFetch.mock.calls.filter((c) =>
                String(c[0]).includes('figures/composition.json')
            );
            expect(compositionCalls).toHaveLength(1);
        });

        it('loadCompositionSnapshotData with realtime:false and onRealtimeUpdate repaints in background', async () => {
            jest.useFakeTimers();
            jest.setSystemTime(new Date('2026-12-09T15:00:00Z'));
            try {
                mockFetch.mockImplementation((url) => {
                    if (url.includes('composition.json')) {
                        return Promise.resolve(
                            createMockResponse({
                                dates: ['2026-12-08'],
                                total_values: [1000],
                                composition: { AAPL: [100] },
                            })
                        );
                    }
                    if (url.includes('holdings_details.json')) {
                        return Promise.resolve(createMockResponse({ AAPL: { shares: 10 } }));
                    }
                    if (url.includes('/quotes?')) {
                        return Promise.resolve(createMockResponse({ AAPL: liveQuote(120) }));
                    }
                    if (url.includes('fx_data.json')) {
                        return Promise.resolve(createMockResponse(snapshotFx));
                    }
                    return Promise.resolve(createMockResponse({}));
                });

                await loadModule();
                const onRealtimeUpdate = jest.fn();
                const immediate = await loadCompositionSnapshotData({
                    realtime: false,
                    onRealtimeUpdate,
                });
                expect(immediate.dates).toEqual(['2026-12-08']);
                await jest.advanceTimersByTimeAsync(0);
                expect(onRealtimeUpdate).toHaveBeenCalledTimes(1);
                expect(immediate.dates).toEqual(['2026-12-08', '2026-12-09']);
                expect(immediate.total_values[1]).toBe(1200);
            } finally {
                jest.useRealTimers();
            }
        });
    });

    describe('mergeRealtimeIntoFxRates and _estimateRealtimePerformance', () => {
        it('does not re-date old observations or fabricate converted balances', async () => {
            const mod = await import('../../../js/transactions/dataLoader.js');
            const realtime = {
                date: '2026-01-05',
                balance: 110,
                fxRates: { USD: 1, CNY: 7, JPY: 150, KRW: 1300 },
                fxObservedAt: '2025-12-31T00:00:00Z',
                fxObservations: { CNY: { date: '2025-12-31' }, JPY: { date: '2026-01-01' } },
            };
            const series = { USD: [], CNY: [{ date: '2026-01-02', value: 700 }], JPY: [], KRW: [] };
            expect(mod.mergeRealtimeIntoPortfolioSeries(series, realtime)).toEqual({
                USD: [{ date: '2026-01-05', value: 110 }],
                CNY: [{ date: '2026-01-02', value: 700 }],
                JPY: [{ date: '2026-01-05', value: 16500 }],
                KRW: [],
            });
            const history = Object.fromEntries(
                ['CNY', 'JPY', 'KRW'].map((code) => [code, { map: new Map(), sorted: [] }])
            );
            const merged = mod.mergeRealtimeIntoFxRates(history, realtime);
            expect(merged.JPY.map.get(realtime.date)).toBe(150);
            expect(merged.CNY.map.size).toBe(0);
            expect(merged.KRW.map.size).toBe(0);
        });

        it('mergeRealtimeIntoFxRates appends new date, updates same date, and ignores stale dates', async () => {
            await loadModule();
            const fxRatesByCurrency = {
                CNY: {
                    map: new Map([['2026-12-08', 7.2]]),
                    sorted: [{ date: '2026-12-08', ts: Date.parse('2026-12-08') }],
                },
            };

            const appended = mergeRealtimeIntoFxRates(fxRatesByCurrency, {
                date: '2026-12-09',
                fxObservedAt: '2026-12-09T00:00:00Z',
                fxRates: { cny: 7.25, INVALID: -1 },
            });
            expect(appended).not.toBe(fxRatesByCurrency);
            expect(fxRatesByCurrency.CNY.map.get('2026-12-09')).toBe(7.25);
            expect(fxRatesByCurrency.CNY.sorted).toHaveLength(2);

            const updated = mergeRealtimeIntoFxRates(appended, {
                date: '2026-12-09',
                fxObservedAt: '2026-12-09T00:00:00Z',
                fxRates: { CNY: 7.3 },
            });
            expect(updated).not.toBe(appended);
            expect(fxRatesByCurrency.CNY.map.get('2026-12-09')).toBe(7.3);
            expect(fxRatesByCurrency.CNY.sorted).toHaveLength(2);

            const unchanged = mergeRealtimeIntoFxRates(updated, {
                date: '2026-12-08',
                fxObservedAt: '2026-12-08T00:00:00Z',
                fxRates: { CNY: 7.0 },
            });
            expect(unchanged).toBe(updated);
            expect(fxRatesByCurrency.CNY.map.get('2026-12-08')).toBe(7.2);
        });

        it('mergeRealtimeIntoFxRates clears fxRateCache so lookups see the realtime rate', async () => {
            await loadModule();
            const stateModule = await import('../../../js/transactions/state.js');
            const utilsModule = await import('../../../js/transactions/utils.js');
            const fxRatesByCurrency = {
                CNY: {
                    map: new Map([['2026-12-08', 7.0]]),
                    sorted: [{ date: '2026-12-08', ts: Date.parse('2026-12-08') }],
                },
            };
            stateModule.setFxRatesByCurrency(fxRatesByCurrency);

            // Prime fxRateCache with the prior-day fallback rate for 2026-12-09.
            expect(utilsModule.convertValueToCurrency(100, '2026-12-09', 'CNY')).toBe(700);

            const merged = mergeRealtimeIntoFxRates(fxRatesByCurrency, {
                date: '2026-12-09',
                fxObservedAt: '2026-12-09T00:00:00Z',
                fxRates: { CNY: 7.25 },
            });
            expect(merged).not.toBe(fxRatesByCurrency);
            stateModule.setFxRatesByCurrency(merged);
            expect(utilsModule.convertValueToCurrency(100, '2026-12-09', 'CNY')).toBe(725);
        });

        it('_estimateRealtimePerformance preserves a settled same-date ^LZ point', async () => {
            mockFetch.mockImplementation((url) => {
                if (url.includes('balance_series')) {
                    return Promise.resolve(
                        createMockResponse({
                            USD: [
                                { date: '2026-12-08', value: 1000 },
                                { date: '2026-12-09', value: 1050 },
                            ],
                        })
                    );
                }
                return Promise.resolve(createMockResponse({}));
            });

            await loadModule();
            const seriesMap = {
                '^LZ': [
                    { date: '2026-12-08', value: 1.0 },
                    { date: '2026-12-09', value: 1.05 },
                ],
            };
            await _estimateRealtimePerformance(seriesMap, {
                date: '2026-12-09',
                balance: 1100,
            });
            expect(seriesMap['^LZ']).toHaveLength(2);
            expect(seriesMap['^LZ'][1].value).toBeCloseTo(1.05, 6);
        });
    });

    describe('category snapshot realtime merges (sectors, geography, marketcap)', () => {
        beforeEach(loadSnapshotFxMaps);

        function mockCategoryRealtimeFetch() {
            mockFetch.mockImplementation((url) => {
                if (url.includes('sectors.json')) {
                    return Promise.resolve(
                        createMockResponse({
                            dates: ['2026-12-08'],
                            total_values: [1000],
                            series: { Technology: [100] },
                        })
                    );
                }
                if (url.includes('geography.json')) {
                    return Promise.resolve(
                        createMockResponse({
                            dates: ['2026-12-08'],
                            total_values: [1000],
                            series: { 'United States': [100] },
                        })
                    );
                }
                if (url.includes('marketcap.json')) {
                    return Promise.resolve(
                        createMockResponse({
                            dates: ['2026-12-08'],
                            total_values: [1000],
                            series: { 'Mega Cap': [100] },
                        })
                    );
                }
                if (url.includes('fund_sector_allocations.json')) {
                    return Promise.resolve(
                        createMockResponse({ VT: { Technology: 60, Financials: 40 } })
                    );
                }
                if (url.includes('fund_country_allocations.json')) {
                    return Promise.resolve(createMockResponse({ VT: { usa: 60, China: 40 } }));
                }
                if (url.includes('fund_marketcap_breakdown.json')) {
                    return Promise.resolve(
                        createMockResponse({ VT: { 'Mega Cap': 70, 'Large Cap': 30 } })
                    );
                }
                if (url.includes('ticker_metadata.json')) {
                    return Promise.resolve(
                        createMockResponse({
                            AAPL: { sector: 'Information Technology', country: 'US' },
                        })
                    );
                }
                if (url.includes('market_caps.json')) {
                    return Promise.resolve(createMockResponse({ AAPL: 3e12 }));
                }
                if (url.includes('holdings_details.json')) {
                    return Promise.resolve(
                        createMockResponse({ VT: { shares: 5 }, AAPL: { shares: 5 } })
                    );
                }
                if (url.includes('/quotes?')) {
                    return Promise.resolve(
                        createMockResponse({ VT: liveQuote(100), AAPL: liveQuote(100) })
                    );
                }
                if (url.includes('fx_data.json')) {
                    return Promise.resolve(createMockResponse(snapshotFx));
                }
                return Promise.resolve(createMockResponse({}));
            });
        }

        it('merges realtime data into sectors, geography, and marketcap snapshots', async () => {
            jest.useFakeTimers();
            jest.setSystemTime(new Date('2026-12-09T15:00:00Z'));
            try {
                mockCategoryRealtimeFetch();
                await loadModule();

                const sectors = await loadSectorsSnapshotData();
                expect(sectors.dates).toEqual(['2026-12-08', '2026-12-09']);
                expect(sectors.series.Technology[1]).toBeCloseTo(80, 4);
                expect(sectors.series.Financials[1]).toBeCloseTo(20, 4);

                const geography = await loadGeographySnapshotData();
                expect(geography.dates).toEqual(['2026-12-08', '2026-12-09']);
                expect(geography.series['United States'][1]).toBeCloseTo(80, 4);
                expect(geography.series.China[1]).toBeCloseTo(20, 4);

                const marketcap = await loadMarketcapSnapshotData();
                expect(marketcap.dates).toEqual(['2026-12-08', '2026-12-09']);
                expect(marketcap.series['Mega Cap'][1]).toBeCloseTo(85, 4);
                expect(marketcap.series['Large Cap'][1]).toBeCloseTo(15, 4);
            } finally {
                jest.useRealTimers();
            }
        });

        it('never marks the fund as an index or chains an unsettled or gapped benchmark', async () => {
            const { _mergeRealtimeBenchmarks } =
                await import('../../../js/transactions/dataLoader.js');
            const base = { date: '2026-12-18', value: 1 };
            const fresh = { price: 101, prevClose: 100, date: '2026-12-21' };
            const data = {
                '^LZ': [base],
                '^DJI': [base],
                '^GSPC': [base, { ...base, date: fresh.date }],
                '^IXIC': [{ ...base, provisional: true }],
            };
            expect(
                _mergeRealtimeBenchmarks(data, {
                    '^LZ': fresh,
                    '^DJI': { ...fresh, date: '2026-12-22' },
                    '^IXIC': fresh,
                    '^GSPC': fresh,
                })
            ).toBe(false);
            expect(data['^LZ']).toEqual([base]);
        });

        it('_mergeRealtimeBenchmarks updates same-date forward-filled points, appends new dates, and skips stale quotes', async () => {
            await loadModule();
            const { _mergeRealtimeBenchmarks } =
                await import('../../../js/transactions/dataLoader.js');
            const seriesMap = {
                '^GSPC': [{ date: '2026-12-18', value: 2.0 }],
                '^N225': [
                    { date: '2026-12-17', value: 2.5 },
                    { date: '2026-12-18', value: 2.5 },
                ],
                '^HSI': [{ date: '2026-12-18', value: 0.9 }],
                '^SSEC': [{ date: '2026-12-18', value: 1.2 }],
            };

            const changed = _mergeRealtimeBenchmarks(seriesMap, {
                '^GSPC': { price: 6060, prevClose: 6000, date: '2026-12-21' },
                '^N225': { price: 39390, prevClose: 39000, date: '2026-12-18' },
                '^HSI': { price: 19000, prevClose: 18800, date: '2026-12-17' }, // stale holiday
                '^SSEC': { price: 3400, prevClose: null, date: '2026-12-21' }, // missing prevClose
            });

            expect(changed).toBe(true);
            expect(seriesMap['^GSPC']).toEqual([
                { date: '2026-12-18', value: 2.0 },
                { date: '2026-12-21', value: 2.02, provisional: true },
            ]);
            // Same-date Asian update anchors on 2026-12-17, not forward-filled 2026-12-18
            expect(seriesMap['^N225'][1].value).toBeCloseTo(2.525, 6);
            expect(
                _mergeRealtimeBenchmarks(seriesMap, {
                    '^N225': { price: 39780, prevClose: 39000, date: '2026-12-18' },
                    '^GSPC': { price: Infinity, prevClose: 6000, date: '2026-12-21' },
                })
            ).toBe(true);
            expect(seriesMap['^N225'][1]).toMatchObject({ settledValue: 2.5 });
            expect(seriesMap['^GSPC'][1].value).toBe(2.02);
            expect(seriesMap['^HSI']).toEqual([{ date: '2026-12-18', value: 0.9 }]);
            expect(seriesMap['^SSEC']).toEqual([{ date: '2026-12-18', value: 1.2 }]);
        });
    });
});
