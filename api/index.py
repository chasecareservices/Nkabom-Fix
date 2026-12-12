"""Vercel entry point: serves the FastAPI backend as one Python function under /api.

vercel.json rewrites every /api/* request here; FastAPI sees the original path.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from app.main import app  # noqa: E402,F401
