"""MeMo esinli LoRA tabanlı kurumsal bellek katmanı (deneysel — Qwen3.5-4B uyarlaması)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from sqldene.yapilandirma import is_experimental_memo_enabled

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_BASE_MODEL_DIR = ROOT_DIR / "models" / "qwen3.5-4b-hf"
DEFAULT_ADAPTER_DIR = ROOT_DIR / "models" / "memo-adapter"
OUTPUTS_DIR = ROOT_DIR / "outputs"

_RECALL_CACHE: dict[tuple[str, str, str], tuple[Any, Any]] = {}


def clear_model_cache() -> None:
    """Bellekte tutulan MeMo model ve tokenizer önbelleğini temizler."""
    _RECALL_CACHE.clear()


def prompt(question: str) -> str:
    """Bellek modeline gönderilecek kurumsal bilgi hatırlama mesajını hazırlar."""
    return (
        "Kurumsal İş Kuralı Belleği\n"
        f"Soru: {question.strip()}\n"
        "Cevap:"
    )


def load_base(model_dir: str | Path | None = None, device: str = "cpu") -> tuple[Any, Any]:
    """Yerel Qwen3.5-4B HuggingFace temel modelini ve tokenizer'ı yükler (deneysel, feature flag korumalı)."""
    if not is_experimental_memo_enabled():
        raise RuntimeError(
            "MeMo devre dışı (ENABLE_EXPERIMENTAL_MEMO=false). "
            "Ağır transformers/torch yüklemesi engellendi."
        )
    target = Path(model_dir) if model_dir is not None else DEFAULT_BASE_MODEL_DIR
    if not target.exists():
        raise FileNotFoundError(
            f"Yerel temel model klasörü bulunamadı: {target}. "
            "Tamamen yerel çalışma kuralı gereği internetten otomatik indirme yapılmaz."
        )
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(target), local_files_only=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    dtype = torch.float16 if device == "cuda" and torch.cuda.is_available() else torch.float32
    model = AutoModelForCausalLM.from_pretrained(
        str(target),
        local_files_only=True,
        torch_dtype=dtype,
    )
    if device == "cuda" and torch.cuda.is_available():
        model = model.to("cuda")
    return model, tokenizer


def train(
    train_path: str | Path | None = None,
    base_model_dir: str | Path | None = None,
    adapter_dir: str | Path | None = None,
    device: str = "cpu",
    epochs: int = 3,
    learning_rate: float = 2e-4,
) -> dict[str, Any]:
    """Reflection QA verisi üzerinde PEFT LoRA eğitimi gerçekleştirir (ENABLE_EXPERIMENTAL_MEMO=true gerekir)."""
    if not is_experimental_memo_enabled():
        raise RuntimeError(
            "MeMo devre dışı (ENABLE_EXPERIMENTAL_MEMO=false). Eğitim başlatılmadı."
        )
    t_path = Path(train_path) if train_path is not None else OUTPUTS_DIR / "reflection_train.jsonl"
    if not t_path.exists():
        raise FileNotFoundError(f"Eğitim dosyası bulunamadı: {t_path}. Önce reflection.py çalıştırın.")

    records = [
        json.loads(line)
        for line in t_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    model, tokenizer = load_base(base_model_dir, device=device)

    import torch
    from peft import LoraConfig, TaskType, get_peft_model

    lora_cfg = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        target_modules=["q_proj", "v_proj"],
    )
    peft_model = get_peft_model(model, lora_cfg)
    peft_model.train()

    optimizer = torch.optim.AdamW(peft_model.parameters(), lr=learning_rate)
    target_device = next(peft_model.parameters()).device

    losses: list[float] = []
    for _epoch in range(max(1, epochs)):
        epoch_loss = 0.0
        for rec in records:
            full_text = f"{prompt(rec['question'])} {rec['answer']}{tokenizer.eos_token or ''}"
            enc = tokenizer(
                full_text,
                return_tensors="pt",
                truncation=True,
                max_length=256,
            ).to(target_device)
            outputs = peft_model(**enc, labels=enc["input_ids"])
            loss = outputs.loss
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            epoch_loss += float(loss.detach().cpu().item())
        losses.append(round(epoch_loss / max(1, len(records)), 4))

    out_dir = Path(adapter_dir) if adapter_dir is not None else DEFAULT_ADAPTER_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    peft_model.save_pretrained(str(out_dir))
    tokenizer.save_pretrained(str(out_dir))
    return {
        "status": "TRAINED",
        "adapter_dir": str(out_dir),
        "records": len(records),
        "epochs": epochs,
        "epoch_losses": losses,
    }


def recall_model(
    base_model_dir: str | Path | None = None,
    adapter_dir: str | Path | None = None,
    device: str = "cpu",
) -> tuple[Any, Any]:
    """Eğitilmiş MeMo LoRA adapter ile bellek modelini yükler ve bellekte (cache) tutar."""
    if not is_experimental_memo_enabled():
        raise RuntimeError("MeMo devre dışı (ENABLE_EXPERIMENTAL_MEMO=false).")
    b_dir = Path(base_model_dir) if base_model_dir is not None else DEFAULT_BASE_MODEL_DIR
    a_dir = Path(adapter_dir) if adapter_dir is not None else DEFAULT_ADAPTER_DIR
    cache_key = (str(b_dir.resolve()), str(a_dir.resolve()), device)
    if cache_key in _RECALL_CACHE:
        return _RECALL_CACHE[cache_key]

    if not a_dir.exists():
        raise FileNotFoundError(f"MeMo adapter klasörü bulunamadı: {a_dir}")
    from peft import PeftModel

    base_model, tokenizer = load_base(b_dir, device=device)
    model = PeftModel.from_pretrained(base_model, str(a_dir), local_files_only=True)
    model.eval()
    _RECALL_CACHE[cache_key] = (model, tokenizer)
    return model, tokenizer


def _resolve_adapter_dir(adapter_dir: str | Path | None, schema_name: str) -> Path:
    if adapter_dir is not None:
        return Path(adapter_dir)
    safe = "".join(ch for ch in (schema_name or "lab").lower() if ch.isalnum() or ch == "_") or "lab"
    scoped = ROOT_DIR / "models" / "memo-adapters" / safe
    return scoped if (scoped.exists() or safe != "lab") else DEFAULT_ADAPTER_DIR


def durum_ozeti(
    schema_name: str = "lab",
    base_model_dir: str | Path | None = None,
    adapter_dir: str | Path | None = None,
) -> dict[str, Any]:
    """MeMo esinli deneysel bellek katmanının feature flag, model ve adapter hazır olma durumunu raporlar."""
    enabled = is_experimental_memo_enabled()
    b_dir = Path(base_model_dir) if base_model_dir is not None else DEFAULT_BASE_MODEL_DIR
    a_dir = _resolve_adapter_dir(adapter_dir, schema_name)
    base_exists = b_dir.exists()
    adapter_exists = a_dir.exists()
    ready = enabled and base_exists and adapter_exists
    return {
        "experimental": True,
        "enabled": enabled,
        "architecture": "MeMo esinli LoRA tabanlı kurumsal bellek (deneysel / varsayılan kapalı)",
        "schema": schema_name or "lab",
        "base_model_dir": str(b_dir),
        "base_model_available": base_exists,
        "adapter_dir": str(a_dir),
        "adapter_available": adapter_exists,
        "ready": ready,
        "memo_status": "AKTIF" if ready else "MEMO_ERISILEMIYOR",
        "fallback_status": None if ready else "E2_MODUNDAN_E1_MODUNA_GECILDI",
        "reason": "" if ready else (
            "MeMo devre dışı (ENABLE_EXPERIMENTAL_MEMO=false)"
            if not enabled
            else "MeMo devre dışı / adapter bulunamadı"
        ),
    }


def recall(
    question: str,
    base_model_dir: str | Path | None = None,
    adapter_dir: str | Path | None = None,
    device: str = "cpu",
    max_new_tokens: int = 96,
    schema_name: str = "lab",
) -> dict[str, Any]:
    """Feature flag açık ve adapter mevcutsa MeMo yanıtı üretir; aksi hâlde ağır import yapmadan E1'e düşer."""
    enabled = is_experimental_memo_enabled()
    a_dir = _resolve_adapter_dir(adapter_dir, schema_name)
    b_dir = Path(base_model_dir) if base_model_dir is not None else DEFAULT_BASE_MODEL_DIR
    if not enabled or not a_dir.exists() or not b_dir.exists():
        reason = (
            "MeMo devre dışı (ENABLE_EXPERIMENTAL_MEMO=false) / adapter bulunamadı; E1 (RAG + deterministik kurallar) kullanılıyor."
            if not enabled
            else "MeMo devre dışı / adapter bulunamadı; E2 modundan E1 (RAG + deterministik kurallar) yoluna geçildi."
        )
        return {
            "available": False,
            "experimental": True,
            "enabled": enabled,
            "memo_status": "MEMO_ERISILEMIYOR",
            "fallback_mode": "E1",
            "fallback_status": "E2_MODUNDAN_E1_MODUNA_GECILDI",
            "answer": "",
            "reason": reason,
        }

    import torch

    model, tokenizer = recall_model(b_dir, a_dir, device=device)
    text_prompt = prompt(question)
    inputs = tokenizer(text_prompt, return_tensors="pt").to(next(model.parameters()).device)
    with torch.no_grad():
        generated = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.pad_token_id,
        )
    out_tokens = generated[0][inputs["input_ids"].shape[1] :]
    answer = tokenizer.decode(out_tokens, skip_special_tokens=True).strip()
    return {
        "available": True,
        "experimental": True,
        "memo_status": "AKTIF",
        "fallback_mode": None,
        "fallback_status": None,
        "answer": answer,
        "reason": "",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="MeMo LoRA Eğitim ve Hatırlama")
    parser.add_argument("--action", choices=["train", "recall"], default="train")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--question", type=str, default="Ciro hesaplama kuralı nedir?")
    args = parser.parse_args()

    if args.action == "train":
        res = train(device=args.device, epochs=args.epochs)
    else:
        res = recall(args.question, device=args.device)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
