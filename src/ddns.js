// SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
// SPDX-License-Identifier: GPL-3.0-or-later
// See NOTICE for attribution and LICENSE for the license terms.

"use strict";

// Only submit the status form. Preserve unsaved settings in the other form.
document.addEventListener("submit", async event => {
    const form = event.target;
    if (form.id !== "recheck") return;
    event.preventDefault();
    const card = document.getElementById("domain-test");
    const note = card.querySelector("[role=status]");
    const button = form.querySelector("button");
    if (button.disabled) return;
    button.disabled = true;
    note.textContent = "DNS und Zertifikat werden geprüft …";
    try {
        const response = await fetch("/ddns", {
            method:"POST", body:new URLSearchParams(new FormData(form)),
            cache:"no-store", signal:AbortSignal.timeout(40000)
        });
        if (!response.ok) throw new Error();
        const doc = new DOMParser().parseFromString(await response.text(), "text/html");
        const updated = doc.getElementById("domain-test");
        if (!updated) {
            note.textContent = doc.querySelector("[role=alert]")?.textContent || "Prüfung fehlgeschlagen.";
            return;
        }
        localize(updated);
        card.replaceWith(updated);
        updated.querySelector("button")?.focus({preventScroll:true});
    } catch {
        note.textContent = "Prüfung fehlgeschlagen. Die angezeigten Werte stammen vom letzten Abruf.";
    } finally {
        button.disabled = false;
    }
});

// Only refresh the card while the server is waiting for DNS propagation.
// Multiple browsers share the same resolver queries. Never overwrite a
// manual check or edits to the configuration form below the card.
async function followDns() {
    const card = document.querySelector('#domain-test[data-follow="yes"]');
    if (!card) return;
    if (!document.hidden && !card.querySelector("button:disabled")) {
        try {
            const response = await fetch("/ddns?observation=1", {
                cache:"no-store", signal:AbortSignal.timeout(10000)
            });
            if (!response.ok) throw new Error();
            const doc = new DOMParser().parseFromString(await response.text(), "text/html");
            const updated = doc.getElementById("domain-test");
            if (!updated) return;
            if (card.isConnected && !card.querySelector("button:disabled")) {
                localize(updated);
                card.replaceWith(updated);
            }
        } catch {
            if (card.isConnected && !card.querySelector("button:disabled")) {
                card.querySelector("[role=status]").textContent = "DNS-Status konnte nicht aktualisiert werden.";
            }
        }
    }
    setTimeout(followDns, 15000);
}

setTimeout(followDns, 15000);
