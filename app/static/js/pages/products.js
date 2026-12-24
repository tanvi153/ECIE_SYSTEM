document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("prod-error");
  let currentTier = "";
  let currentPage = 1;
  const pageSize = 15;

  function renderCompactTable(container, rows, emptyMsg) {
    clear(container);
    if (!rows.length) {
      container.appendChild(el("div", { className: "empty-state", text: emptyMsg }));
      return;
    }
    const tbody = el("tbody");
    rows.forEach((r) => {
      const badgeCls = r.tier === "hero" ? "badge badge-positive" : (r.tier === "at_risk" ? "badge badge-negative" : "badge badge-neutral");
      tbody.appendChild(el("tr", {}, [
        el("td", {}, [el("div", { style: "font-weight:600;", text: r.product_title }), el("div", { style: "font-size:11.5px;color:var(--text-muted);", text: r.parent_asin })]),
        el("td", { text: `$${r.price.toFixed(2)}` }),
        el("td", { text: `${r.avg_rating.toFixed(2)} ★` }),
        el("td", { text: formatNumber(r.total_reviews) }),
        el("td", {}, el("span", { className: badgeCls, text: `${r.positive_pct.toFixed(1)}%` })),
      ]));
    });
    container.appendChild(el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, [
        el("th", { text: "Product" }),
        el("th", { text: "Price" }),
        el("th", { text: "Rating" }),
        el("th", { text: "Reviews" }),
        el("th", { text: "Positive %" }),
      ])),
      tbody,
    ]));
  }

  function renderScatter(items) {
    if (!window.Plotly || !items.length) return;
    const grouped = {};
    items.forEach((p) => {
      if (!grouped[p.category]) grouped[p.category] = [];
      grouped[p.category].push(p);
    });
    const traces = Object.entries(grouped).map(([cat, list]) => ({
      name: cat,
      x: list.map((p) => p.price),
      y: list.map((p) => p.avg_rating),
      text: list.map((p) => `${p.product_title} (${formatNumber(p.total_reviews)} reviews)`),
      mode: "markers",
      type: "scatter",
      marker: { size: list.map((p) => Math.max(8, Math.min(34, Math.sqrt(p.total_reviews) * 1.4))), opacity: 0.78 },
    }));
    Plotly.newPlot("chart-price-scatter", traces, {
      margin: { t: 16, r: 16, b: 44, l: 48 },
      xaxis: { title: "Price ($)", gridcolor: "#ebe0c9" },
      yaxis: { title: "Avg Rating (★)", range: [1, 5.2], gridcolor: "#ebe0c9" },
      legend: { orientation: "h", y: 1.15 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { family: "Inter, sans-serif", color: "#4c4541", size: 12 },
      colorway: ["#4C4541", "#AEAC78", "#F2C46A", "#B54D3E", "#7F7D4F"],
    }, { responsive: true, displayModeBar: false });
  }

  async function loadProducts({ updateHeroRisk = false } = {}) {
    clear(errBox);
    try {
      const qs = new URLSearchParams({ page: String(currentPage), page_size: String(pageSize) });
      if (currentTier) qs.set("tier", currentTier);
      const data = await apiFetch(`/api/v1/analytics/products?${qs.toString()}`);

      if (updateHeroRisk) {
        renderCompactTable(document.getElementById("hero-table"), data.hero_products, "No hero products meet the 3.8★ threshold.");
        renderCompactTable(document.getElementById("risk-table"), data.at_risk_products, "Great job — no products currently below 3.0★.");
        const scatterItems = [...data.products];
        if (!scatterItems.length) scatterItems.push(...data.hero_products, ...data.at_risk_products);
        renderScatter(scatterItems);
      }

      renderCompactTable(document.getElementById("catalog-table"), data.products, "No products match the selected filter.");

      const pgBar = document.getElementById("catalog-pagination");
      clear(pgBar);
      const pg = data.pagination;
      pgBar.appendChild(el("span", { text: `Page ${pg.page} of ${Math.max(1, pg.total_pages)} · ${formatNumber(pg.total_items)} products` }));
      const btns = el("div", { style: "display:flex; gap:8px;" });
      btns.appendChild(el("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: "Previous",
        disabled: pg.page <= 1 ? "disabled" : null,
        onclick: () => { if (currentPage > 1) { currentPage--; loadProducts(); } },
      }));
      btns.appendChild(el("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: "Next",
        disabled: pg.page >= pg.total_pages ? "disabled" : null,
        onclick: () => { if (currentPage < pg.total_pages) { currentPage++; loadProducts(); } },
      }));
      pgBar.appendChild(btns);
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  document.querySelectorAll("#tier-filters .pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#tier-filters .pill-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentTier = btn.dataset.tier || "";
      currentPage = 1;
      loadProducts();
    });
  });

  loadProducts({ updateHeroRisk: true });
});
