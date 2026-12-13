import {
  bindLayerToggles,
  defaultActiveLayers,
  initMapScaffold,
  renderMapPins,
} from "./map.js";
import { renderBoard } from "./board.js";
import { renderFeed } from "./feed.js";
import { bindLineagePanel, renderLineage } from "./lineage.js";

const DATA_FILES = {
  vehicles: "data/vehicles.json",
  schools: "data/schools.json",
  busStops: "data/bus_stops.json",
  open311: "data/open311_requests.json",
  demolitions: "data/demolitions.json",
  corridors: "data/corridors.json",
  opportunities: "data/opportunities.json",
  lineage: "data/lineage.json",
};

async function loadJson(path) {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`Failed to load ${path}: ${response.status}`);
  }
  return response.json();
}

async function loadAll() {
  const entries = await Promise.all(
    Object.entries(DATA_FILES).map(async ([key, path]) => [key, await loadJson(path)])
  );
  return Object.fromEntries(entries);
}

function showToast(message) {
  const toast = document.getElementById("prompt-toast");
  toast.hidden = false;
  toast.textContent = message;
  window.clearTimeout(showToast._timer);
  showToast._timer = window.setTimeout(() => {
    toast.hidden = true;
  }, 4200);
}

function bindPrompt() {
  const form = document.getElementById("prompt-form");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const value = new FormData(form).get("prompt")?.toString().trim();
    if (!value) {
      showToast("Enter a plain-language question to scan.");
      return;
    }
    showToast(
      `Recorded prompt (scaffold): “${value}” — live prompt→product agent path lands after Streaming Agent / C5.`
    );
  });
}

function assertMockSources(datasets) {
  const offenders = Object.entries(datasets)
    .filter(([, value]) => value && value.source && value.source !== "mock")
    .map(([key]) => key);
  if (offenders.length) {
    console.warn("Expected mock source label on", offenders.join(", "));
  }
}

async function main() {
  initMapScaffold();
  bindLineagePanel();
  bindPrompt();

  const datasets = await loadAll();
  assertMockSources(datasets);

  let activeLayers = defaultActiveLayers();
  let filterCorridorId = null;

  const paintMap = () => renderMapPins(datasets, activeLayers);
  paintMap();
  bindLayerToggles((next) => {
    activeLayers = next;
    paintMap();
  });

  renderBoard(datasets.corridors, {
    onSelect: (corridorId) => {
      filterCorridorId =
        filterCorridorId === corridorId ? null : corridorId;
      renderFeed(datasets.opportunities, { filterCorridorId });
    },
  });
  renderFeed(datasets.opportunities);
  renderLineage(datasets.lineage);

  document.title = "Detroit Opportunity Scan · mock scaffold";
}

main().catch((error) => {
  console.error(error);
  showToast(`UI failed to load mock data: ${error.message}`);
});
