import {
    transactionState,
    pushCommandHistory,
    resetHistoryIndex,
    setHistoryIndex,
} from './state.js';

// Bolt: Cache Intl.DateTimeFormat instance to prevent expensive recreation
const getCrosshairDateFormatter = (() => {
    let formatter = null;
    return () => {
        if (!formatter && typeof Intl !== 'undefined') {
            formatter = new Intl.DateTimeFormat('en-US', {
                year: 'numeric',
                month: 'short',
                day: '2-digit',
            });
        }
        return formatter;
    };
})();

import { executeCommand } from './terminal/commands.js';
import { measureTerminalChars } from './terminal/textWrap.js';
import { fitReport } from './terminal/tableLayout.js';
import { autocompleteCommand, resetAutocompleteState } from './terminal/autocomplete.js';

import { initFade, requestFadeUpdate } from './fade.js';
import { cycleCurrency } from '@ui/currencyToggleManager.js';

let crosshairOverlay = null;
let crosshairDetails = null;
let crosshairTimeout = null;
let crosshairShowToken = 0;

let lastEmptyFilterTerm = null;

function formatCrosshairDateLabel(time) {
    if (!Number.isFinite(time)) {
        return '';
    }
    const date = new Date(time);
    if (Number.isNaN(date.getTime())) {
        return '';
    }
    const formatter = getCrosshairDateFormatter();
    if (formatter) {
        return formatter.format(date);
    }
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${date.getFullYear()}-${month}-${day}`;
}

function ensureCrosshairOverlay() {
    if (crosshairOverlay && crosshairDetails) {
        return { overlay: crosshairOverlay, details: crosshairDetails };
    }

    const terminalElement = document.getElementById('terminal');
    if (!terminalElement) {
        return { overlay: null, details: null };
    }

    let overlay = document.getElementById('terminalCrosshairOverlay');
    if (!overlay) {
        overlay = document.createElement('div');
        overlay.id = 'terminalCrosshairOverlay';
        overlay.className = 'terminal-crosshair-overlay';
        overlay.style.visibility = 'hidden';
        overlay.classList.remove('terminal-crosshair-active');
        const panel = document.createElement('div');
        panel.className = 'terminal-crosshair-panel';

        const header = document.createElement('div');
        header.className = 'terminal-crosshair-header';

        const dateSpan = document.createElement('span');
        dateSpan.className = 'terminal-crosshair-date';
        dateSpan.id = 'terminalCrosshairDate';
        header.appendChild(dateSpan);

        const body = document.createElement('div');
        body.className = 'terminal-crosshair-body';

        const listDiv = document.createElement('div');
        listDiv.id = 'terminalCrosshairList';
        listDiv.className = 'terminal-crosshair-list';
        body.appendChild(listDiv);

        const rangeDiv = document.createElement('div');
        rangeDiv.id = 'terminalCrosshairRange';
        rangeDiv.className = 'terminal-crosshair-range';
        rangeDiv.hidden = true;
        body.appendChild(rangeDiv);

        panel.appendChild(header);
        panel.appendChild(body);

        overlay.appendChild(panel);
        terminalElement.appendChild(overlay);
    }

    const details = {
        date: overlay.querySelector('#terminalCrosshairDate'),
        list: overlay.querySelector('#terminalCrosshairList'),
        range: overlay.querySelector('#terminalCrosshairRange'),
    };

    crosshairOverlay = overlay;
    crosshairDetails = details;

    overlay.addEventListener('transitionend', () => {
        // A visibility transition may finish before the first hover frame adds the active class.
        // Hide the panel only during a pending fade-out.
        if (crosshairTimeout !== null) {
            overlay.style.visibility = 'hidden';
        }
    });

    return { overlay, details };
}

// Crosshair snapshots are rebuilt on every hover frame, so the tooltip rows are
// kept and rewritten in place: replacing the DOM subtree each frame forces the
// glass panel to re-layout and re-blur behind it at pointer-move frequency.
const crosshairRowCache = new WeakMap();

function createCrosshairRow() {
    const rowDiv = document.createElement('div');
    rowDiv.className = 'terminal-crosshair-row';

    const keySpan = document.createElement('span');
    keySpan.className = 'terminal-crosshair-key';

    const dotSpan = document.createElement('span');
    dotSpan.className = 'terminal-crosshair-dot';

    const labelNode = document.createTextNode('');

    keySpan.appendChild(dotSpan);
    keySpan.appendChild(labelNode);

    const valSpan = document.createElement('span');
    valSpan.className = 'terminal-crosshair-value';

    const breakdownDiv = document.createElement('div');
    breakdownDiv.className = 'terminal-crosshair-breakdown';

    rowDiv.appendChild(keySpan);
    rowDiv.appendChild(valSpan);

    return { rowDiv, dotSpan, labelNode, valSpan, breakdownDiv, breakdownAttached: false };
}

function setTextIfChanged(node, text) {
    if (node.textContent !== text) {
        node.textContent = text;
    }
}

// A snapshot's row structure only depends on which series are listed and
// whether each one carries a breakdown line; values change every frame and are
// written in place.
function buildCrosshairListStructure(snapshot) {
    const series = Array.isArray(snapshot.series) ? snapshot.series : [];
    let key = snapshot.header ? 'h|' : '|';
    for (let i = 0; i < series.length; i++) {
        const entry = series[i];
        const hasBreakdown = typeof entry.formatted === 'string' && entry.formatted.includes('\n');
        key += `${entry.key}\u0001${entry.label || ''}\u0001${entry.group || ''}\u0001${hasBreakdown ? 1 : 0}\u0002`;
    }
    return key;
}

function createCrosshairGroup(name) {
    const section = document.createElement('div');
    section.className = 'terminal-crosshair-group';
    section.setAttribute('role', 'group');
    section.setAttribute('aria-label', name);
    return section;
}

function buildCrosshairRows(detailsList, snapshot, structureKey) {
    if (typeof detailsList.replaceChildren === 'function') {
        detailsList.replaceChildren();
    } else {
        detailsList.textContent = '';
    }

    const series = Array.isArray(snapshot.series) ? snapshot.series : [];
    const rows = new Array(series.length);
    const groups = new Map();
    let headerDiv = null;

    if (snapshot.header) {
        headerDiv = document.createElement('div');
        headerDiv.className = 'terminal-crosshair-header';
        headerDiv.textContent = snapshot.header;
        detailsList.appendChild(headerDiv);
    }

    for (let i = 0; i < series.length; i++) {
        const entry = series[i];
        const formattedLines = entry.formatted.split('\n');
        const row = createCrosshairRow();
        row.dotSpan.style.background = entry.color || '';
        row.labelNode.nodeValue = ' ' + (entry.label || entry.key);
        row.valSpan.textContent = formattedLines[0];
        if (formattedLines[1]) {
            row.breakdownDiv.textContent = formattedLines[1];
            row.rowDiv.appendChild(row.breakdownDiv);
            row.breakdownAttached = true;
        }
        if (entry.group && !groups.has(entry.group)) {
            const group = createCrosshairGroup(entry.group);
            groups.set(entry.group, group);
            detailsList.appendChild(group);
        }
        const container = groups.get(entry.group) || detailsList;
        container.appendChild(row.rowDiv);
        rows[i] = row;
    }

    crosshairRowCache.set(detailsList, { structureKey, headerDiv, rows });
}

function updateCrosshairDetailsList(detailsList, snapshot) {
    const structureKey = buildCrosshairListStructure(snapshot);
    const cache = crosshairRowCache.get(detailsList);
    if (!cache || cache.structureKey !== structureKey) {
        buildCrosshairRows(detailsList, snapshot, structureKey);
        return;
    }

    if (cache.headerDiv && snapshot.header) {
        setTextIfChanged(cache.headerDiv, snapshot.header);
    }

    const series = Array.isArray(snapshot.series) ? snapshot.series : [];
    for (let i = 0; i < series.length; i++) {
        const entry = series[i];
        const row = cache.rows[i];
        const formattedLines = entry.formatted.split('\n');
        if (row.dotSpan.style.background !== (entry.color || '')) {
            row.dotSpan.style.background = entry.color || '';
        }
        const label = ' ' + (entry.label || entry.key);
        if (row.labelNode.nodeValue !== label) {
            row.labelNode.nodeValue = label;
        }
        setTextIfChanged(row.valSpan, formattedLines[0]);
        if (row.breakdownAttached) {
            setTextIfChanged(row.breakdownDiv, formattedLines[1] || '');
        }
    }
}

function updateCrosshairRangeDetails(rangeContainer, rangeSummary) {
    if (!rangeSummary) {
        if (!rangeContainer.hidden) {
            rangeContainer.hidden = true;
        }
        if (rangeContainer.childElementCount > 0) {
            if (typeof rangeContainer.replaceChildren === 'function') {
                rangeContainer.replaceChildren();
            } else {
                rangeContainer.textContent = '';
            }
        }
        return;
    }

    if (typeof rangeContainer.replaceChildren === 'function') {
        rangeContainer.replaceChildren();
    } else {
        rangeContainer.textContent = '';
    }

    const durationLabel =
        rangeSummary.durationDays >= 1
            ? `${Math.round(rangeSummary.durationDays)} day${
                  Math.round(rangeSummary.durationDays) === 1 ? '' : 's'
              }`
            : `${Math.max(1, Math.round(rangeSummary.durationMs / (1000 * 60 * 60)))} hrs`;

    const startLabel = formatCrosshairDateLabel(rangeSummary.start);
    const endLabel = formatCrosshairDateLabel(rangeSummary.end);

    const headerDiv = document.createElement('div');
    headerDiv.className = 'terminal-crosshair-range-header';
    headerDiv.textContent = `${startLabel} → ${endLabel} · ${durationLabel}`;
    rangeContainer.appendChild(headerDiv);

    if (rangeSummary.entries && rangeSummary.entries.length > 0) {
        const bodyDiv = document.createElement('div');
        bodyDiv.className = 'terminal-crosshair-range-body';

        for (let i = 0; i < rangeSummary.entries.length; i++) {
            const entry = rangeSummary.entries[i];
            const rowDiv = document.createElement('div');
            rowDiv.className = 'terminal-crosshair-range-row';

            const keySpan = document.createElement('span');
            keySpan.className = 'terminal-crosshair-key';

            const dotSpan = document.createElement('span');
            dotSpan.className = 'terminal-crosshair-dot';
            dotSpan.style.background = entry.color;

            keySpan.appendChild(dotSpan);
            keySpan.appendChild(document.createTextNode(' ' + entry.label));

            const valSpan = document.createElement('span');
            valSpan.className = 'terminal-crosshair-value';
            valSpan.textContent =
                entry.deltaFormatted +
                (entry.percentFormatted ? ` (${entry.percentFormatted})` : '');

            rowDiv.appendChild(keySpan);
            rowDiv.appendChild(valSpan);
            bodyDiv.appendChild(rowDiv);
        }

        rangeContainer.appendChild(bodyDiv);
    }

    rangeContainer.hidden = false;
}

function hideCrosshairOverlay(overlay) {
    if (!overlay.classList.contains('terminal-crosshair-active') && crosshairTimeout) {
        // Already fading out; keep the pending timeout instead of restarting it
        // on every hover-frame repaint.
        return;
    }
    crosshairShowToken += 1;
    overlay.classList.remove('terminal-crosshair-active');
    if (crosshairTimeout) {
        clearTimeout(crosshairTimeout);
    }
    crosshairTimeout = setTimeout(() => {
        crosshairTimeout = null;
        overlay.style.visibility = 'hidden';
    }, 160);
}

function showCrosshairOverlay(overlay) {
    if (crosshairTimeout) {
        clearTimeout(crosshairTimeout);
        crosshairTimeout = null;
    }

    const wasActive = overlay.classList.contains('terminal-crosshair-active');
    if (overlay.style.visibility !== 'visible') {
        overlay.style.visibility = 'visible';
    }
    if (wasActive) {
        return;
    }
    // Only the appear transition needs a second frame; hover-frame repaints
    // return above so they cost no extra animation frame.
    crosshairShowToken += 1;
    const token = crosshairShowToken;
    requestAnimationFrame(() => {
        if (token === crosshairShowToken) {
            overlay.classList.add('terminal-crosshair-active');
        }
    });
}

function updateCrosshairDetails(details, snapshot, rangeSummary) {
    if (details.date) {
        const dateLabel = snapshot.dateLabel || '';
        if (details.date.textContent !== dateLabel) {
            details.date.textContent = dateLabel;
        }
    }

    if (details.list && snapshot) {
        updateCrosshairDetailsList(details.list, snapshot);
    }

    if (details.range) {
        updateCrosshairRangeDetails(details.range, rangeSummary);
    }
}

export function updateTerminalCrosshair(snapshot, rangeSummary) {
    const { overlay, details } = ensureCrosshairOverlay();
    if (!overlay || !details) {
        return;
    }

    if (!snapshot) {
        hideCrosshairOverlay(overlay);
        return;
    }

    showCrosshairOverlay(overlay);
    updateCrosshairDetails(details, snapshot, rangeSummary);
}

export function initTerminal({
    filterAndSort,
    toggleTable,
    closeAllFilterDropdowns,
    resetSortState,
    chartManager,
    onCommandExecuted,
}) {
    const terminalInput = document.getElementById('terminalInput');
    const terminal = document.getElementById('terminal');
    const outputContainer = document.getElementById('terminalOutput');

    // Keep reflowable snapshots only as long as their scrollback entries exist.
    const snapshots = new WeakMap();
    let observer;
    let lastWidth = 0;
    /** @param {ResizeObserverEntry[]} entries */
    function reflowMessages([{ contentRect }]) {
        if (!contentRect.width || contentRect.width === lastWidth) {
            return;
        }
        lastWidth = contentRect.width;
        const chars = measureTerminalChars();
        for (const pre of outputContainer.children) {
            const snapshot = snapshots.get(pre);
            if (snapshot) {
                const text = snapshot.format(chars);
                if (text !== pre.textContent) {
                    snapshot.replace(text);
                }
            }
        }
    }

    function appendMessage(message, format = null) {
        if (!outputContainer) {
            return;
        }
        const pre = document.createElement('pre');
        if (!format && /^\+[-+]+\+$/m.test(message)) {
            format = (chars) => fitReport(message, chars);
            pre.textContent = format(measureTerminalChars());
        } else {
            pre.textContent = message;
        }
        outputContainer.appendChild(pre);
        outputContainer.scrollTop = outputContainer.scrollHeight;
        requestFadeUpdate(outputContainer);
        // A chart can finish loading after the user has entered another command.
        const replace = (text) => {
            if (pre.parentNode !== outputContainer) {
                return;
            }
            const atBottom =
                outputContainer.scrollHeight - outputContainer.scrollTop <=
                outputContainer.clientHeight + 1;
            pre.textContent = text;
            if (atBottom) {
                outputContainer.scrollTop = outputContainer.scrollHeight;
            }
            requestFadeUpdate(outputContainer);
        };
        if (format && window.ResizeObserver) {
            snapshots.set(pre, { format, replace });
            if (!observer) {
                observer = new window.ResizeObserver(reflowMessages);
                observer.observe(outputContainer);
            }
        }
        return replace;
    }
    async function processCommand(command) {
        if (!outputContainer) {
            return;
        }
        const promptDiv = document.createElement('div');
        const promptSpan = document.createElement('span');
        promptSpan.className = 'prompt-user';
        promptSpan.textContent = 'lz@fund:~$ ';
        promptDiv.appendChild(promptSpan);
        promptDiv.appendChild(document.createTextNode(command));
        outputContainer.appendChild(promptDiv);
        requestFadeUpdate(outputContainer);

        await executeCommand(command, {
            appendMessage,
            terminalInput,
            chartManager,
            filterAndSort,
            toggleTable,
            closeAllFilterDropdowns,
            resetSortState,
            onCommandExecuted,
        });

        outputContainer.scrollTop = outputContainer.scrollHeight;
    }

    async function processEnterKey(input) {
        const command = input.value.trim();
        resetAutocompleteState();
        if (command) {
            pushCommandHistory(command);
            resetHistoryIndex();
            input.value = '';
            await processCommand(command);
        }
        requestFadeUpdate(outputContainer);
    }

    function processArrowUp(e, input) {
        e.preventDefault();
        if (transactionState.historyIndex < transactionState.commandHistory.length - 1) {
            setHistoryIndex(transactionState.historyIndex + 1);
            input.value = transactionState.commandHistory[transactionState.historyIndex];
        }
        resetAutocompleteState();
        requestFadeUpdate(outputContainer);
    }

    function processArrowDown(e, input) {
        e.preventDefault();
        if (transactionState.historyIndex > 0) {
            setHistoryIndex(transactionState.historyIndex - 1);
            input.value = transactionState.commandHistory[transactionState.historyIndex];
        } else {
            resetHistoryIndex();
            input.value = '';
        }
        resetAutocompleteState();
        requestFadeUpdate(outputContainer);
    }

    function processArrowLeftRight(e, input, direction) {
        if (input.value.trim() === '' && !e.ctrlKey && !e.metaKey) {
            e.preventDefault();
            cycleCurrency(direction);
        } else if (e.ctrlKey || e.metaKey) {
            e.preventDefault();
            cycleCurrency(direction);
        }
        resetAutocompleteState();
        requestFadeUpdate(outputContainer);
    }

    async function handleTerminalInput(e) {
        const input = e.target;
        switch (e.key) {
            case 'Enter':
                await processEnterKey(input);
                break;
            case 'ArrowUp':
                processArrowUp(e, input);
                break;
            case 'ArrowDown':
                processArrowDown(e, input);
                break;
            case 'ArrowLeft':
                processArrowLeftRight(e, input, -1);
                break;
            case 'ArrowRight':
                processArrowLeftRight(e, input, 1);
                break;
            case 'Tab':
                e.preventDefault();
                autocompleteCommand(input);
                break;
            default:
                resetAutocompleteState();
                break;
        }
    }

    if (terminalInput) {
        const isCoarsePointer = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
        if (!isCoarsePointer) {
            terminalInput.focus();
        }
        terminalInput.addEventListener('keydown', handleTerminalInput);
    }

    if (terminal) {
        terminal.addEventListener('click', (e) => {
            if (terminalInput && e.target !== terminalInput) {
                terminalInput.focus();
            }
        });
    }

    document.addEventListener('transactionFilterResult', (event) => {
        if (!outputContainer) {
            return;
        }
        const detail = /** @type {CustomEvent} */ (event).detail || {};
        const { count } = detail;
        const searchTerm = typeof detail.searchTerm === 'string' ? detail.searchTerm.trim() : '';
        if (count === 0 && searchTerm) {
            if (lastEmptyFilterTerm !== searchTerm) {
                appendMessage("No transactions match the current filter. Type 'clear' to reset.");
                lastEmptyFilterTerm = searchTerm;
            }
        } else if (count > 0) {
            lastEmptyFilterTerm = null;
        }
        outputContainer.scrollTop = outputContainer.scrollHeight;
        requestFadeUpdate(outputContainer);
    });

    if (outputContainer) {
        // Initialize scroll fading
        initFade(outputContainer);
    }

    return {
        processCommand,
    };
}
