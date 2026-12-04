"""TRSQL Studio · SqlDeneLLM v3 kurumsal tanıtım ve 16 sayfalık ekran görüntülü .docx üreticisi."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent.parent
IMG_DIR = ROOT / "docs" / "tanitim" / "ekran_goruntuleri"
OUT_DOCX = ROOT / "docs" / "tanitim" / "TRSQL_Studio_Proje_Tanitim_ve_Arayuz_Kilavuzu.docx"

NAVY = RGBColor(18, 36, 61)
BLUE = RGBColor(29, 78, 216)
SLATE = RGBColor(71, 85, 105)
DARK = RGBColor(15, 23, 42)


def _shade_cell(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _add_page_number(run) -> None:
    fld_begin = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instr = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fld_sep = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fld_end = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def _styled_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"
    hdr_cells = tbl.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = ""
        p = hdr_cells[i].paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)
        _shade_cell(hdr_cells[i], "12243D")

    for r_idx, row in enumerate(rows):
        cells = tbl.rows[r_idx + 1].cells
        bg = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row):
            cells[c_idx].text = ""
            p = cells[c_idx].paragraphs[0]
            run = p.add_run(val)
            run.font.size = Pt(9)
            run.font.color.rgb = DARK
            _shade_cell(cells[c_idx], bg)
    doc.add_paragraph()


def _add_heading(doc: Document, text: str, level: int = 1) -> None:
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = NAVY if level == 1 else BLUE


def build_docx(out_path: Path = OUT_DOCX) -> Path:
    doc = Document()

    # Sayfa kenar boşlukları ve temel yazı tipi
    for sec in doc.sections:
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.8)
        sec.left_margin = Inches(0.85)
        sec.right_margin = Inches(0.85)
        sec.different_first_page_header_footer = True

        hdr_p = sec.header.paragraphs[0]
        hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hdr_p.add_run("TRSQL Studio · SqlDeneLLM v3 — Proje Tanıtımı ve Arayüz Kılavuzu")
        hr.font.size = Pt(8.5)
        hr.font.color.rgb = SLATE

        ftr_p = sec.footer.paragraphs[0]
        ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fr1 = ftr_p.add_run("ÖZEL LİSANS — TÜM HAKLAR SAKLIDIR (@seydivakkas)  |  Sayfa ")
        fr1.font.size = Pt(8.5)
        fr1.font.color.rgb = SLATE
        fr_num = ftr_p.add_run()
        fr_num.font.size = Pt(8.5)
        fr_num.font.color.rgb = SLATE
        _add_page_number(fr_num)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = DARK

    # KAPAK SAYFASI
    doc.add_paragraph("\n\n")
    p_kicker = doc.add_paragraph()
    p_kicker.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rk = p_kicker.add_run("TAMAMEN YEREL KURUMSAL TÜRKÇE TEXT-TO-SQL PLATFORMU")
    rk.bold = True
    rk.font.size = Pt(11)
    rk.font.color.rgb = BLUE

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = p_title.add_run("TRSQL Studio\nSqlDeneLLM v3")
    rt.bold = True
    rt.font.size = Pt(28)
    rt.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rs = p_sub.add_run("Proje Mimarisi, Güvenlik Katmanları, Graph RAG ve\n16 Sayfalık Arayüz Tanıtım Kılavuzu")
    rs.font.size = Pt(13)
    rs.font.color.rgb = SLATE

    doc.add_paragraph("\n")
    _styled_table(
        doc,
        ["Özellik", "Değer"],
        [
            ["Sürüm / Dal", "v3 (fix/master-poc-stabilization · FAZ 00–17 Stabilize)"],
            ["Çalışma Modeli", "%100 Yerel — API Anahtarı veya Bulut LLM Kullanılmaz"],
            ["LLM & Embedding", "Yerel Ollama (Qwen3.5-4B) + Yerel multilingual-e5-small"],
            ["Veritabanı", "PostgreSQL 16 (Salt okunur sorgu yürütme, çoklu şema)"],
            ["Arayüz", "16 Sayfalık Birleşik Streamlit TRSQL Studio"],
            ["Telif Hakkı / Lisans", "ÖZEL LİSANS — TÜM HAKLAR SAKLIDIR (2026 · @seydivakkas)"],
        ],
    )
    doc.add_page_break()

    # BÖLÜM 1
    _add_heading(doc, "1. Proje Özeti ve Sabit (FROZEN) Mimari Sözleşmesi", level=1)
    doc.add_paragraph(
        "TRSQL Studio (SqlDeneLLM v3), kurumsal veritabanlarını teknik SQL bilgisi gerektirmeden "
        "Türkçe doğal dil sorularıyla sorgulamak, sonuçları dinamik grafiklerle görselleştirmek ve "
        "tüm süreci kurum içi donanımda (veri sızıntısı olmadan) çalıştırmak için geliştirilmiş bir platformdur."
    )
    _styled_table(
        doc,
        ["Bileşen", "Mimari Karar", "Teknik Sorumluluk"],
        [
            ["Üretken Model (LLM)", "Qwen3.5-4B (Ollama, localhost:11434)", "temperature=0, Direct/Thinking yönlendirme ve <=2 adımlı SQL onarımı."],
            ["Veritabanı", "PostgreSQL 16 (Docker sqldene_postgres)", "Salt okunur (read_only=True), 5 sn timeout, 1.000 satır sınırı."],
            ["RAG-01 · Şema Eşleme", "bilgi_tabani.py + zaman_cozumleyici.py", "Türkçe ek kırpma (stem_tr), eşanlamlılar ve göreli tarih çözümleme."],
            ["RAG-02 · Hibrit Arama", "BM25 + multilingual-e5-small + RRF", "Sütun, iş kuralı, KPI ve örnekleri RRF füzyonu ile sıralama."],
            ["RAG-03 · FK Grafı", "iliski_grafi.py (BFS/Steiner)", "Tekil ve bileşik (composite) FK'lar için en kısa JOIN planı."],
            ["RAG-04 · Few-Shot", "profiller.py + geri_bildirim.py", "ONERILDI → AKTIF yaşam döngülü örnek havuzu (sızıntı korumalı)."],
            ["Bilgi Grafı (Graph RAG)", "sqldene/bilgi_grafi.py (Saf Python PPR)", "Sıfır dış servis (<5 ms) çok-tipli graf yayılımı ile bağlı kural/KPI yakalama."],
            ["Context Builder 2.0", "sqldene/baglam_olusturucu/ (CB01–CB12)", "4096 token bütçesinde budama, CB11 çelişki kapısı, injection temizliği."],
            ["Deneysel MeMo", "sqldene/bellek.py (LoRA Bellek)", "E2 modunda kurumsal bellek; adapter yoksa E2_MODUNDAN_E1_MODUNA_GECILDI."],
        ],
    )

    # BÖLÜM 2
    _add_heading(doc, "2. Uçtan Uca Sorgu Yaşam Döngüsü, RAG ve Güvenlik Kalkanı", level=1)
    bullets = [
        ("Merkezi Orkestrasyon & 24 Durumlu Türkçe Durum Makinesi: ",
         "Her sorgu sorgu_orkestratoru.py üzerinden benzersiz sorgu_id, baglanti_kimligi ve sema_surumu ile izlenir. "
         "SQLite demo yedeği hiçbir zaman canlı CEVAPLANDI durumuna geçemez; DEMO_REFERANSI olarak ayrılır."),
        ("Dinamik Belirsizlik ve Netleştirme Kapısı: ",
         "\"En iyi müşteriler kimler?\" veya \"Performans nasıl?\" gibi ölçüt içermeyen sorular SQL üretimi başlamadan "
         "NEEDS_CLARIFICATION ile durdurulur; aktif veri setinin gerçek KPI ve sayısal sütunlarından tek-tık seçenekler sunulur."),
        ("Çok Katmanlı SQL Güvenliği: ",
         "SQLGlot AST doğrulayıcı çoklu ifadeleri, CTE içi yazma/silme işlemlerini, pg_*/dblink sistem fonksiyonlarını ve "
         "hassas sütunlara (tckn, iban, parola vb.) yönelik SELECT * / SELECT alias.* erişimlerini engeller."),
        ("Fail-Closed EXPLAIN & Onay Parmak İzi: ",
         "EXPLAIN maliyet kontrolü bağlantı/plan hatasında fail-closed (SORGU_PLANI_BASARISIZ) davranır. "
         "SQL, bağlantı veya şema değiştiğinde önceki insan onayı geçersiz olur."),
        ("Güvenli Veri Yükleme (SAVEPOINT): ",
         "CSV/TSV/Excel/JSON dosyalarında yinelenen sütun adları (_2, _3) tekilleştirilir; her FK kısıtı "
         "PostgreSQL SAVEPOINT içinde uygulanır ve hatalı FK'lar failed_fks listesinde raporlanır."),
    ]
    for title_b, body_b in bullets:
        p = doc.add_paragraph(style="List Bullet")
        rb = p.add_run(title_b)
        rb.bold = True
        p.add_run(body_b)

    doc.add_page_break()

    # BÖLÜM 3 — 16 SAYFA REHBERİ (EKRAN GÖRÜNTÜLÜ)
    _add_heading(doc, "3. 16 Sayfalık TRSQL Studio Arayüz Rehberi (Ekran Görüntülü)", level=1)
    doc.add_paragraph(
        "Aşağıda uygulamanın çalışan canlı arayüzünden alınan ekran görüntüleriyle birlikte "
        "16 sayfanın her birinin amacı, teknik işlevleri ve arka uç entegrasyonları yer almaktadır."
    )

    pages_meta = [
        ("01", "Genel Bakış", "Genel",
         "Kullanıcının açılışta hızlı Türkçe soru sorup RAG telemetrisini canlı görebildiği, veri hazırlama ilerlemesini ve mimari özetini takip ettiği ana merkez.",
         "Hızlı soru → SQL yönlendirmesi, canlı RAG-01..04 telemetrisi, 6 adımlı hazırlık ilerleme çubuğu ve 16 sayfa sunum/DOCX indirme rehberi.",
         "sqldene/rag_motoru.py, sqldene/veri_setleri.py, arayuz/sayfalar.py"),
        ("02", "Veri Kaynakları (F01)", "Veri Hazırlama (L0–L1)",
         "CSV, TSV, çok sekmeli Excel (.xlsx), JSON dosyaları veya yerel veri klasörlerinden yeni PostgreSQL şemaları oluşturma ekranı.",
         "Türkçe kodlama (UTF-8/cp1254) ve ayraç (;) algılama, atomik yükleme modları (yenile / yeni / ekle) ve otomatik veri seti kaydı.",
         "sqldene/veri_yukleme/yukleyici.py"),
        ("03", "Dosya Keşfi", "Veri Hazırlama (L0–L1)",
         "Yüklenen dosyaların satır/sütun sayılarını, sütun adlarını ve örnek şirket veri setini inceleme adımı.",
         "Dosya bazlı yapısal keşif, örnek klasörle hızlı başlangıç ve şema öncesi ham envanter çıkarma.",
         "sqldene/veri_yukleme/kesif.py"),
        ("04", "Veri Önizleme", "Veri Hazırlama (L0–L1)",
         "İçe aktarılacak tabloların ilk satırlarını, boş değer oranlarını ve temel sütun dağılımlarını inceleme sayfası.",
         "Tablo seçimi, veri kalitesi ön kontrolü ve boşluk/eksik veri tespiti.",
         "sqldene/veri_yukleme/profilleyici.py"),
        ("05", "Veri Temizleme", "Veri Hazırlama (L0–L1)",
         "Metin sütunlarındaki baştaki/sondaki boşlukları temizleme, yinelenen sütun adlarını (_2, _3) tekilleştirme ve güvenli PostgreSQL tanımlayıcılarına dönüştürme.",
         "Türkçe karakter normalizasyonu, yinelenen sütun adlarının veri kaybı olmadan tekilleştirilmesi.",
         "sqldene/veri_yukleme/temizleyici.py, yukleyici.py"),
        ("06", "Şema Eşleme", "Veri Hazırlama (L0–L1)",
         "Her tablonun sütun veri tiplerini (ALLOWED_PG_TYPES beyaz listesi) ve tekil/bileşik Birincil Anahtar (PK) seçimini düzenleme ekranı.",
         "Otomatik PK ve tip çıkarımı üzerinde tam kullanıcı kontrolü; yalnızca güvenli PostgreSQL tiplerine izin verilir.",
         "sqldene/veri_yukleme/esleyici.py, yukleyici.py"),
        ("07", "Tablo İlişkileri", "Veri Hazırlama (L0–L1)",
         "Tablolar arası Yabancı Anahtar (FK) ilişkilerini otomatik tespit etme, manuel tekil/bileşik FK ekleme ve dinamik ER diyagramını inceleme sayfası.",
         "Ok üstü etiketli (N:1, BİLEŞİK), veri tipli (INT, NUM, TXT, DATE) ve çakışmasız kanallı dinamik SVG ER diyagramı.",
         "sqldene/veri_yukleme/yukleyici.py, arayuz/tema.py (fk_graph_svg)"),
        ("08", "PostgreSQL Veri Merkezi", "Veri Zekâsı (L1–L5)",
         "Canlı PostgreSQL şemalarını tarama, PK benzersizliği ve FK referans bütünlüğünü doğrulama ve veri seti yaşam döngüsünü yönetme ekranı.",
         "check_schema_integrity ile canlı bütünlük raporu, şema silme/yenileme ve aktif şema değiştirme.",
         "sqldene/veri_yukleme/yukleyici.py, sqldene/veri_setleri.py"),
        ("09", "Knowledge Dataset Factory", "Veri Zekâsı (L1–L5)",
         "Her yeni yüklenen veri seti için otomatik olarak alan profili, Türkçe eşanlamlı kavramlar, onaylı KPI'lar, iş kuralları ve sentetik few-shot havuzu üreten fabrika.",
         "Sıfır manuel ayar ile yeni veri setini RAG ve Bilgi Grafı'na hazır hâle getirir; profil CRUD işlemlerini sunar.",
         "sqldene/veri_yukleme/bilgi_fabrikasi.py, sqldene/profiller.py"),
        ("10", "RAG Bilgi Merkezi", "Veri Zekâsı (L1–L5)",
         "RAG-01 eşanlamlılarını düzenleme, BM25+E5+RRF skorlarını ve yeni eklenen Bilgi Grafı (Graph RAG PPR) alt-grafını canlı test etme merkezi.",
         "Kavram eşleme ekleme/silme, örnek soru üzerinde Prompt, Tablolar & JOIN, Bilgi Grafı, İş Kuralları ve CB01–CB12 izini inceleme.",
         "sqldene/rag_motoru.py, sqldene/bilgi_grafi.py, sqldene/bilgi_tabani.py"),
        ("11", "MeMo ve Context Builder 2.0", "Veri Zekâsı (L1–L5)",
         "Deneysel MeMo LoRA bellek katmanının hazır olma durumunu ve Context Builder 2.0 (CB01–CB12) token bütçesi ile çelişki kontrolünü gösteren sayfa.",
         "Adapter yoksa E2_MODUNDAN_E1_MODUNA_GECILDI uyarısını şeffaf biçimde gösterir; token dağılımını ve budama adımlarını sunar.",
         "sqldene/bellek.py, sqldene/baglam_olusturucu/"),
        ("12", "Türkçe Sorgu Laboratuvarı", "Sorgu ve Analiz (L6–L9)",
         "Ana Text-to-SQL çalışma alanı: belirsiz sorularda netleştirme kartı, 3 turlu takip sorusu, E0 vs E1 vs E2 yan yana karşılaştırma, SQL önizleme ve onaylı çalıştırma.",
         "Kullanıcı sorusu güvenlik/belirsizlik kapısından geçer, SQLGlot + iş kuralı + EXPLAIN kontrolü sonrası insan onayıyla PostgreSQL'de yürütülür.",
         "sqldene/sorgu_orkestratoru.py, sqldene/calisma_zamani.py, sqldene/kural_denetcisi.py"),
        ("13", "Sorgu Akışı (L0–L9)", "Sorgu ve Analiz (L6–L9)",
         "Çalıştırılan son sorgunun L0–L9 katmanlarından geçişini, Türkçe durum makinesi adımlarını ve sürelerini denetleme sayfası.",
         "Her durum geçişinin zaman damgası, nedeni ve doğrulama kanıtları şeffaf biçimde listelenir.",
         "sqldene/durum_makinesi.py, sqldene/sorgu_gecmisi.py"),
        ("14", "Analiz ve Raporlar", "Sorgu ve Analiz (L6–L9)",
         "Sorgu sonuçlarını PostgreSQL Decimal desteğiyle dinamik Plotly grafiklerine (Çubuk, Çizgi, Pasta, Dağılım, Tablo) dönüştürme, Türkçe özetleme ve PDF/CSV/SQL indirme sayfası.",
         "ID sütunlarını KPI toplamlarına katmaz; Türkçe sayı biçimleme, satır kırpma uyarıları ve XML kaçışlı PDF raporu üretir.",
         "sqldene/sonuc_zekasi.py"),
        ("15", "Benchmark ve 100 Sorgu Test Lab", "Geliştirici (L8–L9)",
         "40 Altın SQL + Python Oracle, 100 senaryo (Q001–Q100), 12 dayanıklılık varyantı ve E0/E1/E2 ablasyonlarını çalıştırma ve sızıntı raporlama laboratuvarı.",
         "Temiz (%) vs çakışan senaryo ayrımı ve hata kategorisi (tani.py) dökümü sunar.",
         "kiyaslama/calistir.py, senaryolar_40.py, senaryolar_100.py, sqldene/sizinti_analizi.py"),
        ("16", "Sistem Durumu", "Geliştirici (L8–L9)",
         "PostgreSQL 16, yerel Ollama servisi ve modelleri, yerel E5 embedding modeli ve deneysel MeMo adapter sağlık kontrollerini gösteren tanı sayfası.",
         "Canlı servis erişilebilirliği, aktif şema/bağlantı kimliği ve oturum izolasyonu durumu tek bakışta izlenir.",
         "sqldene/calisma_zamani.py, sqldene/bellek.py"),
    ]

    for num, title, layer, purpose, features, modules in pages_meta:
        _add_heading(doc, f"3.{int(num)} {num} · {title}", level=2)
        p_meta = doc.add_paragraph()
        rm1 = p_meta.add_run("Katman: ")
        rm1.bold = True
        p_meta.add_run(f"{layer}   |   ")
        rm2 = p_meta.add_run("İlgili Modüller: ")
        rm2.bold = True
        p_meta.add_run(modules)

        p_purp = doc.add_paragraph()
        rp = p_purp.add_run("Amaç ve Kapsam: ")
        rp.bold = True
        p_purp.add_run(purpose)

        p_feat = doc.add_paragraph()
        rf = p_feat.add_run("Öne Çıkan İşlevler: ")
        rf.bold = True
        p_feat.add_run(features)

        img_path = IMG_DIR / f"{num}.png"
        if img_path.exists():
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(str(img_path), width=Inches(6.2))
            p_cap = doc.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            rc = p_cap.add_run(f"Şekil {int(num)}: {num} · {title} canlı arayüz ekran görüntüsü")
            rc.italic = True
            rc.font.size = Pt(9)
            rc.font.color.rgb = SLATE
        doc.add_page_break()

    # BÖLÜM 4
    _add_heading(doc, "4. Bilimsel Benchmark, Gerçek Ölçümler ve PoC Kabul Durumu", level=1)
    _styled_table(
        doc,
        ["Ölçüm / Kapı", "Sonuç", "Açıklama"],
        [
            ["Birim & Regresyon Testleri (tests/)", "94 / 94 GEÇTİ", "FAZ 00–15 + Graph RAG tüm otomatik testler doğrulandı."],
            ["16 Sayfa Arayüz Kaydı (ui_tests/)", "1 / 1 GEÇTİ", "16 sayfalık kayıt ve canlı Streamlit sağlık kontrolü ok."],
            ["Veri Sızıntısı Analizi (40 Altın SQL)", "23 / 40 Temiz", "17 / 40 AST şablon çakışması (8 / 40 soru eşleşmesi) tespit edildi."],
            ["Canlı 40×3 LLM Benchmark", "OLCULMEDI", "Donanım kabul koşusu için GERCEK_KABUL_CALISTIRMA_REHBERI.md izlenir."],
            ["Nihai PoC Kabul Kararı", "KOSULLU_KABUL", "G0–G5 GEÇTİ, G6 KOŞULLU_GEÇTİ, G7 BEKLEMEDE."],
        ],
    )

    # BÖLÜM 5 — LİSANS
    _add_heading(doc, "5. Özel Lisans", level=1)
    p_lic = doc.add_paragraph(
        "ÖZEL LİSANS — TÜM HAKLAR SAKLIDIR\n"
        "Telif Hakkı (c) 2026 Seydi Eryılmaz (@seydivakkas)\n\n"
        "Bu yazılım ve ilgili tüm dosyalar (\"Yazılım\") yalnızca görüntüleme ve eğitim amaçlı olarak paylaşılmıştır.\n"
        "1. Kopyalanamaz, çoğaltılamaz, dağıtılamaz veya yeniden yayınlanamaz.\n"
        "2. Ticari veya ticari olmayan hiçbir projede kullanılamaz, değiştirilemez.\n"
        "3. Alt lisanslanamaz, satılamaz veya devredilemez.\n"
        "4. Tersine mühendislik yapılamaz.\n\n"
        "YAZARIN AÇIK YAZILI İZNİ OLMAKSIZIN HİÇBİR KULLANIM HAKKI TANINMAZ. İzin talepleri için: GitHub @seydivakkas"
    )
    for run in p_lic.runs:
        run.font.size = Pt(9.5)
        run.font.color.rgb = SLATE

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


if __name__ == "__main__":
    p = build_docx()
    check = Document(str(p))
    print(f"docx_ok: {p} | paragraphs={len(check.paragraphs)} | tables={len(check.tables)} | images={len(check.inline_shapes)}")
