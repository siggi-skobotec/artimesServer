// SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
// SPDX-License-Identifier: GPL-3.0-or-later
// See NOTICE for attribution and LICENSE for the license terms.
// Only an authenticated POST includes the report. Never use browser storage.
const report = document.querySelector("#private");
if (report) {
    const clear = () => report.remove();
    report.hidden = false;
    report.addEventListener("toggle", () => { if (!report.open) clear(); });
    window.addEventListener("pagehide", clear);
    window.setTimeout(clear, 60000);
}
