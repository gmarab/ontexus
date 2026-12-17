"""Backend messages follow the caller's language; text saved in an ontology
follows the instance, and changing it renames rows instead of duplicating them."""
import re
import string

import pytest

from app.config import settings
from app.i18n import LANGUAGES, content_language, parse_accept_language, tr, tr_content
from app.messages import MESSAGES
from app.models.action import Action
from app.models.logic import LogicRule
from app.models.v2.action import OntologyActionType
from app.models.v2.logic import OntologyLogicRule
from app.models.v2.mapping import OntologyMapping
from app.services.v2.mapping.mapping_service import MappingService

CJK = re.compile(r"[\u4e00-\u9fff]")


def _placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_catalog_is_complete_and_consistent():
    for key, texts in MESSAGES.items():
        assert set(texts) == set(LANGUAGES), key
        assert len({frozenset(_placeholders(t)) for t in texts.values()}) == 1, key
        assert not CJK.search(texts["it"] + texts["en"]), key


def test_generated_names_are_unique_per_language():
    """Two names that render alike would make one row stand for both."""
    for prefix in ("rule.", "action."):
        names = [t for k, texts in MESSAGES.items() if k.startswith(prefix) and k.endswith(".name")
                 for t in texts.values()]
        assert len(names) == len(set(names))


@pytest.mark.parametrize("header,expected", [
    ("it", "it"), ("it-IT,it;q=0.9,en;q=0.8", "it"), ("fr,en;q=0.5,zh-CN;q=0.9", "zh"),
    ("fr", None), ("*", None), ("", None), ("it;q=x", None),
])
def test_parse_accept_language(header, expected):
    assert parse_accept_language(header) == expected


def test_error_follows_the_request_language(client, auth_headers):
    def upload(**headers):
        return client.post("/api/v2/datasets/upload", headers={**auth_headers, **headers},
                           files={"file": ("a.exe", b"x")}).json()["detail"]

    assert upload(**{"Accept-Language": "it"}).startswith("Tipo di file non supportato: .exe")
    assert upload(**{"Accept-Language": "en"}).startswith("Unsupported file type: .exe")
    assert upload() == tr("file.unsupported_type", language="zh", ext="exe", allowed=settings.allowed_upload_extensions)


def test_content_language_ignores_the_request(monkeypatch):
    monkeypatch.setattr(settings, "default_language", "it")
    monkeypatch.setattr(settings, "llm_output_language", "auto")
    assert content_language() == "it"
    monkeypatch.setattr(settings, "llm_output_language", "English")
    assert content_language() == "en"
    monkeypatch.setattr(settings, "llm_output_language", "French")  # not in the catalog
    assert tr_content("file.empty") == "Il file è vuoto"


TABLES = ((LogicRule, "name_cn"), (OntologyLogicRule, "name"), (Action, "name_cn"), (OntologyActionType, "name"))


def _rows(db, ontology_id):
    db.expire_all()
    return {model.__tablename__: {row.id: getattr(row, column) for row in
                                  db.query(model).filter(model.ontology_id == ontology_id)}
            for model, column in TABLES}


def _build(db, ontology_id):
    mappings = [OntologyMapping(id=i, ontology_id=ontology_id, curated_dataset_id="ds", entity_class=c,
                                entity_class_cn=n, field_mapping={})
                for i, c, n in (("m1", "Order", "Ordine"), ("m2", "Supplier", "Fornitore"))]
    meta = {"m1": {
        "columns": ["status", "note"], "pk_col": "id",
        "rows": [{"status": "open", "note": ""}],
        "property_mappings": [{"property": "status", "column": "status", "type": "string"},
                              {"property": "due", "column": "due_date", "type": "timestamp"}],
    }, "m2": {"columns": [], "rows": [], "property_mappings": []}}
    relations = [{"src": "Order", "tgt": "Supplier", "rel_type": "HAS_SUPPLIER", "count": 1}]
    service = MappingService(db)
    logic = service._discover_logic_rules(ontology_id, mappings, meta, relations)
    service._discover_action_types(ontology_id, mappings, meta, relations, logic)
    return _rows(db, ontology_id)


def test_rebuild_in_another_language_renames_the_generated_rows(db, ontology, monkeypatch):
    oid = ontology["id"]
    monkeypatch.setattr(settings, "llm_output_language", "auto")
    monkeypatch.setattr(settings, "default_language", "zh")
    chinese = _build(db, oid)
    assert "创建Ordine" in chinese["actions"].values()

    monkeypatch.setattr(settings, "default_language", "it")
    italian = _build(db, oid)

    for table, rows in chinese.items():
        assert rows and italian[table].keys() == rows.keys(), table  # same rows, none added
        assert not [n for n in italian[table].values() if CJK.search(n)], table
    assert "Crea record Ordine" in italian["actions"].values()
    assert _build(db, oid) == italian
    for model, _ in TABLES:
        for row in db.query(model).filter(model.ontology_id == oid):
            assert not CJK.search(str({c.name: getattr(row, c.name) for c in model.__table__.columns}))


def test_discover_again_in_another_language_adds_nothing(db, ontology, admin_user, monkeypatch):
    from app.routers.v2 import logic_actions

    oid = ontology["id"]
    # the endpoints open their own PostgreSQL session: run them on the test one
    monkeypatch.setattr(logic_actions.OntologyWorkingCopyService, "mutate",
                        lambda session, *, callback, **_: (callback(), session.commit()))

    def discover():
        logic_actions.discover_logic_rules(oid, db=db, current_user=admin_user)
        logic_actions.discover_actions(oid, db=db, current_user=admin_user)
        return _rows(db, oid)

    monkeypatch.setattr(settings, "llm_output_language", "auto")
    monkeypatch.setattr(settings, "default_language", "zh")
    chinese = discover()
    monkeypatch.setattr(settings, "default_language", "it")
    italian = discover()
    for table in ("logic_rules", "actions"):
        assert chinese[table] and italian[table].keys() == chinese[table].keys()
        assert not [n for n in italian[table].values() if CJK.search(n)]
    assert not [a.description for a in db.query(Action).filter(Action.ontology_id == oid) if CJK.search(a.description)]
