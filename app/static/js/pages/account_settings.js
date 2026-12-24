document.addEventListener("DOMContentLoaded", () => {
  const { el, clear, apiFetch, confirmAction, showErrorBanner, toast } = window.ECIE;

  async function loadSessions() {
    const box = document.getElementById("sessions-table");
    const errBox = document.getElementById("sessions-error");
    clear(errBox);
    try {
      const sessions = await apiFetch("/api/v1/auth/sessions");
      clear(box);
      if (!sessions.length) {
        box.appendChild(el("div", { className: "empty-state", text: "No sessions found." }));
        return;
      }
      const tbody = el("tbody");
      sessions.forEach((s) => {
        const statusText = s.revoked_at ? "Revoked" : (s.is_current ? "Current" : "Active");
        const statusCls = s.revoked_at ? "badge badge-neutral" : (s.is_current ? "badge badge-positive" : "badge badge-info");
        const actionCell = el("td");
        if (!s.revoked_at && !s.is_current) {
          actionCell.appendChild(el("button", {
            type: "button",
            className: "btn btn-danger btn-sm",
            text: "Revoke",
            onclick: () => confirmAction({
              title: "Revoke session?",
              message: "That device will need to sign in again.",
              confirmLabel: "Revoke",
              danger: true,
              onConfirm: async () => {
                await apiFetch(`/api/v1/auth/sessions/${s.id}`, { method: "DELETE" });
                toast("Session revoked.", "success");
                loadSessions();
              },
            }),
          }));
        } else {
          actionCell.textContent = "—";
        }
        tbody.appendChild(el("tr", {}, [
          el("td", {}, el("span", { className: statusCls, text: statusText })),
          el("td", { text: new Date(s.created_at).toLocaleString() }),
          el("td", { text: s.ip_address || "—" }),
          actionCell,
        ]));
      });
      box.appendChild(el("table", { className: "data-table" }, [
        el("thead", {}, el("tr", {}, [
          el("th", { text: "Status" }),
          el("th", { text: "Started" }),
          el("th", { text: "IP" }),
          el("th", { text: "Action" }),
        ])),
        tbody,
      ]));
    } catch (err) {
      showErrorBanner(errBox, err.message);
    }
  }

  document.getElementById("pwd-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msgBox = document.getElementById("pwd-message");
    clear(msgBox);
    const cur = document.getElementById("current-password").value;
    const next = document.getElementById("new-password").value;
    const confirm = document.getElementById("confirm-password").value;
    if (next !== confirm) {
      showErrorBanner(msgBox, "New password and confirmation do not match.");
      return;
    }
    const btn = document.getElementById("pwd-submit");
    btn.disabled = true;
    try {
      const res = await apiFetch("/api/v1/auth/change-password", {
        method: "POST",
        body: { current_password: cur, new_password: next },
      });
      msgBox.appendChild(el("div", { className: "alert alert-success", text: res.message }));
      e.target.reset();
      loadSessions();
    } catch (err) {
      showErrorBanner(msgBox, err.message);
    } finally {
      btn.disabled = false;
    }
  });

  loadSessions();
});
