/** Detroit bbox (approx) for placeholder map projection. */
const BOUNDS = {
  minLon: -83.28,
  maxLon: -82.9,
  minLat: 42.26,
  maxLat: 42.46,
};

const VIEW = { width: 640, height: 520, pad: 28 };

/** Simplified Detroit outline in lon/lat rings (not survey-grade). */
const DETROIT_RING = [
  [-83.287, 42.331],
  [-83.255, 42.450],
  [-83.160, 42.452],
  [-83.080, 42.450],
  [-82.980, 42.445],
  [-82.910, 42.420],
  [-82.915, 42.355],
  [-82.960, 42.310],
  [-83.020, 42.295],
  [-83.100, 42.300],
  [-83.180, 42.305],
  [-83.250, 42.315],
  [-83.287, 42.331],
];

const CORRIDOR_PATHS = [
  // Woodward-ish
  [
    [-83.052, 42.329],
    [-83.060, 42.350],
    [-83.068, 42.375],
    [-83.075, 42.410],
  ],
  // Grand River-ish
  [
    [-83.050, 42.331],
    [-83.100, 42.350],
    [-83.160, 42.380],
    [-83.210, 42.405],
  ],
  // Van Dyke-ish
  [
    [-83.020, 42.335],
    [-83.012, 42.360],
    [-83.005, 42.390],
    [-82.995, 42.420],
  ],
];

const LAYERS = [
  { id: "buses", label: "Buses", color: "var(--bus)" },
  { id: "schools", label: "Schools", color: "var(--school)" },
  { id: "civic", label: "311", color: "var(--civic)" },
  { id: "demolitions", label: "Demo pipeline", color: "var(--demo)" },
];

export function project(lon, lat) {
  const x =
    VIEW.pad +
    ((lon - BOUNDS.minLon) / (BOUNDS.maxLon - BOUNDS.minLon)) *
      (VIEW.width - VIEW.pad * 2);
  const y =
    VIEW.pad +
    (1 - (lat - BOUNDS.minLat) / (BOUNDS.maxLat - BOUNDS.minLat)) *
      (VIEW.height - VIEW.pad * 2);
  return { x, y };
}

function pathFromRing(ring) {
  return ring
    .map((pair, i) => {
      const { x, y } = project(pair[0], pair[1]);
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(" ") + " Z";
}

function pathFromLine(line) {
  return line
    .map((pair, i) => {
      const { x, y } = project(pair[0], pair[1]);
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(" ");
}

export function initMapScaffold() {
  const outline = document.getElementById("detroit-outline");
  const corridors = document.getElementById("map-corridors");
  outline.innerHTML = `<path d="${pathFromRing(DETROIT_RING)}" />`;
  corridors.innerHTML = CORRIDOR_PATHS.map(
    (line) => `<path d="${pathFromLine(line)}" />`
  ).join("");

  const toggles = document.getElementById("layer-toggles");
  toggles.innerHTML = LAYERS.map(
    (layer) => `
      <label>
        <input type="checkbox" data-layer="${layer.id}" checked />
        ${layer.label}
      </label>`
  ).join("");

  const legend = document.getElementById("map-legend");
  legend.innerHTML = LAYERS.map(
    (layer) => `
      <li><span class="swatch ${layer.id}" aria-hidden="true"></span>${layer.label}</li>`
  ).join("");
}

function pinTitle(layer, record) {
  if (layer === "buses") {
    return `Bus ${record.vehicle_id} · route ${record.route_id} ${record.route_name || ""}`;
  }
  if (layer === "schools") return record.name;
  if (layer === "civic") return `${record.service_name} (#${record.service_request_id})`;
  if (layer === "demolitions") return `${record.address} · ${record.status}`;
  return layer;
}

function pinDetail(layer, record) {
  if (layer === "buses") {
    const speed = record.speed ?? record.speed_mps ?? 0;
    return `${record.current_status || "IN_TRANSIT"} · ${Number(speed).toFixed(1)} m/s`;
  }
  if (layer === "schools") return `${record.school_type} · ${record.operator || ""}`;
  if (layer === "civic") return record.address || record.description || "";
  if (layer === "demolitions") return `${record.program} · planned ${record.planned_date}`;
  return "";
}

export function renderMapPins(datasets, activeLayers) {
  const root = document.getElementById("map-pins");
  const tooltip = document.getElementById("map-tooltip");
  const fragments = [];

  const collections = [
    {
      id: "buses",
      records: datasets.vehicles.records || [],
      lon: (r) => r.longitude,
      lat: (r) => r.latitude,
    },
    {
      id: "schools",
      records: datasets.schools.records || [],
      lon: (r) => r.longitude,
      lat: (r) => r.latitude,
    },
    {
      id: "civic",
      records: datasets.open311.records || [],
      lon: (r) => (typeof r.lon === "number" ? r.lon : r.long),
      lat: (r) => r.lat,
    },
    {
      id: "demolitions",
      records: datasets.demolitions.records || [],
      lon: (r) => r.longitude,
      lat: (r) => r.latitude,
    },
  ];

  for (const collection of collections) {
    if (!activeLayers.has(collection.id)) continue;
    for (const record of collection.records) {
      const lon = collection.lon(record);
      const lat = collection.lat(record);
      if (typeof lon !== "number" || typeof lat !== "number") continue;
      const { x, y } = project(lon, lat);
      const title = pinTitle(collection.id, record);
      const detail = pinDetail(collection.id, record);
      fragments.push(`
        <g class="pin ${collection.id} pulse"
           data-layer="${collection.id}"
           data-title="${escapeAttr(title)}"
           data-detail="${escapeAttr(detail)}"
           transform="translate(${x.toFixed(1)} ${y.toFixed(1)})">
          <circle class="halo" r="8" />
          <circle class="core" r="5.5" />
        </g>`);
    }
  }

  root.innerHTML = fragments.join("");

  root.querySelectorAll(".pin").forEach((pin) => {
    pin.addEventListener("pointerenter", (event) => {
      const target = event.currentTarget;
      tooltip.hidden = false;
      tooltip.innerHTML = `<strong>${target.dataset.title}</strong>${target.dataset.detail || ""}`;
      positionTooltip(event, tooltip);
    });
    pin.addEventListener("pointermove", (event) => positionTooltip(event, tooltip));
    pin.addEventListener("pointerleave", () => {
      tooltip.hidden = true;
    });
  });
}

function positionTooltip(event, tooltip) {
  const shell = document.querySelector(".map-shell");
  const rect = shell.getBoundingClientRect();
  const x = event.clientX - rect.left + 12;
  const y = event.clientY - rect.top + 12;
  tooltip.style.left = `${Math.min(x, rect.width - 220)}px`;
  tooltip.style.top = `${Math.min(y, rect.height - 70)}px`;
}

function escapeAttr(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

export function bindLayerToggles(onChange) {
  const root = document.getElementById("layer-toggles");
  root.addEventListener("change", () => {
    const active = new Set(
      [...root.querySelectorAll("input[data-layer]:checked")].map(
        (el) => el.dataset.layer
      )
    );
    onChange(active);
  });
}

export function defaultActiveLayers() {
  return new Set(LAYERS.map((layer) => layer.id));
}
