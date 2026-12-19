// SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
// SPDX-License-Identifier: GPL-3.0-or-later
// See NOTICE for attribution and LICENSE for the license terms.

"use strict";

// The daemon supplies observations. Browser clocks never age samples or
// turn a missing interval into a zero reading.
let range = "60m";
let pending;
function rect(svg, x, y, width, height, style, text) {
    const node = document.createElementNS(svg.namespaceURI, "rect");
    for (const [k,v] of Object.entries({x,y,width,height,class:style})) node.setAttribute(k,v);
    const title = document.createElementNS(svg.namespaceURI,"title");
    title.textContent = text;
    node.append(title);
    svg.append(node);
}

function draw(key, data) {
    const card = document.getElementById("usage-"+key);
    const bar = card.querySelector(".range");
    const graph = card.querySelector(".history");
    const step = range === "60m" ? 15 : 300;
    const count = step === 15 ? 240 : 288;
    const current = data.current?.[key];
    const valid = Number.isFinite(current);
    const pct = n => percentage.format(n / 100);
    card.querySelector("strong").textContent = valid ? pct(current) : "–";
    card.querySelector(".usage-axis span").textContent = step === 15 ? "Vor 60 min" : "Vor 24 h";
    const detail = card.querySelector(".usage-detail");
    detail.textContent = valid ? "Über alle CPU-Kerne" : "Messwert nicht verfügbar";
    if (valid && key === "ram") {
        const gib = bytes => measurement.format(bytes / 1073741824) + " GiB";
        detail.textContent = gib(data.current.used)+" von "+gib(data.current.total);
    }
    const recent = data.recent?.[key];
    bar.replaceChildren();
    bar.removeAttribute("aria-label");
    graph.setAttribute("viewBox","0 0 "+count+" 100");
    const describe = row => [row.min,row.median,row.max].map(pct).join(" / ")+" · "+row.count+" Messwerte";
    if (recent) {
        const label = "15 s · Min / Median / Max · "+describe(recent);
        rect(bar, recent.min, 0, Math.max(.3,recent.max-recent.min), 8, "", label);
        rect(bar, Math.min(99.5,recent.median), 0, .5, 8, "marker", label);
        if (valid) rect(bar, Math.min(99, current), 1.5, 1, 5, "current", pct(current));
        bar.setAttribute("aria-label",label);
    }
    // Current values change more often than an entire completed bucket.
    const buckets = data.history?.[step] || [];
    const revision = step + ":" + buckets.length + ":" + buckets.at(-1)?.tick;
    if (graph.dataset.revision === revision) return;
    graph.dataset.revision = revision;
    graph.replaceChildren();
    for (const bucket of buckets) {
        const row = bucket[key];
        if (!row) continue;
        const x = count-1-Math.floor(bucket.age/step);
        if (x < 0 || x >= count) continue;
        const date = new Date(bucket.at);
        const label = localDay.format(date)+" "+localClock.format(date)+" · "+describe(row);
        rect(graph,x,100-row.max,.86,row.max-row.median,"upper",label);
        rect(graph,x,Math.min(99,100-row.median),.86,Math.max(1,row.median-row.min),"",label);
    }
}

async function refresh() {
    if (document.hidden || pending) return;
    const requested = range;
    pending = new AbortController();
    const timeout = setTimeout(()=>pending.abort(),5000);
    let data = {};
    try {
        const response = await fetch("/usage?range="+range,{cache:"no-store",signal:pending.signal});
        if (response.ok) data = await response.json();
        if (response.status === 403) clearInterval(timer);
    } catch {
        // Empty data explicitly clears stale values on disconnect.
    } finally {
        clearTimeout(timeout);
        pending = null;
    }
    if (requested !== range) return refresh();
    for (const key of ["cpu","ram"]) draw(key, data);
}

const buttons = document.querySelectorAll("[data-range]");
for (const button of buttons) button.addEventListener("click", () => {
    range = button.dataset.range;
    for (const item of buttons) item.setAttribute("aria-pressed", String(item === button));
    refresh();
});
document.addEventListener("visibilitychange", refresh);
const timer = setInterval(refresh,2000);
refresh();

// Refresh the admin card independently of the two-second resource feed.
// The response contains only escaped, same-origin status markup.
async function updateNetwork() {
    const card = document.getElementById("network-card");
    if (!card || document.hidden) return;
    try {
        const response = await fetch("/network/summary", {cache:"no-store",signal:AbortSignal.timeout(8000)});
        if (!response.ok) throw new Error();
        const doc = new DOMParser().parseFromString(await response.text(),"text/html");
        const updated = doc.getElementById("network-card");
        if (!updated) throw new Error();
        localize(updated);
        if (!card.contains(document.activeElement)) card.replaceWith(updated);
    } catch {
        card.querySelector("[role=alert]").hidden = false;
    }
}
if (document.getElementById("network-card")) setInterval(updateNetwork,15000);
