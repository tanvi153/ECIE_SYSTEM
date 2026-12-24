document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber, toast } = window.ECIE;
  const errBox = document.getElementById("compare-error");
  const picker = document.getElementById("compare-picker");
  const runBtn = document.getElementById("run-compare-btn");
  const PLOT_FONT = { family: "Inter, sans-serif", color: "#4c4541", size: 11.5 };
  const COLORS = ["#AEAC78", "#4C4541", "#F2C46A", "#B54D3E", "#7F7D4F"];

  const params = new URLSearchParams(window.location.search);
  const initialIds = new Set(
    (params.get("ids") || "")
      .split(",")
      .map((v) => parseInt(v.trim(), 10))
      .filter((n) => Number.isInteger(n) && n > 0)
  );
  const selectedIds = new Set(initialIds);

  function renderResults(data) {
    const wrap = document.getElementById("compare-table-wrap");
    clear(wrap);
    const stores = data.stores || [];
    if (!stores.length) {
      wrap.appendChild(el("div", { className: "empty-state", text: "No comparison data available." }));
      return;
    }

    const tbody = el("tbody");
    const metricRows = [
      ["Total Products", (s) => formatNumber(s.total_products)],
      ["Total Reviews", (s) => formatNumber(s.total_reviews)],
      ["Avg Rating", (s) => `${s.avg_rating.toFixed(2)} ★`],
      ["Positive Share", (s) => `${s.positive_pct.toFixed(1)}%`],
      ["Positive Reviews", (s) => formatNumber(s.positive_reviews)],
      ["Negative Reviews", (s) => formatNumber(s.negative_reviews)],
      ["Net Sentiment Score", (s) => `${s.net_sentiment_score >= 0 ? "+" : ""}${s.net_sentiment_score.toFixed(1)}`],
    ];
    metricRows.forEach(([label, fn]) => {
      const cells = [el("td", { style: "font-weight:600;", text: label })];
      stores.forEach((s) => cells.push(el("td", { text: fn(s) })));
      tbody.appendChild(el("tr", {}, cells));
    });

    const headerCells = [el("th", { text: "Metric" })];
    stores.forEach((s) => headerCells.push(el("th", {}, el("a", { href: `/admin/stores/${s.store_id}`, text: s.store_name }))));
    wrap.appendChild(el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, headerCells)),
      tbody,
    ]));

    if (window.Plotly) {
      Plotly.newPlot("chart-compare-nss", [
        {
          name: "Net Sentiment Score",
          type: "bar",
          x: stores.map((s) => s.store_name),
          y: stores.map((s) => s.net_sentiment_score),
          marker: { color: "#AEAC78" },
        },
        {
          name: "Positive %",
          type: "bar",
          x: stores.map((s) => s.store_name),
          y: stores.map((s) => s.positive_pct),
          marker: { color: "#F2C46A" },
        },
      ], {
        barmode: "group",
        margin: { t: 16, r: 16, b: 48, l: 48 },
        legend: { orientation: "h", y: 1.15 },
        paper_bgcolor: "transparent",
        plot_bgcolor: "transparent",
        font: PLOT_FONT,
      }, { responsive: true, displayModeBar: false });

      const tierMap = data.price_tier_breakdown || {};
      const allTiers = [...new Set(Object.values(tierMap).flat().map((t) => t.tier))].sort();
      Plotly.newPlot("chart-compare-tiers", stores.map((s, idx) => {
        const list = tierMap[s.store_name] || [];
        return {
          name: s.store_name,
          type: "bar",
          x: allTiers,
          y: allTiers.map((tierName) => {
            const hit = list.find((t) => t.tier === tierName);
            return hit ? hit.avg_rating : 0;
          }),
          marker: { color: COLORS[idx % COLORS.length] },
        };
      }), {
        barmode: "group",
        margin: { t: 16, r: 16, b: 60, l: 48 },
        yaxis: { title: "Avg Rating", range: [0, 5] },
        legend: { orientation: "h", y: 1.15 },
        paper_bgcolor: "transparent",
        plot_bgcolor: "transparent",
        font: PLOT_FONT,
      }, { responsive: true, displayModeBar: false });
    }
  }

  async function executeCompare() {
    clear(errBox);
    const ids = [...selectedIds];
    if (ids.length < 2 || ids.length > 5) {
      showErrorBanner(errBox, "Select between 2 and 5 storefronts to compare.");
      return;
    }
    const qs = ids.join(",");
    window.history.replaceState(null, "", `/admin/stores/compare?ids=${encodeURIComponent(qs)}`);
    try {
      const data = await apiFetch(`/api/v1/admin/stores/compare?ids=${encodeURIComponent(qs)}`);
      renderResults(data);
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  runBtn.addEventListener("click", executeCompare);

  (async () => {
    try {
      const stores = await apiFetch("/api/v1/admin/stores");
      clear(picker);
      stores.forEach((s) => {
        const cb = el("input", { type: "checkbox" });
        cb.checked = selectedIds.has(s.store_id);
        cb.addEventListener("change", () => {
          if (cb.checked) {
            if (selectedIds.size >= 5) {
              cb.checked = false;
              toast("Maximum 5 storefronts can be compared at once.", "info");
              return;
            }
            selectedIds.add(s.store_id);
          } else {
            selectedIds.delete(s.store_id);
          }
        });
        picker.appendChild(el("label", {
          style: "display:inline-flex;align-items:center;gap:6px;padding:6px 10px;border:1px solid #decbba;border-radius:7px;background:#fcf7f2;cursor:pointer;font-size:12.5px;",
        }, [cb, s.store_name]));
      });

      if (selectedIds.size >= 2 && selectedIds.size <= 5) {
        await executeCompare();
      } else if (selectedIds.size === 1) {
        toast("Pick at least 1 more store to run the side-by-side comparison.", "info");
      }
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  })();
});
