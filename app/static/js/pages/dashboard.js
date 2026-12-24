document.addEventListener("DOMContentLoaded", async () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("dash-error");

  function renderKpi(label, value, meta, valueClass = "") {
    return el("div", { className: "kpi-card" }, [
      el("div", { className: "kpi-label", text: label }),
      el("div", { className: `kpi-value ${valueClass}`, text: value }),
      el("div", { className: "kpi-meta", text: meta }),
    ]);
  }

  function renderSentimentChart(kpis) {
    if (!window.Plotly) return;
    const labels = ["Positive", "Negative"];
    const values = [kpis.positive_reviews, kpis.negative_reviews];
    const colors = ["#10B981", "#EF4444"];
    if (kpis.neutral_reviews > 0) {
      labels.splice(1, 0, "Neutral");
      values.splice(1, 0, kpis.neutral_reviews);
      colors.splice(1, 0, "#F59E0B");
    }
    Plotly.newPlot("chart-sentiment-split", [{
      x: labels,
      y: values,
      type: "bar",
      marker: { color: colors },
      text: values.map((v) => formatNumber(v)),
      textposition: "auto",
    }], {
      margin: { t: 16, r: 16, b: 36, l: 50 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      yaxis: { gridcolor: "#e2e8f0" },
    }, { responsive: true, displayModeBar: false });
  }

  function renderBenchmarkChart(bench) {
    if (!window.Plotly) return;
    const ratingRow = bench.comparison[0];
    const nssRow = bench.comparison[1];
    Plotly.newPlot("chart-benchmark-compare", [
      {
        name: bench.store_name,
        x: ["Net Sentiment (%)", "Avg Rating (×20)"],
        y: [nssRow.store_value, ratingRow.store_value * 20],
        type: "bar",
        marker: { color: "#2563EB" },
      },
      {
        name: "Monitored Stores Avg",
        x: ["Net Sentiment (%)", "Avg Rating (×20)"],
        y: [nssRow.platform_avg, ratingRow.platform_avg * 20],
        type: "bar",
        marker: { color: "#94A3B8" },
      },
    ], {
      barmode: "group",
      margin: { t: 16, r: 16, b: 36, l: 45 },
      legend: { orientation: "h", y: 1.12 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      yaxis: { gridcolor: "#e2e8f0" },
    }, { responsive: true, displayModeBar: false });
  }

  try {
    const [kpis, bench, voc] = await Promise.all([
      apiFetch("/api/v1/analytics/dashboard"),
      apiFetch("/api/v1/analytics/benchmarks"),
      apiFetch("/api/v1/analytics/voice-of-customer?limit=4"),
    ]);

    document.getElementById("dash-subtitle").textContent =
      `Active storefront: ${kpis.store_name} · Source: ${kpis.data_source}`;

    const kpiGrid = document.getElementById("dash-kpis");
    clear(kpiGrid);
    kpiGrid.appendChild(renderKpi("Customer Reviews Ingested", formatNumber(kpis.total_reviews), "Verified Warehouse Snapshot"));
    kpiGrid.appendChild(renderKpi("Store Brand Rating", `${kpis.avg_rating.toFixed(2)} ★`, "Catalog Weighted Mean"));
    kpiGrid.appendChild(renderKpi(
      "Net Sentiment Score (NSS)",
      `${kpis.net_sentiment_score >= 0 ? "+" : ""}${kpis.net_sentiment_score.toFixed(1)}%`,
      "Positives vs Negatives Spread",
      kpis.net_sentiment_score >= 0 ? "success" : "danger"
    ));
    kpiGrid.appendChild(renderKpi(
      "Dissatisfied Customers Alert",
      `${formatNumber(kpis.negative_reviews)} (${kpis.dissatisfaction_rate.toFixed(1)}%)`,
      "Requires Root-Cause Review",
      "danger"
    ));

    renderSentimentChart(kpis);
    renderBenchmarkChart(bench);

    const fbList = document.getElementById("dash-feedback-list");
    clear(fbList);
    if (!voc.recent_negative_feedback.length) {
      fbList.appendChild(el("div", { className: "empty-state", text: "No negative sample reviews recorded." }));
    } else {
      voc.recent_negative_feedback.forEach((item) => {
        fbList.appendChild(el("div", { className: "feedback-card" }, [
          el("div", { className: "feedback-header" }, [
            el("strong", { text: item.product }),
            el("span", { className: "badge badge-negative", text: `${item.rating.toFixed(1)} ★` }),
          ]),
          el("div", { className: "feedback-title", text: `"${item.title}"` }),
          el("div", { className: "feedback-body", text: item.text }),
        ]));
      });
    }
  } catch (err) {
    showErrorBanner(errBox, err.message);
  }
});
