document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("admin-analytics-error");
  const PLOT_FONT = { family: "Inter, sans-serif", color: "#4c4541", size: 11.5 };

  (async () => {
    try {
      const [analytics, catalog] = await Promise.all([
        apiFetch("/api/v1/admin/analytics"),
        apiFetch("/api/v1/admin/catalog"),
      ]);

      const kpis = document.getElementById("admin-analytics-kpis");
      clear(kpis);
      [
        ["Total Reviews", formatNumber(analytics.total_reviews), "Historical marketplace slice"],
        ["Overall Avg Rating", `${analytics.overall_avg_rating.toFixed(2)} ★`, "Weighted across 25 brands"],
        ["Verified Share", `${analytics.verified_purchase_pct.toFixed(1)}%`, "Verified Amazon purchases"],
        ["Hero / At-Risk Ratio", `${catalog.hero_count} / ${catalog.at_risk_count}`, `${catalog.total_products} total tracked listings`],
      ].forEach(([lbl, val, meta]) => {
        kpis.appendChild(el("div", { className: "kpi-card" }, [
          el("div", { className: "kpi-label", text: lbl }),
          el("div", { className: "kpi-value", text: val }),
          el("div", { className: "kpi-meta", text: meta }),
        ]));
      });

      if (window.Plotly) {
        const byVol = [...analytics.brand_performance].sort((a, b) => a.total_reviews - b.total_reviews);
        Plotly.newPlot("chart-brand-volume", [
          {
            name: "Positive",
            type: "bar",
            orientation: "h",
            y: byVol.map((b) => b.store_name),
            x: byVol.map((b) => b.positive_reviews),
            marker: { color: "#AEAC78" },
          },
          {
            name: "Negative",
            type: "bar",
            orientation: "h",
            y: byVol.map((b) => b.store_name),
            x: byVol.map((b) => b.negative_reviews),
            marker: { color: "#B54D3E" },
          },
        ], {
          barmode: "stack",
          margin: { t: 16, r: 16, b: 36, l: 130 },
          legend: { orientation: "h", y: 1.08 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });

        const colorMap = { positive: "#AEAC78", neutral: "#F2C46A", negative: "#B54D3E" };
        const cats = [...new Set(analytics.category_sentiment.map((d) => d.category))];
        const sents = [...new Set(analytics.category_sentiment.map((d) => d.sentiment))];
        Plotly.newPlot("chart-cat-sentiment", sents.map((sent) => ({
          name: sent,
          type: "bar",
          orientation: "h",
          y: cats,
          x: cats.map((c) => {
            const hit = analytics.category_sentiment.find((d) => d.category === c && d.sentiment === sent);
            return hit ? hit.percentage : 0;
          }),
          marker: { color: colorMap[sent] || "#847A72" },
        })), {
          barmode: "stack",
          margin: { t: 16, r: 16, b: 36, l: 165 },
          xaxis: { range: [0, 100], title: "Share (%)" },
          legend: { orientation: "h", y: 1.08 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });

        const tiers = catalog.price_tiers || [];
        Plotly.newPlot("chart-price-range", [{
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

        const byRating = [...analytics.brand_performance].sort((a, b) => a.avg_rating - b.avg_rating);
        Plotly.newPlot("chart-brand-rating", [{
          type: "bar",
          orientation: "h",
          y: byRating.map((b) => b.store_name),
          x: byRating.map((b) => b.avg_rating),
          marker: { color: "#4C4541" },
          hovertemplate: "<b>%{y}</b><br>Avg Rating: %{x:.2f} ★<extra></extra>",
        }], {
          margin: { t: 16, r: 16, b: 36, l: 130 },
          xaxis: { title: "Avg Rating (1–5)", range: [0, 5] },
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
