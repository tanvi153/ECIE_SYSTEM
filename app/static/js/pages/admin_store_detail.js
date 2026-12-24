document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("store-detail-error");
  const root = document.getElementById("store-detail-root");
  const storeId = root ? root.dataset.storeId : "";
  const PLOT_FONT = { family: "Inter, sans-serif", color: "#4c4541", size: 11.5 };

  function renderProductTable(containerId, items, badgeClass, label) {
    const wrap = document.getElementById(containerId);
    clear(wrap);
    if (!items || !items.length) {
      wrap.appendChild(el("div", { className: "empty-state", text: `No ${label.toLowerCase()} products found for this storefront.` }));
      return;
    }
    const tbody = el("tbody");
    items.slice(0, 12).forEach((p) => {
      tbody.appendChild(el("tr", {}, [
        el("td", { style: "font-weight:500;", text: p.product_title }),
        el("td", { text: p.category }),
        el("td", { text: `$${p.price.toFixed(2)}` }),
        el("td", {}, el("span", { className: badgeClass, text: `${p.avg_rating.toFixed(2)} ★` })),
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
      const data = await apiFetch(`/api/v1/admin/stores/${encodeURIComponent(storeId)}`);
      const k = data.kpis;

      document.getElementById("store-detail-title").textContent = k.store_name;
      document.getElementById("store-detail-subtitle").textContent =
        `Store ID #${k.store_id} · ${formatNumber(data.total_products)} monitored products · Read-only administrator deep-dive.`;
      document.getElementById("store-compare-link").href =
        `/admin/stores/compare?ids=${encodeURIComponent(String(k.store_id))}`;

      const kpis = document.getElementById("store-detail-kpis");
      clear(kpis);
      [
        ["Total Reviews", formatNumber(k.total_reviews), `${formatNumber(k.positive_reviews)} pos · ${formatNumber(k.negative_reviews)} neg`],
        ["Average Rating", `${k.avg_rating.toFixed(2)} ★`, "Weighted across all listings"],
        ["Net Sentiment Score", `${k.net_sentiment_score >= 0 ? "+" : ""}${k.net_sentiment_score.toFixed(1)}`, `Dissatisfaction: ${k.dissatisfaction_rate.toFixed(1)}%`],
        ["Catalog Size", formatNumber(data.total_products), `${data.hero_products.length} hero · ${data.at_risk_products.length} at-risk`],
      ].forEach(([lbl, val, meta]) => {
        kpis.appendChild(el("div", { className: "kpi-card" }, [
          el("div", { className: "kpi-label", text: lbl }),
          el("div", { className: "kpi-value", text: val }),
          el("div", { className: "kpi-meta", text: meta }),
        ]));
      });

      renderProductTable("store-hero-table", data.hero_products, "badge badge-positive", "Hero");
      renderProductTable("store-risk-table", data.at_risk_products, "badge badge-negative", "At-risk");

      if (window.Plotly) {
        const comp = data.benchmarks.comparison || [];
        Plotly.newPlot("chart-store-bench", [
          {
            name: k.store_name,
            type: "bar",
            x: comp.map((c) => c.metric),
            y: comp.map((c) => c.store_value),
            marker: { color: "#AEAC78" },
          },
          {
            name: "Platform Avg",
            type: "bar",
            x: comp.map((c) => c.metric),
            y: comp.map((c) => c.platform_avg),
            marker: { color: "#4C4541" },
          },
        ], {
          barmode: "group",
          margin: { t: 16, r: 16, b: 48, l: 48 },
          legend: { orientation: "h", y: 1.15 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });

        const tiers = data.benchmarks.price_tiers || [];
        Plotly.newPlot("chart-store-tiers", [{
          type: "bar",
          x: tiers.map((t) => t.tier),
          y: tiers.map((t) => t.avg_rating),
          marker: { color: "#F2C46A" },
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
