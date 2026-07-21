"""pytest configuration for opencode-go-monitor."""

import pytest
from pathlib import Path

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture
def sample_usage_html(fixtures_dir: Path) -> str:
    """Load the saved SSR usage page HTML fixture."""
    path = fixtures_dir / "usage-page.html"
    if path.exists():
        return path.read_text()
    return ""
