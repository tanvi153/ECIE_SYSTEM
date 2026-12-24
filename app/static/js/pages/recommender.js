document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("rec-error");
  let mode = "text";

  async function loadCatalog(search = "") {
    const sel = document.getElementById("rec-asin-select");
    clear(sel);
    const qs = new URLSearchParams({ page: "1", page_size: "40" });
    if (search) qs.set("search", search);
    const data = await apiFetch(`/api/v1/recommendations/catalog?${qs.toString()}`);
    if (!data.items.length) {
      sel.appendChild(el("option", { value: "", text: "No matching products found" }));
      return;
    }
    data.items.forEach((p) => {
      sel.appendChild(el("option", {
        value: p.parent_asin,
        text: `[${p.parent_asin}] ${p.product_title.slice(0, 70)} ($${(p.price ?? 0).toFixed(2)}) — ${p.avg_rating ?? "—"}★`,
      }));
    });
  }

  async function runQuery() {
    clear(errBox);
    const targetBanner = document.getElementById("rec-target-banner");
    const resultsBox = document.getElementById("rec-results");
    clear(targetBanner);
    targetBanner.classList.add("hidden");
    clear(resultsBox);

    const query = mode === "asin"
      ? document.getElementById("rec-asin-select").value
      : document.getElementById("rec-text-query").value.trim();
    if (!query) {
      showErrorBanner(errBox, "Please select a product or enter search keywords.");
      return;
    }

    const btn = document.getElementById("rec-run-btn");
    btn.disabled = true;
    btn.textContent = "Searching...";
    try {
      const data = await apiFetch("/api/v1/recommendations/query", {
        method: "POST",
        body: {
          mode,
          query,
          ranking: document.getElementById("rec-ranking").value,
          min_rating: parseFloat(document.getElementById("rec-min-rating").value),
          top_n: parseInt(document.getElementById("rec-top-n").value, 10),
        },
      });

      if (data.target_product) {
        const t = data.target_product;
        targetBanner.classList.remove("hidden");
        targetBanner.appendChild(el("div", { className: "card", style: "border-left:4px solid var(--brand);" }, [
          el("div", { style: "font-size:11px;font-weight:700;text-transform:uppercase;color:var(--brand);", text: "Selected Baseline Product" }),
          el("div", { style: "font-weight:700;margin-top:4px;", text: t.product_title }),
          el("div", { style: "font-size:12.5px;color:var(--text-muted);margin-top:4px;", text: `${t.category} · $${(t.price ?? 0).toFixed(2)} · ★ ${t.avg_rating ?? "—"} (${formatNumber(t.review_count)} reviews) · ${t.parent_asin}` }),
        ]));
      }

      if (!data.recommendations.length) {
        resultsBox.appendChild(el("div", { className: "card empty-state", text: data.message || "No matching recommendations found." }));
        return;
      }

      data.recommendations.forEach((item) => {
        const titleRow = el("div", { style: "display:flex;align-items:center;gap:8px;flex-wrap:wrap;" }, [
          el("strong", { style: "font-size:14.5px;", text: `#${item.rank}. ${item.product_title}` }),
        ]);
        if (item.is_top_rated) {
          titleRow.appendChild(el("span", { className: "badge badge-positive", text: "Top Rated" }));
        }
        resultsBox.appendChild(el("div", { className: "rec-card" }, [
          el("div", { className: "rec-card-head" }, [
            el("div", {}, [
              titleRow,
              el("div", { style: "font-size:12px;color:var(--text-muted);margin-top:4px;", text: `${item.category} · ASIN: ${item.parent_asin}` }),
            ]),
            el("div", { className: "rec-price", text: `$${(item.price ?? 0).toFixed(2)}` }),
          ]),
          el("div", { className: "rec-stats" }, [
            el("div", {}, [el("div", { style: "color:var(--text-muted);", text: "Customer Rating" }), el("strong", { text: `★ ${(item.avg_rating ?? 0).toFixed(1)} / 5.0` })]),
            el("div", {}, [el("div", { style: "color:var(--text-muted);", text: "Review Volume" }), el("strong", { text: formatNumber(item.review_count) })]),
            el("div", {}, [el("div", { style: "color:var(--text-muted);", text: "Similarity Match" }), el("strong", { text: `${(item.similarity_score * 100).toFixed(1)}%` })]),
            el("div", {}, [el("div", { style: "color:var(--text-muted);", text: "Composite Score" }), el("strong", { text: `${(item.composite_score * 100).toFixed(1)}%` })]),
          ]),
        ]));
      });
    } catch (err) {
      showErrorBanner(errBox, err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Find Recommendations";
    }
  }

  document.querySelectorAll("#rec-mode-group .pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#rec-mode-group .pill-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      mode = btn.dataset.mode;
      document.getElementById("rec-text-wrap").classList.toggle("hidden", mode !== "text");
      document.getElementById("rec-asin-wrap").classList.toggle("hidden", mode !== "asin");
      if (mode === "asin" && !document.getElementById("rec-asin-select").options.length) {
        loadCatalog().catch((err) => showErrorBanner(errBox, err.message));
      }
    });
  });

  document.getElementById("rec-catalog-btn").addEventListener("click", () => {
    loadCatalog(document.getElementById("rec-catalog-search").value.trim()).catch((err) => showErrorBanner(errBox, err.message));
  });
  document.getElementById("rec-min-rating").addEventListener("input", (e) => {
    document.getElementById("rec-rating-val").textContent = parseFloat(e.target.value).toFixed(1);
  });
  document.getElementById("rec-top-n").addEventListener("input", (e) => {
    document.getElementById("rec-topn-val").textContent = e.target.value;
  });
  document.getElementById("rec-run-btn").addEventListener("click", runQuery);
  runQuery();
});
