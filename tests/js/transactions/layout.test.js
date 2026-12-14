import { adjustMobilePanels } from '../../../js/transactions/layout.js';

describe('adjustMobilePanels', () => {
    let tableContainer, plotSection, chartContainer, legend;

    beforeEach(() => {
        document.body.innerHTML = '';

        // Mock window dimensions
        Object.defineProperty(window, 'innerWidth', { value: 500, writable: true });
        Object.defineProperty(window, 'innerHeight', { value: 800, writable: true });

        // Setup DOM elements
        tableContainer = document.createElement('div');
        tableContainer.className = 'table-responsive-container';

        plotSection = document.createElement('div');
        plotSection.id = 'runningAmountSection';

        chartContainer = document.createElement('div');
        chartContainer.className = 'chart-container';

        legend = document.createElement('div');
        legend.className = 'chart-legend';

        plotSection.appendChild(chartContainer);
        plotSection.appendChild(legend);

        document.body.appendChild(tableContainer);
        document.body.appendChild(plotSection);

        // Mock getBoundingClientRect
        const rect = { top: 100, bottom: 200, left: 0, right: 100, width: 100, height: 100 };
        tableContainer.getBoundingClientRect = () => /** @type {any} */ (rect);
        plotSection.getBoundingClientRect = () => /** @type {any} */ (rect);

        // Mock getComputedStyle
        window.getComputedStyle = jest.fn().mockReturnValue({
            paddingTop: '10px',
            paddingBottom: '10px',
            marginTop: '5px',
        });

        // Mock offsetHeight
        Object.defineProperty(legend, 'offsetHeight', {
            value: 20,
            writable: true,
            configurable: true,
        });
    });

    it('resets heights for desktop (>768px)', () => {
        window.innerWidth = 800;
        tableContainer.style.height = '500px';
        plotSection.style.height = '500px';
        chartContainer.style.height = '400px';

        adjustMobilePanels();

        expect(tableContainer.style.height).toBe('');
        expect(plotSection.style.height).toBe('');
        expect(chartContainer.style.height).toBe('');
    });

    it('resets heights for desktop (>768px) with missing elements', () => {
        window.innerWidth = 800;
        tableContainer.remove();
        plotSection.remove();
        chartContainer.remove();

        expect(() => adjustMobilePanels()).not.toThrow();
    });

    it('handles mobile view with missing elements', () => {
        document.body.innerHTML = '';
        expect(() => adjustMobilePanels()).not.toThrow();
    });

    it('sets available height for visible tableContainer in mobile', () => {
        adjustMobilePanels();
        // viewport = 800, top = 100, spacing = 16 => 800 - 100 - 16 = 684
        expect(tableContainer.style.height).toBe('684px');
    });

    it('resets height if panel is hidden', () => {
        tableContainer.classList.add('is-hidden');
        tableContainer.style.height = '500px';

        adjustMobilePanels();

        expect(tableContainer.style.height).toBe('');
    });

    it('calculates chart container height inside visible plot section', () => {
        // cardHeight = 684
        // paddings = 10+10 = 20
        // legend height = 20
        // legend margin = 5
        // innerAvailable = 684 - 20 - 20 - 5 = 639
        adjustMobilePanels();
        expect(plotSection.style.height).toBe('684px');
        expect(chartContainer.style.height).toBe('639px');
    });

    it('uses fallback math.max for small heights', () => {
        window.innerHeight = 200;
        // 200 - 100 - 16 = 84 < 200 => height should be 200px
        adjustMobilePanels();
        expect(tableContainer.style.height).toBe('200px');
        expect(plotSection.style.height).toBe('200px');
        // chart inner available => 200 - 20 - 20 - 5 = 155 < 160 => 160px
        expect(chartContainer.style.height).toBe('160px');
    });

    it('handles missing legend', () => {
        legend.remove();
        adjustMobilePanels();
        // cardHeight = 684
        // paddings = 20
        // legend missing = 0 height, 0 margin
        // inner = 684 - 20 - 0 - 0 = 664
        expect(chartContainer.style.height).toBe('664px');
    });

    it('subtracts legend margin-bottom (legend above chart on mobile)', () => {
        window.getComputedStyle = jest.fn().mockImplementation((el) => {
            if (el === legend) {
                return { marginTop: '0px', marginBottom: '12px' };
            }
            return { paddingTop: '10px', paddingBottom: '10px' };
        });
        adjustMobilePanels();
        // cardHeight = 684, paddings = 20, legend height = 20, margin = 0 + 12
        // inner = 684 - 20 - 20 - 12 = 632
        expect(chartContainer.style.height).toBe('632px');
    });

    it('ignores legend margin when legend is display:none', () => {
        Object.defineProperty(legend, 'offsetHeight', {
            value: 0,
            writable: true,
            configurable: true,
        });
        window.getComputedStyle = jest.fn().mockImplementation((el) => {
            if (el === legend) {
                return { display: 'none', marginTop: '12px', marginBottom: '0px' };
            }
            return { paddingTop: '10px', paddingBottom: '10px' };
        });
        adjustMobilePanels();
        // cardHeight = 684, paddings = 20, hidden legend = 0
        // inner = 684 - 20 = 664
        expect(chartContainer.style.height).toBe('664px');
    });

    it('handles hidden plotSection and clears chart container height', () => {
        plotSection.classList.add('is-hidden');
        chartContainer.style.height = '400px';
        plotSection.style.height = '400px';

        adjustMobilePanels();

        expect(chartContainer.style.height).toBe('');
        expect(plotSection.style.height).toBe('');
    });

    it('handles null panel in calculatePanelHeight', () => {
        plotSection.remove();
        expect(() => adjustMobilePanels()).not.toThrow();
    });

    it('handles missing chart container when adjusting height', () => {
        chartContainer.remove();
        expect(() => adjustMobilePanels()).not.toThrow();
    });

    it('handles hidden plotSection and chartContainer is present but plotSection is somehow null', () => {
        plotSection.classList.add('is-hidden');
        chartContainer.style.height = '400px';
        plotSection.style.height = '400px';
        document.body.innerHTML = `
            <div id="runningAmountSection" class="is-hidden">
                <div class="chart-container"></div>
            </div>
        `;
    });

    it('tests branches in adjustChartContainerHeight', () => {
        // cardStyles without paddingTop or paddingBottom
        window.getComputedStyle = jest.fn().mockImplementation((el) => {
            if (el === legend) {
                return {};
            }
            return {};
        });

        // legend height
        Object.defineProperty(legend, 'offsetHeight', {
            value: 0,
            writable: true,
            configurable: true,
        });

        adjustMobilePanels();
        // Since plotSection padding is 0, legend is 0, inner = 684
        expect(chartContainer.style.height).toBe('684px');
    });
});
