const PULL_EASING = 'cubic-bezier(0.25, 0.46, 0.45, 0.94)';
const SNAPBACK_EASING = 'cubic-bezier(0.34, 1.56, 0.64, 1)';

function animateOffset(el, x, y, durationMs, easing) {
    const transform = `translate(${x}px, ${y}px)`;
    if (typeof el.animate === 'function') {
        el.animate([{ transform }], {
            duration: durationMs,
            easing,
            fill: 'forwards',
        });
        return;
    }
    el.style.transform = transform;
}

export function initMagneticNav() {
    if (typeof window === 'undefined') {
        return;
    }

    // Check for touch devices - usually magnetic hover feels bad on touch
    const isTouchDevice = 'ontouchstart' in window || navigator.maxTouchPoints > 0;
    if (isTouchDevice) {
        return;
    }

    // Target nav elements and footer icons
    const magneticElements = document.querySelectorAll(
        '.container li, .nav-container li, #currencyToggleContainer .currency-toggle'
    );

    magneticElements.forEach((el) => {
        el.addEventListener('mousemove', (e) => {
            const mouseEvent = /** @type {MouseEvent} */ (e);
            const rect = el.getBoundingClientRect();

            // Calculate center of element
            const centerX = rect.left + rect.width / 2;
            const centerY = rect.top + rect.height / 2;

            // Calculate distance from center to cursor
            const distX = mouseEvent.clientX - centerX;
            const distY = mouseEvent.clientY - centerY;

            // Strength of pull factor (lower = less pull)
            const strength = 0.4;

            animateOffset(el, distX * strength, distY * strength, 300, PULL_EASING);

            // Pull the child element (e.g. <a> or <i>) slightly more for a parallax effect
            const child = el.querySelector('a, i');
            if (child) {
                animateOffset(
                    child,
                    distX * (strength * 1.5),
                    distY * (strength * 1.5),
                    300,
                    PULL_EASING
                );
            }
        });

        el.addEventListener('mouseleave', () => {
            // Elastic snap back to origin
            animateOffset(el, 0, 0, 700, SNAPBACK_EASING);

            const child = el.querySelector('a, i');
            if (child) {
                animateOffset(child, 0, 0, 700, SNAPBACK_EASING);
            }
        });
    });
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initMagneticNav);
} else {
    initMagneticNav();
}
