"""The UI translates validation issues from `code` + `location`, so every issue
must carry the values its text needs; `message` is only an English fallback."""
import re

from app.engine.post_harness.validator import PostHarnessValidator


def _issues(data):
    return {i.code: i for i in PostHarnessValidator().validate(data).issues}


def test_issues_carry_their_values_and_no_chinese_text():
    entity = {"name_cn": "Diver", "type": "Custom", "properties": {"a": "b"}}
    relation = {"source": "Diver", "type": "uses", "target": "Tank"}
    issues = _issues({
        "entities": [entity, dict(entity), {"name_cn": "CUS0001"}, {}],
        "relations": [relation, dict(relation), {}],
        "logic_rules": [{"name_cn": "Gas", "linked_entities": ["SAC"]}, {}],
        "actions": [{"name_cn": "Plan", "rules": "x", "linked_entities": ["SAC"], "linked_logic_names": ["No"]}, {}],
    })
    assert issues["LOGIC_BROKEN_ENTITY_REF"].location == {"rule": "Gas", "missing": "SAC"}
    assert issues["RELATION_DUPLICATE"].location == relation
    assert "ACTION_MALFORMED_FIELD" in issues
    assert all(i.location for i in issues.values())
    assert not [i.message for i in issues.values() if re.search(r"[\u4e00-\u9fff]", i.message)]


def test_custom_type_ratio_carries_counts():
    issues = _issues({"entities": [{"name_cn": "Diver", "type": "Custom", "properties": {"a": "b"}}]})
    assert issues["HIGH_CUSTOM_TYPE_RATIO"].location == {"custom": 1, "total": 1}
