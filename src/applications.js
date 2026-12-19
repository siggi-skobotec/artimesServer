// SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
// SPDX-License-Identifier: GPL-3.0-or-later
// See NOTICE for attribution and LICENSE for the license terms.

"use strict";

// Refresh only the server-rendered, escaped status cards. Never fetch
// configuration pages, submit forms or replace the navigation/background.
const stack = document.querySelector(".stack");
let fetching = false;
async function updateApplications() {
    if (document.hidden || fetching) return;
    fetching = true;
    try {
        const response = await fetch("/applications/fragment", {
            cache:"no-store", signal:AbortSignal.timeout(10000)
        });
        if (!response.ok) throw new Error();
        const fragment = new DOMParser().parseFromString(await response.text(), "text/html");
        if (!fragment.querySelector(".app-heading")) throw new Error();
        localize(fragment);
        const focus = stack.contains(document.activeElement) && document.activeElement.href;
        stack.replaceChildren(...fragment.body.children);
        if (focus) {
            Array.from(stack.querySelectorAll("a")).find(link => link.href === focus)?.focus({preventScroll:true});
        }
    } catch {
        document.querySelector("#refresh-error").hidden = false;
    } finally {
        fetching = false;
    }
}
setInterval(updateApplications, 15000);
document.addEventListener("visibilitychange", updateApplications);
