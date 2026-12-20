"""Mimari koruma (Architecture Guard) ve tek orkestrasyon kontratı testleri."""

from __future__ import annotations

import ast
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from sqldene import calisma_zamani as runtime
from sqldene import durum_makinesi as dm
from sqldene import rag_motoru as rag
from sqldene import sorgu_orkestratoru as ork


def _scan_arayuz_forbidden_calls(arayuz_dir: Path) -> list[str]:
    """AST taramasıyla `arayuz/` içindeki doğrudan yürütme/üretim bypass çağrılarını bulur."""
    violations: list[str] = []
    forbidden_attr_pairs = {
        ("runtime", "execute"),
        ("runtime", "generate_checked"),
        ("runtime", "explain_cost_check"),
        ("runtime", "execute_sqlite_ro"),
        ("runtime", "execute_demo_sqlite"),
        ("executor", "execute"),
        ("executor", "explain_cost_check"),
        ("repair", "generate_checked"),
    }
    forbidden_cursor_names = {"cur", "cursor"}

    for py_file in sorted(arayuz_dir.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                owner, attr = func.value.id, func.attr
                if (owner, attr) in forbidden_attr_pairs:
                    violations.append(f"{py_file.name}:{node.lineno} -> {owner}.{attr}()")
                elif attr == "execute" and owner.lower() in forbidden_cursor_names:
                    violations.append(f"{py_file.name}:{node.lineno} -> {owner}.execute()")
    return violations


def test_arayuz_runtime_bypass_yok() -> None:
    """`arayuz/` ve `ui/` altındaki hiçbir dosyada doğrudan yürütme/üretim bypass çağrısı olmamalıdır."""
    root = Path(__file__).resolve().parent.parent
    violations = _scan_arayuz_forbidden_calls(root / "arayuz") + _scan_arayuz_forbidden_calls(root / "ui")
    assert violations == [], f"Mimari kontrat ihlali tespit edildi: {violations}"


def test_sorgu_yurut_degistirilmis_sql_ve_gecersiz_parmak_izi_reddi(tmp_path: Path) -> None:
    """Değiştirilmiş SQL, yanlış veya süresi dolmuş onay_parmak_izi ile sorgu_yurut reddedilmelidir."""
    cat = rag.catalog()
    with patch.object(runtime, "ask_model", return_value="SELECT COUNT(*) FROM lab.customers;"):
        haz = ork.sorgu_hazirla(
            "Müşteri sayısını göster.",
            catalog_data=cat,
            onay_gerekli=True,
        )
    assert haz["durum"] == dm.SorguDurumu.ONAY_BEKLENIYOR.value
    assert isinstance(haz["validated_sql"], runtime.ValidatedSQL)
    assert haz["onay_parmak_izi"]

    # 1. Yanlış parmak izi reddedilmeli
    bad_fp = ork.sorgu_yurut(
        haz,
        onaylandi=True,
        onay_parmak_izi="deadbeefdeadbeef",
        catalog_data=cat,
        gecmis_dosyasi=tmp_path / "g1.jsonl",
    )
    assert bad_fp["durum"] == dm.SorguDurumu.DOGRULAMA_BASARISIZ.value
    assert bad_fp["onay_durumu"] == "reddedildi"
    assert bad_fp["yurutme_sonucu"] is None

    # 2. Onaylandıktan sonra SQL değiştirilip eski parmak izi gönderilirse reddedilmeli
    tampered = ork.sorgu_yurut(
        haz,
        onaylandi=True,
        duzenlenmis_sql="SELECT COUNT(*) FROM lab.orders;",
        onay_parmak_izi=haz["onay_parmak_izi"],
        catalog_data=cat,
        gecmis_dosyasi=tmp_path / "g2.jsonl",
    )
    assert tampered["durum"] == dm.SorguDurumu.DOGRULAMA_BASARISIZ.value
    assert tampered["onay_durumu"] == "reddedildi"
    assert tampered["yurutme_sonucu"] is None

    # 3. Token süresi dolduysa yürütme reddedilmeli
    expired_haz = {**haz, "onay_son_gecerlilik_ts": time.time() - 5.0}
    expired = ork.sorgu_yurut(
        expired_haz,
        onaylandi=True,
        onay_parmak_izi=haz["onay_parmak_izi"],
        catalog_data=cat,
        gecmis_dosyasi=tmp_path / "g3.jsonl",
    )
    assert expired["durum"] == dm.SorguDurumu.DOGRULAMA_BASARISIZ.value
    assert "süresi doldu" in expired["hata"].lower()
    assert expired["yurutme_sonucu"] is None


def test_durum_makinesi_gecersiz_atlama_engeli() -> None:
    """Durum makinesi geçersiz geçişleri GecersizDurumGecisiHatasi ile reddetmelidir."""
    iz = dm.SorguDurumIzleyici("SRG-TEST", dm.SorguDurumu.SORU_ALINDI)
    with pytest.raises(dm.GecersizDurumGecisiHatasi):
        iz.gecis_yap(dm.SorguDurumu.CEVAPLANDI, gercek_yurutme=True)
