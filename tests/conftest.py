from __future__ import annotations

from pathlib import Path

import pytest
from app.adapters.museum_loader import load_museum
from app.domain.museum import Museum, install_museum

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "museum.json"


@pytest.fixture
def museum() -> Museum:
    """Load the frozen dataset without polluting the global registry."""
    return load_museum(DATA_PATH, install=False)


@pytest.fixture
def installed_museum(museum: Museum) -> Museum:
    """Install the frozen dataset for module-level domain queries."""
    install_museum(museum)
    return museum
