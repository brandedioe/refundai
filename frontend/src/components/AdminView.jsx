import { useEffect, useState } from "react";
import { api, formatDate, money, outcomeLabel, recommendationLabel } from "../lib/api";

export default function AdminView() {
  const [stats, setStats] = useState(null);
  const [refunds, setRefunds] = useState([]);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(null);
  const [audit, setAudit] = useState([]);
  const [error, setError] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const [reviewing, setReviewing] = useState(false);

  async function load() {
    try {
      const [s, r] = await Promise.all([api.stats(), api.refunds(filter || undefined)]);
      setStats(s);
      setRefunds(r);
    } catch (e) {
      setError(e.message);
    }
  }

  useEffect(() => { load(); }, [filter]);

  async function openDetail(refund) {
    setSelected(refund);
    setReviewNote("");
    try {
      setAudit(await api.refundAudit(refund.id));
    } catch (e) {
      setError(e.message);
    }
  }

  async function submitReview(decision) {
    if (!selected || !reviewNote.trim()) {
      setError("Add a short note explaining the human decision.");
      return;
    }
    setReviewing(true);
    try {
      const updated = await api.humanReview(selected.id, decision, reviewNote.trim());
      setSelected(updated);
      setAudit(await api.refundAudit(selected.id));
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setReviewing(false);
    }
  }

  return (
    <div>
      {stats && (
        <div className="stats">
          <Stat label="Total requests" value={stats.total_requests} />
          <Stat label="Approved" value={stats.approved} tone="approved" />
          <Stat label="Denied" value={stats.denied} tone="denied" />
          <Stat label="Escalated" value={stats.escalated} tone="escalated" />
          <Stat label="Awaiting human review" value={stats.pending_human_review} tone="escalated" />
          <Stat label="Prompt-injection attempts flagged" value={stats.injection_attempts_flagged} tone="denied" />
          <Stat label="AI via OpenAI" value={stats.ai_openai_calls} />
          <Stat label="AI via Gemini" value={stats.ai_gemini_calls} />
          <Stat label="AI via fallback" value={stats.ai_fallback_calls} />
        </div>
      )}

      <section className="card">
        <div className="card-head">
          <h2>Refund requests</h2>
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">All outcomes</option>
            <option value="approved">Approved</option>
            <option value="denied">Denied</option>
            <option value="escalated">Escalated</option>
          </select>
        </div>
        {error && <p className="error">{error}</p>}
        {refunds.length === 0 ? (
          <p className="muted">No refund requests yet. Submit one from the customer tab to see it here.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Ref</th><th>Customer</th><th>Order</th><th>Amount</th>
                <th>AI recommends</th><th>Policy decides</th><th>Final outcome</th><th>When</th>
              </tr>
            </thead>
            <tbody>
              {refunds.map((r) => (
                <tr key={r.id} onClick={() => openDetail(r)} className="clickable">
                  <td><strong>{r.reference}</strong></td>
                  <td>{r.customer_name}</td>
                  <td>{r.order_number}<br /><span className="muted small">{r.product_name}</span></td>
                  <td>{money(r.amount_usd)}</td>
                  <td><span className={`badge small ${r.ai_recommendation}`}>{recommendationLabel(r.ai_recommendation)}</span></td>
                  <td><span className={`badge small ${r.policy_decision}`}>{outcomeLabel(r.policy_decision)}</span></td>
                  <td><span className={`badge small ${r.final_outcome}`}>{outcomeLabel(r.final_outcome)}</span>
                    {r.requires_human_review && <span className="needs-review"> · needs review</span>}</td>
                  <td>{formatDate(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {selected && (
        <section className="card detail">
          <div className="card-head">
            <h2>{selected.reference} — {selected.customer_name} · {selected.order_number}</h2>
            <button className="secondary" onClick={() => setSelected(null)}>Close</button>
          </div>
          <p className="muted">
            {selected.product_name} · {money(selected.amount_usd)} · “{selected.reason}”
          </p>

          <div className="split">
            <div className="split-box">
              <h3>AI recommendation</h3>
              <p className="big">{recommendationLabel(selected.ai_recommendation)}</p>
              <p className="muted small">
                {selected.ai_mode === "openai" ? "OpenAI model" : selected.ai_mode === "gemini" ? "Gemini model" : "Deterministic fallback (no API key)"}
                {selected.ai_confidence != null ? ` · confidence ${(selected.ai_confidence * 100).toFixed(0)}%` : ""}
              </p>
              <p>{selected.ai_reasoning}</p>
              {selected.ai_flags?.length > 0 && <p className="flag">Flagged: {selected.ai_flags.join(", ")}</p>}
            </div>
            <div className="split-box">
              <h3>Policy decision</h3>
              <p className="big">{outcomeLabel(selected.policy_decision)}</p>
              <ul className="rules">
                {(selected.policy_reasons || []).map((r) => (
                  <li key={r.rule}><strong>{r.rule} → {outcomeLabel(r.outcome)}</strong> — {r.detail}</li>
                ))}
              </ul>
            </div>
            <div className="split-box final">
              <h3>Final outcome</h3>
              <p className="big">{outcomeLabel(selected.final_outcome)}</p>
              <p>
                {selected.ai_recommendation === selected.policy_decision
                  ? "The AI agreed with the policy."
                  : `The AI recommended ${recommendationLabel(selected.ai_recommendation).toLowerCase()}, but the policy decision stands.`}
              </p>
              {selected.human_decision && (
                <p><strong>Human review:</strong> {outcomeLabel(selected.human_decision)} — “{selected.human_note}”</p>
              )}
            </div>
          </div>

          <h3>Message sent to the customer</h3>
          <blockquote>{selected.customer_message}</blockquote>

          <h3>Audit log</h3>
          <ol className="audit">
            {audit.map((a) => (
              <li key={a.id}>
                <span className="audit-actor">{a.actor}</span> · <strong>{a.action}</strong> — {a.detail}
                <span className="muted small"> · {formatDate(a.created_at)}</span>
              </li>
            ))}
          </ol>

          {selected.requires_human_review && selected.status === "pending" && (
            <div className="review">
              <h3>Human review</h3>
              <p className="muted">This request was escalated. Decide it as a human reviewer — your decision and note are recorded in the audit log.</p>
              <textarea rows={2} value={reviewNote} onChange={(e) => setReviewNote(e.target.value)}
                placeholder="e.g. Verified with the customer on the phone; genuine fault." />
              <div className="review-actions">
                <button className="primary" disabled={reviewing} onClick={() => submitReview("approve")}>Approve refund</button>
                <button className="danger" disabled={reviewing} onClick={() => submitReview("deny")}>Deny refund</button>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function Stat({ label, value, tone }) {
  return (
    <div className="stat">
      <span className="stat-value">{value}</span>
      <span className={`stat-label ${tone || ""}`}>{label}</span>
    </div>
  );
}
