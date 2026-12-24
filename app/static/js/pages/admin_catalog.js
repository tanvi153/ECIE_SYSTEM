document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("admin-catalog-error");
  const PLOT_FONT = { family: "Inter, sans-serif", color: "#4c4541", size: 11.5 };

  function renderProducts(containerId, items, badgeCls) {
    const wrap = document.getElementById(containerId);
    clear(wrap);
    if (!items || !items.length) {
      wrap.appendChild(el("div", { className: "empty-state", text: "No listings found." }));
      return;
    }
    const tbody = el("tbody");
    items.forEach((p) => {
      tbody.appendChild(el("tr", {}, [
        el("td", { style: "font-weight:500;", text: p.product_title }),
        el("td", { text: p.category }),
        el("td", { text: `$${p.price.toFixed(2)}` }),
        el("td", {}, el("span", { className: badgeCls, text: `${p.avg_rating.toFixed(2)} ★` })),
        el("td", { text: formatNumber(p.total_reviews) }),
      ]));
    });
    wrap.appendChild(el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, [
        el("th", { text: "Product" }),
        el("th", { text: "Category" }),
        el("th", { text: "Price" }),
        el("th", { text: "Rating" }),
        el("th", { text: "Reviews" }),
      ])),
      tbody,
    ]));
  }

  (async () => {
    try {
      const data = await apiFetch("/api/v1/admin/catalog");

      const kpis = document.getElementById("admin-catalog-kpis");
      clear(kpis);
      [
        ["Total Products", formatNumber(data.total_products), "Across all monitored brands"],
        ["Hero Listings", formatNumber(data.hero_count), "Avg rating ≥ 3.8★"],
        ["Standard Listings", formatNumber(data.standard_count), "Avg rating 3.01★ – 3.79★"],
        ["At-Risk Listings", formatNumber(data.at_risk_count), "Avg rating ≤ 3.0★"],
      ].forEach(([lbl, val, meta]) => {
        kpis.appendChild(el("div", { className: "kpi-card" }, [
          el("div", { className: "kpi-label", text: lbl }),
          el("div", { className: "kpi-value", text: val }),
          el("div", { className: "kpi-meta", text: meta }),
        ]));
      });

      const catWrap = document.getElementById("table-cat-health");
      clear(catWrap);
      const tbody = el("tbody");
      data.categories.forEach((c) => {
        tbody.appendChild(el("tr", {}, [
          el("td", { style: "font-weight:600;", text: c.category }),
          el("td", { text: formatNumber(c.total_products) }),
          el("td", { text: formatNumber(c.total_reviews) }),
          el("td", { text: `${c.avg_rating.toFixed(2)} ★` }),
          el("td", {}, el("span", { className: "badge badge-positive", text: formatNumber(c.hero_count) })),
          el("td", { text: formatNumber(c.standard_count) }),
          el("td", {}, el("span", { className: "badge badge-negative", text: formatNumber(c.at_risk_count) })),
        ]));
      });
      catWrap.appendChild(el("table", { className: "data-table" }, [
        el("thead", {}, el("tr", {}, [
          el("th", { text: "Category" }),
          el("th", { text: "Products" }),
          el("th", { text: "Reviews" }),
          el("th", { text: "Avg Rating" }),
          el("th", { text: "Hero" }),
          el("th", { text: "Standard" }),
          el("th", { text: "At-Risk" }),
        ])),
        tbody,
      ]));

      renderProducts("table-top-hero", data.top_hero_products, "badge badge-positive");
      renderProducts("table-top-risk", data.top_at_risk_products, "badge badge-negative");

      if (window.Plotly) {
        const cats = data.categories;
        Plotly.newPlot("chart-cat-health", [
          { name: "Hero", type: "bar", orientation: "h", y: cats.map((c) => c.category), x: cats.map((c) => c.hero_count), marker: { color: "#AEAC78" } },
          { name: "Standard", type: "bar", orientation: "h", y: cats.map((c) => c.category), x: cats.map((c) => c.standard_count), marker: { color: "#F2C46A" } },
          { name: "At-Risk", type: "bar", orientation: "h", y: cats.map((c) => c.category), x: cats.map((c) => c.at_risk_count), marker: { color: "#B54D3E" } },
        ], {
          barmode: "stack",
          margin: { t: 16, r: 16, b: 36, l: 160 },
          legend: { orientation: "h", y: 1.12 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });

        const tiers = data.price_tiers || [];
        Plotly.newPlot("chart-catalog-tiers", [{
          type: "bar",
          x: tiers.map((t) => t.tier),
          y: tiers.map((t) => t.avg_rating),
          marker: { color: "#4C4541" },
          hovertemplate: "<b>%{x}</b><br>Avg Rating: %{y:.2f} ★<extra></extra>",
        }], {
          margin: { t: 16, r: 16, b: 56, l: 48 },
          yaxis: { title: "Avg Rating", range: [0, 5] },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });
      }
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  })();
});
