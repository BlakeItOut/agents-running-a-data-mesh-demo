const state = new Map();

export function renderFeed(opportunities, { filterCorridorId } = {}) {
  const root = document.getElementById("feed-list");
  let records = [...(opportunities.records || [])].sort((a, b) => a.rank - b.rank);

  if (filterCorridorId) {
    records = records.filter((item) => item.corridor_id === filterCorridorId);
  }

  if (!records.length) {
    root.innerHTML = `<p class="zone-note">No ranked opportunities for this cluster in the mock set.</p>`;
    return;
  }

  root.innerHTML = records
    .map((item, index) => {
      const status = state.get(item.id) || item.status || "pending";
      const statusClass =
        status === "approved"
          ? "is-approved"
          : status === "dismissed"
            ? "is-dismissed"
            : "";
      return `
        <article class="opp-card ${statusClass}" data-opp-id="${item.id}" style="animation-delay:${index * 40}ms">
          <div class="opp-top">
            <div>
              <div class="opp-rank">Rank ${item.rank} · score ${item.score}</div>
              <h3 class="opp-title">${escapeHtml(item.title)}</h3>
            </div>
            <span class="status-tag">${escapeHtml(status)}</span>
          </div>
          <p class="opp-summary">${escapeHtml(item.summary)}</p>
          <ul class="evidence">
            ${(item.evidence || [])
              .map(
                (ev) => `
              <li>
                <span class="src">${escapeHtml(ev.source)} · conf ${(ev.confidence * 100).toFixed(0)}%</span>
                ${escapeHtml(ev.claim)}
              </li>`
              )
              .join("")}
          </ul>
          <div class="card-actions">
            <button type="button" class="approve" data-action="approve" ${status !== "pending" ? "disabled" : ""}>Approve</button>
            <button type="button" class="dismiss" data-action="dismiss" ${status !== "pending" ? "disabled" : ""}>Dismiss</button>
          </div>
        </article>`;
    })
    .join("");

  root.querySelectorAll(".card-actions button").forEach((button) => {
    button.addEventListener("click", () => {
      const card = button.closest(".opp-card");
      const id = card.dataset.oppId;
      const next = button.dataset.action === "approve" ? "approved" : "dismissed";
      state.set(id, next);
      renderFeed(opportunities, { filterCorridorId });
    });
  });
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}
