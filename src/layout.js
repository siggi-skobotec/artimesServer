// SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
// SPDX-License-Identifier: GPL-3.0-or-later
// See NOTICE for attribution and LICENSE for the license terms.

"use strict";

// All instants need a zone. DDNS also supplies a UTC calendar date;
// localizing that date must never shift expiry across midnight.
const languages = navigator.languages;
const calendar = {day: "2-digit", month: "2-digit", year: "numeric"};
const localDay = new Intl.DateTimeFormat(languages, calendar);
const localClock = new Intl.DateTimeFormat(languages, {hour: "2-digit", minute: "2-digit"});
const expiryDay = new Intl.DateTimeFormat(languages, {...calendar, timeZone: "UTC"});
const precise = new Intl.DateTimeFormat(languages, {
    ...calendar, hour: "2-digit", minute: "2-digit", second: "2-digit", timeZoneName: "short"
});

function formatLocalDateTime(element) {
    let source = element.textContent.trim();
    if (["Noch keine", "noch ausstehend"].includes(source)) return;
    element.textContent = "—";
    const legacy = source.match(/^(\d\d)\.(\d\d)\.(\d{4})(?: (\d\d:\d\d) UTC)?$/);
    const dayOnly = legacy && !legacy[4];
    if (legacy) {
        source = legacy[3] + "-" + legacy[2] + "-" + legacy[1] + "T" + (legacy[4] || "00:00") + "Z";
    }
    if (element.hasAttribute("data-epoch")) {
        if (!/^\d{1,11}$/.test(source)) return;
        source = new Date(Number(source) * 1000).toISOString();
    }
    // Reject invalid dates even if Date would roll into the next month.
    if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)$/.test(source)) return;
    const date = new Date(source);
    if (!Number.isFinite(date.getTime())) return;
    const day = source.slice(0, 10);
    if (new Date(day).toISOString().slice(0, 10) !== day) return;
    element.dateTime = dayOnly ? day : date.toISOString();
    element.textContent = dayOnly ? expiryDay.format(date) : localDay.format(date) + " " + localClock.format(date);
    element.title = dayOnly ? day + " UTC" : precise.format(date);
}

// Only marked quantities are formatted. Machine-readable form values,
// serial numbers, version strings and confidential reports stay untouched.
const measurement = new Intl.NumberFormat(languages, {maximumFractionDigits: 2});
// Preserve Docker's finer precision and the single decimal place of
// the existing size helper without changing either transport format.
const capacity = new Intl.NumberFormat(languages, {minimumFractionDigits: 1, maximumFractionDigits: 4});
const percentage = new Intl.NumberFormat(languages, {style: "percent", maximumFractionDigits: 2});

function formatQuantity(text) {
    return text.replace(/(-?\d+(?:[.,]\d+)?)\s*(%|[KMGTPE]?i?B|°C)|^(-?\d+(?:[.,]\d+)?)$/g,
        (match, raw, unit, scalar) => {
            const value = Number((raw || scalar).replace(",", "."));
            if (unit === "%") return percentage.format(value / 100);
            if (!unit) return measurement.format(value);
            const formatter = unit === "°C" || !/[.,]/.test(raw) ? measurement : capacity;
            return formatter.format(value) + " " + unit;
        });
}

// Fragments are localized before insertion, exactly once per measurement.
function localize(root) {
    root.querySelectorAll("time").forEach(formatLocalDateTime);
    root.querySelectorAll("[data-quantity]").forEach(node => {
        node.textContent = formatQuantity(node.textContent.trim());
    });
    root.querySelectorAll("[data-seconds]").forEach(node => {
        const n = Number(node.textContent);
        node.textContent = Number.isFinite(n) && n >= 0
            ? measurement.format(Math.floor(n / 60)) + " min " + measurement.format(Math.floor(n % 60)) + " s"
            : "–";
    });
}
localize(document);

// The image itself defines its aspect ratio. Above 115% return to its
// natural width in one step. No inline styles are needed under the CSP.
const library = document.querySelector(".library");
function configureLibrary() {
    function resizeLibrary() {
        const factor = innerWidth * library.naturalHeight / (innerHeight * library.naturalWidth);
        document.body.classList.toggle("stretch", factor >= 1 && factor <= 1.15);
        document.body.classList.toggle("wide", factor > 1.15);
    }
    resizeLibrary();
    window.addEventListener("resize", resizeLibrary);
}
if (library.naturalWidth) configureLibrary();
else library.addEventListener("load", configureLibrary);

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
