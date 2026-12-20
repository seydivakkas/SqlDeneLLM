"""Merkezi bilgi erişimi (Retrieval) ve RRF konfigürasyon yükleyicisi."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RETRIEVAL_CONFIG_PATH = ROOT_DIR / "config" / "retrieval.yaml"


class RetrievalConfig(BaseModel):
    """Tüm RRF `k`, kanal ağırlıkları ve pgvector indeks ayarlarının doğrulamalı modeli."""

    model_config = ConfigDict(frozen=True)

    backend: Literal["auto", "pgvector", "memory"] = "auto"
    vector_dim: int = Field(default=384, ge=8, le=4096)
    pgvector_index_type: Literal["hnsw", "ivfflat"] = "hnsw"

    rrf_k: int = Field(default=60, ge=1, le=1000)
    lexical_weight: float = Field(default=1.0, ge=0.0)
    vector_weight: float = Field(default=1.0, ge=0.0)
    graph_weight: float = Field(default=0.5, ge=0.0)

    graph_enabled_default: bool = False

    seed_table_weight: float = Field(default=1.0, ge=0.0)
    seed_column_weight: float = Field(default=1.0, ge=0.0)
    seed_synonym_weight: float = Field(default=0.5, ge=0.0)
    seed_fallback_weight: float = Field(default=0.5, ge=0.0)

    kpi_rank_cutoff: int = Field(default=3, ge=1, le=20)
    kpi_top_k: int = Field(default=3, ge=1, le=10)


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """PyYAML kurulu değilse düz anahtar-değer YAML dosyasını deterministik ayrıştırır."""
    data: dict[str, Any] = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, raw_val = line.split(":", 1)
        k = key.strip()
        v = raw_val.strip().strip('"').strip("'")
        low = v.lower()
        if low in {"true", "yes"}:
            data[k] = True
        elif low in {"false", "no"}:
            data[k] = False
        else:
            try:
                data[k] = int(v)
            except ValueError:
                try:
                    data[k] = float(v)
                except ValueError:
                    data[k] = v
    return data


def load_retrieval_config(config_path: str | Path | None = None) -> RetrievalConfig:
    """`config/retrieval.yaml` ve ortam değişkenlerinden `RetrievalConfig` yükler."""
    path = Path(config_path) if config_path is not None else DEFAULT_RETRIEVAL_CONFIG_PATH
    raw: dict[str, Any] = {}
    if path.exists():
        content = path.read_text(encoding="utf-8")
        try:
            import yaml

            loaded = yaml.safe_load(content)
            if isinstance(loaded, dict):
                raw = dict(loaded)
        except ImportError:
            raw = _parse_simple_yaml(content)

    env_backend = os.getenv("SQLDENE_RETRIEVAL_BACKEND", "").strip().lower()
    if env_backend in {"auto", "pgvector", "memory"}:
        raw["backend"] = env_backend
    env_k = os.getenv("SQLDENE_RRF_K", "").strip()
    if env_k.isdigit():
        raw["rrf_k"] = int(env_k)
    env_graph = os.getenv("SQLDENE_GRAPH_RAG_DEFAULT", "").strip().lower()
    if env_graph in {"1", "true", "yes", "on"}:
        raw["graph_enabled_default"] = True
    elif env_graph in {"0", "false", "no", "off"}:
        raw["graph_enabled_default"] = False

    return RetrievalConfig.model_validate(raw)
