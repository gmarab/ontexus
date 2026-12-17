"""自然语言 → Cypher 转换服务"""
from __future__ import annotations
import json
import logging
import re
from dataclasses import dataclass

from app.i18n import tr

logger = logging.getLogger(__name__)


@dataclass
class CypherPlan:
    cypher: str
    explanation: str
    confidence: float


class NL2CypherService:
    """将自然语言查询转换为 Cypher 语句"""

    def __init__(self, db=None):
        self._db = db

    # 内置安全 Cypher 模式（自然语言关键词 → 模板）
    SAFE_PATTERNS = [
        ("有哪些", "MATCH (n) WHERE n.ontology_id = $ontology_id RETURN n LIMIT 50"),
        ("所有节点", "MATCH (n) WHERE n.ontology_id = $ontology_id RETURN n LIMIT 100"),
        ("关系", "MATCH (n)-[r]->(m) WHERE n.ontology_id = $ontology_id RETURN n, r, m LIMIT 50"),
    ]

    def translate(self, question: str, ontology_schema: dict | None = None) -> CypherPlan:
        """
        将自然语言问题转为 Cypher。
        先尝试 LLM，失败时用规则模板兜底。
        """
        try:
            return self._llm_translate(question, ontology_schema or {})
        except Exception as e:
            logger.info(f"LLM 翻译失败，使用规则模板: {e}")
            return self._rule_translate(question)

    def _llm_translate(self, question: str, schema: dict) -> CypherPlan:
        schema_str = json.dumps(schema, ensure_ascii=False, indent=2) if schema else "(unknown schema)"
        prompt = f"""Convert the natural-language question below into a Neo4j Cypher query.

Graph schema:
{schema_str}

Question: {question}

Requirements:
1. Generate only MATCH/RETURN/WHERE/WITH statements (CREATE/DELETE/SET/MERGE are not allowed)
2. Use the $ontology_id parameter to restrict the query to the ontology
3. LIMIT must not exceed 200
4. Use labels, relation types and property values exactly as they appear in the schema; do not translate them
5. Write explanation in the language of the question

Return JSON (this structure only, no other text):
{{"cypher": "MATCH ...", "explanation": "what the query does", "confidence": 0.9}}"""

        from app.services import llm_service
        from app.services.model_config_selector import llm_call_kwargs, select_llm_model_config
        call_kwargs = llm_call_kwargs(select_llm_model_config(
            self._db,
            purpose_tags=("NL2Cypher", "图谱查询", "Cypher生成"),
            allow_vlm=False,
        ))
        if not call_kwargs:
            raise RuntimeError("No LLM model config available for NL2Cypher")
        raw = llm_service._call_llm(
            **call_kwargs,
            messages=[
                {"role": "system", "content": "You are a Neo4j Cypher expert. Output JSON only."},
                {"role": "user", "content": prompt},
            ]
        )
        data = json.loads(raw) if isinstance(raw, str) else raw
        cypher = data.get("cypher", "")
        # 安全检查
        self._validate_read_only(cypher)
        return CypherPlan(
            cypher=cypher,
            explanation=data.get("explanation", ""),
            confidence=float(data.get("confidence", 0.7)),
        )

    def _rule_translate(self, question: str) -> CypherPlan:
        """规则模板匹配"""
        q_lower = question.lower()
        for keyword, cypher in self.SAFE_PATTERNS:
            if keyword in q_lower or keyword in question:
                return CypherPlan(
                    cypher=cypher,
                    explanation=tr("graph.keyword_match", keyword=keyword),
                    confidence=0.5,
                )
        # 默认：返回所有节点
        return CypherPlan(
            cypher="MATCH (n) WHERE n.ontology_id = $ontology_id RETURN n LIMIT 50",
            explanation=tr("graph.default_query"),
            confidence=0.3,
        )

    @staticmethod
    def _validate_read_only(cypher: str):
        """阻断写操作"""
        upper = cypher.upper().strip()
        for kw in ("CREATE", "MERGE", "DELETE", "DETACH", "SET ", "REMOVE", "DROP"):
            if kw in upper:
                raise ValueError(tr("graph.write_blocked", keyword=kw.strip()))
