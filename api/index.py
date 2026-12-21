"""Vercel Serverless entrypoint for ResolveDesk FastAPI app."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from incident_orchestrator.api import app  # noqa: E402, F401
