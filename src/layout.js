// SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
// SPDX-License-Identifier: GPL-3.0-or-later
// See NOTICE for attribution and LICENSE for the license terms.

"use strict";

// The fixed menu is a sibling of the only page scroller. Route page keys
// there even before the user clicks within it. Keep native form controls.
const scroller = document.getElementById("scroll");
// Reset document navigation while retaining the explicit disk anchor after
// a visibility change. Live usage updates never navigate or move the page.
if (!location.hash) {
    history.scrollRestoration = "manual";
    scroller.scrollTop = 0;
}

document.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.altKey || event.metaKey || event.ctrlKey ||
        event.target.closest("input, select, textarea, [contenteditable], dialog")) return;
    const distance = scroller.clientHeight - parseFloat(getComputedStyle(scroller).scrollPaddingTop) - 32;
    const destinations = {
        PageDown: scroller.scrollTop + distance,
        PageUp: scroller.scrollTop - distance,
        Home: 0,
        End: scroller.scrollHeight
    };
    if (Object.hasOwn(destinations, event.key)) {
        event.preventDefault();
        scroller.scrollTop = destinations[event.key];
    }
});

// Native tab navigation can consider a control behind the transparent
// part of the mask visible. Correct it after the browser has scrolled.
scroller.addEventListener("focusin", event => {
    const target = event.target;
    if (target === scroller) return;
    requestAnimationFrame(() => {
        const rect = target.getBoundingClientRect();
        const top = scroller.getBoundingClientRect().top + parseFloat(getComputedStyle(scroller).scrollPaddingTop);
        if (rect.top < top || rect.bottom > innerHeight - 8) {
            target.scrollIntoView({block: "nearest", inline: "nearest", behavior: "instant"});
        }
    });
});
