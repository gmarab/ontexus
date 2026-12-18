"""v2 Graph API — the ontology's concept graph, read from SQL"""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from app.deps import get_current_user
from app.models.user import User
from app.services.relation_dedup import dedupe_relation_edges as _dedupe_relation_edges
from app.database import SessionLocal
from sqlalchemy.orm import Session
from app.services.ontology_access import GrantDenied, require_project_grant

router = APIRouter(dependencies=[Depends(get_current_user)])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _require_read(ontology_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    try:
        require_project_grant(db, actor, ontology_id, "read")
    except GrantDenied as exc:
        raise HTTPException(status_code=404, detail="ONTOLOGY_NOT_FOUND") from exc


@router.get("/{ontology_id}/graph", dependencies=[Depends(_require_read)])
def get_graph(ontology_id: str, limit: int = 200, label_filter: str | None = None):
    """The ontology's concepts (Entity) and the relations between them."""
    from app.models.entity import Entity
    from app.models.relation import Relation

    db = SessionLocal()
    try:
        query = db.query(Entity).filter(Entity.ontology_id == ontology_id)
        if label_filter:
            query = query.filter(Entity.type == label_filter)
        entities = query.limit(limit).all()
        entity_ids = {e.id for e in entities}
        relations = db.query(Relation).filter(Relation.ontology_id == ontology_id).all()
        edges = _dedupe_relation_edges(
            r for r in relations
            if r.source_entity in entity_ids and r.target_entity in entity_ids
        )
        nodes = [
            {
                "id": e.id,
                "labels": [e.type or "OntologyEntity"],
                "properties": {
                    **(e.properties or {}),
                    "id": e.id,
                    "source_id": e.id,
                    "ontology_id": ontology_id,
                    "name_cn": e.name_cn or "",
                    "name_en": e.name_en or "",
                    "name": e.name_cn or e.name_en or e.id,
                    "type": e.type or "",
                    "description": e.description or "",
                    "confidence": e.confidence or 1.0,
                    "version": e.version or "v0.1",
                },
            }
            for e in entities
        ]
        return {"nodes": nodes, "edges": edges}
    finally:
        db.close()


@router.get("/{ontology_id}/graph/quality", dependencies=[Depends(_require_read)])
def graph_quality(ontology_id: str):
    from app.models.entity import Entity
    from app.models.relation import Relation
    from collections import Counter

    db = SessionLocal()
    try:
        entities = db.query(Entity).filter(Entity.ontology_id == ontology_id).all()
        relations = db.query(Relation).filter(Relation.ontology_id == ontology_id).all()
        entity_ids = {e.id for e in entities}
        connected_ids = {r.source_entity for r in relations} | {r.target_entity for r in relations}
        orphan_relations = [
            r.id for r in relations
            if r.source_entity not in entity_ids or r.target_entity not in entity_ids
        ]
        isolated = [e.id for e in entities if e.id not in connected_ids]
        names = [e.name_cn for e in entities if e.name_cn]
        duplicate_names = {name: count for name, count in Counter(names).items() if count > 1}
        object_types = Counter(e.type or "Entity" for e in entities)
        relation_types = Counter(r.type or "RELATED" for r in relations)
        node_count = len(entities)
        edge_count = len(relations)
        duplicate_name_instances = sum(duplicate_names.values())
        quality_score = 1.0
        if node_count:
            quality_score -= min(0.4, len(isolated) / node_count * 0.4)
            quality_score -= min(0.25, duplicate_name_instances / node_count * 0.25)
        if edge_count:
            quality_score -= min(0.25, len(orphan_relations) / edge_count * 0.25)
        return {
            "ontology_id": ontology_id,
            "node_count": node_count,
            "edge_count": edge_count,
            "isolated_node_count": len(isolated),
            "orphan_relation_count": len(orphan_relations),
            "duplicate_display_name_count": duplicate_name_instances,
            "object_type_counts": dict(object_types),
            "relation_type_counts": dict(relation_types),
            "relation_density": round(edge_count / node_count, 4) if node_count else 0,
            "quality_score": round(max(0.0, quality_score), 4),
            "samples": {
                "isolated_node_ids": isolated[:10],
                "orphan_relation_ids": orphan_relations[:10],
                "duplicate_display_names": dict(list(duplicate_names.items())[:10]),
            },
        }
    finally:
        db.close()


@router.get("/{ontology_id}/integrations/status", dependencies=[Depends(_require_read)])
def integration_status(ontology_id: str):
    from app.services.v2.vector.chroma_service import ChromaService
    chroma = ChromaService()
    return {
        "ontology_id": ontology_id,
        "chroma": {"available": chroma.available, "entity_count": chroma.count(ontology_id)},
    }
