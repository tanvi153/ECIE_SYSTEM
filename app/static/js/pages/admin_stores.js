document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber, toast } = window.ECIE;
  const errBox = document.getElementById("stores-error");
  const searchInput = document.getElementById("store-search-input");
  const sortSelect = document.getElementById("store-sort-select");
  const compareBtn = document.getElementById("compare-selected-btn");

  let allBrands = [];
  const selectedIds = new Set();

  function updateCompareBtn() {
    const count = selectedIds.size;
    compareBtn.textContent = `Compare Selected (${count})`;
    compareBtn.disabled = count < 2 || count > 5;
  }

  function getFilteredSorted() {
    const q = searchInput.value.trim().toLowerCase();
    let rows = allBrands.filter((b) => !q || b.store_name.toLowerCase().includes(q));
    const sortVal = sortSelect.value;
    if (sortVal === "avg_rating_desc") rows.sort((a, b) => b.avg_rating - a.avg_rating);
    else if (sortVal === "avg_rating_asc") rows.sort((a, b) => a.avg_rating - b.avg_rating);
    else if (sortVal === "total_reviews_desc") rows.sort((a, b) => b.total_reviews - a.total_reviews);
    else if (sortVal === "nss_desc") rows.sort((a, b) => b.net_sentiment_score - a.net_sentiment_score);
    else if (sortVal === "store_name_asc") rows.sort((a, b) => a.store_name.localeCompare(b.store_name));
    return rows;
  }

  function renderTable() {
    const wrap = document.getElementById("stores-table-wrap");
    clear(wrap);
    const rows = getFilteredSorted();
    if (!rows.length) {
      wrap.appendChild(el("div", { className: "empty-state", text: "No storefronts match your search." }));
      return;
    }
    const tbody = el("tbody");
    rows.forEach((b) => {
      const cb = el("input", { type: "checkbox", "aria-label": `Select ${b.store_name}` });
      cb.checked = selectedIds.has(b.store_id);
      cb.addEventListener("change", () => {
        if (cb.checked) {
          if (selectedIds.size >= 5) {
            cb.checked = false;
            toast("You can compare up to 5 storefronts at once.", "info");
            return;
          }
          selectedIds.add(b.store_id);
        } else {
          selectedIds.delete(b.store_id);
        }
        updateCompareBtn();
      });

      const nssCls = b.net_sentiment_score >= 20
        ? "badge badge-positive"
        : b.net_sentiment_score < 0
          ? "badge badge-negative"
          : "badge badge-neutral";

      tbody.appendChild(el("tr", {}, [
        el("td", {}, cb),
        el("td", { text: String(b.store_id) }),
        el("td", {}, el("a", {
          href: `/admin/stores/${b.store_id}`,
          style: "font-weight:600;color:#4c4541;",
          text: b.store_name,
        })),
        el("td", { text: formatNumber(b.total_products) }),
        el("td", { text: formatNumber(b.total_reviews) }),
        el("td", { text: `${b.avg_rating.toFixed(2)} ★` }),
        el("td", { text: `${b.positive_pct.toFixed(1)}%` }),
        el("td", {}, el("span", { className: nssCls, text: `${b.net_sentiment_score >= 0 ? "+" : ""}${b.net_sentiment_score.toFixed(1)}` })),
        el("td", {}, el("a", { href: `/admin/stores/${b.store_id}`, className: "btn btn-secondary btn-sm", text: "View Analytics" })),
      ]));
    });
    wrap.appendChild(el("table", { className: "data-table" }, [
      el("thead", {}, el("tr", {}, [
        el("th", { text: "Compare" }),
        el("th", { text: "ID" }),
        el("th", { text: "Storefront" }),
        el("th", { text: "Products" }),
        el("th", { text: "Reviews" }),
        el("th", { text: "Avg Rating" }),
        el("th", { text: "Positive %" }),
        el("th", { text: "NSS" }),
        el("th", { text: "Action" }),
      ])),
      tbody,
    ]));
  }

  searchInput.addEventListener("input", renderTable);
  sortSelect.addEventListener("change", renderTable);
  compareBtn.addEventListener("click", () => {
    if (selectedIds.size >= 2) {
      const ids = [...selectedIds].join(",");
      window.location.href = `/admin/stores/compare?ids=${encodeURIComponent(ids)}`;
    }
  });

  (async () => {
    try {
      const data = await apiFetch("/api/v1/admin/dashboard");
      allBrands = data.brand_performance || [];
      renderTable();
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  })();
});
