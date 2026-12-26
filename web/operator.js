"use strict";

const labels = { pending: "Pending", desk: "At desk", closed: "Closed" };
const endpoint = "/desk/api/reports";
const queue = document.querySelector("#queue");
const notice = document.querySelector("#queue-notice");
const refresh = document.querySelector("#refresh");
const filters = document.querySelectorAll("[data-status]");
let reports = [];
let active = "pending";
let hasLoaded = false;
let busy = false;

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function reportRow(report) {
  const row = element("article", "", "report");
  const summary = document.createElement("div");
  const time = new Date(report.created).toLocaleString();
  const channel = report.source === "phone" ? "Phone" : "Browser";
  summary.append(
    element("h2", report.item),
    element("p", report.route + " · " + channel, "metadata"),
    element("p", report.code.slice(0, 4) + " " + report.code.slice(4), "reference"),
    element("p", time, "metadata"),
  );

  const details = document.createElement("dl");
  details.append(
    element("dt", "Caller’s clue"),
    element("dd", report.clue || "No clue provided"),
    element("dt", "Suggested inventory item"),
    element("dd", report.lead || "Manual search"),
  );
  if (report.inventoryMark) {
    details.append(element("dd", report.inventoryMark, "inventory-mark"));
  }

  const action = document.createElement("form");
  const status = document.createElement("select");
  status.id = "status-" + report.code;
  const label = element("label", "Review status");
  label.htmlFor = status.id;
  for (const [value, name] of Object.entries(labels)) {
    const option = element("option", name);
    option.value = value;
    status.append(option);
  }
  status.value = report.status;
  const save = element("button", "Save status", "primary");
  save.disabled = true;
  status.onchange = () => { save.disabled = status.value === report.status; };
  action.onsubmit = async (event) => {
    event.preventDefault();
    if (busy || status.value === report.status) return;
    const next = status.value;
    setBusy(true);
    try {
      const result = await fetch(endpoint + "/" + report.code, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: next, previous: report.status }),
      });
      if (result.status === 409) {
        await loadReports("Another reviewer changed this report. The queue has been refreshed.");
        return;
      }
      if (!result.ok) throw new Error("Save failed");
      report.status = next;
      render("Report " + report.code + " moved to " + labels[next].toLowerCase() + ".");
    } catch {
      showNotice("Could not save this status. Try refreshing the queue.", true);
    } finally {
      setBusy(false);
    }
  };
  action.append(label, status, save);
  row.append(summary, details, action);
  return row;
}

function showNotice(text, error = false) {
  notice.textContent = text;
  notice.toggleAttribute("data-error", error);
}

function render(message = "") {
  const visible = reports.filter((r) => active === "all" || r.status === active);
  queue.replaceChildren(...visible.map(reportRow));
  showNotice(message || (visible.length
    ? visible.length + (visible.length === 1 ? " report" : " reports")
    : "There are no reports in this view."));
}

function setBusy(value) {
  busy = value;
  refresh.disabled = value;
  for (const button of filters) button.disabled = value;
  queue.setAttribute("aria-busy", String(value));
}

async function loadReports(message) {
  setBusy(true);
  try {
    const response = await fetch(endpoint, { cache: "no-store" });
    if (!response.ok) throw new Error("Could not load reports");
    reports = await response.json();
    hasLoaded = true;
    render(message);
  } catch {
    showNotice("Could not load the queue. Check your connection and refresh.", true);
  } finally {
    setBusy(false);
  }
}

for (const button of filters) {
  button.onclick = () => {
    active = button.dataset.status;
    for (const current of filters) current.setAttribute("aria-pressed", String(current === button));
    if (hasLoaded) render();
  };
}
refresh.onclick = () => loadReports();
loadReports();
