from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.deps import get_db, get_current_user, require_admin, require_editor
from app.models.entity import Entity
from app.models.relation import Relation
from app.models.ontology import OntologyProject
from app.models.user import User
from app.services.ontology_access import GrantDenied, require_project_grant
from app.services.publication.working_copy import OntologyWorkingCopyService
from app.services.relation_dedup import dedupe_relation_rows

router = APIRouter()


def _grant(db: Session, actor: User, ontology_id: str, capability: str) -> dict:
    try:
        return require_project_grant(db, actor, ontology_id, capability)
    except GrantDenied as exc:
        raise HTTPException(status_code=404, detail="ONTOLOGY_NOT_FOUND") from exc

@router.get("")
def get_graph(ontology_id: str, limit: int = 300, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _grant(db, current_user, ontology_id, "read")
    project = db.query(OntologyProject).filter(OntologyProject.id == ontology_id).first()
    if not project:
        raise HTTPException(404, "Ontology not found")

    entities = db.query(Entity).filter(Entity.ontology_id == ontology_id).limit(limit).all()
    relations = dedupe_relation_rows(
        db.query(Relation).filter(Relation.ontology_id == ontology_id).all()
    )
    entity_ids = {e.id for e in entities}

    nodes = [
        {
            "data": {
                "id": e.id,
                "label": e.name_cn or e.name_en or e.id,
                "name_en": e.name_en,
                "name_abbr": e.name_abbr,
                "type": e.type,
                "confidence": e.confidence,
            }
        }
        for e in entities
    ]

    edges = [
        {
            "data": {
                "id": r.id,
                "source": r.source_entity,
                "target": r.target_entity,
                "label": r.type,
                "confidence": r.confidence,
            }
        }
        for r in relations
        if r.source_entity in entity_ids and r.target_entity in entity_ids
    ]

    return {
        "data": {
            "nodes": nodes,
            "edges": edges,
            "meta": {
                "ontology_id": ontology_id,
                "name": project.name,
                "entity_count": len(nodes),
                "relation_count": len(edges),
                "source": "sqlite",
            }
        }
    }


@router.post("/relations")
def create_relation(
    ontology_id: str,
    body: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_editor)
):
    from app.models.relation import Relation
    import uuid
    _grant(db, current_user, ontology_id, "edit")
    source_entity = body.get("source_entity")
    target_entity = body.get("target_entity")
    if not source_entity or not target_entity:
        raise HTTPException(status_code=422, detail="source_entity and target_entity are required")
    source = db.query(Entity).filter(
        Entity.id == source_entity, Entity.ontology_id == ontology_id
    ).first()
    target = db.query(Entity).filter(
        Entity.id == target_entity, Entity.ontology_id == ontology_id
    ).first()
    if source is None or target is None:
        raise HTTPException(status_code=422, detail="RELATION_ENTITIES_MUST_BELONG_TO_ONTOLOGY")

    def _write():
        relation = Relation(
            id=str(uuid.uuid4()),
            ontology_id=ontology_id,
            source_entity=source_entity,
            target_entity=target_entity,
            type=body.get("type", "关联"),
            properties=body.get("properties", {}),
            confidence=body.get("confidence", 1.0),
        )
        db.add(relation); db.flush()
        return {"data": {"id": relation.id, "source": relation.source_entity, "target": relation.target_entity, "type": relation.type}}
    return OntologyWorkingCopyService.mutate(db, ontology_id=ontology_id, actor_id=current_user.id, operation="relation.create", callback=_write)

@router.delete("/relations/{relation_id}", status_code=204)
def delete_relation(ontology_id: str, relation_id: str, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    _grant(db, current_user, ontology_id, "edit")
    r = db.query(Relation).filter(Relation.id == relation_id, Relation.ontology_id == ontology_id).first()
    if not r:
        raise HTTPException(404, "Not found")
    def _write():
        db.delete(r); db.flush()
    return OntologyWorkingCopyService.mutate(db, ontology_id=ontology_id, actor_id=current_user.id, operation="relation.delete", callback=_write)
