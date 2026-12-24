document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, badgeClassForSentiment } = window.ECIE;
  const errBox = document.getElementById("xai-error");
  const textArea = document.getElementById("xai-text");
  const analyzeBtn = document.getElementById("xai-analyze-btn");

  function renderDriverChart(containerId, items, color, emptyLabel) {
    const node = document.getElementById(containerId);
    if (!items.length) {
      clear(node);
      node.appendChild(el("div", { className: "empty-state", text: emptyLabel }));
      return;
    }
    clear(node);
    if (!window.Plotly) return;
    Plotly.newPlot(containerId, [{
      type: "bar",
      orientation: "h",
      y: items.map((i) => i.word).reverse(),
      x: items.map((i) => Math.abs(i.weight)).reverse(),
      marker: { color },
    }], {
      margin: { t: 10, r: 20, b: 36, l: 120 },
      xaxis: { title: "Impact Weight", gridcolor: "#e2e8f0" },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
    }, { responsive: true, displayModeBar: false });
  }

  async function runAnalysis() {
    clear(errBox);
    const text = textArea.value.trim();
    if (!text) {
      showErrorBanner(errBox, "Please enter a customer review before analyzing.");
      return;
    }
    analyzeBtn.disabled = true;
    analyzeBtn.textContent = "Analyzing...";
    try {
      const res = await apiFetch("/api/v1/sentiment/analyze", {
        method: "POST",
        body: { text },
      });
      document.getElementById("xai-results").classList.remove("hidden");

      const badge = document.getElementById("xai-badge");
      badge.className = `${badgeClassForSentiment(res.sentiment)} badge-lg`;
      badge.textContent = res.sentiment.toUpperCase();
      document.getElementById("xai-stars").textContent = `Estimated Star Band: ${res.estimated_star_band}`;
      document.getElementById("xai-confidence").textContent = `${(res.confidence * 100).toFixed(1)}%`;
      document.getElementById("xai-preprocessed").textContent = res.preprocessed_text;

      // Safe DOM rendering of token spans (never innerHTML with untrusted text)
      const hlBox = document.getElementById("xai-highlight-box");
      clear(hlBox);
      res.spans.forEach((span) => {
        if (span.polarity === "positive") {
          hlBox.appendChild(el("span", { className: "xai-token-pos", title: `Positive (${span.weight.toFixed(3)})`, text: span.text }));
        } else if (span.polarity === "negative") {
          hlBox.appendChild(el("span", { className: "xai-token-neg", title: `Negative (${span.weight.toFixed(3)})`, text: span.text }));
        } else {
          hlBox.appendChild(document.createTextNode(span.text));
        }
      });

      renderDriverChart("chart-xai-pos", res.top_positive, "#AEAC78", "No strong positive trigger words detected.");
      renderDriverChart("chart-xai-neg", res.top_negative, "#B54D3E", "No strong negative trigger words detected.");
    } catch (err) {
      showErrorBanner(errBox, err.message);
    } finally {
      analyzeBtn.disabled = false;
      analyzeBtn.textContent = "Analyze Sentiment";
    }
  }

  analyzeBtn.addEventListener("click", runAnalysis);

  (async () => {
    try {
      const presets = await apiFetch("/api/v1/sentiment/presets");
      const wrap = document.getElementById("xai-presets");
      presets.forEach((p) => {
        wrap.appendChild(el("button", {
          type: "button",
          className: "pill-btn",
          text: p.label,
          onclick: () => {
            textArea.value = p.text;
            runAnalysis();
          },
        }));
      });
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  })();
});
