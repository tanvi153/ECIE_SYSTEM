document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, showErrorBanner, formatNumber, badgeClassForSentiment, toast } = window.ECIE;
  const errBox = document.getElementById("audit-error");
  const fileInput = document.getElementById("audit-file-input");
  const dropzone = document.getElementById("audit-dropzone");

  let lastMode = "sample"; // "sample" | "upload"
  let lastFile = null;
  let lastColumn = null;
  let lastReviews = [];
  let activeFilter = "all";

  function renderAudit(data) {
    document.getElementById("audit-results").classList.remove("hidden");
    const s = data.summary;
    const kpiBox = document.getElementById("audit-kpis");
    clear(kpiBox);
    const items = [
      ["Total Reviews", formatNumber(s.total_reviews), data.filename || "Uploaded dataset"],
      ["Positive", `${formatNumber(s.positive_count)} (${s.positive_pct.toFixed(1)}%)`, "Predicted positive"],
      ["Negative", `${formatNumber(s.negative_count)} (${s.negative_pct.toFixed(1)}%)`, "Predicted negative"],
      ["Avg Confidence", `${s.avg_confidence_pct.toFixed(1)}%`, "Mean top-class probability"],
    ];
    if (s.has_neutral) {
      items.splice(2, 0, ["Neutral", `${formatNumber(s.neutral_count)} (${s.neutral_pct.toFixed(1)}%)`, "Predicted neutral"]);
      kpiBox.className = "grid-3";
    } else {
      kpiBox.className = "grid-4";
    }
    items.forEach(([label, val, meta]) => {
      kpiBox.appendChild(el("div", { className: "kpi-card" }, [
        el("div", { className: "kpi-label", text: label }),
        el("div", { className: "kpi-value", text: val }),
        el("div", { className: "kpi-meta", text: meta }),
      ]));
    });

    if (window.Plotly) {
      const labels = s.has_neutral ? ["Positive", "Neutral", "Negative"] : ["Positive", "Negative"];
      const counts = s.has_neutral ? [s.positive_count, s.neutral_count, s.negative_count] : [s.positive_count, s.negative_count];
      const colors = s.has_neutral ? ["#AEAC78", "#F2C46A", "#B54D3E"] : ["#AEAC78", "#B54D3E"];
      Plotly.newPlot("chart-audit-dist", [{
        x: labels,
        y: counts,
        type: "bar",
        marker: { color: colors },
        text: counts.map(String),
        textposition: "auto",
      }], {
        margin: { t: 16, r: 16, b: 36, l: 44 },
        yaxis: { gridcolor: "#e2e8f0" },
        paper_bgcolor: "transparent",
        plot_bgcolor: "transparent",
      }, { responsive: true, displayModeBar: false });
    }

    const colBar = document.getElementById("audit-col-bar");
    const colSel = document.getElementById("audit-col-select");
    if (data.available_columns.length > 1) {
      colBar.classList.remove("hidden");
      clear(colSel);
      data.available_columns.forEach((c) => {
        const opt = el("option", { value: c, text: c });
        if (c === data.text_column) opt.selected = true;
        colSel.appendChild(opt);
      });
    } else {
      colBar.classList.add("hidden");
    }

    const filterWrap = document.getElementById("audit-filters");
    clear(filterWrap);
    const choices = s.has_neutral ? ["all", "positive", "neutral", "negative"] : ["all", "positive", "negative"];
    choices.forEach((choice) => {
      filterWrap.appendChild(el("button", {
        type: "button",
        className: `pill-btn ${activeFilter === choice ? "active" : ""}`,
        text: choice.charAt(0).toUpperCase() + choice.slice(1),
        onclick: () => { activeFilter = choice; rerun(); },
      }));
    });

    document.getElementById("audit-meta").textContent =
      `Text column: ${data.text_column} · Showing ${formatNumber(data.rows.length)} row(s)${data.truncated ? " (truncated)" : ""}`;

    const tblBox = document.getElementById("audit-table");
    clear(tblBox);
    if (!data.rows.length) {
      tblBox.appendChild(el("div", { className: "empty-state", text: "No reviews match this filter." }));
    } else {
      const tbody = el("tbody");
      data.rows.forEach((row) => {
        tbody.appendChild(el("tr", {}, [
          el("td", { text: String(row.row_index + 1) }),
          el("td", { text: row.review_text }),
          el("td", {}, el("span", { className: badgeClassForSentiment(row.predicted_sentiment), text: row.predicted_sentiment.toUpperCase() })),
          el("td", { text: row.confidence_pct !== null ? `${row.confidence_pct.toFixed(1)}%` : "—" }),
        ]));
      });
      tblBox.appendChild(el("table", { className: "data-table" }, [
        el("thead", {}, el("tr", {}, [
          el("th", { text: "#" }),
          el("th", { text: "Review Text" }),
          el("th", { text: "Sentiment" }),
          el("th", { text: "Confidence" }),
        ])),
        tbody,
      ]));
    }

    if (activeFilter === "all") {
      lastReviews = data.rows.map((r) => r.review_text);
    }
  }

  async function runSample() {
    clear(errBox);
    lastMode = "sample";
    lastFile = null;
    try {
      const data = await apiFetch(`/api/v1/audit/sample?sentiment_filter=${activeFilter}`);
      renderAudit(data);
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  async function runUpload(file, textCol = null) {
    clear(errBox);
    lastMode = "upload";
    lastFile = file;
    lastColumn = textCol;
    const fd = new FormData();
    fd.append("file", file);
    fd.append("sentiment_filter", activeFilter);
    if (textCol) fd.append("text_column", textCol);
    try {
      const data = await apiFetch("/api/v1/audit/upload", { method: "POST", body: fd });
      renderAudit(data);
      toast(`Audited ${data.summary.total_reviews} reviews from ${file.name}.`, "success");
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  function rerun() {
    if (lastMode === "upload" && lastFile) runUpload(lastFile, lastColumn);
    else runSample();
  }

  document.getElementById("audit-sample-btn").addEventListener("click", () => { activeFilter = "all"; runSample(); });
  document.getElementById("audit-browse-btn").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => {
    if (fileInput.files.length) { activeFilter = "all"; runUpload(fileInput.files[0]); }
  });
  document.getElementById("audit-reprocess-btn").addEventListener("click", () => {
    if (lastFile) runUpload(lastFile, document.getElementById("audit-col-select").value);
  });

  ["dragenter", "dragover"].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
  });
  ["dragleave", "drop"].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.remove("dragover"); });
  });
  dropzone.addEventListener("drop", (e) => {
    if (e.dataTransfer?.files?.length) { activeFilter = "all"; runUpload(e.dataTransfer.files[0]); }
  });

  document.getElementById("audit-export-btn").addEventListener("click", async () => {
    if (!lastReviews.length) {
      showErrorBanner(errBox, "Run an audit with 'All' filter before exporting CSV.");
      return;
    }
    try {
      const resp = await apiFetch("/api/v1/audit/export", {
        method: "POST",
        body: { reviews: lastReviews },
      });
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "ecie_sentiment_audit_results.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  });
});
