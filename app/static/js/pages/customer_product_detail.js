document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber } = window.ECIE;
  const root = document.getElementById("prod-analysis-root");
  const asin = root ? root.dataset.asin : "";
  const errBox = document.getElementById("prod-analysis-error");

  function renderThemes(containerId, themes, cls) {
    const box = document.getElementById(containerId);
    clear(box);
    if (!themes || !themes.length) {
      box.appendChild(el("div", { className: "empty-state", text: "No recurring theme terms extracted from sampled reviews." }));
      return;
    }
    themes.forEach((t) => {
      box.appendChild(el("span", { className: `theme-chip ${cls}`, text: `${t.term} (${t.mentions})` }));
    });
  }

  function renderReviews(containerId, reviews, toneCls) {
    const box = document.getElementById(containerId);
    clear(box);
    if (!reviews || !reviews.length) {
      box.appendChild(el("div", { className: "empty-state", text: "No representative review excerpts available." }));
      return;
    }
    reviews.forEach((rv) => {
      const metaBadges = [el("span", { className: `badge ${toneCls}`, text: `${rv.rating.toFixed(1)} ★` })];
      if (rv.verified_purchase) metaBadges.push(el("span", { className: "badge badge-info", text: "Verified Purchase" }));
      if (rv.helpful_vote > 0) metaBadges.push(el("span", { style: "font-size:11.5px;color:#847a72;", text: `${formatNumber(rv.helpful_vote)} helpful` }));

      box.appendChild(el("article", { className: "review-excerpt" }, [
        el("div", { className: "review-excerpt-head" }, metaBadges),
        el("div", { className: "review-excerpt-title", text: rv.review_title }),
        el("div", { className: "review-excerpt-body", text: rv.review_text }),
      ]));
    });
  }

  (async () => {
    try {
      const data = await apiFetch(`/api/v1/customer/products/${encodeURIComponent(asin)}?sample_limit=6`);
      const p = data.product;

      document.getElementById("pa-title").textContent = p.product_title;
      document.getElementById("pa-subtitle").textContent =
        `${p.category} · ASIN ${p.parent_asin} · Catalog price $${p.price.toFixed(2)}` +
        (p.title_is_placeholder ? " · Original catalog title unavailable in source dataset" : "");
      const topicsWrap = document.getElementById("pa-topics-wrap");
      clear(topicsWrap);
      if (data.inferred_topics && data.inferred_topics.length) {
        topicsWrap.classList.remove("hidden");
        topicsWrap.appendChild(el("span", { style: "font-size:11.5px;color:#847a72;font-weight:500;", text: "Topics from reviews:" }));
        data.inferred_topics.forEach((topic) => {
          topicsWrap.appendChild(el("span", { className: "reason-pill", text: topic }));
        });
      }
      document.getElementById("pa-alts-link").href =
        `/customer/recommendations?asin=${encodeURIComponent(p.parent_asin)}`;

      const kpis = document.getElementById("pa-kpis");
      clear(kpis);
      [
        ["Average Rating", `${p.avg_rating.toFixed(2)} ★`, data.quality_summary],
        ["Total Reviews", formatNumber(p.total_reviews), data.verified_purchase_pct !== null ? `${data.verified_purchase_pct.toFixed(1)}% verified purchases` : "Historical Amazon records"],
        ["Positive Share", `${data.positive_pct.toFixed(1)}%`, `${formatNumber(data.positive_reviews)} positive reviews`],
        ["Negative Share", `${data.negative_pct.toFixed(1)}%`, `${formatNumber(data.negative_reviews)} critical reviews`],
      ].forEach(([lbl, val, meta]) => {
        kpis.appendChild(el("div", { className: "kpi-card" }, [
          el("div", { className: "kpi-label", text: lbl }),
          el("div", { className: "kpi-value", text: val }),
          el("div", { className: "kpi-meta", text: meta }),
        ]));
      });

      document.getElementById("pa-source-badge").textContent =
        data.reviews_source === "database" ? "Live Review DB" : "Snapshot Summary";
      document.getElementById("pa-sentiment-caption").textContent =
        `Based on ${formatNumber(p.total_reviews)} historical reviews recorded for this product.`;

      const bar = document.getElementById("pa-sentiment-bar");
      clear(bar);
      bar.appendChild(el("div", { className: "sentiment-seg-pos", style: `width:${data.positive_pct}%;`, title: `Positive ${data.positive_pct}%` }));
      bar.appendChild(el("div", { className: "sentiment-seg-neu", style: `width:${data.neutral_pct}%;`, title: `Neutral ${data.neutral_pct}%` }));
      bar.appendChild(el("div", { className: "sentiment-seg-neg", style: `width:${data.negative_pct}%;`, title: `Negative ${data.negative_pct}%` }));

      const legend = document.getElementById("pa-sentiment-legend");
      clear(legend);
      legend.appendChild(el("span", { text: `Positive: ${data.positive_pct.toFixed(1)}% (${formatNumber(data.positive_reviews)})` }));
      if (data.neutral_reviews > 0) legend.appendChild(el("span", { text: `Neutral: ${data.neutral_pct.toFixed(1)}% (${formatNumber(data.neutral_reviews)})` }));
      legend.appendChild(el("span", { text: `Negative: ${data.negative_pct.toFixed(1)}% (${formatNumber(data.negative_reviews)})` }));

      renderThemes("pa-pos-themes", data.appreciated_themes, "pos");
      renderThemes("pa-neg-themes", data.complaint_themes, "neg");
      renderReviews("pa-pos-reviews", data.positive_reviews_sample, "badge-positive");
      renderReviews("pa-neg-reviews", data.negative_reviews_sample, "badge-negative");

      document.getElementById("pa-disclaimer").textContent = data.disclaimer;
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  })();
});
