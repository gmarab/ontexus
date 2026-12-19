from unittest.mock import MagicMock, patch

from app.models.entity import Entity
from app.models.relation import Relation
from app.routers.v2 import graph as graph_router


def test_graph_quality_reports_isolated_and_duplicate_nodes(db):
    ontology_id = "ont-graph-quality"
    db.add_all([
        Entity(id="e1", ontology_id=ontology_id, name_cn="供应商A", name_en="Supplier", type="Supplier", properties={}),
        Entity(id="e2", ontology_id=ontology_id, name_cn="供应商A", name_en="Supplier", type="Supplier", properties={}),
        Entity(id="e3", ontology_id=ontology_id, name_cn="订单1", name_en="Order", type="Order", properties={}),
    ])
    db.add(Relation(
        id="r1",
        ontology_id=ontology_id,
        source_entity="e3",
        target_entity="e1",
        type="HAS_SUPPLIER",
        properties={},
    ))
    db.commit()

    with patch.object(graph_router, "SessionLocal", return_value=db):
        result = graph_router.graph_quality(ontology_id)

    assert result["node_count"] == 3
    assert result["edge_count"] == 1
    assert result["isolated_node_count"] == 1
    assert result["duplicate_display_name_count"] == 2
    assert result["object_type_counts"]["Supplier"] == 2
    assert result["relation_type_counts"]["HAS_SUPPLIER"] == 1
    assert result["quality_score"] < 1


def test_integration_status_reports_chroma():
    fake_chroma = MagicMock()
    fake_chroma.available = True
    fake_chroma.count.return_value = 42

    with patch("app.services.v2.vector.chroma_service.ChromaService", return_value=fake_chroma):
        result = graph_router.integration_status("ont-1")

    assert "neo4j" not in result
    assert result["chroma"]["available"] is True
    assert result["chroma"]["entity_count"] == 42


def test_graph_returns_concepts_and_their_relations_from_sql(db):
    ontology_id = "ont-sql-graph"
    db.add_all([
        Entity(id="supplier-1", ontology_id=ontology_id, name_cn="供应商A", name_en="Supplier A", type="SupplierDatabase", properties={}),
        Entity(id="order-1", ontology_id=ontology_id, name_cn="PO-1", name_en="PO-1", type="SupplierOrders", properties={}),
        Entity(id="other-1", ontology_id="ont-other", name_cn="X", name_en="X", type="SupplierOrders", properties={}),
    ])
    db.add(Relation(
        id="rel-1",
        ontology_id=ontology_id,
        source_entity="order-1",
        target_entity="supplier-1",
        type="HAS_SUP",
        properties={"source": "test"},
    ))
    db.commit()

    with patch.object(graph_router, "SessionLocal", return_value=db):
        result = graph_router.get_graph(ontology_id)

    assert set(result) == {"nodes", "edges"}
    assert {node["id"] for node in result["nodes"]} == {"supplier-1", "order-1"}
    assert result["nodes"][0]["properties"]["source_id"] == result["nodes"][0]["id"]
    assert result["edges"][0]["source"] == "order-1"
    assert result["edges"][0]["target"] == "supplier-1"


def test_graph_label_filter_keeps_only_that_type(db):
    ontology_id = "ont-sql-graph-filter"
    db.add_all([
        Entity(id="s-1", ontology_id=ontology_id, name_cn="A", name_en="A", type="Supplier", properties={}),
        Entity(id="o-1", ontology_id=ontology_id, name_cn="B", name_en="B", type="Order", properties={}),
    ])
    db.commit()

    with patch.object(graph_router, "SessionLocal", return_value=db):
        result = graph_router.get_graph(ontology_id, label_filter="Supplier")

    assert [node["id"] for node in result["nodes"]] == ["s-1"]
    assert result["edges"] == []


def test_graph_query_and_analytics_endpoints_are_gone():
    """The Cypher console, NL queries, the graph analytics and the Neo4j sync
    were removed together with Neo4j."""
    from fastapi.routing import APIRoute
    from app.main import app

    paths = {route.path for route in app.routes if isinstance(route, APIRoute)}
    prefix = "/api/v2/ontologies/{ontology_id}/graph"
    for gone in ("/cypher", "/ask", "/neighbors/{node_id}", "/path", "/degree/{node_id}", "/top-nodes", "/sync"):
        assert prefix + gone not in paths
    assert prefix in paths and prefix + "/quality" in paths
