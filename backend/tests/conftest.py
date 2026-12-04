"""Test environment setup.

The app reads its settings (DATABASE_URL, OPENAI_API_KEY, ADMIN_TOKEN)
once, when app.config is first imported. These must be set BEFORE any
test module imports the app — pytest loads this conftest before the test
modules, so the values here win over the production defaults.
"""

import os

# Unconditional: the test suite must always run against the throwaway
# SQLite database in fallback mode, whatever the shell has set.
os.environ["DATABASE_URL"] = "sqlite:///./test_assessment.db"
os.environ["OPENAI_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["ADMIN_TOKEN"] = "test-admin-token"
