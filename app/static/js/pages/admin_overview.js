document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("admin-error");

  function renderStoresTable(stores) {
    const box = document.getElementById("admin-stores-table");
    clear(box);
    if (!stores.length) {
      box.appendChild(el("div", { className: "empty-state", text: "No storefronts match your search." }));
      return;
    }
    const tbody = el("tbody");
    stores.forEach((s) => {
      tbody.appendChild(el("tr", {}, [
        el("td", { text: String(s.store_id) }),
        el("td", { style: "font-weight:600;", text: s.store_name }),
        el("td", { text: formatNumber(s.total_products) }),
        el("td", { text: formatNumber(s.total_reviews) }),
      ]));
    });
    box.appendChild(el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, [
        el("th", { text: "Store ID" }),
        el("th", { text: "Storefront Name" }),
        el("th", { text: "Tracked Products" }),
        el("th", { text: "Total Reviews" }),
      ])),
      tbody,
    ]));
  }

  async function loadStores(search = "") {
    const qs = search ? `?search=${encodeURIComponent(search)}` : "";
    const stores = await apiFetch(`/api/v1/admin/stores${qs}`);
    renderStoresTable(stores);
  }

  let debounceTimer = null;
  document.getElementById("admin-store-search").addEventListener("input", (e) => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => loadStores(e.target.value.trim()).catch((err) => showErrorBanner(errBox, err.message)), 250);
  });

  (async () => {
    try {
      const overview = await apiFetch("/api/v1/admin/overview");
      const kpis = document.getElementById("admin-kpis");
      clear(kpis);
      const cards = [
        ["Report Reviews (2012–2023)", formatNumber(overview.total_reviews), "Pre-aggregated analytical slice"],
        ["Monitored Flagship Brands", formatNumber(overview.monitored_stores), "Storefront accounts in snapshot"],
        ["Verified Purchase Share", `${overview.verified_purchase_pct.toFixed(1)}%`, "From master unified report"],
        ["Active Model Classes", overview.sentiment_model_classes.join(" / ") || "N/A", "Loaded sentiment_pipeline.joblib"],
      ];
      cards.forEach(([label, val, meta]) => {
        kpis.appendChild(el("div", { className: "kpi-card" }, [
          el("div", { className: "kpi-label", text: label }),
          el("div", { className: "kpi-value", text: val }),
          el("div", { className: "kpi-meta", text: meta }),
        ]));
      });

      if (window.Plotly) {
        const colorMap = { positive: "#AEAC78", neutral: "#F2C46A", negative: "#B54D3E" };
        const cats = [...new Set(overview.category_sentiment.map((d) => d.category))];
        const sents = [...new Set(overview.category_sentiment.map((d) => d.sentiment))];
        Plotly.newPlot("chart-admin-cat", sents.map((sent) => ({
          name: sent,
          type: "bar",
          orientation: "h",
          y: cats,
          x: cats.map((c) => {
            const hit = overview.category_sentiment.find((d) => d.category === c && d.sentiment === sent);
            return hit ? hit.percentage : 0;
          }),
          marker: { color: colorMap[sent] || "#64748B" },
        })), {
          barmode: "stack",
          margin: { t: 20, r: 16, b: 36, l: 170 },
          xaxis: { range: [0, 100], title: "Share (%)" },
          legend: { orientation: "h", y: 1.15 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: { family: "Inter, sans-serif", color: "#4c4541", size: 12 },
        }, { responsive: true, displayModeBar: false });

        const topNames = [...new Set(overview.top_stores.map((d) => d.store_name))];
        const storeSents = [...new Set(overview.top_stores.map((d) => d.sentiment))];
        Plotly.newPlot("chart-admin-stores", storeSents.map((sent) => ({
          name: sent,
          type: "bar",
          orientation: "h",
          y: topNames,
          x: topNames.map((n) => {
            const hit = overview.top_stores.find((d) => d.store_name === n && d.sentiment === sent);
            return hit ? hit.review_count : 0;
          }),
          marker: { color: colorMap[sent] || "#64748B" },
        })), {
          barmode: "group",
          margin: { t: 20, r: 16, b: 36, l: 130 },
          legend: { orientation: "h", y: 1.15 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
        }, { responsive: true, displayModeBar: false });
      }

      await loadStores();
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  })();
});
