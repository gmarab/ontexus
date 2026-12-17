import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

# ID/numbered-record pattern: a bare letter-prefix+digits code (CUS0001), or
# any name ending in a run of 3+ digits (客户001) — both are the shape of a
# specific record identifier, not a concept/type name, and indicate the LLM
# leaked a per-row instance into the concept-level entities list.
_INSTANCE_ID_PATTERN = re.compile(r"^[A-Za-z]+\d+$")
_INSTANCE_TRAILING_DIGITS_PATTERN = re.compile(r"\d{3,}$")


def _looks_like_instance_id(name: str) -> bool:
    return bool(_INSTANCE_ID_PATTERN.match(name)) or bool(_INSTANCE_TRAILING_DIGITS_PATTERN.search(name))


class Severity(str, Enum):
    FATAL = "fatal"
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass
class ValidationIssue:
    """`message` is an English fallback: the UI translates `code`, filling the
    text with the values in `location` (see `extract.issue` in the locales)."""
    severity: Severity
    code: str
    message: str
    location: Optional[dict] = None


@dataclass
class ValidationReport:
    issues: list = field(default_factory=list)

    def add(self, severity: Severity, code: str, message: str, location: Optional[dict] = None):
        self.issues.append(ValidationIssue(severity=severity, code=code, message=message, location=location))

    def has_fatal(self) -> bool:
        return any(i.severity == Severity.FATAL for i in self.issues)

    def has_errors(self) -> bool:
        return any(i.severity == Severity.ERROR for i in self.issues)

    def to_dict(self) -> dict:
        by_severity: dict = {}
        for issue in self.issues:
            s = issue.severity.value
            entry: dict = {"code": issue.code, "message": issue.message}
            if issue.location:
                entry["location"] = issue.location
            by_severity.setdefault(s, []).append(entry)
        return {
            "has_fatal": self.has_fatal(),
            "has_errors": self.has_errors(),
            "total_issues": len(self.issues),
            "by_severity": by_severity,
        }

    def to_summary(self) -> str:
        fatals = [i for i in self.issues if i.severity == Severity.FATAL]
        errors = [i for i in self.issues if i.severity == Severity.ERROR]
        if fatals:
            return f"[FATAL] {fatals[0].message}"
        if errors:
            msgs = "; ".join(i.message for i in errors[:3])
            suffix = f" ({len(errors)} errors in total)" if len(errors) > 3 else ""
            return msgs + suffix
        return "Validation passed"


class PostHarnessValidator:
    # Default allowed entity types — prompt-agnostic base set
    DEFAULT_ALLOWED_TYPES = {
        "Supplier", "Product", "Material", "Warehouse", "Document",
        "Category", "Process", "ProductionLine", "PurchasingOrder",
        "CustomerOrder", "Organization", "Facility", "Concept",
        "Disease", "Drug", "Symptom", "Treatment", "RiskFactor", "Pathogenesis", "Subtype", "Scale", "Examination", "NonDrugTreatment", "FAQ", "DiagnosisCriteria", "FollowupQuestion", "DiversionRule", "ClinicalFocus",
        "Asset", "Liability", "Revenue", "Expense",
        "Subject", "Right", "Obligation",
        "Course", "Knowledge", "Skill",
    }

    def validate(self, data: dict, allowed_types: Optional[set] = None) -> ValidationReport:
        report = ValidationReport()
        self._structure_check(data, report)
        if report.has_fatal():
            return report
        self._field_check(data, report)
        self._reference_check(data, report)
        self._dedup_check(data, report)
        self._instance_leakage_check(data, report)
        self._type_check(data, report, allowed_types or self.DEFAULT_ALLOWED_TYPES)
        self._action_shape_check(data, report)    # Fix 3: Action component shape validation
        self._linked_ref_check(data, report)      # Fix 3: semantic reference integrity
        return report

    # ── 1. Structure ────────────────────────────────────────────────────────
    def _structure_check(self, data: dict, report: ValidationReport):
        if not isinstance(data, dict):
            report.add(Severity.FATAL, "INVALID_STRUCTURE", "The LLM output is not a valid JSON object")
            return
        entities = data.get("entities")
        if not isinstance(entities, list):
            report.add(Severity.FATAL, "MISSING_ENTITIES", "The entities field is missing or is not an array")
            return
        if len(entities) == 0:
            report.add(Severity.FATAL, "EMPTY_ENTITIES",
                       "The LLM extracted no entities: check the prompt or the document content")
        for field_name in ("relations", "logic_rules", "actions"):
            val = data.get(field_name)
            if val is not None and not isinstance(val, list):
                report.add(Severity.ERROR, f"INVALID_{field_name.upper()}",
                           f"The {field_name} field must be an array")

    # ── 2. Required fields ──────────────────────────────────────────────────
    def _field_check(self, data: dict, report: ValidationReport):
        for i, e in enumerate(data.get("entities", [])):
            if not isinstance(e, dict):
                continue
            name = e.get("name_cn") or f"#{i}"
            if not e.get("name_cn"):
                report.add(Severity.ERROR, "ENTITY_MISSING_NAME",
                           f"Entity #{i} has no name_cn", {"index": i})
            if not e.get("type"):
                report.add(Severity.ERROR, "ENTITY_MISSING_TYPE",
                           f'Entity "{name}" has no type', {"name": name})
            props = e.get("properties") or {}
            if not isinstance(props, dict) or len(props) == 0:
                report.add(Severity.WARNING, "ENTITY_MISSING_PROPS",
                           f'Entity "{name}" has no properties', {"name": name})

        for i, r in enumerate(data.get("relations", [])):
            if not isinstance(r, dict):
                continue
            for fn in ("source", "target", "type"):
                if not r.get(fn):
                    report.add(Severity.ERROR, f"RELATION_MISSING_{fn.upper()}",
                               f"Relation #{i} has no {fn}", {"index": i})

        for i, rule in enumerate(data.get("logic_rules", [])):
            if not isinstance(rule, dict):
                continue
            if not rule.get("name_cn"):
                report.add(Severity.ERROR, "LOGIC_MISSING_NAME",
                           f"Logic rule #{i} has no name_cn", {"index": i})
            linked = rule.get("linked_entities") or []
            if not linked:
                name = rule.get("name_cn", f"#{i}")
                report.add(Severity.WARNING, "LOGIC_NO_LINKED_ENTITIES",
                           f'Logic rule "{name}" has no linked_entities', {"name": name})

        for i, action in enumerate(data.get("actions", [])):
            if not isinstance(action, dict):
                continue
            name = action.get("name_cn", f"#{i}")
            if not action.get("name_cn"):
                report.add(Severity.ERROR, "ACTION_MISSING_NAME",
                           f"Action #{i} has no name_cn", {"index": i})
            if not (action.get("linked_logic_names") or action.get("linked_logic_ids")):
                report.add(Severity.WARNING, "ACTION_NO_LOGIC_LINK",
                           f'Action "{name}" is not linked to any logic rule', {"name": name})
            if not action.get("rules"):
                report.add(Severity.WARNING, "ACTION_NO_RULES",
                           f'Action "{name}" has no rules (edits to apply to the ontology)', {"name": name})

    # ── 3. Reference integrity ──────────────────────────────────────────────
    def _reference_check(self, data: dict, report: ValidationReport):
        entity_names = {
            e["name_cn"] for e in data.get("entities", [])
            if isinstance(e, dict) and e.get("name_cn")
        }
        for i, r in enumerate(data.get("relations", [])):
            if not isinstance(r, dict):
                continue
            for direction, field_name in (("source", "source"), ("target", "target")):
                val = r.get(field_name)
                if val and val not in entity_names:
                    report.add(Severity.ERROR, f"BROKEN_REF_{direction.upper()}",
                               f'Relation #{i}: {field_name} "{val}" is not in entities',
                               {"index": i, "missing": val})

    # ── 4. Deduplication (mutates data in-place) ────────────────────────────
    def _dedup_check(self, data: dict, report: ValidationReport):
        # Entities: dedup by (name_cn, type)
        seen_ents: set = set()
        new_ents = []
        for e in data.get("entities", []):
            if not isinstance(e, dict):
                continue
            key = (e.get("name_cn"), e.get("type"))
            if key in seen_ents:
                report.add(Severity.WARNING, "ENTITY_DUPLICATE",
                           f'Duplicate entity "{key[0]}" (type={key[1]}): only the first one was kept',
                           {"name_cn": key[0], "type": key[1]})
            else:
                seen_ents.add(key)
                new_ents.append(e)
        data["entities"] = new_ents

        # Relations: dedup by (source, type, target)
        seen_rels: set = set()
        new_rels = []
        for r in data.get("relations", []):
            if not isinstance(r, dict):
                continue
            key = (r.get("source"), r.get("type"), r.get("target"))
            if key in seen_rels:
                report.add(Severity.WARNING, "RELATION_DUPLICATE",
                           f"Duplicate relation ({key[0]})-[{key[1]}]→({key[2]}): removed",
                           {"source": key[0], "type": key[1], "target": key[2]})
            else:
                seen_rels.add(key)
                new_rels.append(r)
        data["relations"] = new_rels

    # ── 4b. Instance leakage (record-shaped names in entities) ──────────────
    def _instance_leakage_check(self, data: dict, report: ValidationReport):
        for e in data.get("entities", []):
            if not isinstance(e, dict):
                continue
            name = e.get("name_cn") or ""
            if name and _looks_like_instance_id(name):
                report.add(Severity.WARNING, "ENTITY_LOOKS_LIKE_INSTANCE",
                           f'Entity "{name}" looks like a record identifier: it should be an instance, not a concept',
                           {"name_cn": name})

    # ── 6. Structural shape check on Action components ─────────────────────
    def _action_shape_check(self, data: dict, report: ValidationReport):
        list_fields = ("parameters", "rules", "submission_criteria", "side_effects")
        for action in data.get("actions", []):
            if not isinstance(action, dict):
                continue
            name = action.get("name_cn", "?")
            for field_name in list_fields:
                val = action.get(field_name)
                if val is not None and not isinstance(val, list):
                    report.add(
                        Severity.ERROR, "ACTION_MALFORMED_FIELD",
                        f'Action "{name}": {field_name} must be an array',
                        {"name": name, "field": field_name},
                    )

    # ── 7. Semantic reference integrity ────────────────────────────────────
    def _linked_ref_check(self, data: dict, report: ValidationReport):
        """Check that linked_entities / linked_logic_names point to real items."""
        entity_names = {
            e["name_cn"] for e in data.get("entities", [])
            if isinstance(e, dict) and e.get("name_cn")
        }
        logic_names = {
            r["name_cn"] for r in data.get("logic_rules", [])
            if isinstance(r, dict) and r.get("name_cn")
        }

        for rule in data.get("logic_rules", []):
            if not isinstance(rule, dict):
                continue
            rname = rule.get("name_cn", "?")
            for ent in rule.get("linked_entities", []):
                if ent and ent not in entity_names:
                    report.add(
                        Severity.WARNING, "LOGIC_BROKEN_ENTITY_REF",
                        f'Logic rule "{rname}": linked entity "{ent}" is not in entities',
                        {"rule": rname, "missing": ent},
                    )

        for action in data.get("actions", []):
            if not isinstance(action, dict):
                continue
            aname = action.get("name_cn", "?")
            for ent in action.get("linked_entities", []):
                if ent and ent not in entity_names:
                    report.add(
                        Severity.WARNING, "ACTION_BROKEN_ENTITY_REF",
                        f'Action "{aname}": linked entity "{ent}" is not in entities',
                        {"action": aname, "missing": ent},
                    )
            for lname in action.get("linked_logic_names", []):
                if lname and lname not in logic_names:
                    report.add(
                        Severity.WARNING, "ACTION_BROKEN_LOGIC_REF",
                        f'Action "{aname}": linked logic rule "{lname}" is not in logic_rules',
                        {"action": aname, "missing": lname},
                    )

    # ── 5. Type whitelist ───────────────────────────────────────────────────
    def _type_check(self, data: dict, report: ValidationReport, allowed_types: set):
        custom_count = 0
        total = len([e for e in data.get("entities", []) if isinstance(e, dict)])
        for e in data.get("entities", []):
            if not isinstance(e, dict):
                continue
            etype = e.get("type", "")
            if etype and etype not in allowed_types:
                custom_count += 1
                report.add(Severity.INFO, "UNKNOWN_ENTITY_TYPE",
                           f'Entity "{e.get("name_cn", "?")}": type "{etype}" is not one of the preset types',
                           {"name_cn": e.get("name_cn"), "type": etype})
        if total > 0 and custom_count / total > 0.5:
            report.add(Severity.WARNING, "HIGH_CUSTOM_TYPE_RATIO",
                       f"{custom_count}/{total} entities use a type that is not preset: consider updating the prompt",
                       {"custom": custom_count, "total": total})
