"""
api/language_bridge.py - Safe, Low-RAM Assamese/Indic to English Translation Bridge.
Mirrors backend/language_bridge.py for Render/Vercel serverless module resolution parity.
"""

from backend.language_bridge import LanguageBridge, language_bridge

__all__ = ["LanguageBridge", "language_bridge"]
