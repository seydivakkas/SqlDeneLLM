# SqlDeneLLM v3 ve Context Builder 2.0 (`DEVELOPMENT_V3.md`)

- `sqldene/knowledge.py`: 200 Türkçe kavram eşleştirmesi + kural tabanlı ek kırpma (`stem_tr`).
- `sqldene/rag.py`: BM25 + yerel `multilingual-e5-small` (veya Demo modunda 3-gram kosinüs) + RRF (`k=60`).
- `sqldene/fk_graph.py`: BFS tabanlı en kısa JOIN yolu ve belirsizlik tespiti.
- `sqldene/context_builder/`: `CB01–CB12` modülleri (`collector`, `relevance`, `schema_context`, `join_context`, `few_shot_context`, `business_context`, `conflict_detector`, `compressor`, `token_budget`, `prompt_assembler`, `validator`, `trace`, `builder`).
- `sqldene/context.py`: Eski çağrıları Context Builder 2.0 paketine yönlendiren köprü modül.
