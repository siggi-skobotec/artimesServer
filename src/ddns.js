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
