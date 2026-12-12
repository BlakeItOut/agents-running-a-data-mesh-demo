function scoreClass(score) {
  if (score >= 80) return "high";
  if (score >= 65) return "mid";
  return "low";
}

export function renderBoard(corridors, { onSelect } = {}) {
  const body = document.getElementById("board-body");
  const rows = [...(corridors.records || [])].sort(
    (a, b) => b.opportunity_score - a.opportunity_score
  );

  body.innerHTML = rows
    .map(
      (row) => `
      <tr data-corridor-id="${row.id}" tabindex="0">
        <td>
          <span class="cluster-name">${escapeHtml(row.name)}</span>
          <span class="cluster-schools">${escapeHtml(row.school_cluster)}</span>
        </td>
        <td>${escapeHtml(row.corridor)}</td>
        <td>
          <span class="score-chip ${scoreClass(row.opportunity_score)}" title="${escapeAttr(row.summary || "")}">
            ${row.opportunity_score}
          </span>
        </td>
        <td>
          <div class="signal-stack">
            <span class="signal">transit ${row.transit_score}</span>
            <span class="signal">311×${row.open_311_nearby}</span>
            <span class="signal">demo ${row.demo_pressure}</span>
            <span class="signal">buses ${row.vehicles_nearby}</span>
          </div>
        </td>
      </tr>`
    )
    .join("");

  body.querySelectorAll("tr[data-corridor-id]").forEach((tr) => {
    const activate = () => {
      body.querySelectorAll("tr").forEach((el) => el.classList.remove("is-active"));
      tr.classList.add("is-active");
      onSelect?.(tr.dataset.corridorId);
    };
    tr.addEventListener("click", activate);
    tr.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        activate();
      }
    });
  });
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function escapeAttr(value) {
  return escapeHtml(value).replaceAll('"', "&quot;");
}
