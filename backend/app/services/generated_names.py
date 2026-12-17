"""Names of generated logic rules and actions, which also identify their rows."""
from sqlalchemy.orm import Session

from app.i18n import tr_content, variants


def generated_name(db: Session, ontology_id: str, key: str, **values) -> str:
    """Name `key` in the content language, adopting the rows saved in another one.

    The builders look their rows up by name, so after a language change a row
    must be renamed first or it would be generated a second time. Does not
    commit: the rename belongs to the caller's transaction.
    """
    from app.models.action import Action
    from app.models.logic import LogicRule
    from app.models.v2.action import OntologyActionType
    from app.models.v2.logic import OntologyLogicRule

    name = tr_content(key, **values)
    others = [v for v in variants(key, **values) if v != name]
    legacy, v2 = (LogicRule, OntologyLogicRule) if key.startswith("rule.") else (Action, OntologyActionType)
    db.flush()  # the sessions run with autoflush off
    for model, column in ((legacy, "name_cn"), (v2, "name")):
        rows = db.query(model).filter(
            model.ontology_id == ontology_id, getattr(model, column).in_([name, *others]),
        ).all()
        if rows and not any(getattr(row, column) == name for row in rows):
            row = min(rows, key=lambda r: others.index(getattr(r, column)))
            setattr(row, column, name)
            if model is legacy:
                row.name_en = name.replace(": ", "_").replace(" ", "_")
    db.flush()
    return name
