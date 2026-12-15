"""Locate the integration and its synthetic fixtures without importing Home Assistant."""

from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
COMPONENT = TEST_DIR.parents[1] / "custom_components" / "alexa_surface_manager"
FIXTURE_DIR = TEST_DIR / "fixtures"
