"""TRSQL Studio · SqlDeneLLM v3 için 16 sayfanın canlı ekran görüntülerinden akıcı demo GIF üretir."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent.parent
IMG_DIR = ROOT / "docs" / "tanitim" / "ekran_goruntuleri"
OUT_GIF = ROOT / "docs" / "tanitim" / "trsql_demo.gif"

TARGET_W, TARGET_H = 960, 648  # 960x600 ekran görüntüsü + 48px başlık bandı
BAR_H = 48

PAGES = [
    ("01", "01 · Genel Bakış", "Hızlı Türkçe Soru → SQL, Canlı RAG Telemetrisi & Mimari Özeti", 1600),
    ("02", "02 · Veri Kaynakları", "CSV, Excel, JSON veya Klasörden Atomik PostgreSQL Yükleme", 1200),
    ("03", "03 · Dosya Keşfi", "Satır/Sütun Envanteri, Kodlama & Ayraç Algılama", 1000),
    ("04", "04 · Veri Önizleme", "Ham Tablolar, Boş Değer Oranı & Sütun İstatistikleri", 1000),
    ("05", "05 · Veri Temizleme", "Boşluk Kırpma & Yinelenen Sütunları Tekilleştirme", 1000),
    ("06", "06 · Şema Eşleme", "Beyaz Listeli PostgreSQL Tipi & Tekil/Bileşik PK Seçimi", 1200),
    ("07", "07 · Tablo İlişkileri", "Ok Etiketli (N:1, BİLEŞİK) Dinamik SVG ER Diyagramı", 1800),
    ("08", "08 · PostgreSQL Veri Merkezi", "Canlı Şema Tarayıcı, PK/FK Referans Bütünlüğü Kontrolü", 1200),
    ("09", "09 · Knowledge Dataset Factory", "Otomatik Profil, Eşanlamlılar, KPI, Kural & Few-Shot Üretimi", 1400),
    ("10", "10 · RAG Bilgi Merkezi", "BM25 + multilingual-e5-small + RRF & Bilgi Grafı (PPR)", 1600),
    ("11", "11 · MeMo ve Context Builder 2.0", "Deneysel LoRA Bellek & CB01–CB12 Bütçe/Çelişki Kapısı", 1200),
    ("12", "12 · Türkçe Sorgu Laboratuvarı", "Netleştirme Kartı, 3 Turlu Takip, E0/E1/E2 & İnsan Onayı", 2000),
    ("13", "13 · Sorgu Akışı (L0–L9)", "24 Durumlu Türkçe Durum Makinesi & Yürütme Kanıtları", 1200),
    ("14", "14 · Analiz ve Raporlar", "Decimal Destekli Plotly Grafikleri, Türkçe Yorum & PDF", 1800),
    ("15", "15 · Benchmark ve 100 Sorgu Test Lab", "40 Altın SQL + Oracle, 100 Senaryo & Sızıntı Analizi", 1400),
    ("16", "16 · Sistem Durumu", "PostgreSQL 16, Yerel Ollama, E5 & MeMo Sağlık Kontrolü", 1200),
]


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _make_cover(font_lg, font_md, font_sm) -> Image.Image:
    canvas = Image.new("RGB", (TARGET_W, TARGET_H), (11, 19, 36))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, TARGET_W, 6], fill=(59, 130, 246))
    draw.text((64, 150), "TRSQL Studio · SqlDeneLLM v3", font=font_lg, fill=(248, 250, 252))
    draw.text((64, 215), "100% Yerel Türkçe Text-to-SQL, Graph RAG ve 16 Sayfalık Arayüz Turu", font=font_md, fill=(147, 197, 253))
    chips = [
        "PostgreSQL 16",
        "Ollama · Qwen3.5-4B",
        "multilingual-e5-small + Graph RAG",
        "Context Builder 2.0",
        "SQLGlot Güvenlik",
    ]
    x = 64
    for ch in chips:
        tw = draw.textlength(ch, font=font_sm)
        bw = int(tw + 26)
        draw.rounded_rectangle([x, 285, x + bw, 319], radius=10, fill=(21, 35, 62), outline=(59, 130, 246), width=1)
        draw.text((x + 13, 294), ch, font=font_sm, fill=(226, 232, 240))
        x += bw + 10
    draw.text((64, 380), "16 canlı sayfa · Dinamik ER diyagramı · Dinamik netleştirme · E0/E1/E2 karşılaştırma", font=font_sm, fill=(166, 183, 212))
    return canvas


def build_gif(out_path: Path = OUT_GIF) -> Path:
    font_lg = _load_font(38, bold=True)
    font_title = _load_font(16, bold=True)
    font_md = _load_font(20, bold=False)
    font_sm = _load_font(14, bold=False)

    frames: list[Image.Image] = []
    durations: list[int] = []

    cover = _make_cover(font_lg, font_md, font_sm)
    frames.append(cover.quantize(colors=128, method=Image.Quantize.MEDIANCUT))
    durations.append(2000)

    total = len(PAGES)
    for idx, (num, title, desc, dur) in enumerate(PAGES, start=1):
        img_path = IMG_DIR / f"{num}.png"
        if not img_path.exists():
            continue
        shot = Image.open(img_path).convert("RGB").resize((TARGET_W, TARGET_H - BAR_H), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (TARGET_W, TARGET_H), (248, 250, 252))
        draw = ImageDraw.Draw(canvas)

        # Üst kurumsal başlık şeridi
        draw.rectangle([0, 0, TARGET_W, BAR_H], fill=(15, 23, 42))
        draw.text((16, 13), title, font=font_title, fill=(248, 250, 252))
        title_w = draw.textlength(title, font=font_title)
        draw.text((28 + title_w, 15), f"—  {desc}", font=font_sm, fill=(147, 197, 253))

        step_txt = f"{idx}/{total}"
        step_w = draw.textlength(step_txt, font=font_sm)
        draw.text((TARGET_W - step_w - 16, 15), step_txt, font=font_sm, fill=(148, 163, 184))

        # İlerleme çubuğu
        prog_w = int((idx / total) * TARGET_W)
        draw.rectangle([0, BAR_H - 3, TARGET_W, BAR_H], fill=(30, 41, 59))
        draw.rectangle([0, BAR_H - 3, prog_w, BAR_H], fill=(59, 130, 246))

        canvas.paste(shot, (0, BAR_H))
        frames.append(canvas.quantize(colors=128, method=Image.Quantize.MEDIANCUT))
        durations.append(dur)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    return out_path


if __name__ == "__main__":
    p = build_gif()
    size_kb = p.stat().st_size / 1024
    with Image.open(p) as im:
        print(f"gif_ok: {p} | frames={getattr(im, 'n_frames', 1)} | size={im.size} | {size_kb:.1f} KB")
