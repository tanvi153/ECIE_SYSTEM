document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const form = document.getElementById("analysis-search-form");
  const input = document.getElementById("analysis-search-input");
  const errBox = document.getElementById("analysis-search-error");
  const labelBox = document.getElementById("analysis-results-label");
  const grid = document.getElementById("analysis-results-grid");

  async function runSearch(query) {
    clear(errBox);
    const params = new URLSearchParams({ sort: "most_reviewed", page: "1", page_size: "12" });
    if (query) params.set("search", query);
    try {
      const data = await apiFetch(`/api/v1/customer/products?${params.toString()}`);
      labelBox.textContent = query
        ? `${formatNumber(data.pagination.total_items)} matching product(s) for "${query}"`
        : "Popular heavily reviewed products ready to inspect:";
      clear(grid);
      if (!data.items.length) {
        grid.appendChild(el("div", { className: "empty-state", text: "No reviewed products matched your query." }));
        return;
      }
      data.items.forEach((p) => {
        grid.appendChild(el("article", { className: "product-card" }, [
          el("div", {}, [
            el("div", { style: "font-size:11.5px;color:#847a72;", text: `${p.category} · ${p.parent_asin}` }),
            el("h4", { className: "product-card-title", text: p.product_title }),
            el("div", { className: "product-card-meta" }, [
              el("strong", { text: `${p.avg_rating.toFixed(2)} ★ (${formatNumber(p.total_reviews)} reviews)` }),
              el("span", { text: `$${p.price.toFixed(2)}` }),
            ]),
          ]),
          el("div", { className: "product-card-actions" }, [
            el("a", { href: `/customer/products/${encodeURIComponent(p.parent_asin)}`, className: "btn btn-primary btn-sm", style: "flex:1;justify-content:center;", text: "Open Analysis" }),
          ]),
        ]));
      });
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    runSearch(input.value.trim());
  });

  runSearch("");
});
