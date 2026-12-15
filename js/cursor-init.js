// Custom cursor and UI enhancements
import { initCursor } from './vendor/cursor.js';

// Initialize cursor after DOM is ready
function initCursorOnce() {
    const { cursor } = initCursor({
        cursor: {
            hoverTargets: 'a, button, .container li',
            followEase: 0.75,
            fadeEase: 0.1,
            hoverScale: 3,
        },
    });
    window.cursorInstances = { cursor };
}

// Module scripts are deferred; wait for DOMContentLoaded when still loading
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initCursorOnce);
} else {
    initCursorOnce();
}
