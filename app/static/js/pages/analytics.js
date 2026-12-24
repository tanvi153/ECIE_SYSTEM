document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner } = window.ECIE;
  const errBox = document.getElementById("analytics-error");

  function renderBenchmarks(data) {
    const wrap = document.getElementById("bench-table");
    clear(wrap);
    const tbody = el("tbody");
    data.comparison.forEach((row) => {
      tbody.appendChild(el("tr", {}, [
        el("td", { style: "font-weight:600;", text: row.metric }),
        el("td", { text: String(row.store_value) }),
        el("td", { text: String(row.platform_avg) }),
      ]));
    });
    wrap.appendChild(el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, [
        el("th", { text: "Metric" }),
        el("th", { text: data.store_name }),
        el("th", { text: "Monitored Stores Avg" }),
      ])),
      tbody,
    ]));

    if (window.Plotly) {
      Plotly.newPlot("chart-price-tiers", [{
        x: data.price_tiers.map((t) => t.tier),
        y: data.price_tiers.map((t) => t.avg_rating),
        type: "bar",
        marker: { color: ["#e8d8b4", "#aeac78", "#f2c46a", "#4c4541"] },
        text: data.price_tiers.map((t) => t.avg_rating.toFixed(2)),
        textposition: "auto",
      }], {
        margin: { t: 12, r: 12, b: 56, l: 44 },
        yaxis: { range: [2, 5], title: "Weighted Avg Rating (★)", gridcolor: "#ebe0c9" },
        paper_bgcolor: "transparent",
        plot_bgcolor: "transparent",
        font: { family: "Inter, sans-serif", color: "#4c4541", size: 12 },
      }, { responsive: true, displayModeBar: false });
    }
  }

  function renderTrends(data) {
    if (!window.Plotly) return;
    const cats = [...new Set(data.category_sentiment.map((d) => d.category))];
    const sentiments = [...new Set(data.category_sentiment.map((d) => d.sentiment))];
    const colorMap = { positive: "#AEAC78", neutral: "#F2C46A", negative: "#B54D3E" };

    const catTraces = sentiments.map((sent) => ({
      name: sent.charAt(0).toUpperCase() + sent.slice(1),
      type: "bar",
      orientation: "h",
      y: cats,
      x: cats.map((c) => {
        const hit = data.category_sentiment.find((d) => d.category === c && d.sentiment === sent);
        return hit ? hit.percentage : 0;
      }),
      marker: { color: colorMap[sent] || "#64748B" },
    }));
    Plotly.newPlot("chart-cat-sentiment", catTraces, {
      barmode: "stack",
      margin: { t: 20, r: 16, b: 40, l: 170 },
      xaxis: { title: "Share (%)", range: [0, 100], gridcolor: "#e2e8f0" },
      legend: { orientation: "h", y: 1.15 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
    }, { responsive: true, displayModeBar: false });

    const trendTraces = cats.map((cat, idx) => {
      const palette = ["#4C4541", "#AEAC78", "#F2C46A", "#B54D3E"];
      const pts = data.yearly_trends.filter((p) => p.category === cat);
      return {
        name: cat,
        x: pts.map((p) => p.review_year),
        y: pts.map((p) => p.avg_rating),
        mode: "lines+markers",
        type: "scatter",
        line: { color: palette[idx % palette.length], width: 2.2 },
        marker: { color: palette[idx % palette.length], size: 5 },
      };
    });
    Plotly.newPlot("chart-yearly-trend", trendTraces, {
      margin: { t: 20, r: 16, b: 40, l: 48 },
      yaxis: { range: [2.5, 5], title: "Weighted Avg Rating (★)", gridcolor: "#ebe0c9" },
      xaxis: { title: "Year", gridcolor: "#ebe0c9" },
      legend: { orientation: "h", y: 1.18 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { family: "Inter, sans-serif", color: "#4c4541", size: 12 },
    }, { responsive: true, displayModeBar: false });
  }

  async function loadTrends() {
    const yf = document.getElementById("trend-year-from").value;
    const yt = document.getElementById("trend-year-to").value;
    try {
      const data = await apiFetch(`/api/v1/analytics/trends?year_from=${yf}&year_to=${yt}`);
      renderTrends(data);
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  document.getElementById("trend-apply-btn").addEventListener("click", loadTrends);

  (async () => {
    try {
      const bench = await apiFetch("/api/v1/analytics/benchmarks");
      renderBenchmarks(bench);
      await loadTrends();
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  })();
});
