"""Citations of Agent answers: the model only sees source ids, and only the
ids it was really given reach the stored answer."""
import json

import pytest

from app.models.element_source import ElementSource
from app.models.file import UploadedFile
from app.runtime.langgraph_runtime import LangGraphRuntime, _readable_schema
from app.services.runtime import citations as module
from app.services.runtime.citations import (
    CITATION_REVIEW, TurnCitations, hide_markers, only_ids_added, strip_citation_numbers, uncited_blocks,
    without_deleted_files,
)
from tests.agent.test_langgraph_runtime import (
    FakeGateway, _branch, _context, _manifest, _run, _seed_unit_graph,
)


@pytest.fixture
def branches(monkeypatch):
    """Data grants of the user; unrestricted unless the test narrows them."""
    current = [_branch()]
    monkeypatch.setattr(module, "effective_data_branches", lambda *a, **k: current)
    return current


def _source(db, element_id, page, quote="q", kind="instance", file_id="f-1", filename="contratto.pdf", ordinal=0):
    db.add(ElementSource(ontology_id="o-1", element_kind=kind, element_id=element_id, ordinal=ordinal,
                         file_id=file_id, filename=filename, page=page, page_kind="page" if page else None, quote=quote))
    db.commit()


def test_answer_gets_numbered_sources(db, branches):
    _source(db, "i-1", 7, "first quote")
    _source(db, "i-2", 7, "second quote")
    _source(db, "i-3", None, None, file_id="f-2", filename="nota.docx")
    citations = TurnCitations(db, "u-1")
    ids = citations.cite("o-1", "instance", ["i-1", "i-2", "i-3", "i-4"])
    assert ids == {"i-1": ["S1"], "i-2": ["S2"], "i-3": ["S3"]}

    answer, sources = citations.resolve("Nota [S3]. Scade a maggio [S1, S2]. Ancora [S1][S3].")
    assert answer == "Nota [1]. Scade a maggio [2]. Ancora [2][1]."
    assert sources == [
        {"n": 1, "ontology_id": "o-1", "file_id": "f-2", "filename": "nota.docx", "page": None, "page_kind": None,
         "quotes": []},
        {"n": 2, "ontology_id": "o-1", "file_id": "f-1", "filename": "contratto.pdf", "page": 7, "page_kind": "page",
         "quotes": ["first quote", "second quote"]},
    ]


def test_invented_ids_are_removed(db, branches):
    _source(db, "i-1", 7)
    citations = TurnCitations(db, "u-1")
    citations.cite("o-1", "instance", ["i-1"])
    answer, sources = citations.resolve("Vero [S1, S99]. Falso [S42]. Elenco [1] e array[0].")
    assert answer == "Vero [1]. Falso. Elenco [1] e array[0]."
    assert [s["n"] for s in sources] == [1]


def test_answer_is_untouched_when_no_source_was_given(db, branches):
    assert TurnCitations(db, "u-1").resolve("Modello [S1] in vendita") == ("Modello [S1] in vendita", [])


@pytest.mark.parametrize("limits", [
    {"property_allowlist": frozenset({"name_cn"})}, {"entity_allowlist": frozenset({"e-1"})},
    {"relation_allowlist": frozenset()}, {"row_policy": {"property": "a", "op": "eq", "value": 1}},
])
def test_quote_is_hidden_from_a_restricted_reader(db, branches, limits):
    branches[:] = [_branch(**limits)]
    _source(db, "i-1", 7, "salary 90000")
    citations = TurnCitations(db, "u-1")
    citations.cite("o-1", "instance", ["i-1"])
    _, sources = citations.resolve("x [S1]")
    assert sources[0]["page"] == 7 and sources[0]["quotes"] == []


def test_model_reads_ids_and_the_event_carries_the_sources(db, branches):
    _seed_unit_graph(db)
    _source(db, "i-1", 7, "quote text")
    seen = []

    def caller(_info, messages, tools):
        seen.append(messages)
        if len(seen) == 1:
            return {"content": "", "tool_calls": [{"id": "c-1", "name": tools[0]["function"]["name"],
                                                   "arguments_json": "{}"}]}
        return {"content": "La soglia è 500 [S1].", "tool_calls": []}

    events = _run(LangGraphRuntime(db, caller=caller, gateway=FakeGateway()), _context())
    final = next(e for e in events if e.event_type == "final_response")
    assert final.payload["message"] == "La soglia è 500 [1]."
    assert [(c["filename"], c["page"]) for c in final.payload["citations"]] == [("contratto.pdf", 7)]
    assert "source ids" in seen[0][0]["content"]
    tool_result = json.loads(next(m["content"] for m in seen[1] if m["role"] == "tool"))
    assert tool_result["items"][0]["sources"] == ["S1"]
    # neither the file name nor the quote is sent to the model
    assert "contratto.pdf" not in json.dumps(seen[1]) and "quote text" not in json.dumps(seen[1])


def test_ontology_without_sources_behaves_as_before(db):
    _seed_unit_graph(db)
    systems = []

    def caller(_info, messages, _tools):
        systems.append(messages[0]["content"])
        return {"content": "Risposta [S1]", "tool_calls": []}

    events = _run(LangGraphRuntime(db, caller=caller, gateway=FakeGateway()), _context())
    final = next(e for e in events if e.event_type == "final_response")
    assert final.payload == {"message": "Risposta [S1]"}
    assert "source ids" not in systems[0]


def test_prefetched_rows_carry_their_sources(db, branches):
    _source(db, "i-1", 7)
    runtime = LangGraphRuntime(db)
    runtime._gateway = FakeGateway()
    runtime._bindings = [{"ontology_id": "o-1"}]
    runtime._release_by_ontology = {"o-1": "r-1"}
    runtime._owner_user_id = "u-1"
    runtime._citations = TurnCitations(db, "u-1")
    assembled = {"ontologies": [{"ontology_id": "o-1", "instance_count": 1, "instance_chars": 30}]}
    assert runtime._prefetch_instances(_context(), assembled, [])["rows"][0]["_sources"] == ["S1"]


def test_schema_cites_entities_and_relations():
    sources = {"entity": {"e-0": ["S1"]}, "relation": {"r-risk": ["S2", "S3"]}}
    schema = _readable_schema(_manifest(2), [_branch()], cite=lambda kind, ids: sources[kind])
    assert schema["entities"] == [{"name": "Entity0", "description": "d0", "sources": ["S1"]},
                                  {"name": "Entity1", "description": "d1"}]
    assert schema["relations"] == ["Entity0-risks->Entity1 [S2, S3]"]


def test_live_preview_and_history_hide_the_numbers():
    assert hide_markers("Scade [S1, S2] a maggio [S3][S4].") == "Scade a maggio."
    assert strip_citation_numbers("Scade [1][2] a maggio, lista[7]", [{"n": 1}, {"n": 2}]) == "Scade a maggio, lista[7]"
    assert strip_citation_numbers("Voce [1]", None) == "Voce [1]"
    assert strip_citation_numbers(None, None) == ""


def test_deleted_file_keeps_its_name_but_not_the_link(db):
    db.add(UploadedFile(id="f-1", ontology_id="o-1", filename="a.pdf", file_path="/x", file_size=1))
    db.commit()
    stored = [[{"file_id": "f-1", "filename": "a.pdf"}, {"file_id": "f-2", "filename": "b.pdf"}], None]
    without_deleted_files(db, stored)
    assert stored[0] == [{"file_id": "f-1", "filename": "a.pdf"}, {"file_id": None, "filename": "b.pdf"}]


def test_reminder_goes_at_the_end_of_the_last_question_only():
    from app.services.runtime.citations import CITATION_REMINDER, with_citation_reminder
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "q1"},
                {"role": "assistant", "content": "a1"}, {"role": "user", "content": "q2"}]
    sent = with_citation_reminder(messages)
    assert [m["content"] for m in sent] == ["s", "q1", "a1", "q2" + CITATION_REMINDER]
    assert messages[-1]["content"] == "q2"  # the stored history is not touched
    assert with_citation_reminder([{"role": "system", "content": "s"}]) == [{"role": "system", "content": "s"}]


# ── automatic check of the answer ──────────────────────────────────────────
def test_uncited_blocks_skip_headings_short_lines_and_cited_items():
    answer = ("## Emergenze\n\n**1. Gas**\n\n- La perdita di gas va gestita con il compagno di immersione [S1].\n"
              "- La risalita disordinata segue spesso la perdita del compagno di immersione.\n- Breve.\n\n"
              "In sintesi conta la pianificazione prima di ogni immersione [S2, S3].")
    assert uncited_blocks(answer) == ["- La risalita disordinata segue spesso la perdita del compagno di immersione."]


def test_a_revision_is_accepted_only_when_it_adds_ids():
    original = "La sosta si fa a 5 metri.\n\n- Dura 3 minuti."
    assert only_ids_added(original, "La sosta si fa a 5 metri [S1].\n\n- Dura 3 minuti [S1].")
    assert not only_ids_added(original, original)
    assert not only_ids_added(original, "La sosta si fa a circa 5 metri [S1].\n\n- Dura 3 minuti.")


def _review_run(db, revision):
    _seed_unit_graph(db)
    _source(db, "i-1", 7)
    calls = []
    first = "La soglia è 500 [S1].\n\n- Il fornitore principale è ACME e serve tutti gli ordini aperti."

    def caller(_info, messages, tools):
        calls.append(messages)
        if len(calls) == 1:
            return {"content": "", "tool_calls": [{"id": "c-1", "name": tools[0]["function"]["name"],
                                                   "arguments_json": "{}"}]}
        return {"content": first if len(calls) == 2 else revision, "tool_calls": []}

    events = _run(LangGraphRuntime(db, caller=caller, gateway=FakeGateway()), _context())
    return calls, next(e for e in events if e.event_type == "final_response").payload["message"]


def test_missing_ids_are_added_by_a_second_request(db, branches):
    calls, message = _review_run(
        db, "La soglia è 500 [S1].\n\n- Il fornitore principale è ACME e serve tutti gli ordini aperti [S1].")
    assert message.endswith("ordini aperti [1].")
    # the review sees the data read by the tools and the first answer
    assert calls[2][-1]["content"] == CITATION_REVIEW
    assert any(m["role"] == "tool" for m in calls[2]) and calls[2][-2]["role"] == "assistant"


def test_a_review_that_rewrites_the_answer_is_discarded(db, branches):
    _calls, message = _review_run(db, "Riassunto diverso [S1].")
    assert message == "La soglia è 500 [1].\n\n- Il fornitore principale è ACME e serve tutti gli ordini aperti."


def test_no_review_when_every_item_is_cited(db, branches):
    _seed_unit_graph(db)
    _source(db, "i-1", 7)
    calls = []

    def caller(_info, messages, tools):
        calls.append(messages)
        if len(calls) == 1:
            return {"content": "", "tool_calls": [{"id": "c-1", "name": tools[0]["function"]["name"],
                                                   "arguments_json": "{}"}]}
        return {"content": "Il fornitore principale è ACME e serve tutti gli ordini aperti [S1].", "tool_calls": []}

    _run(LangGraphRuntime(db, caller=caller, gateway=FakeGateway()), _context())
    assert len(calls) == 2
