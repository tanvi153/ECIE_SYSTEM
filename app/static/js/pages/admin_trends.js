document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner } = window.ECIE;
  const errBox = document.getElementById("admin-trends-error");
  const catSel = document.getElementById("trends-category");
  const fromInput = document.getElementById("trends-year-from");
  const toInput = document.getElementById("trends-year-to");
  const form = document.getElementById("trends-filter-form");
  const resetBtn = document.getElementById("trends-reset-btn");
  const PLOT_FONT = { family: "Inter, sans-serif", color: "#4c4541", size: 11.5 };
  const SERIES_COLORS = ["#AEAC78", "#4C4541", "#F2C46A", "#B54D3E", "#7F7D4F", "#847A72", "#C69128", "#6F7C46"];
  let populatedCategories = false;

  async function loadTrends() {
    clear(errBox);
    const params = new URLSearchParams();
    if (catSel.value) params.set("category", catSel.value);
    if (fromInput.value) params.set("year_from", fromInput.value);
    if (toInput.value) params.set("year_to", toInput.value);
    const qs = params.toString() ? `?${params.toString()}` : "";

    try {
      const data = await apiFetch(`/api/v1/admin/trends${qs}`);

      if (!populatedCategories) {
        const uniqueCats = [...new Set(data.category_sentiment.map((d) => d.category))].sort();
        uniqueCats.forEach((cat) => {
          catSel.appendChild(el("option", { value: cat, text: cat }));
        });
        populatedCategories = true;
      }

      if (window.Plotly) {
        const cats = [...new Set(data.yearly_trends.map((t) => t.category))];
        Plotly.newPlot("chart-trends-yearly", cats.map((cat, idx) => {
          const pts = data.yearly_trends
            .filter((t) => t.category === cat)
            .sort((a, b) => a.review_year - b.review_year);
          return {
            name: cat,
            type: "scatter",
            mode: "lines+markers",
            x: pts.map((p) => p.review_year),
            y: pts.map((p) => p.avg_rating),
            line: { color: SERIES_COLORS[idx % SERIES_COLORS.length], width: 2.2 },
            marker: { size: 5.5 },
          };
        }), {
          margin: { t: 16, r: 16, b: 40, l: 48 },
          yaxis: { title: "Avg Rating", range: [2.5, 5.0] },
          xaxis: { title: "Year" },
          legend: { orientation: "h", y: -0.22 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });

        const colorMap = { positive: "#AEAC78", neutral: "#F2C46A", negative: "#B54D3E" };
        const sentCats = [...new Set(data.category_sentiment.map((d) => d.category))];
        const sents = [...new Set(data.category_sentiment.map((d) => d.sentiment))];
        Plotly.newPlot("chart-trends-cat", sents.map((sent) => ({
          name: sent,
          type: "bar",
          orientation: "h",
          y: sentCats,
          x: sentCats.map((c) => {
            const hit = data.category_sentiment.find((d) => d.category === c && d.sentiment === sent);
            return hit ? hit.percentage : 0;
          }),
          marker: { color: colorMap[sent] || "#847A72" },
        })), {
          barmode: "stack",
          margin: { t: 16, r: 16, b: 36, l: 165 },
          xaxis: { range: [0, 100], title: "Share (%)" },
          legend: { orientation: "h", y: 1.12 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: PLOT_FONT,
        }, { responsive: true, displayModeBar: false });
      }
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    loadTrends();
  });
  resetBtn.addEventListener("click", () => {
    catSel.value = "";
    fromInput.value = "";
    toInput.value = "";
    loadTrends();
  });

  loadTrends();
});
