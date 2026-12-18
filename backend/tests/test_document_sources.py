"""Sources of extracted elements: page detection, quote location, merging of
duplicates, and what a whole extraction run stores."""
import os
import uuid
from types import SimpleNamespace

import pytest

from app.models.element_source import ElementSource
from app.models.entity import Entity
from app.models.entity_instance import EntityInstance
from app.models.file import UploadedFile
from app.models.relation import Relation
from app.services.document_pages import DocumentPage, QuoteIndex, document_pages
from app.services.element_sources import attach_sources, SourceDocument, SOURCES_KEY
from app.services.llm_service import (
    apply_entity_resolution, infer_relations, normalize_extracted_ontology, relation_type_key,
)
from app.tasks.extraction import _merge_extraction_results
from tests.test_extraction_task import _normal_session, _seed, admin_user, patch_sessionlocal  # noqa: F401


def make_pdf(pages: list[list[str]]) -> bytes:
    """Minimal PDF with one text line per string; an empty list is a blank page."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        stream = b"BT /F1 12 Tf 72 720 Td 14 TL " + b" ".join(
            b"(" + line.encode() + b") Tj T*" for line in lines) + b" ET"
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R "
                       b"/Resources << /Font << /F1 3 0 R >> >> >>" % len(objects))
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(kids))
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return out + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)


def _file(filename, converted_md="", file_path="", file_id="f-1"):
    return SimpleNamespace(id=file_id, filename=filename, converted_md=converted_md, file_path=str(file_path))


# ── pages ──────────────────────────────────────────────────────────────────
def test_pdf_pages_keep_their_number_after_a_blank_cover(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(make_pdf([[], ["Second page text"], ["Third page text"]]))
    pages = document_pages(_file("a.pdf", "Second page text\n\n\fThird page text", path))
    assert [(p.number, p.kind, p.text.strip()) for p in pages] == [
        (1, "page", ""), (2, "page", "Second page text"), (3, "page", "Third page text")]


@pytest.mark.parametrize("content", [None, b"not a pdf", make_pdf([[]])])
def test_unreadable_pdf_is_cited_without_pages(tmp_path, content):
    path = tmp_path / "a.pdf"
    if content is not None:
        path.write_bytes(content)
    assert document_pages(_file("a.pdf", "one\n\n\ftwo", path)) == [DocumentPage("one\n\n\ftwo")]


def test_slides_use_the_number_of_the_converted_marker():
    md = "<!-- Slide number: 1 -->\n# Intro\n\n<!-- Slide number: 3 -->\n# Budget"
    assert [(p.number, p.kind, p.text.strip()) for p in document_pages(_file("a.pptx", md))] == [
        (1, "slide", "# Intro"), (3, "slide", "# Budget")]


def test_word_document_has_no_pages():
    assert document_pages(_file("a.docx", "text")) == [DocumentPage("text")]


# ── quotes ─────────────────────────────────────────────────────────────────
def _index(*texts):
    return QuoteIndex([DocumentPage(t, n, "page") for n, t in enumerate(texts, 1)])


def test_quote_matches_despite_line_breaks_hyphenation_and_typography():
    index = _index("cover", "", "• L’auto-\nrizzazione scade  dopo\n30 giorni “lavorativi”.")
    found, page = index.locate("L'autorizzazione scade dopo 30 giorni \"lavorativi\"")
    assert found and page.number == 3


def test_quote_shortened_with_an_ellipsis_is_found_by_its_longest_part():
    index = _index("nothing here", "The supplier must deliver within ten days of the order.")
    assert index.locate("The supplier ... within ten days of the order")[1].number == 2


def test_invented_quote_is_not_found():
    assert _index("The supplier delivers").locate("The customer pays within sixty days") == (False, None)


def test_short_text_on_several_pages_does_not_tell_the_page():
    index = _index("Contract 2026 intro", "Contract 2026 terms")
    assert index.locate("Contract 2026") == (True, None)
    assert index.locate("Contract 2026 terms")[1].number == 2


def test_quote_in_a_document_without_pages_is_found_without_page():
    index = QuoteIndex([DocumentPage("The supplier must deliver within ten days")])
    assert index.locate("must deliver within ten days") == (True, None)


# ── from quotes to sources ─────────────────────────────────────────────────
def _document(file_id="f-1", filename="a.pdf", texts=("alpha beta gamma delta", "the supplier delivers goods")):
    return SourceDocument(file_id, filename, _index(*texts))


def test_quote_becomes_a_source_and_leaves_no_trace_in_the_item():
    result = {"instances": [{"name_cn": "ACME", "source_quote": "the supplier delivers goods",
                             "properties": {"city": "Roma", "source_quote": "the supplier delivers goods"}}]}
    item = attach_sources(result, [_document()])["instances"][0]
    assert item[SOURCES_KEY][0] == {"file_id": "f-1", "filename": "a.pdf", "page": 2, "page_kind": "page",
                                    "quote": "the supplier delivers goods"}
    assert "source_quote" not in item and item["properties"] == {"city": "Roma"}


@pytest.mark.parametrize("quote", [None, "", "a sentence the model made up"])
def test_without_a_real_quote_only_the_file_is_cited(quote):
    item = {"name_cn": "ACME", **({"source_quote": quote} if quote is not None else {})}
    assert attach_sources({"entities": [item]}, [_document()])["entities"][0][SOURCES_KEY] == [
        {"file_id": "f-1", "filename": "a.pdf", "page": None, "page_kind": None, "quote": None}]


def test_with_several_documents_only_the_ones_containing_the_quote_are_cited():
    documents = [_document(), _document("f-2", "b.pdf", ("the customer pays invoices",))]
    items = attach_sources({"entities": [{"name_cn": "A", "source_quote": "the customer pays invoices"},
                                         {"name_cn": "B", "source_quote": "not in any document"}]}, documents)["entities"]
    assert [s["filename"] for s in items[0][SOURCES_KEY]] == ["b.pdf"]
    assert SOURCES_KEY not in items[1]


def test_merging_duplicates_keeps_every_source():
    one, two = ({"file_id": f, "filename": f, "page": 1, "page_kind": "page", "quote": f} for f in "ab")

    def part(source):
        return {"entities": [{"name_cn": "X", SOURCES_KEY: [source]}, {"name_cn": "Y", SOURCES_KEY: [source]}],
                "relations": [{"source": "X", "target": "Y", "type": "IS-A", SOURCES_KEY: [source]}],
                "instances": [{"entity_type": "X", "name_cn": "x1", SOURCES_KEY: [source]}],
                "instance_relations": [{"source": "x1", "target": "x2", "type": "causes", SOURCES_KEY: [source]}]}

    merged = _merge_extraction_results([part(one), part(two), part(one)])
    for collection in ("entities", "relations", "instances", "instance_relations"):
        assert merged[collection][0][SOURCES_KEY] == [one, two], collection


def test_entity_resolution_keeps_the_sources_of_aliases():
    resolved = apply_entity_resolution({
        "entities": [{"name_cn": "VAT", SOURCES_KEY: ["s1"]}, {"name_cn": "Value added tax", SOURCES_KEY: ["s2"]},
                     {"name_cn": "Tax", SOURCES_KEY: ["s3"]}],
        "relations": [{"source": "VAT", "target": "Tax", "type": "IS-A", SOURCES_KEY: ["s4"]},
                      {"source": "Value added tax", "target": "Tax", "type": "IS-A", SOURCES_KEY: ["s5"]}],
    }, {"VAT": "VAT", "Value added tax": "VAT", "Tax": "Tax"})
    assert resolved["entities"][0][SOURCES_KEY] == ["s1", "s2"]
    assert [r[SOURCES_KEY] for r in resolved["relations"]] == [["s4", "s5"]]


def test_normalization_keeps_the_quotes_of_duplicates():
    result = normalize_extracted_ontology({
        "entities": [{"name_cn": "Supplier", "source_quote": "q1"}, {"name_cn": "supplier", "source_quote": "q2"},
                     {"name_cn": "Company"}],
        "relations": [{"source": "Supplier", "target": "Company", "type": "IS-A", "source_quote": "q3"},
                      {"source": "Supplier", "target": "Company", "type": "IS-A", "source_quote": "q4"}],
    })
    assert result["entities"][0]["source_quote"] == ["q1", "q2"]
    assert [r["source_quote"] for r in result["relations"]] == [["q3", "q4"]]


# ── a whole run ────────────────────────────────────────────────────────────
def _run_extraction(monkeypatch, patch, task_id, responses):
    from app.tasks.extraction import run_extraction

    prompts = []
    answers = iter(responses)

    def extract(text, prompt, *_args, **_kwargs):
        prompts.append(prompt)
        return next(answers)

    patch(_normal_session)
    monkeypatch.setattr("app.services.llm_service.extract_ontology", extract)
    monkeypatch.setattr("app.services.llm_service.resolve_entities", lambda *a, **k: {})
    monkeypatch.setattr("app.services.llm_service.infer_relations", lambda *a, **k: [])
    run_extraction.run(task_id)
    return prompts


def test_extraction_stores_the_page_of_every_element(db, admin_user, patch_sessionlocal, monkeypatch, tmp_path):  # noqa: F811
    from app.models.extraction_task import ExtractionTask

    task_id = _seed(db, admin_user)
    ontology_id = db.get(ExtractionTask, task_id).ontology_id
    file = db.query(UploadedFile).filter_by(ontology_id=ontology_id).one()
    path = tmp_path / "contract.pdf"
    path.write_bytes(make_pdf([[], ["A supplier is a company that sells goods"],
                               ["ACME Spa supplies Beta Srl with steel since 2019"]]))
    file.filename, file.file_path = "contract.pdf", str(path)
    db.commit()

    def result(instance_quote):
        return {
            "entities": [{"name_cn": "Supplier", "type": "Organization", "description": "d",
                          "source_quote": "A supplier is a company that sells goods"},
                         {"name_cn": "Company", "type": "Organization", "description": "d"}],
            "relations": [{"source": "Supplier", "target": "Company", "type": "IS-A",
                           "source_quote": "supplier is a company that sells goods"}],
            "instances": [{"entity_type": "Supplier", "name_cn": "ACME Spa", "properties": {"city": "Roma"},
                           "source_quote": instance_quote},
                          {"entity_type": "Supplier", "name_cn": "Beta Srl", "source_quote": "invented sentence here"}],
            "instance_relations": [{"source": "ACME Spa", "target": "Beta Srl", "type": "SUPPLIES",
                                    "source_quote": "ACME Spa supplies Beta Srl with steel"}],
        }

    prompts = _run_extraction(monkeypatch, patch_sessionlocal, task_id,
                              [result("ACME Spa supplies Beta Srl with steel since 2019")])
    assert "source_quote" in prompts[0]

    db.expire_all()
    assert db.get(ExtractionTask, task_id).status == "completed", db.get(ExtractionTask, task_id).error

    def pages(kind, element_id):
        rows = db.query(ElementSource).filter_by(element_kind=kind, element_id=element_id).all()
        return [(r.filename, r.file_id, r.page) for r in rows]

    entity = {e.name_cn: e.id for e in db.query(Entity).filter_by(ontology_id=ontology_id)}
    instance = {i.row_identity: i for i in db.query(EntityInstance).filter_by(ontology_id=ontology_id)}
    is_a = db.query(Relation).filter_by(ontology_id=ontology_id, type="IS-A").one()
    assert pages("entity", entity["Supplier"]) == [("contract.pdf", file.id, 2)]
    assert pages("entity", entity["Company"]) == [("contract.pdf", file.id, None)]
    assert pages("relation", is_a.id) == [("contract.pdf", file.id, 2)]
    assert pages("instance", instance["ACME Spa"].id) == [("contract.pdf", file.id, 3)]
    assert pages("instance", instance["Beta Srl"].id) == [("contract.pdf", file.id, None)]
    assert db.query(ElementSource).filter_by(element_kind="instance_relation").one().page == 3
    # the quote never becomes a property of the element
    assert "source_quote" not in str(instance["ACME Spa"].row_data)

    # a second run replaces the sources instead of adding to them
    _run_extraction(monkeypatch, patch_sessionlocal, task_id, [result("a supplier is a company that sells")])
    db.expire_all()
    assert pages("instance", instance["ACME Spa"].id) == [("contract.pdf", file.id, 2)]
    assert db.query(ElementSource).filter_by(element_kind="instance_relation").count() == 1


# ── relation types differing only in case or separators ────────────────────
@pytest.mark.parametrize("variant", ["uses", "USES", " Uses ", "USES"])
def test_relation_type_key_ignores_case(variant):
    assert relation_type_key(variant) == "USES"
    assert relation_type_key("is-a") == relation_type_key("IS_A") == relation_type_key("Is a") == "IS_A"
    assert relation_type_key("USES") != relation_type_key("USED_BY")


def test_normalization_merges_relation_types_written_differently():
    result = normalize_extracted_ontology({
        "entities": [{"name_cn": "GAV"}, {"name_cn": "Assetto"}],
        "relations": [{"source": "Assetto", "target": "GAV", "type": "uses", "source_quote": "q1"},
                      {"source": "Assetto", "target": "GAV", "type": "USES", "source_quote": "q2"}],
    })
    assert [(r["type"], r["source_quote"]) for r in result["relations"]] == [("uses", ["q1", "q2"])]


def test_relation_inference_skips_a_relation_already_found_in_lower_case(monkeypatch):
    monkeypatch.setattr("app.services.llm_service._call_llm", lambda *a, **k: (
        '{"relations": [{"source": "A", "target": "B", "type": "DETERMINES"},'
        ' {"source": "A", "target": "C", "type": "IS-A"}, {"source": "A", "target": "C", "type": "IS_A"}]}'))
    found = infer_relations([{"name_cn": n} for n in "ABC"], [{"source": "A", "target": "B", "type": "determines"}],
                            "text", {}, "m")
    assert [(r["target"], r["type"]) for r in found] == [("C", "IS-A")]


def test_rerun_with_a_differently_written_type_reuses_the_relation(db, admin_user, patch_sessionlocal, monkeypatch):  # noqa: F811
    from app.models.entity_instance_relation import EntityInstanceRelation
    from app.models.extraction_task import ExtractionTask

    task_id = _seed(db, admin_user)
    ontology_id = db.get(ExtractionTask, task_id).ontology_id

    def result(concept_type, instance_type):
        return {
            "entities": [{"name_cn": "Supplier", "type": "Organization", "description": "d"},
                         {"name_cn": "Company", "type": "Organization", "description": "d"}],
            "relations": [{"source": "Supplier", "target": "Company", "type": concept_type}],
            "instances": [{"entity_type": "Supplier", "name_cn": "ACME Spa"},
                          {"entity_type": "Company", "name_cn": "Beta Srl"}],
            "instance_relations": [{"source": "ACME Spa", "target": "Beta Srl", "type": instance_type}],
        }

    _run_extraction(monkeypatch, patch_sessionlocal, task_id, [result("SUPPLIES", "supplies")])
    _run_extraction(monkeypatch, patch_sessionlocal, task_id, [result("supplies", "Supplies")])
    db.expire_all()
    assert db.get(ExtractionTask, task_id).status == "completed", db.get(ExtractionTask, task_id).error
    # the first spelling stays, every edge points at the one relation
    relations = db.query(Relation).filter_by(ontology_id=ontology_id).all()
    assert [r.type for r in relations] == ["SUPPLIES"]
    edges = db.query(EntityInstanceRelation).filter_by(ontology_id=ontology_id).all()
    assert [e.relation_definition_id for e in edges] == [relations[0].id]


# ── opening the cited file ─────────────────────────────────────────────────
@pytest.fixture
def uploaded(db, tmp_path):
    def create(ontology_id, filename, content, mime="application/pdf"):
        path = tmp_path / f"{uuid.uuid4()}{filename[filename.rindex('.'):]}"
        path.write_bytes(content)
        file = UploadedFile(id=str(uuid.uuid4()), ontology_id=ontology_id, filename=filename, file_path=str(path),
                            file_size=len(content), mime_type=mime, converted_md="x")
        db.add(file)
        db.commit()
        return file
    return create


def _ontology(client, headers, name="Fonti"):
    response = client.post("/api/v1/ontologies", json={"name": name, "domain": "供应链"}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def test_cited_pdf_opens_in_the_browser_and_other_files_download(client, admin_token, uploaded):
    headers = {"Authorization": f"Bearer {admin_token}"}
    ontology_id = _ontology(client, headers)
    pdf = uploaded(ontology_id, "Contratto è.pdf", b"%PDF-1.4 x")
    response = client.get(f"/api/v1/ontologies/{ontology_id}/files/{pdf.id}/content", headers=headers)
    assert response.status_code == 200 and response.content == b"%PDF-1.4 x"
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline")

    # the declared type is not trusted: this must never render as a page
    html = uploaded(ontology_id, "note.txt", b"<script>alert(1)</script>", mime="text/html")
    response = client.get(f"/api/v1/ontologies/{ontology_id}/files/{html.id}/content", headers=headers)
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["content-disposition"].startswith("attachment")


def test_cited_file_needs_access_to_its_ontology(client, admin_token, uploaded):
    headers = {"Authorization": f"Bearer {admin_token}"}
    ontology_id, other_id = _ontology(client, headers), _ontology(client, headers, "Altra")
    pdf = uploaded(ontology_id, "a.pdf", b"%PDF-1.4 x")
    url = f"/api/v1/ontologies/{ontology_id}/files/{pdf.id}/content"
    assert client.get(url).status_code in (401, 403)
    assert client.get(f"/api/v1/ontologies/{other_id}/files/{pdf.id}/content", headers=headers).status_code == 404
    os.remove(pdf.file_path)
    assert client.get(url, headers=headers).status_code == 404
