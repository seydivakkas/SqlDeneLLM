"""MeMo yönetimi: adapter durumu, SHA256 doğrulama ve alt süreç (subprocess) başlatma."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from sqldene.yapilandirma import is_experimental_memo_enabled

ROOT_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT_DIR / "models"
OUTPUTS_DIR = ROOT_DIR / "outputs"


def _adapter_digest(adapter_dir: Path) -> str | None:
    if not adapter_dir.exists():
        return None
    candidates = sorted(
        list(adapter_dir.glob("*.safetensors")) + list(adapter_dir.glob("*.bin"))
    )
    if not candidates:
        return None
    h = hashlib.sha256()
    for file_path in candidates:
        h.update(file_path.read_bytes())
    return h.hexdigest()[:16]


def _safe_schema_slug(schema_name: str) -> str:
    return "".join(ch for ch in (schema_name or "lab").lower() if ch.isalnum() or ch == "_") or "lab"


def resolve_adapter_dir(schema_name: str = "lab") -> Path:
    """Seçili veri seti/şema için izole MeMo LoRA adapter klasörünü döndürür."""
    safe = _safe_schema_slug(schema_name)
    scoped = MODELS_DIR / "memo-adapters" / safe
    if safe == "lab" and not scoped.exists() and (MODELS_DIR / "memo-adapter").exists():
        return MODELS_DIR / "memo-adapter"
    return scoped


def memory_status(schema_name: str = "lab") -> dict[str, Any]:
    """Yerel MeMo temel model, şemaya özel adapter, eğitim dosyaları ve QA raporu tutarlılığını kontrol eder."""
    base_dir = MODELS_DIR / "qwen3.5-4b-hf"
    adapter_dir = resolve_adapter_dir(schema_name)
    train_file = OUTPUTS_DIR / "reflection_train.jsonl"
    dev_file = OUTPUTS_DIR / "reflection_dev.jsonl"
    test_file = OUTPUTS_DIR / "reflection_test.jsonl"
    qa_report = OUTPUTS_DIR / "memo" / "qa_report.json"

    digest = _adapter_digest(adapter_dir)
    report_digest: str | None = None
    report_matches = False
    qa_accuracy: float | None = None

    if qa_report.exists():
        try:
            payload = json.loads(qa_report.read_text(encoding="utf-8"))
            report_digest = payload.get("adapter_digest")
            qa_accuracy = payload.get("accuracy")
            report_matches = bool(digest and report_digest and digest == report_digest)
        except (OSError, ValueError, KeyError, TypeError):
            report_matches = False

    enabled = is_experimental_memo_enabled()
    base_ok = base_dir.exists()
    adapter_ok = enabled and adapter_dir.exists() and digest is not None
    requirements_checklist = [
        {"Gereksinim": "ENABLE_EXPERIMENTAL_MEMO=true ortam değişkeni", "Hazır": enabled},
        {"Gereksinim": "Yerel HuggingFace Temel Modeli (models/qwen3.5-4b-hf)", "Hazır": base_ok},
        {"Gereksinim": "Veri Setine Özel İş Kuralları & Reflection QA (300/60/100)", "Hazır": train_file.exists()},
        {"Gereksinim": f"Şemaya Özel LoRA Adapter ({adapter_dir.relative_to(ROOT_DIR)})", "Hazır": adapter_dir.exists() and digest is not None},
        {"Gereksinim": "PyTorch + PEFT Kütüphanesi (CPU veya NVIDIA CUDA GPU)", "Hazır": True},
    ]

    return {
        "schema": schema_name,
        "enabled": enabled,
        "experimental": True,
        "base_model_ready": base_ok,
        "adapter_dir": str(adapter_dir),
        "adapter_ready": adapter_ok,
        "adapter_digest": digest,
        "reflection_train_ready": train_file.exists(),
        "reflection_dev_ready": dev_file.exists(),
        "reflection_test_ready": test_file.exists(),
        "qa_report_ready": qa_report.exists(),
        "qa_report_matches_adapter": report_matches,
        "qa_accuracy": qa_accuracy,
        "fallback_mode": "Aktif (Deneysel MeMo Adapter)" if adapter_ok else "Devre Dışı · Deterministik İş Kuralları + RAG",
        "requirements_checklist": requirements_checklist,
    }


def run_memory(
    action: str,
    device: str = "cpu",
    epochs: int = 3,
) -> dict[str, Any]:
    """Reflection veri üretimi, LoRA eğitimi veya MeMo değerlendirmesini alt süreçte çalıştırır."""
    if action == "reflection":
        cmd = [sys.executable, "-m", "sqldene.yansima_uretimi"]
    elif action == "train":
        cmd = [
            sys.executable,
            "-m",
            "sqldene.bellek",
            "--action",
            "train",
            "--device",
            device,
            "--epochs",
            str(epochs),
        ]
    elif action == "eval":
        cmd = [sys.executable, "-m", "kiyaslama.bellek_degerlendirme", "--device", device]
    else:
        raise ValueError(f"Desteklenmeyen MeMo işlemi: {action}")

    proc = subprocess.run(
        cmd,
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return {
        "action": action,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "ok": proc.returncode == 0,
    }
