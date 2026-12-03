"""Çekirdek modül testleri: Türkçe metin, ek çözümleme, BM25, FK grafı, RAG ve Context Builder 2.0."""

from sqldene import iliski_grafi as fk_graph, bilgi_tabani as knowledge, rag_motoru as rag


def test_turkish_normalization_and_stemming() -> None:
    assert knowledge.normalized("İstanbul'daki Hasılatımız!") == "istanbul daki hasilatimiz"
    assert knowledge.stem_tr("hasılatımız") == "hasilat"
    assert knowledge.stem_tr("müşterilerin") == "musteri"


def test_query_links_catches_inflected_terms() -> None:
    links = knowledge.query_links("Toplam hasılatımız ne kadar?")
    targets = [lnk["target"] for lnk in links]
    assert any("net_amount" in t for t in targets)


def test_fk_graph_shortest_path_and_plan() -> None:
    fks = knowledge.load_json("foreign_keys.json")
    paths = fk_graph.shortest_paths(fks, "customers", "products")
    assert len(paths) == 1
    assert len(paths[0]) == 3  # customers -> orders -> order_items -> products
    plan = fk_graph.connection_plan(["customers", "products"], fks)
    assert plan["connected"] is True
    assert set(plan["tables"]) == {"customers", "orders", "order_items", "products"}


def test_rag_retrieve_and_context_builder_2() -> None:
    hybrid = rag.Hybrid(force_demo=True)
    ctx = rag.retrieve("2026-04 döneminde ciroya göre ilk 3 müşteriyi göster.", hybrid=hybrid, mode="E1")
    assert ctx["rag_backend"] == "trigram_demo"
    assert "customers" in ctx["selected_tables"]
    assert len(ctx["business_rules"]) <= 3
    assert len(ctx["few_shot_examples"]) <= 3
    assert len(ctx["cb_trace"]) == 12
    assert ctx["validation"]["valid"] is True
    assert ctx["token_report"]["within_budget"] is True
