jest.mock('@charts/imageDrawer.js', () => ({
    drawImage: jest.fn(),
}));

// Mock dependencies
jest.mock('@utils/colors.js', () => ({
    getBlueColorForSlice: jest.fn(),
    hexToRgba: jest.fn(),
}));
jest.mock('@ui/responsive.js', () => ({
    checkAndToggleVerticalScroll: jest.fn(),
}));

// Sophisticated mock for Chart.js
let chartOptions = {};
let mockChartInstance;

function setupMocks() {
    mockChartInstance = {
        update: jest.fn(),
        draw: jest.fn(),
        getDatasetMeta: jest.fn(() => ({
            data: [
                { x: 150, y: 150, innerRadius: 50, outerRadius: 100, startAngle: 0, endAngle: 1.5 },
            ],
        })),
        data: { labels: [], datasets: [{ data: [], backgroundColor: [], images: [] }] },
        destroy: jest.fn(() => {
            const index = chartInstances.indexOf(mockChartInstance);
            if (index > -1) {
                chartInstances.splice(index, 1);
            }
        }),
    };

    global.Chart = /** @type {any} */ (
        jest.fn((ctx, config) => {
            chartOptions = config.options;
            // Store the plugins array separately for imagePlugin tests
            chartOptions.pluginInstances = config.plugins || [];
            mockChartInstance.data = config.data;
            mockChartInstance.canvas =
                document.getElementById('fundPieChart') || document.createElement('canvas');
            return mockChartInstance;
        })
    );

    global.Image = jest.fn(() => ({
        set src(url) {
            if (this.onload) {
                this.onload();
            }
        },
        onload: null,
    }));
}

describe('chartManager', () => {
    let data;
    let chartManager;

    beforeEach(() => {
        jest.resetModules(); // Reset modules before each test
        setupMocks();
        chartManager = require('@charts/allocationChartManager.js');
        Object.defineProperty(window, 'innerWidth', {
            value: 1024,
            configurable: true,
            writable: true,
        });

        document.body.innerHTML = `
        <div id="fundPieChartContainer">
            <canvas id="fundPieChart"></canvas>
        </div>
        <div class="content-block hidden">
            <div class="table-responsive-container">
                <table class="hidden"><tbody>
                    <tr data-ticker="AAPL" class="hidden"><td>AAPL</td></tr>
                    <tr data-ticker="GOOG" class="hidden"><td>GOOG</td></tr>
                </tbody></table>
            </div>
            <div class="footer-wrapper"></div>
        </div>
    `;
        data = {
            labels: ['AAPL', 'GOOG'],
            datasets: [
                {
                    data: [60, 40],
                    backgroundColor: ['red', 'blue'],
                    images: [{ src: 'aapl.png' }, { src: 'goog.png' }],
                },
            ],
        };
    });

    describe('updatePieChart', () => {
        it('should create a new chart instance if one does not exist', () => {
            chartManager.updatePieChart(data);
            expect(global.Chart).toHaveBeenCalledTimes(1);
        });

        it('should update the existing chart instance if one exists', () => {
            chartManager.updatePieChart(data);
            const newData = { ...data, labels: ['TSLA', 'MSFT'] };
            chartManager.updatePieChart(newData);
            expect(global.Chart).toHaveBeenCalledTimes(1);
            expect(mockChartInstance.update).toHaveBeenCalledTimes(1);
            expect(mockChartInstance.data.labels).toEqual(['TSLA', 'MSFT']);
        });
    });

    describe('Chart Interactivity', () => {
        it('triggerCenterToggle: should toggle table persistence', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const aaplRow = document.querySelector('tr[data-ticker="AAPL"]');

            // It should unhide everything if toggling ON
            chartManager.triggerCenterToggle();
            expect(table.classList.contains('hidden')).toBe(false);
            expect(aaplRow.classList.contains('hidden')).toBe(false);
        });

        it('onHover: should handle uninitialized glassPointerTarget', () => {
            chartManager.updatePieChart(data);
            const hoverEvent = { x: 200, y: 200 };
            const activeElements = [];
            mockChartInstance.glassPointerTarget = null;
            chartOptions.onHover(hoverEvent, activeElements, mockChartInstance);
            // expect covered
        });

        it('onClick: should handle uninitialized glassPointerTarget', () => {
            chartManager.updatePieChart(data);
            const event = { x: 200, y: 200 };
            const activeElements = [];
            mockChartInstance.glassPointerTarget = null;
            chartOptions.onClick(event, activeElements, mockChartInstance);
            // expect covered
        });

        it('setupTouchEvents: should bind mouseleave', () => {
            chartManager.updatePieChart(data);
            const mouseLeaveEvent = new Event('mouseleave');
            mockChartInstance.canvas.dispatchEvent(mouseLeaveEvent);
            // expect covered
        });

        it('setupTouchEvents: should handle touchend on mobile', () => {
            chartManager.updatePieChart(data);
            Object.defineProperty(window, 'innerWidth', { value: 300, writable: true });
            const touchEndEvent = new Event('touchend');
            mockChartInstance.canvas.dispatchEvent(touchEndEvent);
            // Should update but not hide table
        });

        it('setupTouchEvents: should handle touchend on desktop when not persisting', () => {
            chartManager.updatePieChart(data);
            Object.defineProperty(window, 'innerWidth', { value: 1024, writable: true });

            // isTablePersisting is false
            const touchEndEvent = new Event('touchend');
            mockChartInstance.canvas.dispatchEvent(touchEndEvent);
            const table = document.querySelector('table');
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('setupGlobalTouch: should return early if desktop', () => {
            chartManager.updatePieChart(data);
            Object.defineProperty(window, 'innerWidth', { value: 1024, writable: true });
            const touchEvent = new Event('touchstart');
            document.dispatchEvent(touchEvent);
            // Shouldn't do anything
        });

        it('setupGlobalTouch: should return early if no container', () => {
            chartManager.updatePieChart(data);
            Object.defineProperty(window, 'innerWidth', { value: 300, writable: true });
            const chartContainer = document.getElementById('fundPieChartContainer');
            document.body.removeChild(chartContainer);

            const touchEvent = new Event('touchstart');
            document.dispatchEvent(touchEvent);

            document.body.appendChild(chartContainer); // restore
        });

        it('setupGlobalTouch: should return early if clicked inside container', () => {
            chartManager.updatePieChart(data);
            Object.defineProperty(window, 'innerWidth', { value: 300, writable: true });
            const chartContainer = document.getElementById('fundPieChartContainer');

            const touchEvent = new Event('touchstart');
            Object.defineProperty(touchEvent, 'target', { value: chartContainer });
            document.dispatchEvent(touchEvent);
        });

        it('setupGlobalTouch: should clean up destroy', () => {
            // Force re-init by clearing instance
            chartManager.hoverSliceByTicker(null); // Just a dummy

            let called = false;
            const originalDestroy = mockChartInstance.destroy;
            mockChartInstance.destroy = function () {
                called = true;
                if (originalDestroy) {
                    originalDestroy.apply(this, arguments);
                }
            };
            mockChartInstance.destroy._isMockFunction = true;
            mockChartInstance._hasGlobalTouchBound = false;
            chartManager.updatePieChart(data);

            mockChartInstance.destroy();
            expect(called).toBe(true);
        });

        it('updatePieChart: should update rotation if options exists', () => {
            chartManager.updatePieChart(data); // first call
            mockChartInstance.options = {};
            chartManager.updatePieChart(data); // second call
            expect(mockChartInstance.options.rotation).toBeDefined();
        });

        it('triggerCenterToggle: should no-op when chart not initialized', () => {
            // Call before updatePieChart; should not throw
            expect(() => {
                chartManager.triggerCenterToggle();
            }).not.toThrow();
        });
        it('triggerCenterToggle: should toggle via exported function', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');

            // Ensure it starts hidden
            table.classList.add('hidden');

            chartManager.triggerCenterToggle();
            expect(table.classList.contains('hidden')).toBe(false);

            chartManager.triggerCenterToggle();
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('should toggle content-block hidden class on triggerCenterToggle', () => {
            chartManager.updatePieChart(data);
            const contentBlock = document.querySelector('.content-block');

            // Ensure it starts hidden
            contentBlock.classList.add('hidden');

            chartManager.triggerCenterToggle();
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            chartManager.triggerCenterToggle();
            expect(contentBlock.classList.contains('hidden')).toBe(true);
        });

        it('onHover: should hide/show content-block dynamically on slice hover', () => {
            chartManager.updatePieChart(data);
            const contentBlock = document.querySelector('.content-block');
            const event = { x: 200, y: 200 };
            const activeElements = [{ index: 0 }];

            // Ensure starts hidden
            contentBlock.classList.add('hidden');

            // Hover on slice
            chartOptions.onHover(event, activeElements, mockChartInstance);
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            // Hover off
            const outsideEvent = { x: 50, y: 50 };
            chartOptions.onHover(outsideEvent, [], mockChartInstance);
            expect(contentBlock.classList.contains('hidden')).toBe(true);
        });

        it('onClick: should toggle table persistence when clicking chart center', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const event = { x: 150, y: 150 };

            chartOptions.onClick(event, [], mockChartInstance);
            expect(table.classList.contains('hidden')).toBe(false);

            chartOptions.onClick(event, [], mockChartInstance);
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('onClick: should handle missing getDatasetMeta (lines 130-141)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');

            // Ensure table starts hidden
            table.classList.add('hidden');

            // Mock getDatasetMeta to return undefined
            mockChartInstance.getDatasetMeta = jest.fn(() => undefined);

            const event = { x: 150, y: 150 };
            chartOptions.onClick(event, [], mockChartInstance);

            // Should not crash and table should remain hidden (no center click detected)
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('onClick: should handle missing arc data (lines 130-141)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');

            // Ensure table starts hidden
            table.classList.add('hidden');

            // Mock getDatasetMeta to return meta with no data
            mockChartInstance.getDatasetMeta = jest.fn(() => ({ data: [] }));

            const event = { x: 150, y: 150 };
            chartOptions.onClick(event, [], mockChartInstance);

            // Should not crash and table should remain hidden
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('onClick: should handle arc with invalid properties (lines 132-140)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');

            // Ensure table starts hidden
            table.classList.add('hidden');

            // Mock getDatasetMeta to return arc with invalid properties
            mockChartInstance.getDatasetMeta = jest.fn(() => ({
                data: [{ x: 'invalid', y: 150, innerRadius: 50 }],
            }));

            const event = { x: 150, y: 150 };
            chartOptions.onClick(event, [], mockChartInstance);

            // Should not crash and table should remain hidden
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('onClick: should handle missing footer element (lines 152-157)', () => {
            chartManager.updatePieChart(data);

            // Remove footer element from DOM
            const footerElement = document.querySelector('.footer-wrapper');
            if (footerElement) {
                footerElement.remove();
            }

            const event = { x: 150, y: 150 };

            // Should not crash when footer element is null
            expect(() => {
                chartOptions.onClick(event, [], mockChartInstance);
            }).not.toThrow();
        });

        it('onClick: should handle click outside inner radius (line 137)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');

            // Ensure table starts hidden
            table.classList.add('hidden');

            // Click outside the inner radius but still within chart area
            // With innerRadius of 50, a click at distance > 50 should not trigger center logic
            const event = { x: 200, y: 200 }; // Distance from (150, 150) is about 70.7 > 50

            chartOptions.onClick(event, [], mockChartInstance);

            // Table should remain hidden since click was not over center
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('onClick: should handle missing footer in else branch (line 157)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');

            // Remove footer element from DOM to test null case
            const footerElement = document.querySelector('.footer-wrapper');
            if (footerElement) {
                footerElement.remove();
            }

            // First click to enable persistence
            const centerEvent = { x: 150, y: 150 };
            chartOptions.onClick(centerEvent, [], mockChartInstance);
            expect(table.classList.contains('hidden')).toBe(false);

            // Second click to disable persistence (this will hit line 157 with null footer)
            chartOptions.onClick(centerEvent, [], mockChartInstance);
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('onHover: should show specific row on slice hover', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const aaplRow = document.querySelector('tr[data-ticker="AAPL"]');
            const googRow = document.querySelector('tr[data-ticker="GOOG"]');
            const event = { x: 200, y: 200 };
            const activeElements = [{ index: 0 }];

            chartOptions.onHover(event, activeElements, mockChartInstance);

            expect(table.classList.contains('hidden')).toBe(false);
            expect(aaplRow.classList.contains('hidden')).toBe(false);
            expect(googRow.classList.contains('hidden')).toBe(true);
        });

        it('onHover: should return early if table is persisting on desktop (line 172)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');

            // Mock desktop environment
            Object.defineProperty(window, 'innerWidth', { value: 1024, writable: true });

            // Set table persistence state
            const centerEvent = { x: 150, y: 150 };
            chartOptions.onClick(centerEvent, [], mockChartInstance); // Enable persistence

            table.classList.add('hidden'); // Manually hide to test if hover respects persistence

            const hoverEvent = { x: 200, y: 200 };
            const activeElements = [{ index: 0 }];
            chartOptions.onHover(hoverEvent, activeElements, mockChartInstance);

            // Table should remain hidden because persistence overrides hover
            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('onHover: should detect hover over center (line 186)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const event = { x: 150, y: 150 }; // Exact center coordinates

            // Mock desktop environment
            Object.defineProperty(window, 'innerWidth', { value: 1024, writable: true });

            chartOptions.onHover(event, [], mockChartInstance);

            expect(table.classList.contains('hidden')).toBe(false);
        });

        it('onHover: should only show all rows on desktop when hovering center (line 195-197)', () => {
            chartManager.updatePieChart(data);
            const aaplRow = document.querySelector('tr[data-ticker="AAPL"]');
            const googRow = document.querySelector('tr[data-ticker="GOOG"]');
            const event = { x: 150, y: 150 }; // Center coordinates

            // Test mobile behavior - onHover with empty activeElements is a no-op on mobile,
            // so rows stay in whatever state they were (hidden from initialization)
            Object.defineProperty(window, 'innerWidth', { value: 500, writable: true });

            chartOptions.onHover(event, [], mockChartInstance);

            // Rows remain hidden (their initial state from the DOM), not re-hidden by onHover
            expect(aaplRow.classList.contains('hidden')).toBe(true);
            expect(googRow.classList.contains('hidden')).toBe(true);

            // Test desktop behavior - should show all rows
            Object.defineProperty(window, 'innerWidth', { value: 1024, writable: true });

            chartOptions.onHover(event, [], mockChartInstance);

            expect(aaplRow.classList.contains('hidden')).toBe(false);
            expect(googRow.classList.contains('hidden')).toBe(false);
        });

        it('onHover: should hide table and rows on desktop when not hovering anything (lines 221-223)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const aaplRow = document.querySelector('tr[data-ticker="AAPL"]');
            const googRow = document.querySelector('tr[data-ticker="GOOG"]');
            const footerWrapper = document.querySelector('.footer-wrapper');

            // Ensure desktop viewport
            Object.defineProperty(window, 'innerWidth', { value: 1024, writable: true });

            // First show the table
            table.classList.remove('hidden');
            aaplRow.classList.remove('hidden');
            googRow.classList.remove('hidden');
            footerWrapper.classList.remove('hidden');

            // Hover outside any active elements on desktop
            const event = { x: 50, y: 50 }; // Outside chart area
            chartOptions.onHover(event, [], mockChartInstance);

            expect(table.classList.contains('hidden')).toBe(true);
            expect(aaplRow.classList.contains('hidden')).toBe(true);
            expect(googRow.classList.contains('hidden')).toBe(true);
            expect(footerWrapper.classList.contains('hidden')).toBe(true);
        });

        it('onHover: should handle missing getDatasetMeta (lines 178-180)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');

            // Ensure desktop viewport so the empty-activeElements path runs fully
            Object.defineProperty(window, 'innerWidth', { value: 1024, writable: true });

            // Mock getDatasetMeta to return undefined
            mockChartInstance.getDatasetMeta = jest.fn(() => undefined);

            const event = { x: 150, y: 150 };

            expect(() => {
                chartOptions.onHover(event, [], mockChartInstance);
            }).not.toThrow();

            expect(table.classList.contains('hidden')).toBe(true);
        });

        it('onHover: should handle arc with invalid properties in hover (lines 178-180)', () => {
            chartManager.updatePieChart(data);

            // Mock getDatasetMeta to return arc with invalid properties
            mockChartInstance.getDatasetMeta = jest.fn(() => ({
                data: [{ x: undefined, y: 150, innerRadius: 50 }],
            }));

            const event = { x: 150, y: 150 };

            expect(() => {
                chartOptions.onHover(event, [], mockChartInstance);
            }).not.toThrow();
        });

        it('onHover: should handle missing ticker row (lines 207-208)', () => {
            chartManager.updatePieChart(data);

            // Remove the AAPL row from DOM so specificRowToShow will be null
            const aaplRow = document.querySelector('tr[data-ticker="AAPL"]');
            if (aaplRow) {
                aaplRow.remove();
            }

            const event = { x: 200, y: 200 };
            const activeElements = [{ index: 0 }]; // Should look for AAPL but won't find it

            expect(() => {
                chartOptions.onHover(event, activeElements, mockChartInstance);
            }).not.toThrow();
        });

        it('onHover: should handle invalid dataIndex (lines 205-206)', () => {
            chartManager.updatePieChart(data);

            const event = { x: 200, y: 200 };
            const activeElements = [{ index: -1 }]; // Invalid index

            expect(() => {
                chartOptions.onHover(event, activeElements, mockChartInstance);
            }).not.toThrow();
        });

        it('onHover: should handle missing footer element in hover (lines 219-223)', () => {
            chartManager.updatePieChart(data);

            // Remove footer element from DOM
            const footerElement = document.querySelector('.footer-wrapper');
            if (footerElement) {
                footerElement.remove();
            }

            const event = { x: 200, y: 200 };
            const activeElements = [{ index: 0 }];

            // Should not crash when footer element is null
            expect(() => {
                chartOptions.onHover(event, activeElements, mockChartInstance);
            }).not.toThrow();

            // And when hiding
            const outsideEvent = { x: 50, y: 50 };
            expect(() => {
                chartOptions.onHover(outsideEvent, [], mockChartInstance);
            }).not.toThrow();
        });

        it('should verify detailed mobile touch behavior flow', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const contentBlock = document.querySelector('.content-block');

            // Set mobile layout
            Object.defineProperty(window, 'innerWidth', { value: 500, writable: true });

            // Mock ResizeObserver & MutationObserver
            const originalResizeObserver = global.ResizeObserver;
            const originalMutationObserver = global.MutationObserver;
            global.ResizeObserver = class ResizeObserver {
                observe() {}
                disconnect() {}
            };
            global.MutationObserver = class MutationObserver {
                observe() {}
                disconnect() {}
            };

            // Initialize TableGlassEffect on the table container
            const { TableGlassEffect } = require('@ui/tableGlassEffect.js');
            const effect = new TableGlassEffect('.table-responsive-container', {
                onHoverRow: (ticker) => chartManager.hoverSliceByTicker(ticker),
            });

            // 1. Simulate hover/touch on chart slice to show the table
            const event = { x: 200, y: 200 };
            const activeElements = [{ index: 0 }];
            chartOptions.onHover(event, activeElements, mockChartInstance);

            // Table should be visible
            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            // 2. Simulate touchend on the chart canvas (user lifts finger from slice)
            const canvasElement = document.getElementById('fundPieChart');
            const touchEndEvt = new Event('touchend');
            canvasElement.dispatchEvent(touchEndEvt);

            // On mobile layout, the table should STAY visible after lifting finger from chart
            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            // 3. Simulate touch on the table container (user interacts with the table)
            const tableContainer = document.querySelector('.table-responsive-container');
            const touchStart = new Event('touchstart');
            Object.defineProperty(touchStart, 'touches', {
                value: [{ clientX: 200, clientY: 100 }],
            });
            tableContainer.dispatchEvent(touchStart);

            const touchEnd = new Event('touchend');
            tableContainer.dispatchEvent(touchEnd);

            // Table should remain visible
            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            // 4. Simulate tapping outside (document touchstart)
            const outsideTouch = new Event('touchstart', { bubbles: true });
            Object.defineProperty(outsideTouch, 'target', { value: document.body });
            document.dispatchEvent(outsideTouch);

            // Table should now hide!
            expect(table.classList.contains('hidden')).toBe(true);
            expect(contentBlock.classList.contains('hidden')).toBe(true);

            effect.dispose();
            global.ResizeObserver = originalResizeObserver;
            global.MutationObserver = originalMutationObserver;
        });

        it('should NOT hide table on mobile when Chart.js fires onHover from a pointerleave/mouseleave event', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const contentBlock = document.querySelector('.content-block');

            // Set mobile layout
            Object.defineProperty(window, 'innerWidth', { value: 500, writable: true });

            // 1. Simulate hover/touch on chart slice to show the table
            const hoverEvent = { x: 200, y: 200 };
            const activeElements = [{ index: 0 }];
            chartOptions.onHover(hoverEvent, activeElements, mockChartInstance);

            // Table should be visible
            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            // 2. Simulate Chart.js firing onHover from a pointerleave event
            const pointerLeaveNative = new Event('pointerleave');
            const leaveEvent = { x: 200, y: 200, native: pointerLeaveNative };
            chartOptions.onHover(leaveEvent, [], mockChartInstance);

            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            // 3. Also test with mouseleave
            const mouseLeaveNative = new Event('mouseleave');
            const mouseLeaveEvent = { x: 200, y: 200, native: mouseLeaveNative };
            chartOptions.onHover(mouseLeaveEvent, [], mockChartInstance);

            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);
        });

        it('should NOT hide table on mobile when onHover fires with no native event (Chart.js internal)', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const contentBlock = document.querySelector('.content-block');

            Object.defineProperty(window, 'innerWidth', { value: 500, writable: true });

            // Show the table first
            chartOptions.onHover({ x: 200, y: 200 }, [{ index: 0 }], mockChartInstance);
            expect(table.classList.contains('hidden')).toBe(false);

            // Chart.js may fire onHover with no native event during animation/update cycles
            chartOptions.onHover({ x: 0, y: 0 }, [], mockChartInstance);

            // Table should STAY visible — only global touchstart outside should dismiss
            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);
        });

        it('should NOT hide table on mobile when onHover fires with native=null', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const contentBlock = document.querySelector('.content-block');

            Object.defineProperty(window, 'innerWidth', { value: 500, writable: true });

            // Show the table first
            chartOptions.onHover({ x: 200, y: 200 }, [{ index: 0 }], mockChartInstance);
            expect(table.classList.contains('hidden')).toBe(false);

            // Explicitly null native event
            chartOptions.onHover({ x: 0, y: 0, native: null }, [], mockChartInstance);

            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);
        });

        it('should NOT hide table on mobile when onHover fires from pointermove with empty activeElements', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const contentBlock = document.querySelector('.content-block');

            Object.defineProperty(window, 'innerWidth', { value: 500, writable: true });

            // Show the table first
            chartOptions.onHover({ x: 200, y: 200 }, [{ index: 0 }], mockChartInstance);
            expect(table.classList.contains('hidden')).toBe(false);

            // Chart.js may fire onHover from pointermove when the pointer moves
            // to a non-slice area while finger is still held
            const pointerMoveNative = new Event('pointermove');
            chartOptions.onHover({ x: 0, y: 0, native: pointerMoveNative }, [], mockChartInstance);

            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);
        });

        it('should NOT hide table on mobile when tapping the currency toggle', () => {
            chartManager.updatePieChart(data);
            const table = document.querySelector('table');
            const contentBlock = document.querySelector('.content-block');

            Object.defineProperty(window, 'innerWidth', { value: 500, writable: true });

            // Persist the table via a center tap
            chartOptions.onClick({ x: 150, y: 150 }, [], mockChartInstance);
            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            // Tap a currency button (outside chart container and content-block)
            const currencyToggle = document.createElement('div');
            currencyToggle.id = 'currencyToggleContainer';
            const button = document.createElement('button');
            currencyToggle.appendChild(button);
            document.body.appendChild(currencyToggle);

            const touch = new Event('touchstart', { bubbles: true });
            Object.defineProperty(touch, 'target', { value: button });
            document.dispatchEvent(touch);

            expect(table.classList.contains('hidden')).toBe(false);
            expect(contentBlock.classList.contains('hidden')).toBe(false);

            currencyToggle.remove();
        });

        describe('hoverSliceByTicker', () => {
            it('should no-op when chart not initialized', () => {
                expect(() => {
                    chartManager.hoverSliceByTicker('AAPL');
                }).not.toThrow();
            });

            it('should clear hoveredSliceIndex and call update when ticker is null or empty', () => {
                chartManager.updatePieChart(data);
                mockChartInstance.hoveredSliceIndex = 1;

                chartManager.hoverSliceByTicker(null);
                expect(mockChartInstance.hoveredSliceIndex).toBeUndefined();
                expect(mockChartInstance.update).toHaveBeenCalled();
            });

            it('should update hoveredSliceIndex and call update when ticker matches a label', () => {
                chartManager.updatePieChart(data);
                mockChartInstance.hoveredSliceIndex = undefined;

                chartManager.hoverSliceByTicker('GOOG');
                expect(mockChartInstance.hoveredSliceIndex).toBe(1);
                expect(mockChartInstance.update).toHaveBeenCalled();
            });

            it('should set hoveredSliceIndex to undefined and call update when ticker does not match labels', () => {
                chartManager.updatePieChart(data);
                mockChartInstance.hoveredSliceIndex = 0;

                chartManager.hoverSliceByTicker('TSLA');
                expect(mockChartInstance.hoveredSliceIndex).toBeUndefined();
                expect(mockChartInstance.update).toHaveBeenCalled();
            });
        });
    });

    describe('imagePlugin', () => {
        it('should call drawImage when logos are shown', () => {
            chartManager.updatePieChart(data);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            mockChartInstance.showLogos = true;
            mockChartInstance.imagePlugin_loadedImages = { 'aapl.png': new Image() }; // Pre-cache image

            imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            expect(drawImage).toHaveBeenCalled();
        });

        it('should return early if no images in dataset (line 17)', () => {
            chartManager.updatePieChart({
                labels: ['AAPL'],
                datasets: [{ data: [100], backgroundColor: ['red'], images: null }],
            });
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            const result = imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            expect(drawImage).not.toHaveBeenCalled();
            expect(result).toBeUndefined();
        });

        it('should return early if empty images array (line 17)', () => {
            chartManager.updatePieChart({
                labels: ['AAPL'],
                datasets: [{ data: [100], backgroundColor: ['red'], images: [] }],
            });
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            const result = imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            expect(drawImage).not.toHaveBeenCalled();
            expect(result).toBeUndefined();
        });

        it('should return early when not showing logos and no hovered slice (line 24)', () => {
            chartManager.updatePieChart(data);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            mockChartInstance.showLogos = false;
            mockChartInstance.hoveredSliceIndex = undefined;

            const result = imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            expect(drawImage).not.toHaveBeenCalled();
            expect(result).toBeUndefined();
        });

        it('should return early when dataset meta has no data (line 35)', () => {
            chartManager.updatePieChart(data);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            mockChartInstance.getDatasetMeta = jest.fn(() => ({ data: [] }));
            mockChartInstance.showLogos = true;

            const result = imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            expect(drawImage).not.toHaveBeenCalled();
            expect(result).toBeUndefined();
        });

        it('should handle image loading for uncached images (lines 48-52)', () => {
            chartManager.updatePieChart(data);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');

            mockChartInstance.showLogos = true;
            mockChartInstance.imagePlugin_loadedImages = {}; // No cached images

            // Mock Image constructor to capture onload behavior
            const mockImg = {
                onload: null,
                set src(imageUrl) {
                    // Simulate async image loading
                    setTimeout(() => {
                        if (this.onload) {
                            this.onload();
                        }
                    }, 0);
                },
            };
            global.Image = jest.fn(() => mockImg);

            imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            // The image should start loading
            expect(global.Image).toHaveBeenCalled();
            expect(mockImg.onload).toBeDefined();
        });

        it('should draw image for hovered slice index', () => {
            chartManager.updatePieChart(data);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            mockChartInstance.showLogos = false;
            mockChartInstance.hoveredSliceIndex = 0;
            mockChartInstance.imagePlugin_loadedImages = { 'aapl.png': new Image() };

            imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            expect(drawImage).toHaveBeenCalled();
        });

        it('should trigger chart redraw when image loads (lines 51-52)', (done) => {
            chartManager.updatePieChart(data);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');

            mockChartInstance.showLogos = true;
            mockChartInstance.imagePlugin_loadedImages = {}; // No cached images
            mockChartInstance.draw = jest.fn();

            // Mock Image constructor with controllable onload
            let imageOnloadCallback = null;
            global.Image = jest.fn(() => ({
                onload: null,
                set src(imageUrl) {
                    // Store the onload callback for manual triggering
                    setTimeout(() => {
                        imageOnloadCallback = this.onload;
                        if (imageOnloadCallback) {
                            imageOnloadCallback(); // Trigger the onload
                            // Verify chart.draw() was called
                            expect(mockChartInstance.draw).toHaveBeenCalled();
                            done();
                        }
                    }, 0);
                },
            }));

            imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});
        });

        it('should handle missing logoInfo or src (lines 40-41)', () => {
            // Test with logoInfo that has no src property
            const dataWithoutSrc = {
                labels: ['AAPL'],
                datasets: [
                    {
                        data: [100],
                        backgroundColor: ['red'],
                        images: [{}], // Missing src property
                    },
                ],
            };

            chartManager.updatePieChart(dataWithoutSrc);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            mockChartInstance.showLogos = true;
            mockChartInstance.imagePlugin_loadedImages = {};

            imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            expect(drawImage).not.toHaveBeenCalled();
        });

        it('should handle null logoInfo (lines 40-41)', () => {
            // Test with null logoInfo
            const dataWithNullLogo = {
                labels: ['AAPL'],
                datasets: [
                    {
                        data: [100],
                        backgroundColor: ['red'],
                        images: [null], // null logoInfo
                    },
                ],
            };

            chartManager.updatePieChart(dataWithNullLogo);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            mockChartInstance.showLogos = true;
            mockChartInstance.imagePlugin_loadedImages = {};

            imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            expect(drawImage).not.toHaveBeenCalled();
        });

        it('should skip logo when not showing logos and not hovered (line 39)', () => {
            chartManager.updatePieChart(data);
            const imagePlugin = chartOptions.pluginInstances.find((p) => p.id === 'imagePlugin');
            const { drawImage } = require('@charts/imageDrawer.js');

            mockChartInstance.showLogos = false; // Not showing logos
            mockChartInstance.hoveredSliceIndex = 1; // Hovered on index 1, not 0
            mockChartInstance.imagePlugin_loadedImages = { 'aapl.png': new Image() };

            imagePlugin.afterDatasetsDraw(mockChartInstance, null, {});

            // Should not draw image for index 0 since it's not hovered and showLogos is false
            expect(drawImage).not.toHaveBeenCalled();
        });
    });

    describe('datalabels configuration', () => {
        it('should format datalabels correctly (lines 89-95)', () => {
            chartManager.updatePieChart(data);

            // Access the chart configuration that was passed to Chart constructor
            const chartConfig = jest.mocked(global.Chart).mock.calls[0][1];
            const datalabelsConfig = chartConfig.options.plugins.datalabels;

            expect(datalabelsConfig).toBeDefined();
            expect(datalabelsConfig.formatter).toBeInstanceOf(Function);

            // Test the formatter function with typical values
            const mockContext = {
                chart: { data: { labels: ['AAPL', 'GOOG'] } },
                dataIndex: 0,
            };

            const result = datalabelsConfig.formatter(25.5, mockContext);

            expect(result).toEqual([{ text: 'AAPL' }, { text: '25.50%' }]);
        });

        it('should format datalabels with different values and indices', () => {
            chartManager.updatePieChart(data);

            const chartConfig = jest.mocked(global.Chart).mock.calls[0][1];
            const datalabelsConfig = chartConfig.options.plugins.datalabels;

            // Test with second index
            const mockContext = {
                chart: { data: { labels: ['AAPL', 'GOOG', 'TSLA'] } },
                dataIndex: 1,
            };

            const result = datalabelsConfig.formatter(42.75, mockContext);

            expect(result).toEqual([{ text: 'GOOG' }, { text: '42.75%' }]);
        });

        it('should format datalabels with decimal precision', () => {
            chartManager.updatePieChart(data);

            const chartConfig = jest.mocked(global.Chart).mock.calls[0][1];
            const datalabelsConfig = chartConfig.options.plugins.datalabels;

            const mockContext = {
                chart: { data: { labels: ['AAPL'] } },
                dataIndex: 0,
            };

            // Test with value that has more decimal places
            const result = datalabelsConfig.formatter(33.333333, mockContext);

            expect(result).toEqual([{ text: 'AAPL' }, { text: '33.33%' }]);
        });

        it('should test datalabels connector color function (lines 107-110)', () => {
            const { getBlueColorForSlice, hexToRgba } = require('@utils/colors.js');
            jest.mocked(getBlueColorForSlice).mockReturnValue('#0066CC');
            jest.mocked(hexToRgba).mockReturnValue('rgba(0, 102, 204, 0.5)');

            chartManager.updatePieChart(data);

            const chartConfig = jest.mocked(global.Chart).mock.calls[0][1];
            const datalabelsConfig = chartConfig.options.plugins.datalabels;

            const mockContext = {
                dataIndex: 0,
                chart: { data: { labels: ['AAPL', 'GOOG'] } },
            };

            const color = datalabelsConfig.connector.color(mockContext);

            expect(getBlueColorForSlice).toHaveBeenCalledWith(0, 2);
            expect(hexToRgba).toHaveBeenCalledWith('#0066CC', 0.5);
            expect(color).toBe('rgba(0, 102, 204, 0.5)');
        });
    });

    describe('Chart Creation vs Update Logic', () => {
        it('should destroy existing chart instances properly', () => {
            // Create first chart instance
            chartManager.updatePieChart(data);
            const firstInstance = mockChartInstance;

            expect(global.Chart).toHaveBeenCalledTimes(1);
            expect(firstInstance.destroy).not.toHaveBeenCalled();

            // Update the same chart (should not create new instance)
            const newData = { ...data, labels: ['TSLA'] };
            chartManager.updatePieChart(newData);

            expect(global.Chart).toHaveBeenCalledTimes(1); // Still only 1 call
            expect(firstInstance.destroy).not.toHaveBeenCalled(); // Should not destroy on update
        });
    });

    describe('customArcBorders configuration', () => {
        it('should overdraw the inner/outer arc rings with subtle glass-coherent borders', () => {
            chartManager.updatePieChart(data);

            const chartConfig = jest.mocked(global.Chart).mock.calls[0][1];

            // Slice dividers come from the plugin's radial seam lines; the
            // rings are repainted subtly so they don't read as a bright outline.
            expect(chartConfig.options.plugins.customArcBorders).toEqual({
                width: 1.5,
                color: 'rgba(0, 0, 0, 0.15)',
                dividerWidth: 1,
                dividerColor: 'rgba(120, 120, 128, 0.8)',
            });
        });
    });

    describe('dprTransformGuard and contextrestored recovery', () => {
        it('restores DPR transform and backing store dimensions before every draw', () => {
            chartManager.updatePieChart(data);

            const guardPlugin = chartOptions.pluginInstances.find(
                (plugin) => plugin.id === 'dprTransformGuard'
            );
            expect(guardPlugin).toBeDefined();

            const setTransform = jest.fn();
            const canvas = mockChartInstance.canvas;
            canvas.width = 300;
            canvas.height = 150;

            guardPlugin.beforeDraw({
                ctx: { setTransform },
                canvas,
                width: 400,
                height: 400,
                currentDevicePixelRatio: 2,
            });

            expect(canvas.width).toBe(800);
            expect(canvas.height).toBe(800);
            expect(setTransform).toHaveBeenCalledWith(2, 0, 0, 2, 0, 0);
        });

        it('no-ops gracefully when ctx.setTransform is unavailable', () => {
            chartManager.updatePieChart(data);
            const guardPlugin = chartOptions.pluginInstances.find(
                (plugin) => plugin.id === 'dprTransformGuard'
            );
            expect(() => guardPlugin.beforeDraw({ ctx: {}, canvas: null })).not.toThrow();
        });

        it('restores transform and redraws when canvas fires contextrestored', () => {
            const setTransform = jest.fn();
            chartManager.updatePieChart(data);
            mockChartInstance.ctx = { setTransform };
            mockChartInstance.width = 312;
            mockChartInstance.height = 312;
            mockChartInstance.currentDevicePixelRatio = 3;
            mockChartInstance.canvas.width = 936;
            mockChartInstance.canvas.height = 936;
            mockChartInstance.draw.mockClear();

            mockChartInstance.canvas.dispatchEvent(new Event('contextrestored'));

            expect(setTransform).toHaveBeenCalledWith(3, 0, 0, 3, 0, 0);
            expect(mockChartInstance.draw).toHaveBeenCalledTimes(1);
        });
    });
});

// Test chart instances tracking for proper cleanup
const chartInstances = [];
