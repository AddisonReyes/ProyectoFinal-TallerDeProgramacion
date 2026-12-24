"""Keep the application's default engine away from configured or deployed databases.

Tests requiring migrations create their own temporary file and explicitly pass its URL.
This must run before test modules import app.database.
"""
import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
