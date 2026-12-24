/* Shared E-CIE Frontend Helpers (XSS-safe DOM, fetch wrapper, sidebar, modal, toasts) */
window.ECIE = (() => {
  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [key, val] of Object.entries(attrs)) {
      if (key === "className") node.className = val;
      else if (key === "text") node.textContent = String(val ?? "");
      else if (key.startsWith("on") && typeof val === "function") node.addEventListener(key.slice(2), val);
      else if (val !== null && val !== undefined) node.setAttribute(key, String(val));
    }
    const list = Array.isArray(children) ? children : [children];
    for (const child of list) {
      if (child === null || child === undefined) continue;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    }
    return node;
  }

  function clear(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
  }

  function toast(message, kind = "info") {
    const stack = document.getElementById("toast-stack");
    if (!stack) return;
    const item = el("div", { className: `toast ${kind}`, text: message });
    stack.appendChild(item);
    setTimeout(() => item.remove(), 3800);
  }

  async function apiFetch(url, options = {}) {
    const opts = {
      credentials: "same-origin",
      headers: { ...(options.headers || {}) },
      ...options,
    };
    if (opts.body && !(opts.body instanceof FormData) && typeof opts.body === "object") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    const resp = await fetch(url, opts);
    if (resp.status === 401 && !url.includes("/auth/login")) {
      window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
      throw new Error("Session expired. Redirecting to login.");
    }
    const contentType = resp.headers.get("content-type") || "";
    if (!resp.ok) {
      let msg = `Request failed (${resp.status})`;
      if (contentType.includes("application/json")) {
        const errBody = await resp.json().catch(() => null);
        msg = errBody?.error?.message || msg;
      }
      throw new Error(msg);
    }
    if (contentType.includes("application/json")) return resp.json();
    return resp;
  }

  let confirmCallback = null;
  function confirmAction({ title, message, confirmLabel = "Confirm", danger = false, onConfirm }) {
    const backdrop = document.getElementById("confirm-modal");
    if (!backdrop) return;
    document.getElementById("confirm-title").textContent = title;
    document.getElementById("confirm-message").textContent = message;
    const okBtn = document.getElementById("confirm-ok-btn");
    okBtn.textContent = confirmLabel;
    okBtn.className = danger ? "btn btn-danger" : "btn btn-primary";
    confirmCallback = onConfirm;
    backdrop.classList.remove("hidden");
  }

  function closeConfirmModal() {
    const backdrop = document.getElementById("confirm-modal");
    if (backdrop) backdrop.classList.add("hidden");
    confirmCallback = null;
  }

  function showErrorBanner(container, message) {
    if (!container) return;
    clear(container);
    container.appendChild(el("div", { className: "alert alert-error", text: message }));
  }

  function formatNumber(n) {
    return Number(n || 0).toLocaleString();
  }

  function badgeClassForSentiment(label) {
    const l = String(label || "").toLowerCase();
    if (l === "positive") return "badge badge-positive";
    if (l === "negative") return "badge badge-negative";
    return "badge badge-neutral";
  }

  function initShell() {
    const collapseBtn = document.getElementById("sidebar-collapse-btn");
    if (collapseBtn) {
      if (localStorage.getItem("ecie_sidebar_collapsed") === "1") {
        document.body.classList.add("sidebar-collapsed");
      }
      collapseBtn.addEventListener("click", () => {
        document.body.classList.toggle("sidebar-collapsed");
        localStorage.setItem(
          "ecie_sidebar_collapsed",
          document.body.classList.contains("sidebar-collapsed") ? "1" : "0"
        );
        window.dispatchEvent(new Event("resize"));
      });
    }

    const mobileBtn = document.getElementById("mobile-menu-btn");
    const backdrop = document.getElementById("sidebar-backdrop");
    if (mobileBtn) {
      mobileBtn.addEventListener("click", () => document.body.classList.toggle("mobile-nav-open"));
    }
    if (backdrop) {
      backdrop.addEventListener("click", () => document.body.classList.remove("mobile-nav-open"));
    }

    const logoutBtn = document.getElementById("sidebar-logout-btn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", () => {
        confirmAction({
          title: "Log out of E-CIE?",
          message: "Your current session will be revoked on the server.",
          confirmLabel: "Log out",
          danger: true,
          onConfirm: async () => {
            try {
              await apiFetch("/api/v1/auth/logout", { method: "POST" });
            } catch (_) {
              // Redirect cleanly even if session already expired
            }
            window.location.href = "/login";
          },
        });
      });
    }

    const cancelBtn = document.getElementById("confirm-cancel-btn");
    const okBtn = document.getElementById("confirm-ok-btn");
    if (cancelBtn) cancelBtn.addEventListener("click", closeConfirmModal);
    if (okBtn) {
      okBtn.addEventListener("click", async () => {
        const fn = confirmCallback;
        closeConfirmModal();
        if (typeof fn === "function") await fn();
      });
    }
  }

  document.addEventListener("DOMContentLoaded", initShell);

  return {
    el,
    clear,
    toast,
    apiFetch,
    confirmAction,
    showErrorBanner,
    formatNumber,
    badgeClassForSentiment,
  };
})();
