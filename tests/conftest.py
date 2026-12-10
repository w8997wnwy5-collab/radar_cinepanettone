"""Strumenti comuni ai test: nessun test usa la rete."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from cinepanettone.config import load_config
from cinepanettone.models import Capo

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def cfg():
    """La configurazione vera del repository: i test proteggono anche le regole dei look."""
    return load_config(ROOT)


@pytest.fixture
def progetto(tmp_path: Path) -> Path:
    """Una copia del progetto con la configurazione vera e nessun dato."""
    shutil.copytree(ROOT / "config", tmp_path / "config")
    return tmp_path


def capo(titolo: str, **campi) -> Capo:
    base = dict(id=f"test:{abs(hash(titolo))}", fonte_id="test", fonte="Negozio di prova",
                titolo=titolo, url="https://example.invalid/p")
    base.update(campi)
    return Capo(**base)
