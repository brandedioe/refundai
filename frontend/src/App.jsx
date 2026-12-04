import { useEffect, useState } from "react";
import { api, setAdminToken } from "./lib/api";
import CustomerView from "./components/CustomerView";
import AdminView from "./components/AdminView";

export default function App() {
  const [tab, setTab] = useState("customer");
  const [health, setHealth] = useState(null);
  const [adminToken, setAdminTokenState] = useState("");
  const [tokenInput, setTokenInput] = useState("");
  const [tokenError, setTokenError] = useState("");
  const [verifying, setVerifying] = useState(false);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth({ status: "unreachable" }));
  }, []);

  async function unlockAdmin(e) {
    e.preventDefault();
    if (!tokenInput.trim()) {
      setTokenError("Enter the admin token first.");
      return;
    }
    setVerifying(true);
    setTokenError("");
    setAdminToken(tokenInput);
    try {
      // Verify the token before opening the dashboard: a wrong token
      // shows "Invalid token" here instead of a dashboard full of 401s.
      await api.stats();
      setAdminTokenState(tokenInput);
    } catch (err) {
      setAdminToken("");
      setTokenError(
        String(err.message).includes("401")
          ? "Invalid token — please check it and try again."
          : "Could not reach the backend — is the app running?"
      );
    } finally {
      setVerifying(false);
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <div>
            <h1>RefundAI</h1>
            <p className="subtitle">
              AI-powered customer support refund system — the AI recommends,
              the policy decides.
            </p>
          </div>
          <div className="health">
            {health ? (
              <>
                <span className={`dot ${health.status === "ok" ? "ok" : "bad"}`} />
                <span>
                  {health.status === "ok" ? "Backend connected" : "Backend unreachable"}
                  {health.ai_mode ? ` · AI: ${health.ai_mode === "openai" ? "OpenAI" : health.ai_mode === "gemini" ? "Gemini" : "fallback (no API key)"}` : ""}
                </span>
              </>
            ) : (
              <span>Checking backend…</span>
            )}
          </div>
        </div>
        <nav className="tabs">
          <button className={tab === "customer" ? "active" : ""} onClick={() => setTab("customer")}>
            Customer — request a refund
          </button>
          <button className={tab === "admin" ? "active" : ""} onClick={() => setTab("admin")}>
            Admin dashboard
          </button>
        </nav>
      </header>

      <main className="main">
        {tab === "customer" ? (
          <CustomerView />
        ) : adminToken ? (
          <AdminView />
        ) : (
          <form className="token-gate" onSubmit={unlockAdmin}>
            <h2>Admin dashboard</h2>
            <p>
              Enter the admin token to unlock the dashboard. It is kept in
              memory only and never stored in the browser.
            </p>
            <input
              type="password"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Admin token"
              autoComplete="off"
            />
            {tokenError && <p className="error">{tokenError}</p>}
            <button type="submit" className="primary" disabled={verifying}>
              {verifying ? "Checking…" : "Unlock"}
            </button>
          </form>
        )}
      </main>

      <footer className="footer">
        RefundAI · Take-home assessment build · FastAPI + PostgreSQL + React · AI
        recommendation is advisory only — the deterministic refund policy makes
        every final decision.
      </footer>
    </div>
  );
}
