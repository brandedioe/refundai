"""Application settings, read from the environment.

Only two things are secret/optional here:
- DATABASE_URL  (default points at the docker-compose Postgres service)
- OPENAI_API_KEY / GEMINI_API_KEY (optional — when neither is set the AI
  layer runs in clearly labelled deterministic fallback mode; see ai.py.
  Set one key to use the live model. If both are set, OpenAI wins.)
- ADMIN_TOKEN (shared admin token for the /api/admin/* endpoints and the
  admin-facing refund reads; default is the documented dev value
  "change-me" — set a real one in production, see README §2)
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "RefundAI — AI-Powered Customer Support Refund System"
    database_url: str = "postgresql+psycopg2://refundai:refundai@db:5432/refundai"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    # Free key from Google AI Studio (aistudio.google.com) — no card
    # needed. Same AI contract as OpenAI; see ai.py.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    ai_timeout_seconds: float = 20.0
    # Tighten-only rule (policy.py): the AI may only escalate an approval
    # into human review, and only when its confidence is at least this high
    # AND it flags the request as suspicious. It can never loosen a decision.
    ai_tighten_min_confidence: float = 0.7
    # Shared token for admin endpoints. Dev default is "change-me";
    # set ADMIN_TOKEN in the environment (or .env) for anything real.
    admin_token: str = "change-me"
    # Refund policy parameters (also documented in docs/REFUND_POLICY.md)
    refund_window_days: int = 30
    human_review_threshold_usd: float = 500.0
    max_reason_length: int = 2000
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def ai_provider(self) -> str:
        """Which live AI provider to use: "openai" | "gemini" | "".
        OpenAI wins when both keys are set; "" means fallback mode."""
        if self.openai_api_key.strip():
            return "openai"
        if self.gemini_api_key.strip():
            return "gemini"
        return ""

    @property
    def ai_enabled(self) -> bool:
        return bool(self.ai_provider)


settings = Settings()
