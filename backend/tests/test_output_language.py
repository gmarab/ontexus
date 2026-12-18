"""The ontology prompts are written once in English; the language of the
generated text is set by `output_language_rule` (document language by default,
`LLM_OUTPUT_LANGUAGE` to force one)."""
import json
import re
import uuid
from types import SimpleNamespace

import pytest

from app.config import settings
from app.models.prompt import Prompt
from app.routers.prompts import BUILTIN_PROMPTS, LEGACY_PROMPT_NAMES, seed_builtin_prompts
from app.services import llm_service
from app.services.output_language import output_language_rule

MODEL = {"provider": "openai", "api_key": "x"}
CJK = re.compile(r"[\u4e00-\u9fff]+")
# literals the code itself emits or filters on, quoted in the prompts on purpose
ALLOWED_CJK = {"来源文件", "关联", "供应商"}


def _unexpected_cjk(text: str) -> set[str]:
    return set(CJK.findall(text)) - ALLOWED_CJK


@pytest.fixture
def calls(monkeypatch):
    """Capture the messages of every LLM call; reply with an empty object."""
    seen: list[str] = []

    def fake(*args, messages=None, **kwargs):
        seen.append("\n".join(m["content"] for m in (messages or args[4])))
        return "{}"

    monkeypatch.setattr(llm_service, "_call_llm", fake)
    return seen


def test_auto_follows_the_source_language(monkeypatch):
    monkeypatch.setattr(settings, "llm_output_language", "auto")
    assert "main language of the document" in output_language_rule()
    assert "name_cn" not in output_language_rule()
    assert "does NOT ask for a Chinese name" in output_language_rule(ontology_fields=True)


def test_configured_language_is_forced(monkeypatch):
    monkeypatch.setattr(settings, "llm_output_language", "Italian")
    assert "Write all generated text in Italian" in output_language_rule()


def test_every_simple_mode_step_is_english_and_carries_the_rule(calls):
    llm_service.extract_ontology("Il fornitore consegna il materiale.", "my own prompt", MODEL, "m")
    llm_service.summarize_entity("Fornitore", "Chi fornisce", "", MODEL, "m")
    llm_service.resolve_entities([{"name_cn": "Fornitore"}, {"name_cn": "Fornitori"}], MODEL, "m",
                                 existing_entities=[{"name_cn": "Azienda fornitrice"}])
    llm_service.infer_relations([{"name_cn": n} for n in ("Fornitore", "Merce", "Magazzino")], [], "testo", MODEL, "m")
    assert len(calls) == 4
    assert not [c for c in calls if _unexpected_cjk(c)]
    assert "my own prompt" in calls[0] and "[OUTPUT LANGUAGE]" in calls[0]
    assert "[OUTPUT LANGUAGE]" in calls[1]
    # these two only select among given names: they must copy, not translate
    assert "never translated" in calls[2] and "never translated" in calls[3]


def test_pipeline_mode_prompts_are_english_and_carry_the_rule(calls, monkeypatch):
    from app.services import model_config_selector
    from app.services.v2.graph.nl2cypher import NL2CypherService
    from app.services.v2.mapping.auto_mapper import AutoMapper
    from app.services.v2.mapping.mapping_service import MappingService
    from app.services.v2.pipeline.steps import md_to_structured

    kwargs = {"provider": "openai", "api_key": "x", "api_base": None, "model": "m"}
    monkeypatch.setattr(model_config_selector, "select_llm_model_config", lambda *a, **k: object())
    monkeypatch.setattr(model_config_selector, "llm_call_kwargs", lambda *a, **k: kwargs)

    mapper = AutoMapper.__new__(AutoMapper)
    mapper._db = None
    mapper._llm_suggest("fornitori", ["nome"], [{"nome": "Rossi"}], "")
    service = MappingService.__new__(MappingService)
    service._db = None
    service._llm_suggest_semantic_relations("", {"name_cn": "Fornitore", "fields": ["nome"]}, [])
    service._llm_suggest_business_rules("", "Fornitore", ["nome"], [])
    assert len(calls) == 3
    assert all("[OUTPUT LANGUAGE]" in c for c in calls)

    service._llm_detect_fk(["fornitore"], "Supplier", "fornitori")
    nl = NL2CypherService()
    nl._llm_translate("Quali sono i fornitori?", {})
    assert len(calls) == 5

    enrich: list[str] = []
    monkeypatch.setattr(md_to_structured, "_call_with_model",
                        lambda cfg, messages: enrich.append("\n".join(m["content"] for m in messages)) or "{}")
    step = md_to_structured.MarkdownToStructuredStep.__new__(md_to_structured.MarkdownToStructuredStep)
    step._llm_enrich_rows([{"section_title": "Fornitori"}], SimpleNamespace(), {})
    step._extract("testo", {"nome": "nome"}, None)
    step._auto_extract_with_llm([{"markdown_text": "testo"}], None)
    assert len(enrich) == 3 and "[OUTPUT LANGUAGE]" in enrich[0]
    assert not [c for c in calls + enrich if _unexpected_cjk(c)]


def test_audit_prompt_is_english_and_carries_the_rule(monkeypatch):
    from app.services import audit_service

    seen = []

    def fake(api_key, api_base, model_name, system, turns):
        seen.append(system + json.dumps(turns, ensure_ascii=False)
                    + json.dumps(audit_service._tool_definitions(), ensure_ascii=False))
        raise RuntimeError("stop")

    monkeypatch.setattr(audit_service, "_call_openai_with_tools", fake)
    audit_service.run_react_audit(
        {"entities": [], "relations": [], "logic_rules": [], "actions": []}, MODEL, "m")
    assert "[OUTPUT LANGUAGE]" in seen[0] and not _unexpected_cjk(seen[0])


def test_explicit_language_wins_over_the_configured_one(monkeypatch):
    monkeypatch.setattr(settings, "llm_output_language", "Italian")
    assert "Write all generated text in Chinese" in output_language_rule(language="Chinese")


@pytest.mark.parametrize("code,name", [("it", "Italian"), ("en", "English"), ("zh", "Chinese")])
def test_audit_findings_follow_the_ui_language(monkeypatch, code, name):
    from app.services import audit_service

    monkeypatch.setattr(settings, "llm_output_language", "auto")
    seen = []

    def fake(api_key, api_base, model_name, system, turns):
        seen.append(system)
        raise RuntimeError("stop")

    monkeypatch.setattr(audit_service, "_call_openai_with_tools", fake)
    audit_service.run_react_audit(
        {"entities": [], "relations": [], "logic_rules": [], "actions": []}, MODEL, "m", language=code)
    assert f"Write all generated text in {name}" in seen[0]
    assert "without translating them" in seen[0]


def test_audit_request_passes_the_ui_language_to_the_task(client, db, auth_headers, ontology, monkeypatch):
    from app.models.model_config import ModelConfig
    from app.services.publication.extraction_model_port import default_extraction_model_port
    from app.tasks import audit as audit_task

    model = ModelConfig(id=str(uuid.uuid4()), name="m", provider="openai", api_base="http://x/v1",
                        created_by=ontology["created_by"])
    db.add(model)
    db.commit()
    monkeypatch.setattr(default_extraction_model_port, "resolve_model", lambda db, model_id: model)
    queued = []
    monkeypatch.setattr(audit_task.run_audit, "delay", lambda *args: queued.append(args))

    r = client.post(f"/api/v1/ontologies/{ontology['id']}/audit",
                    json={"model_id": model.id, "model_name": "m"},
                    headers={**auth_headers, "Accept-Language": "it,en;q=0.8"})
    assert r.status_code == 200, r.text
    assert queued == [(r.json()["data"]["task_id"], "it")]


def test_builtin_templates_are_english_and_structurally_valid():
    from app.tasks.extraction import CONCEPT_INSTANCE_DIRECTIVE

    assert not _unexpected_cjk(CONCEPT_INSTANCE_DIRECTIVE)
    for template in BUILTIN_PROMPTS:
        content = template["content"]
        assert not _unexpected_cjk(content), template["name"]
        skeleton = json.loads(content[content.index('{\n  "entities"'):])
        assert set(skeleton) == {"entities", "relations", "logic_rules", "actions"}
        types = skeleton["relations"][0]["type"].split("|")
        # vague or non-ASCII types are dropped after extraction: never offer them
        assert all(t.isascii() and t not in llm_service.VAGUE_RELATION_TYPES for t in types), template["name"]


def test_seed_renames_legacy_templates_in_place(db, admin_user):
    db.query(Prompt).delete()
    legacy_id, own_id = str(uuid.uuid4()), str(uuid.uuid4())
    db.add(Prompt(id=legacy_id, name=LEGACY_PROMPT_NAMES["Finance Ontology Extraction"], domain="财务",
                  content="vecchio", version="v1.0", created_by=admin_user.id))
    db.add(Prompt(id=own_id, name="Il mio prompt", domain="财务", content="mio", version="v1.0",
                  created_by=admin_user.id))
    db.commit()

    seed_builtin_prompts(db, admin_user.id)
    seed_builtin_prompts(db, admin_user.id)  # idempotent

    assert db.get(Prompt, legacy_id).name == "Finance Ontology Extraction"
    assert db.get(Prompt, legacy_id).content != "vecchio"
    assert db.get(Prompt, own_id).content == "mio"
    assert db.query(Prompt).count() == len(BUILTIN_PROMPTS) + 1
