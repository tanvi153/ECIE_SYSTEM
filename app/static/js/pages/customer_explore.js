document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("explore-error");
  const form = document.getElementById("explore-filter-form");
  const searchEl = document.getElementById("exp-search");
  const catEl = document.getElementById("exp-category");
  const ratingEl = document.getElementById("exp-min-rating");
  const minPriceEl = document.getElementById("exp-min-price");
  const maxPriceEl = document.getElementById("exp-max-price");
  const sortEl = document.getElementById("exp-sort");
  const resetBtn = document.getElementById("exp-reset-btn");

  const initParams = new URLSearchParams(window.location.search);
  let currentPage = Math.max(1, parseInt(initParams.get("page") || "1", 10) || 1);
  searchEl.value = initParams.get("search") || "";
  ratingEl.value = initParams.get("min_rating") || "";
  minPriceEl.value = initParams.get("min_price") || "";
  maxPriceEl.value = initParams.get("max_price") || "";
  sortEl.value = initParams.get("sort") || "most_reviewed";
  const initialCategory = initParams.get("category") || "";

  function qualityBadgeClass(label) {
    if (label === "Strongly Rated") return "badge badge-positive";
    if (label === "Generally Positive") return "badge badge-info";
    if (label === "Mixed Feedback") return "badge badge-neutral";
    return "badge badge-negative";
  }

  function renderCard(p) {
    return el("article", { className: "product-card" }, [
      el("div", {}, [
        el("div", { style: "display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;" }, [
          el("span", { style: "font-size:11.5px;color:#847a72;", text: p.category }),
          el("span", { className: qualityBadgeClass(p.quality_label), text: p.quality_label }),
        ]),
        el("h4", { className: "product-card-title", text: p.product_title }),
        p.title_is_placeholder
          ? el("div", { style: "font-size:11px;color:#847a72;margin:-2px 0 6px;", text: `Source catalog title unavailable · ASIN ${p.parent_asin}` })
          : null,
        el("div", { className: "product-card-meta" }, [
          el("strong", { text: `${p.avg_rating.toFixed(2)} ★ (${formatNumber(p.total_reviews)})` }),
          el("span", { text: `$${p.price.toFixed(2)}` }),
        ]),
        el("div", { style: "font-size:12px;color:#6f7c46;margin-top:4px;font-weight:500;", text: `${p.positive_pct.toFixed(1)}% positive · ASIN ${p.parent_asin}` }),
      ]),
      el("div", { className: "product-card-actions" }, [
        el("a", { href: `/customer/products/${encodeURIComponent(p.parent_asin)}`, className: "btn btn-primary btn-sm", style: "flex:1;justify-content:center;", text: "Analyze" }),
        el("a", { href: `/customer/recommendations?asin=${encodeURIComponent(p.parent_asin)}`, className: "btn btn-secondary btn-sm", style: "flex:1;justify-content:center;", text: "Alternatives" }),
      ]),
    ]);
  }

  function renderPagination(meta) {
    const bar = document.getElementById("explore-pagination");
    clear(bar);
    if (!meta || meta.total_pages <= 1) return;
    const prev = el("button", { type: "button", className: "btn btn-secondary btn-sm", text: "Previous" });
    prev.disabled = !meta.has_prev;
    prev.addEventListener("click", () => { currentPage = Math.max(1, meta.page - 1); loadProducts(); });
    const next = el("button", { type: "button", className: "btn btn-secondary btn-sm", text: "Next" });
    next.disabled = !meta.has_next;
    next.addEventListener("click", () => { currentPage = meta.page + 1; loadProducts(); });
    bar.appendChild(prev);
    bar.appendChild(el("span", { style: "font-size:12.5px;color:#685f59;margin:0 10px;", text: `Page ${meta.page} of ${meta.total_pages}` }));
    bar.appendChild(next);
  }

  async function loadProducts() {
    clear(errBox);
    const params = new URLSearchParams();
    if (searchEl.value.trim()) params.set("search", searchEl.value.trim());
    if (catEl.value) params.set("category", catEl.value);
    if (ratingEl.value) params.set("min_rating", ratingEl.value);
    if (minPriceEl.value) params.set("min_price", minPriceEl.value);
    if (maxPriceEl.value) params.set("max_price", maxPriceEl.value);
    if (sortEl.value) params.set("sort", sortEl.value);
    params.set("page", String(currentPage));
    params.set("page_size", "18");

    window.history.replaceState(null, "", `/customer/explore?${params.toString()}`);

    try {
      const data = await apiFetch(`/api/v1/customer/products?${params.toString()}`);
      document.getElementById("explore-summary").textContent =
        `Showing ${data.items.length} of ${formatNumber(data.pagination.total_items)} matching products.`;
      const grid = document.getElementById("explore-grid");
      clear(grid);
      if (!data.items.length) {
        grid.appendChild(el("div", { className: "empty-state", text: "No products match these filters. Try broadening your search." }));
      } else {
        data.items.forEach((p) => grid.appendChild(renderCard(p)));
      }
      renderPagination(data.pagination);
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    currentPage = 1;
    loadProducts();
  });
  resetBtn.addEventListener("click", () => {
    searchEl.value = "";
    catEl.value = "";
    ratingEl.value = "";
    minPriceEl.value = "";
    maxPriceEl.value = "";
    sortEl.value = "most_reviewed";
    currentPage = 1;
    loadProducts();
  });

  (async () => {
    try {
      const cats = await apiFetch("/api/v1/customer/categories");
      cats.forEach((c) => {
        const opt = el("option", { value: c.category, text: c.category });
        if (c.category === initialCategory) opt.selected = true;
        catEl.appendChild(opt);
      });
    } catch (_) {
      // Categories fallback cleanly to "All Categories"
    }
    await loadProducts();
  })();
});
