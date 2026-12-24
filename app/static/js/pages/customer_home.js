document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const errBox = document.getElementById("customer-home-error");

  function qualityBadgeClass(label) {
    if (label === "Strongly Rated") return "badge badge-positive";
    if (label === "Generally Positive") return "badge badge-info";
    if (label === "Mixed Feedback") return "badge badge-neutral";
    return "badge badge-negative";
  }

  function buildProductCard(p) {
    return el("article", { className: "product-card" }, [
      el("div", {}, [
        el("div", { style: "display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;" }, [
          el("span", { style: "font-size:11.5px;color:#847a72;", text: p.category }),
          el("span", { className: qualityBadgeClass(p.quality_label), text: p.quality_label }),
        ]),
        el("h4", { className: "product-card-title", text: p.product_title }),
        p.title_is_placeholder
          ? el("div", { style: "font-size:11px;color:#847a72;margin:-2px 0 6px;", text: `Catalog ID ${p.parent_asin} (source title unavailable)` })
          : null,
        el("div", { className: "product-card-meta" }, [
          el("strong", { text: `${p.avg_rating.toFixed(2)} ★ (${formatNumber(p.total_reviews)})` }),
          el("span", { text: `$${p.price.toFixed(2)}` }),
        ]),
        el("div", { style: "font-size:12px;color:#6f7c46;margin-top:4px;font-weight:500;", text: `${p.positive_pct.toFixed(1)}% positive sentiment` }),
      ]),
      el("div", { className: "product-card-actions" }, [
        el("a", { href: `/customer/products/${encodeURIComponent(p.parent_asin)}`, className: "btn btn-primary btn-sm", style: "flex:1;justify-content:center;", text: "Analyze" }),
        el("a", { href: `/customer/recommendations?asin=${encodeURIComponent(p.parent_asin)}`, className: "btn btn-secondary btn-sm", style: "flex:1;justify-content:center;", text: "Alternatives" }),
      ]),
    ]);
  }

  function renderGrid(containerId, items) {
    const grid = document.getElementById(containerId);
    clear(grid);
    if (!items || !items.length) {
      grid.appendChild(el("div", { className: "empty-state", text: "No reviewed products available yet." }));
      return;
    }
    items.forEach((p) => grid.appendChild(buildProductCard(p)));
  }

  (async () => {
    try {
      const data = await apiFetch("/api/v1/customer/home");
      document.getElementById("home-catalog-meta").textContent =
        `Searching ${formatNumber(data.catalog_size)} reviewed products with historical Amazon ratings and real review excerpts.`;

      const catBox = document.getElementById("home-categories");
      clear(catBox);
      data.categories.forEach((c) => {
        catBox.appendChild(el("a", {
          href: `/customer/explore?category=${encodeURIComponent(c.category)}`,
          className: "category-tile",
        }, [
          el("strong", { text: c.category }),
          el("span", { text: `${formatNumber(c.product_count)} products · ${c.avg_rating.toFixed(2)} ★` }),
        ]));
      });

      renderGrid("home-hero-grid", data.hero_products);
      renderGrid("home-top-grid", data.top_rated_products);
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  })();
});
