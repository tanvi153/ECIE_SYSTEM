document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("admin-dash-error");
  const PLOT_FONT = { family: "Inter, sans-serif", color: "#4c4541", size: 11.5 };
  const SERIES_COLORS = ["#AEAC78", "#4C4541", "#F2C46A", "#B54D3E", "#7F7D4F", "#847A72", "#C69128", "#6F7C46"];

  function renderBrandTable(containerId, rows, tone) {
    const box = document.getElementById(containerId);
    clear(box);
    if (!rows.length) {
      box.appendChild(el("div", { className: "empty-state", text: "No storefront metrics available." }));
      return;
    }
    const tbody = el("tbody");
    rows.forEach((b) => {
      const badgeCls = tone === "low" ? "badge badge-negative" : "badge badge-positive";
      tbody.appendChild(el("tr", {}, [
        el("td", {}, el("a", {
          href: `/admin/stores/${b.store_id}`,
          style: "font-weight:600;color:#4c4541;",
          text: b.store_name,
        })),
        el("td", { text: `${b.avg_rating.toFixed(2)} ★` }),
        el("td", {}, el("span", { className: badgeCls, text: `${b.net_sentiment_score >= 0 ? "+" : ""}${b.net_sentiment_score.toFixed(1)}` })),
        el("td", { text: formatNumber(b.total_reviews) }),
      ]));
    });
    box.appendChild(el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, [
        el("th", { text: "Brand" }),
        el("th", { text: "Avg Rating" }),
        el("th", { text: "NSS" }),
        el("th", { text: "Reviews" }),
      ])),
      tbody,
    ]));
  }

  (async () => {
    try {
      const data = await apiFetch("/api/v1/admin/dashboard");

      const kpis = document.getElementById("admin-dash-kpis");
      clear(kpis);
      [
        ["Monitored Stores", formatNumber(data.total_monitored_stores), "Active flagship brands"],
        ["Marketplace Reviews", formatNumber(data.total_reviews), `${data.verified_purchase_pct.toFixed(1)}% verified purchases`],
        ["Monitored Products", formatNumber(data.total_monitored_products), "Across all 25 storefronts"],
        ["Overall Avg Rating", `${data.overall_avg_rating.toFixed(2)} ★`, `Net Sentiment Score: ${data.overall_nss >= 0 ? "+" : ""}${data.overall_nss.toFixed(1)}`],
      ].forEach(([label, val, meta]) => {
        kpis.appendChild(el("div", { className: "kpi-card" }, [
          el("div", { className: "kpi-label", text: label }),
          el("div", { className: "kpi-value", text: val }),
          el("div", { className: "kpi-meta", text: meta }),
        ]));
      });

      renderBrandTable("table-top-brands", data.top_brands, "top");
      renderBrandTable("table-low-brands", data.underperforming_brands, "low");

      if (window.Plotly) {
        const sortedBrands = [...data.brand_performance].sort((a, b) => a.net_sentiment_score - b.net_sentiment_score);
        Plotly.newPlot("chart-brand-nss", [{
          type: "bar",
          orientation: "h",
          y: sortedBrands.map((b) => b.store_name),
          x: sortedBrands.map((b) => b.net_sentiment_score),
          marker: {
            color: sortedBrands.map((b) => (b.net_sentiment_score >= 0 ? "#AEAC78" : "#B54D3E")),
          },
          hovertemplate: "<b>%{y}</b><br>NSS: %{x:.1f}<extra></extra>",
        }], {
          margin: { t: 16, r: 16, b: 36, l: 130 },
          xaxis: { title: "Net Sentiment Score", zeroline: true, zerolinecolor: "#cbb6a4" },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });

        const catSorted = [...data.category_ratings].sort((a, b) => a.avg_rating - b.avg_rating);
        Plotly.newPlot("chart-cat-rating", [{
          type: "bar",
          orientation: "h",
          y: catSorted.map((c) => c.category),
          x: catSorted.map((c) => c.avg_rating),
          marker: { color: "#F2C46A" },
          hovertemplate: "<b>%{y}</b><br>Avg Rating: %{x:.2f} ★<extra></extra>",
        }], {
          margin: { t: 16, r: 16, b: 36, l: 160 },
          xaxis: { title: "Average Rating (1–5)", range: [0, 5] },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });

        const cats = [...new Set(data.yearly_trends.map((t) => t.category))];
        Plotly.newPlot("chart-yearly-trends", cats.map((cat, idx) => {
          const pts = data.yearly_trends
            .filter((t) => t.category === cat)
            .sort((a, b) => a.review_year - b.review_year);
          return {
            name: cat,
            type: "scatter",
            mode: "lines+markers",
            x: pts.map((p) => p.review_year),
            y: pts.map((p) => p.avg_rating),
            line: { color: SERIES_COLORS[idx % SERIES_COLORS.length], width: 2 },
            marker: { size: 5 },
          };
        }), {
          margin: { t: 16, r: 16, b: 36, l: 48 },
          yaxis: { title: "Avg Rating", range: [2.5, 5.0] },
          xaxis: { title: "Year" },
          legend: { orientation: "h", y: -0.22 },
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
