"use strict";

const labels = { pending: "Pending", desk: "At desk", closed: "Closed" };
// An absolute address also works when the page was opened with a login in its link.
const endpoint = location.origin + "/desk/api/reports";
const queue = document.querySelector("#queue");
const notice = document.querySelector("#queue-notice");
const refresh = document.querySelector("#refresh");
const search = document.querySelector("#search");
const reference = document.querySelector("#reference");
const filters = document.querySelectorAll("[data-status]");
// Choices not saved yet, by reference, with the status they were made against.
const drafts = new Map();
let reports = [];
let total = 0;
let active = "pending";
let wanted = "";
let request = 0;
let busy = false;

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function spaced(code) {
  return code.slice(0, 4) + " " + code.slice(4);
}

function reportRow(report) {
  const row = element("article", "", "report");
  const summary = document.createElement("div");
  const time = new Date(report.created).toLocaleString();
  const channel = report.source === "phone" ? "Phone" : "Browser";
  const title = element("h2", report.item);
  const code = element("p", spaced(report.code), "reference");
  title.id = "item-" + report.code;
  code.id = "code-" + report.code;
  row.setAttribute("aria-labelledby", title.id + " " + code.id);
  summary.append(
    title,
    element("p", report.route + " · " + channel, "metadata"),
    code,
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
  const about = ", " + report.item + ", " + spaced(report.code);
  status.id = "status-" + report.code;
  status.setAttribute("aria-label", "Review status" + about);
  const label = element("label", "Review status");
  label.htmlFor = status.id;
  for (const [value, name] of Object.entries(labels)) {
    const option = element("option", name);
    option.value = value;
    status.append(option);
  }
  // A choice made against an older status would overwrite someone else's decision.
  const draft = drafts.get(report.code);
  if (draft && draft.previous !== report.status) drafts.delete(report.code);
  status.value = drafts.get(report.code)?.status ?? report.status;
  const save = element("button", "Save status", "primary");
  save.setAttribute("aria-label", "Save status" + about);
  save.dataset.save = "";
  const changed = () => status.value !== report.status;
  save.update = () => { save.disabled = busy || !changed(); };
  save.update();
  status.onchange = () => {
    if (changed()) drafts.set(report.code, { status: status.value, previous: report.status });
    else drafts.delete(report.code);
    save.update();
  };
  action.onsubmit = (event) => {
    event.preventDefault();
    if (!busy && changed()) saveStatus(report, status.value);
  };
  action.append(label, status, save);
  row.append(summary, details, action);
  return row;
}

async function saveStatus(report, next) {
  setBusy(true);
  let message = "";
  try {
    const result = await fetch(endpoint + "/" + report.code, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: next, previous: report.status }),
    });
    if (result.status === 409) {
      const [current] = (await fetchReports("code=" + report.code)).rows;
      message = "Another reviewer already moved report " + spaced(report.code) +
        (current ? " to " + labels[current.status].toLowerCase() : "") + ". Your choice was not saved.";
    } else if (!result.ok) {
      throw new Error("Save failed");
    } else {
      message = "Report " + spaced(report.code) + " moved to " + labels[next].toLowerCase() + ".";
    }
    drafts.delete(report.code);
  } catch {
    showNotice("Could not save this status. Try refreshing the queue.", true);
    return;
  } finally {
    setBusy(false);
  }
  await loadReports(message);
}

function showNotice(text, error = false) {
  notice.textContent = text;
  notice.toggleAttribute("data-error", error);
}

function summary() {
  if (!reports.length) {
    return wanted ? "No report has the reference " + spaced(wanted) + "." : "There are no reports in this view.";
  }
  if (total > reports.length) return "Showing the latest " + reports.length + " of " + total + " reports.";
  return total + (total === 1 ? " report" : " reports");
}

function setBusy(value) {
  busy = value;
  refresh.disabled = value;
  for (const button of filters) button.disabled = value;
  for (const save of queue.querySelectorAll("[data-save]")) save.update();
  queue.setAttribute("aria-busy", String(value));
}

async function fetchReports(query) {
  const response = await fetch(endpoint + "?" + query, { cache: "no-store" });
  if (!response.ok) throw new Error("Could not load reports");
  return { rows: await response.json(), total: Number(response.headers.get("X-Total-Count")) };
}

async function loadReports(message = "") {
  const current = ++request;
  const query = wanted ? "code=" + wanted : active === "all" ? "" : "status=" + active;
  try {
    const found = await fetchReports(query);
    if (current !== request) return; // another tab was opened meanwhile
    reports = found.rows;
    total = found.total;
    queue.replaceChildren(...reports.map(reportRow));
    showNotice(message || summary());
  } catch {
    if (current === request) {
      showNotice("Could not load the queue. Check your connection and refresh.", true);
    }
  }
}

function pressed(status) {
  for (const button of filters) {
    button.setAttribute("aria-pressed", String(button.dataset.status === status));
  }
}

for (const button of filters) {
  button.onclick = () => {
    active = button.dataset.status;
    wanted = reference.value = "";
    pressed(active);
    loadReports();
  };
}
search.onsubmit = (event) => {
  event.preventDefault();
  const digits = reference.value.replace(/\D/g, "");
  if (digits.length !== 8) {
    showNotice("Enter the eight digits of a reference.", true);
    return;
  }
  wanted = digits;
  pressed("");
  loadReports();
};
refresh.onclick = () => loadReports();
loadReports();
