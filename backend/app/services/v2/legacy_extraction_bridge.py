"""将 v1 LLM 提取结果写入 ChromaDB 的桥接器"""
from __future__ import annotations
import logging

logger = logging.getLogger(__name__)


class LegacyExtractionBridge:
    def __init__(self):
        self._chroma = None
        self._init_chroma()

    def _init_chroma(self):
        try:
            from app.services.v2.vector.chroma_service import ChromaService
            self._chroma = ChromaService()
        except Exception as e:
            logger.warning(f"ChromaDB init failed in bridge: {e}")

    def sync_to_chroma(self, ontology_id: str, entities: list[dict]) -> None:
        """向 ChromaDB 存储嵌入"""
        if not self._chroma or not self._chroma.available:
            logger.info(f"[bridge] ChromaDB unavailable — skip sync for ontology {ontology_id}")
            return
        count = self._chroma.upsert_entities(ontology_id, entities)
        logger.info(f"[bridge] ChromaDB sync: ontology={ontology_id}, {count} entities upserted")

    def sync_all(self, ontology_id: str, entities: list[dict], relations: list[dict]) -> None:
        self.sync_to_chroma(ontology_id, entities)
