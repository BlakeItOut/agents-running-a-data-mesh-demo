export function renderLineage(lineage) {
  const trust = lineage.trust || {};
  const summary = document.getElementById("trust-summary");
  summary.innerHTML = `
    <span class="trust-chip">overall: ${escapeHtml(trust.overall || "unknown")}</span>
    <span class="trust-chip">contracts: ${escapeHtml(trust.contracts || "n/a")}</span>
    <span class="trust-chip">freshness SLA: ${escapeHtml(String(trust.freshness_sla_seconds ?? "—"))}s</span>
    <span class="trust-chip">${escapeHtml(trust.notes || "")}</span>
  `;

  const graph = document.getElementById("lineage-graph");
  const edges = lineage.edges || [];
  const nodes = lineage.nodes || [];

  graph.innerHTML = nodes
    .map((node) => {
      const outbound = edges.filter((edge) => edge.from === node.id);
      return `
        <div class="lineage-node-row">
          <div class="lineage-node">
            <span class="kind">${escapeHtml(node.kind)} · ${escapeHtml(node.trust || "")}</span>
            <strong>${escapeHtml(node.label)}</strong>
          </div>
          <ul class="lineage-edges">
            ${
              outbound.length
                ? outbound
                    .map(
                      (edge) =>
                        `<li>→ ${escapeHtml(labelFor(nodes, edge.to))} <em>(${escapeHtml(edge.via)})</em></li>`
                    )
                    .join("")
                : `<li>terminal / sink</li>`
            }
          </ul>
        </div>`;
    })
    .join("");
}

export function bindLineagePanel() {
  const panel = document.getElementById("lineage-panel");
  const openBtn = document.getElementById("lineage-toggle");
  const closeBtn = document.getElementById("lineage-close");

  const setOpen = (open) => {
    panel.hidden = !open;
    openBtn.setAttribute("aria-expanded", open ? "true" : "false");
  };

  openBtn.addEventListener("click", () => setOpen(panel.hidden));
  closeBtn.addEventListener("click", () => setOpen(false));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !panel.hidden) setOpen(false);
  });
}

function labelFor(nodes, id) {
  return nodes.find((node) => node.id === id)?.label || id;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}
