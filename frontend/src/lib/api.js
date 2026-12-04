/* Thin fetch wrapper around the FastAPI backend. All calls are same-origin
   (/api) — in dev Vite proxies to :8000, in Docker nginx proxies to the
   backend container.
   Admin calls (stats, policy, refund list/detail/audit, human review)
   send the shared admin token (X-Admin-Token). The token is entered at
   runtime in the Admin tab and kept in memory only — it is never baked
   into the built JavaScript and never stored in the browser. The customer
   calls never send it: the customer endpoints are public and return a
   slim response (outcome, reference, message) by design. */

let adminToken = "";

export function setAdminToken(token) {
  adminToken = token || "";
}

function adminHeaders() {
  return adminToken ? { "X-Admin-Token": adminToken } : {};
}

async function request(path, options = {}) {
  const { headers, ...rest } = options;
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(headers || {}) },
    ...rest,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      /* keep statusText */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: () => request("/api/health"),
  customers: (search) =>
    request(`/api/customers${search ? `?search=${encodeURIComponent(search)}` : ""}`),
  orders: (customerId) => request(`/api/customers/${customerId}/orders`),
  submitRefund: (body) =>
    request("/api/refunds", { method: "POST", body: JSON.stringify(body) }),
  refunds: (outcome) =>
    request(`/api/refunds${outcome ? `?outcome=${outcome}` : ""}`, {
      headers: adminHeaders(),
    }),
  refund: (id) => request(`/api/refunds/${id}`, { headers: adminHeaders() }),
  refundAudit: (id) =>
    request(`/api/refunds/${id}/audit`, { headers: adminHeaders() }),
  stats: () => request("/api/admin/stats", { headers: adminHeaders() }),
  policy: () => request("/api/admin/policy", { headers: adminHeaders() }),
  humanReview: (id, decision, note) =>
    request(`/api/admin/refunds/${id}/review`, {
      method: "POST",
      headers: adminHeaders(),
      body: JSON.stringify({ decision, note }),
    }),
};

export function outcomeLabel(outcome) {
  return { approved: "Approved", denied: "Denied", escalated: "Escalated" }[outcome] || outcome;
}

/* Display verb for the AI recommendation column (the AI "recommends" an
   action; the stored value is the past-tense outcome word). */
export function recommendationLabel(rec) {
  return { approved: "Approve", denied: "Deny", escalated: "Escalate" }[rec] || rec;
}

export function money(n) {
  return `$${Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function formatDate(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-GB", {
    day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
  });
}
