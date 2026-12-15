/**
 * @jest-environment jsdom
 */

import { initMagneticNav } from '../../../js/ui/magnetic_nav.js';

describe('Magnetic Nav', () => {
    let animateMock;

    beforeEach(() => {
        jest.resetModules();
        document.body.innerHTML = `
            <nav class="container">
                <li><a href="#">Link 1</a></li>
                <li><a href="#">Link 2</a></li>
            </nav>
            <div id="currencyToggleContainer">
                <button class="currency-toggle active" data-currency="USD">$</button>
                <button class="currency-toggle" data-currency="CNY">¥</button>
            </div>
            <div id="calendar-navigation-controls">
                <button class="cal-nav-btn" id="cal-prev"><i class="fa fa-chevron-left"></i></button>
                <button class="cal-nav-btn" id="cal-today"><i class="fa fa-circle-o"></i></button>
                <button class="cal-nav-btn" id="cal-next"><i class="fa fa-chevron-right"></i></button>
            </div>
            <footer><a href="#">Footer</a></footer>
        `;

        animateMock = jest.fn(() => ({ finished: Promise.resolve(), cancel: jest.fn() }));
        Element.prototype.animate = /** @type {typeof Element.prototype.animate} */ (
            /** @type {unknown} */ (animateMock)
        );

        // Reset touch mock
        delete window.ontouchstart;
        Object.defineProperty(navigator, 'maxTouchPoints', { value: 0, configurable: true });
    });

    it('should attach event listeners to elements', () => {
        initMagneticNav();
        const firstLi = document.querySelector('li');

        // Mock getBoundingClientRect
        firstLi.getBoundingClientRect = jest.fn(
            () =>
                /** @type {DOMRect} */ ({
                    left: 0,
                    top: 0,
                    width: 100,
                    height: 100,
                })
        );

        const mouseMoveEvent = new MouseEvent('mousemove', {
            clientX: 60,
            clientY: 60,
        });

        firstLi.dispatchEvent(mouseMoveEvent);
        expect(animateMock).toHaveBeenCalled();

        const mouseLeaveEvent = new MouseEvent('mouseleave');
        firstLi.dispatchEvent(mouseLeaveEvent);
        expect(animateMock.mock.calls.length).toBeGreaterThan(1);
    });

    it('should not attach listeners on touch devices', () => {
        /** @type {any} */ (window).ontouchstart = true;
        initMagneticNav();

        const firstLi = document.querySelector('li');
        firstLi.getBoundingClientRect = jest.fn(
            () => /** @type {DOMRect} */ ({ width: 100, height: 100 })
        );

        const mouseMoveEvent = new MouseEvent('mousemove', { clientX: 60, clientY: 60 });
        firstLi.dispatchEvent(mouseMoveEvent);

        expect(animateMock).not.toHaveBeenCalled();
    });

    it('should apply magnetic effect to currency toggle buttons', () => {
        initMagneticNav();
        const currencyBtn = document.querySelector('#currencyToggleContainer .currency-toggle');

        currencyBtn.getBoundingClientRect = jest.fn(
            () =>
                /** @type {DOMRect} */ ({
                    left: 0,
                    top: 0,
                    width: 30,
                    height: 30,
                })
        );

        const mouseMoveEvent = new MouseEvent('mousemove', {
            clientX: 20,
            clientY: 20,
        });

        currencyBtn.dispatchEvent(mouseMoveEvent);
        expect(animateMock).toHaveBeenCalled();

        animateMock.mockClear();
        const mouseLeaveEvent = new MouseEvent('mouseleave');
        currencyBtn.dispatchEvent(mouseLeaveEvent);
        expect(animateMock).toHaveBeenCalledWith(
            [{ transform: 'translate(0px, 0px)' }],
            expect.objectContaining({
                duration: 700,
                fill: 'forwards',
            })
        );
    });

    it('should not apply magnetic effect to calendar navigation buttons', () => {
        initMagneticNav();
        const calBtn = document.querySelector('#calendar-navigation-controls .cal-nav-btn');

        calBtn.getBoundingClientRect = jest.fn(
            () =>
                /** @type {DOMRect} */ ({
                    left: 0,
                    top: 0,
                    width: 30,
                    height: 30,
                })
        );

        const mouseMoveEvent = new MouseEvent('mousemove', {
            clientX: 20,
            clientY: 20,
        });

        calBtn.dispatchEvent(mouseMoveEvent);
        // Calendar nav buttons are excluded from magnetic effect
        expect(animateMock).not.toHaveBeenCalled();
    });
});
