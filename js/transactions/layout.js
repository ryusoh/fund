function resetDesktopStyles(tableContainer, plotSection, chartContainer, analysisSection) {
    if (tableContainer) {
        tableContainer.style.height = '';
    }
    if (plotSection) {
        plotSection.style.height = '';
    }
    if (chartContainer) {
        chartContainer.style.height = '';
    }
    if (analysisSection) {
        analysisSection.style.height = '';
    }
}

function calculatePanelHeight(panel, viewportHeight, bottomSpacing) {
    if (!panel || panel.classList.contains('is-hidden')) {
        if (panel) {
            panel.style.height = '';
        }
        return null;
    }
    const rect = panel.getBoundingClientRect();
    const available = Math.max(200, viewportHeight - rect.top - bottomSpacing);
    panel.style.height = `${available}px`;
    return available;
}

function adjustChartContainerHeight(plotSection, chartContainer, legend, cardHeight) {
    if (chartContainer && cardHeight !== null) {
        const cardStyles = window.getComputedStyle(plotSection);
        const paddingTop = parseFloat(cardStyles.paddingTop) || 0;
        const paddingBottom = parseFloat(cardStyles.paddingBottom) || 0;
        const legendHeight = legend ? legend.offsetHeight : 0;
        // The legend sits below the chart on desktop (margin-top) and is hidden
        // on mobile — ignore CSS margins when display:none or height is 0.
        const legendStyles = legend ? window.getComputedStyle(legend) : null;
        const legendHidden = !legendStyles || legendStyles.display === 'none' || legendHeight === 0;
        const legendMargin = legendHidden
            ? 0
            : (parseFloat(legendStyles.marginTop) || 0) +
              (parseFloat(legendStyles.marginBottom) || 0);
        const innerAvailable = Math.max(
            160,
            cardHeight - paddingTop - paddingBottom - legendHeight - legendMargin
        );
        chartContainer.style.height = `${innerAvailable}px`;
    }
}

export function adjustMobilePanels() {
    const tableContainer = document.querySelector('.table-responsive-container');
    const plotSection = document.getElementById('runningAmountSection');
    const analysisSection = document.getElementById('analysisSection');
    const chartContainer = plotSection ? plotSection.querySelector('.chart-container') : null;
    const legend = plotSection ? plotSection.querySelector('.chart-legend') : null;

    if (window.innerWidth > 768) {
        resetDesktopStyles(tableContainer, plotSection, chartContainer, analysisSection);
        return;
    }

    const viewportHeight = window.innerHeight;
    const bottomSpacing = 16;

    calculatePanelHeight(tableContainer, viewportHeight, bottomSpacing);

    if (plotSection && !plotSection.classList.contains('is-hidden')) {
        const cardHeight = calculatePanelHeight(plotSection, viewportHeight, bottomSpacing);
        adjustChartContainerHeight(plotSection, chartContainer, legend, cardHeight);
    } else if (chartContainer) {
        chartContainer.style.height = '';
        if (plotSection) {
            plotSection.style.height = '';
        }
    }

    if (analysisSection) {
        calculatePanelHeight(analysisSection, viewportHeight, bottomSpacing);
    }
}
