// SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
// SPDX-License-Identifier: GPL-3.0-or-later
// See NOTICE for attribution and LICENSE for the license terms.

"use strict";

// Keep one minute in this tab only. Each slot spans two seconds and uses
// the same 0–100 % scale, even when the server is almost idle.
const interval = 2000;
const percent = new Intl.NumberFormat("de-DE", {maximumFractionDigits: 1});

function chart(id) {
    const card = document.getElementById(id);
    const graph = card.querySelector("svg");
    const bars = [];
    for (let i = 0; i < 30; i++) {
        const bar = document.createElementNS(graph.namespaceURI, "rect");
        bar.setAttribute("x", i * 10 + 1);
        bar.setAttribute("width", 8);
        bar.setAttribute("rx", 1.5);
        graph.append(bar);
        bars.push(bar);
    }

    const history = [];
    return (value, detail) => {
        const valid = Number.isFinite(value) && value >= 0 && value <= 100;
        card.querySelector("strong").textContent = valid ? percent.format(value) + " %" : "–";
        card.querySelector(".usage-detail").textContent = detail || "Messwert nicht verfügbar";

        const now = performance.now();
        if (valid) history.push({time: now, value});
        while (history.length && now - history[0].time >= 30 * interval) history.shift();

        // Leave gaps for missed samples. A measured zero has a thin baseline.
        for (const bar of bars) bar.setAttribute("height", 0);
        for (const sample of history) {
            const index = 29 - Math.round((now - sample.time) / interval);
            if (index < 0) continue;
            const height = Math.max(1, sample.value * 0.6);
            bars[index].setAttribute("height", height);
            bars[index].setAttribute("y", 60 - height);
        }
    };
}

const cpu = chart("usage-cpu");
const ram = chart("usage-ram");
let pending = false;
let timer;

async function refresh() {
    if (pending || document.hidden) return;
    pending = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    try {
        const response = await fetch("/usage", {signal: controller.signal, cache: "no-store"});
        if (response.status === 403) {
            clearInterval(timer);
            document.removeEventListener("visibilitychange", refresh);
            cpu(null, "Bitte erneut anmelden");
            ram(null, "Bitte erneut anmelden");
            return;
        }
        if (!response.ok) throw new Error();
        const data = await response.json();
        cpu(data.cpu, data.cpu === null ? "Warte auf CPU-Messwerte …" : "Über alle CPU-Kerne");
        ram(data.ram, data.detail);
    } catch {
        cpu(null);
        ram(null);
    } finally {
        clearTimeout(timeout);
        pending = false;
    }
}

document.addEventListener("visibilitychange", refresh);
timer = setInterval(refresh, interval);
refresh();
