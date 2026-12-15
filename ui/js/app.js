const BOUNDS = { minLon: -83.287, maxLon: -82.91, minLat: 42.255, maxLat: 42.46 };
const VIEW = { width: 640, height: 520, pad: 28 };
const DETROIT_RING = [
  [-83.287, 42.331],
  [-83.255, 42.45],
  [-83.16, 42.452],
  [-83.08, 42.45],
  [-82.98, 42.445],
  [-82.91, 42.42],
  [-82.915, 42.355],
  [-82.96, 42.31],
  [-83.02, 42.295],
  [-83.1, 42.3],
  [-83.18, 42.305],
  [-83.25, 42.315],
  [-83.287, 42.331],
];

const LAYERS = [
  { id: "vehicles", label: "Buses", color: "var(--bus)", on: true },
  { id: "schools", label: "Schools", color: "var(--school)", on: true },
  { id: "stops", label: "Stops", color: "var(--stop)", on: false },
  { id: "parcels", label: "Land bank", color: "var(--parcel)", on: true },
];

const state = {
  snapshot: null,
  selectedId: null,
  layers: Object.fromEntries(LAYERS.map((layer) => [layer.id, layer.on])),
  approved: loadSet("scan-approved"),
  dismissed: loadSet("scan-dismissed"),
  requestId: 0,
};

const svgNS = "http://www.w3.org/2000/svg";

function loadSet(key) {
  try {
    return new Set(JSON.parse(sessionStorage.getItem(key) || "[]"));
  } catch {
    return new Set();
  }
}

function saveSet(key, values) {
  sessionStorage.setItem(key, JSON.stringify([...values]));
}

function project(lon, lat) {
  const x =
    VIEW.pad +
    ((lon - BOUNDS.minLon) / (BOUNDS.maxLon - BOUNDS.minLon)) * (VIEW.width - VIEW.pad * 2);
  const y =
    VIEW.pad +
    (1 - (lat - BOUNDS.minLat) / (BOUNDS.maxLat - BOUNDS.minLat)) * (VIEW.height - VIEW.pad * 2);
  return { x, y };
}

function el(tag, attrs, children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (key === "class") node.className = value;
    else if (value != null) node.setAttribute(key, value);
  }
  for (const child of children || []) {
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function badge(status) {
  const label = status === "proven" ? "Proven" : "Provisional";
  return el("span", { class: `badge ${status === "proven" ? "proven" : "provisional"}` }, [label]);
}

function mph(speedMps) {
  if (speedMps == null || Number.isNaN(Number(speedMps))) return "speed n/a";
  return `${Math.round(Number(speedMps) * 2.23694)} mph`;
}

function drawOutline() {
  const group = document.getElementById("detroit-outline");
  const d =
    DETROIT_RING.map((pair, index) => {
      const { x, y } = project(pair[0], pair[1]);
      return `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
    }).join(" ") + " Z";
  const path = document.createElementNS(svgNS, "path");
  path.setAttribute("d", d);
  path.setAttribute("class", "city-outline");
  group.replaceChildren(path);
}

function pin(parent, lon, lat, attrs, title) {
  if (lon == null || lat == null) return;
  if (lon < BOUNDS.minLon || lon > BOUNDS.maxLon || lat < BOUNDS.minLat || lat > BOUNDS.maxLat) return;
  const { x, y } = project(lon, lat);
  const node = document.createElementNS(svgNS, attrs.shape || "circle");
  node.setAttribute("cx", x.toFixed(1));
  node.setAttribute("cy", y.toFixed(1));
  if (attrs.shape !== "polygon") node.setAttribute("r", String(attrs.r || 3));
  node.setAttribute("fill", attrs.fill);
  node.setAttribute("stroke", attrs.stroke || "white");
  node.setAttribute("stroke-width", attrs.strokeWidth || "0.8");
  if (attrs.opacity) node.setAttribute("opacity", attrs.opacity);
  node.addEventListener("pointerenter", (event) => showTip(event, title));
  node.addEventListener("pointerleave", hideTip);
  parent.append(node);
}

function showTip(event, text) {
  const tip = document.getElementById("map-tooltip");
  tip.hidden = false;
  tip.textContent = text;
  const shell = document.querySelector(".map-shell");
  const rect = shell.getBoundingClientRect();
  const x = Math.min(event.clientX - rect.left + 8, rect.width - 180);
  const y = Math.max(event.clientY - rect.top - 36, 8);
  tip.style.left = `${x}px`;
  tip.style.bottom = "auto";
  tip.style.top = `${y}px`;
}

function hideTip() {
  document.getElementById("map-tooltip").hidden = true;
}

function drawMap(snapshot) {
  const pins = document.getElementById("map-pins");
  pins.replaceChildren();
  const map = snapshot.map;
  if (state.layers.stops) {
    for (const stop of map.stops) {
      pin(pins, stop.lon, stop.lat, { r: 1.6, fill: "#93a8ba", stroke: "#061018", opacity: "0.75" }, `${stop.name} · ${stop.claim_status}`);
    }
  }
  if (state.layers.parcels) {
    for (const parcel of map.parcel_pins) {
      pin(
        pins,
        parcel.lon,
        parcel.lat,
        { r: 2.2, fill: "#e08a4f", stroke: "#1a0d08", strokeWidth: "0.4" },
        `Land bank ${parcel.parcel_number} · ${parcel.claim_status}`,
      );
    }
  }
  if (state.layers.schools) {
    for (const school of snapshot.clusters) {
      const selected = school.id === state.selectedId;
      pin(
        pins,
        school.lon,
        school.lat,
        {
          r: school.rank <= snapshot.feed_limit ? 5 : 3,
          fill: selected ? "#2ee0d0" : "#8eb8ea",
          stroke: selected ? "#f3fffd" : "#061018",
          strokeWidth: selected ? "1.6" : "0.6",
        },
        `${school.rank}. ${school.name} · score ${school.score} · ${school.claim_status}`,
      );
    }
  }
  if (state.layers.vehicles) {
    for (const vehicle of map.vehicles) {
      const route = vehicle.route_short_name || vehicle.route_id || "?";
      busPin(
        pins,
        vehicle.lon,
        vehicle.lat,
        `Bus ${vehicle.vehicle_id} route ${route} · ${mph(vehicle.speed_mps)} · ${vehicle.claim_status}`,
      );
    }
  }
}

function busPin(parent, lon, lat, title) {
  if (lon == null || lat == null) return;
  if (lon < BOUNDS.minLon || lon > BOUNDS.maxLon || lat < BOUNDS.minLat || lat > BOUNDS.maxLat) return;
  const { x, y } = project(lon, lat);
  const halo = document.createElementNS(svgNS, "circle");
  halo.setAttribute("class", "pin-bus-halo");
  halo.setAttribute("cx", x.toFixed(1));
  halo.setAttribute("cy", y.toFixed(1));
  halo.setAttribute("r", "8");
  const core = document.createElementNS(svgNS, "circle");
  core.setAttribute("class", "pin-bus");
  core.setAttribute("cx", x.toFixed(1));
  core.setAttribute("cy", y.toFixed(1));
  core.setAttribute("r", "3.1");
  core.addEventListener("pointerenter", (event) => showTip(event, title));
  core.addEventListener("pointerleave", hideTip);
  parent.append(halo, core);
}

function renderBoard(snapshot) {
  const body = document.getElementById("board-body");
  body.replaceChildren();
  for (const row of snapshot.clusters) {
    const tr = document.createElement("tr");
    tr.setAttribute("aria-selected", row.id === state.selectedId ? "true" : "false");
    tr.append(
      el("td", { class: "num" }, [String(row.rank)]),
      el("td", {}, [row.name]),
      el("td", { class: "num" }, [row.zip_code || ""]),
      el("td", {}, [el("span", { class: "score-chip score-chip-compact" }, [String(row.score)])]),
      el("td", {}, [badge(row.claim_status)]),
    );
    tr.addEventListener("click", () => {
      state.selectedId = row.id;
      render(snapshot);
    });
    body.append(tr);
  }
  document.getElementById("board-note").textContent =
    `${snapshot.clusters.length} school clusters · click a row to mark it on the map`;
}

function renderFeed(snapshot) {
  const list = document.getElementById("feed-list");
  list.replaceChildren();
  const cards = snapshot.clusters
    .slice(0, snapshot.feed_limit)
    .filter((row) => !state.dismissed.has(row.id));
  document.getElementById("feed-note").textContent = snapshot.map.parcel_pins_note;
  if (!cards.length) {
    list.append(el("p", {}, ["No ranked cards in this view. Clear dismissals or widen the filter."]));
    return;
  }
  for (const row of cards) {
    const card = el("article", { class: state.approved.has(row.id) ? "card is-approved" : "card" });
    const head = el("div", { class: "card-head" });
    head.append(
      el("span", { class: "rank-chip" }, [String(row.rank)]),
      el("div", { class: "card-title" }, [
        el("h3", {}, [row.name]),
        el("p", {}, [`${row.address} · ZIP ${row.zip_code}`]),
      ]),
      el("div", { class: "score-chip" }, [
        el("span", { class: "score-chip-label" }, ["Score"]),
        el("span", { class: "score-chip-value" }, [String(row.score)]),
      ]),
    );
    card.append(
      head,
      el("div", { class: "card-meta" }, [
        badge(row.claim_status),
        el("span", { class: "maturity-tag" }, [row.maturity]),
      ]),
      el("p", { class: "breakdown" }, [row.score_breakdown]),
    );
    const items = document.createElement("ul");
    for (const fact of row.evidence) {
      const examples = fact.examples && fact.examples.length ? ` Examples: ${fact.examples.join(", ")}.` : "";
      items.append(
        el("li", {}, [
          `${fact.fact}${examples} `,
          `${fact.product_id} · ${fact.maturity} · ${fact.claim_status}`,
        ]),
      );
    }
    card.append(items);
    const actions = el("div", { class: "card-actions" });
    const approve = el("button", { type: "button", class: "primary" }, [
      state.approved.has(row.id) ? "Approved" : "Approve",
    ]);
    approve.addEventListener("click", () => {
      if (state.approved.has(row.id)) state.approved.delete(row.id);
      else state.approved.add(row.id);
      saveSet("scan-approved", state.approved);
      render(snapshot);
    });
    const dismiss = el("button", { type: "button" }, ["Dismiss"]);
    dismiss.addEventListener("click", () => {
      state.dismissed.add(row.id);
      saveSet("scan-dismissed", state.dismissed);
      render(snapshot);
    });
    actions.append(approve, dismiss);
    card.append(actions);
    list.append(card);
  }
}

function renderLineage(snapshot) {
  const graph = document.getElementById("lineage-graph");
  graph.replaceChildren();
  graph.append(el("p", {}, [snapshot.trust.detail]));
  for (const node of snapshot.lineage.nodes) {
    const block = el("article", { class: "lineage-node" });
    block.append(
      badge(node.claim_status),
      el("h3", {}, [`${node.name} · ${node.maturity}`]),
      el("p", {}, [node.product_id]),
      el("p", {}, [node.evidence]),
    );
    graph.append(block);
  }
  for (const edge of snapshot.lineage.edges) {
    graph.append(el("p", { class: "lineage-edge" }, [`${edge.from} → ${edge.to} (${edge.label})`]));
  }
  const vehicles = snapshot.sources.vehicles || {};
  const fetched = vehicles.fetched_at || "unknown time";
  document.getElementById("lineage-note").textContent =
    `${vehicles.count ?? 0} vehicles fetched ${fetched}. ${vehicles.join || ""}`;
}

function syncLevers(scoring) {
  document.getElementById("radius_m").value = String(scoring.radius_m);
  document.getElementById("transit_mode").value = scoring.transit_mode;
  for (const name of ["land_bank_weight", "vacant_weight", "transit_weight"]) {
    document.getElementById(name).value = String(scoring[name]);
    document.getElementById(`${name}_out`).textContent = String(scoring[name]);
  }
  const term =
    scoring.transit_mode === "gap" ? scoring.transit_term_gap : scoring.transit_term_served;
  const note = document.getElementById("formula-note");
  note.textContent = `score = ${scoring.expression}. transit_term (${scoring.transit_mode}) = ${term}.`;
  note.title = scoring.note;
}

function render(snapshot) {
  state.snapshot = snapshot;
  const pill = document.getElementById("trust-pill");
  pill.textContent = snapshot.trust.headline;
  pill.className = `trust-pill ${snapshot.trust.claim_status === "proven" ? "proven" : "provisional"}`;
  const vehicleMeta = snapshot.sources.vehicles || {};
  const notes = (snapshot.prompt_notes || []).join(" ");
  const source = document.getElementById("source-banner");
  if (snapshot.screen_label) source.textContent = snapshot.screen_label;
  document.getElementById("trust-strip").textContent =
    `${snapshot.trust.detail} ${notes} Vehicles: ${vehicleMeta.count ?? 0} at ${vehicleMeta.fetched_at || "n/a"} (${vehicleMeta.origin || "unlabeled"}).`;
  document.getElementById("map-note").textContent =
    `Equirectangular city outline. ${snapshot.map.vehicles.length} buses, ${snapshot.clusters.length} schools, ${snapshot.map.parcel_pins.length} land-bank sample pins.`;
  syncLevers(snapshot.scoring);
  drawMap(snapshot);
  renderBoard(snapshot);
  renderFeed(snapshot);
  renderLineage(snapshot);
  document.getElementById("error-banner").hidden = true;
}

function showError(message) {
  const banner = document.getElementById("error-banner");
  banner.hidden = false;
  banner.textContent = message;
}

async function load(extra) {
  const id = ++state.requestId;
  const params = new URLSearchParams(new FormData(document.getElementById("lever-form")));
  params.set("prompt", document.getElementById("prompt-input").value);
  if (extra && extra.fresh) params.set("fresh", "1");
  document.getElementById("app").classList.add("is-busy");
  try {
    const response = await fetch(`/api/snapshot?${params.toString()}`);
    const body = await response.json();
    if (id !== state.requestId) return;
    if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
    render(body);
  } catch (error) {
    if (id !== state.requestId) return;
    showError(error instanceof Error ? error.message : String(error));
  } finally {
    if (id === state.requestId) document.getElementById("app").classList.remove("is-busy");
  }
}

function setupLayers() {
  const host = document.getElementById("layer-toggles");
  for (const layer of LAYERS) {
    const input = el("input", { type: "checkbox", id: `layer-${layer.id}` });
    input.checked = state.layers[layer.id];
    input.addEventListener("change", () => {
      state.layers[layer.id] = input.checked;
      if (state.snapshot) drawMap(state.snapshot);
    });
    const label = el("label", {}, [input, layer.label]);
    host.append(label);
  }
}

function setupLineage() {
  const panel = document.getElementById("lineage-panel");
  const toggle = document.getElementById("lineage-toggle");
  function setOpen(open) {
    panel.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
  }
  toggle.addEventListener("click", () => setOpen(panel.hidden));
  document.getElementById("lineage-close").addEventListener("click", () => setOpen(false));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") setOpen(false);
  });
}

function setupControls() {
  document.getElementById("prompt-form").addEventListener("submit", (event) => {
    event.preventDefault();
    load();
  });
  document.getElementById("refresh-btn").addEventListener("click", () => load({ fresh: true }));
  const form = document.getElementById("lever-form");
  let timer = 0;
  function scheduleLoad() {
    window.clearTimeout(timer);
    timer = window.setTimeout(() => load(), 200);
  }
  form.addEventListener("input", (event) => {
    const target = event.target;
    if (target instanceof HTMLInputElement && target.type === "range") {
      const out = document.getElementById(`${target.name}_out`);
      if (out) out.textContent = target.value;
    }
    scheduleLoad();
  });
  form.addEventListener("change", scheduleLoad);
  form.addEventListener("submit", (event) => event.preventDefault());
}

drawOutline();
setupLayers();
setupLineage();
setupControls();
load();
