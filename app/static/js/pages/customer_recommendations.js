document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const root = document.getElementById("hero-rec-root");
  const initialAsin = root ? (root.dataset.initialAsin || "").trim() : "";
  const urlAsin = (new URLSearchParams(window.location.search).get("asin") || "").trim();
  const errBox = document.getElementById("hero-rec-error");
  const form = document.getElementById("hero-rec-form");
  const asinInput = document.getElementById("hr-asin-input");
  const topNSelect = document.getElementById("hr-top-n");

  function fmtDelta(val, suffix) {
    const sign = val > 0 ? "+" : "";
    return `${sign}${val}${suffix}`;
  }

  function renderResults(data) {
    const t = data.target_product;
    document.getElementById("hr-target-section").classList.remove("hidden");
    document.getElementById("hr-target-title").textContent = t.product_title;
    document.getElementById("hr-target-meta").textContent =
      `${t.category} · ASIN ${t.parent_asin} · ${t.avg_rating.toFixed(2)} ★ · ${t.positive_pct.toFixed(1)}% positive · ${formatNumber(t.total_reviews)} reviews · $${t.price.toFixed(2)}`;
    document.getElementById("hr-target-analyze").href = `/customer/products/${encodeURIComponent(t.parent_asin)}`;

    const alts = data.alternatives || [];
    const altsSection = document.getElementById("hr-alts-section");
    const compareSection = document.getElementById("hr-compare-section");
    const grid = document.getElementById("hr-alts-grid");
    const tableWrap = document.getElementById("hr-compare-table");
    clear(grid);
    clear(tableWrap);
    altsSection.classList.remove("hidden");
    compareSection.classList.remove("hidden");

    if (!alts.length) {
      grid.appendChild(el("div", { className: "empty-state", text: "No stronger alternatives were found in this category." }));
      return;
    }

    alts.forEach((alt) => {
      const p = alt.product;
      const reasonPills = (alt.why_recommended || []).map((r) => el("span", { className: "reason-pill", text: r }));
      const deltaCls = alt.rating_delta >= 0 ? "badge badge-positive" : "badge badge-neutral";

      grid.appendChild(el("article", { className: "product-card" }, [
        el("div", {}, [
          el("div", { style: "display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;" }, [
            el("span", { className: "badge badge-info", text: `#${alt.rank} Alternative` }),
            el("span", { className: deltaCls, text: `${fmtDelta(alt.rating_delta.toFixed(2), "★")}` }),
          ]),
          el("h4", { className: "product-card-title", text: p.product_title }),
          el("div", { className: "product-card-meta" }, [
            el("strong", { text: `${p.avg_rating.toFixed(2)} ★ (${formatNumber(p.total_reviews)})` }),
            el("span", { text: `$${p.price.toFixed(2)}` }),
          ]),
          el("div", { style: "font-size:12px;color:#6f7c46;margin-top:4px;font-weight:500;", text: `${p.positive_pct.toFixed(1)}% positive (${fmtDelta(alt.sentiment_delta_pct.toFixed(1), "%")})` }),
          el("div", { style: "display:flex;gap:6px;flex-wrap:wrap;margin-top:10px;" }, reasonPills),
        ]),
        el("div", { className: "product-card-actions" }, [
          el("a", { href: `/customer/products/${encodeURIComponent(p.parent_asin)}`, className: "btn btn-primary btn-sm", style: "flex:1;justify-content:center;", text: "Analyze" }),
        ]),
      ]));
    });

    // Side-by-side comparison table (target + ranked alternatives)
    const allItems = [
      { label: "Selected", product: t, sim: "—", score: "—" },
      ...alts.map((a) => ({ label: `#${a.rank}`, product: a.product, sim: a.similarity_score.toFixed(2), score: a.hero_score.toFixed(2) })),
    ];
    const tbody = el("tbody");
    allItems.forEach((row) => {
      const p = row.product;
      tbody.appendChild(el("tr", {}, [
        el("td", {}, el("span", { className: row.label === "Selected" ? "badge badge-neutral" : "badge badge-info", text: row.label })),
        el("td", {}, el("a", { href: `/customer/products/${encodeURIComponent(p.parent_asin)}`, style: "font-weight:600;color:#4c4541;", text: p.product_title })),
        el("td", { text: `$${p.price.toFixed(2)}` }),
        el("td", { text: `${p.avg_rating.toFixed(2)} ★` }),
        el("td", { text: `${p.positive_pct.toFixed(1)}%` }),
        el("td", { text: formatNumber(p.total_reviews) }),
        el("td", { text: p.quality_label }),
        el("td", { text: row.score }),
      ]));
    });
    tableWrap.appendChild(el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, [
        el("th", { text: "Rank" }),
        el("th", { text: "Product" }),
        el("th", { text: "Catalog Price" }),
        el("th", { text: "Avg Rating" }),
        el("th", { text: "Positive %" }),
        el("th", { text: "Reviews" }),
        el("th", { text: "Quality" }),
        el("th", { text: "Hero Score" }),
      ])),
      tbody,
    ]));

    const noteEl = document.getElementById("hr-note");
    noteEl.textContent = data.note;
    noteEl.classList.remove("hidden");
  }

  async function loadRecs(asin) {
    clear(errBox);
    const cleaned = asin.trim().toUpperCase();
    if (!cleaned) return;
    asinInput.value = cleaned;
    const topN = topNSelect.value;
    window.history.replaceState(null, "", `/customer/recommendations?asin=${encodeURIComponent(cleaned)}`);
    try {
      const data = await apiFetch(`/api/v1/customer/products/${encodeURIComponent(cleaned)}/recommendations?top_n=${encodeURIComponent(topN)}`);
      renderResults(data);
    } catch (err) {
      document.getElementById("hr-target-section").classList.add("hidden");
      document.getElementById("hr-alts-section").classList.add("hidden");
      document.getElementById("hr-compare-section").classList.add("hidden");
      document.getElementById("hr-note").classList.add("hidden");
      showErrorBanner(errBox, err.message);
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    loadRecs(asinInput.value);
  });

  const startAsin = initialAsin || urlAsin;
  if (startAsin) loadRecs(startAsin);
});
