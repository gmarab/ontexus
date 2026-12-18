"""
ReAct 本体质量审查 Agent

使用 LLM tool calling 多步推理，检查本体的语义质量问题。
支持 OpenAI 和 Anthropic 两种 provider，适配各自的 tool calling 格式差异。
"""

import json
import uuid
from typing import Callable

from app.i18n import LANGUAGE_NAMES
from app.services.output_language import output_language_rule

# ── 预置领域关系模式（用于 find_missing_relations 工具的规则推断）──────────
DOMAIN_RELATION_PATTERNS = [
    ("Supplier", "Organization", "IS-A"),
    ("Supplier", "RawMaterial", "supply"),
    ("RawMaterial", "Component", "PART-OF"),
    ("Component", "Product", "PART-OF"),
    ("Disease", "Symptom", "causes"),
    ("Drug", "Disease", "treats"),
    ("Drug", "Symptom", "treats"),
    ("Patient", "Disease", "INSTANCE-OF"),
    ("Doctor", "Patient", "treats"),
    ("Hospital", "Department", "PART-OF"),
    ("Organization", "Employee", "PART-OF"),
    ("Process", "Step", "PART-OF"),
    ("Rule", "Entity", "APPLIES_TO"),
    ("Action", "Rule", "GOVERNED_BY"),
    ("Category", "Item", "PART-OF"),
]

SYSTEM_PROMPT = """You are an ontology quality auditor. Your task is to check the given ontology systematically for semantic quality problems, reasoning in several steps.

You can call these tools:
- get_ontology_summary: ontology statistics (number of entities, type distribution, relation density, etc.)
- list_isolated_entities: entities that take part in no relation
- check_relation_refs: checks that the source/target of every relation resolves to a known entity
- check_logic_refs: checks that the linked_entities of every logic rule point to known entities
- check_action_refs: checks that the linked_entities and linked_logic_ids of every action can be resolved
- get_entity_coverage: share of entities of each type that take part in relations, to find types with low coverage
- find_missing_relations: infers from the entity types whether obvious relations are missing
- submit_findings: submits the final result (calling this tool ends the audit)

Strategy:
1. Call get_ontology_summary first to understand the overall size
2. Call the checking tools one after another to find problems
3. Follow up on the problems you find (e.g. isolated entities → find_missing_relations)
4. Once you have enough information, call submit_findings with your conclusions

Format of each finding:
{
  "severity": "critical | warning | info",
  "category": "isolated_entity | broken_ref | missing_relation | low_coverage | action_unreachable | other",
  "title": "short title (at most 12 words)",
  "description": "detailed description and suggested fix",
  "affected_items": ["names of the affected entities/rules/actions"]
}

Always end the audit by calling submit_findings; do not write your conclusions as plain text."""


# ── 工具定义 ──────────────────────────────────────────────────────────────────

def _tools_for_openai() -> list:
    base = _tool_definitions()
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            }
        }
        for t in base
    ]


def _tools_for_anthropic() -> list:
    return _tool_definitions()


def _tool_definitions() -> list:
    return [
        {
            "name": "get_ontology_summary",
            "description": "Ontology statistics: number of entities, type distribution, number of relations, relation density, estimated number of isolated entities",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "list_isolated_entities",
            "description": "Lists the isolated entities that appear in no relation (as source or target), with name_cn and type",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "check_relation_refs",
            "description": "Checks that the source/target entity IDs of all relations belong to known entities and returns the broken relations",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "check_logic_refs",
            "description": "Checks that the names in the linked_entities of all logic rules point to known entities and returns the broken references",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "check_action_refs",
            "description": "Checks that the linked_entities and linked_logic_ids of all actions can be resolved and returns the broken ones",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "get_entity_coverage",
            "description": "Computes, for each entity type, the share of entities that take part in relations and returns the types below 50% with their entities",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "find_missing_relations",
            "description": "Given a list of entity names, infers from preset domain patterns which entities may lack a relation between them",
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "name_cn of the entities to check",
                    }
                },
                "required": ["entity_names"],
            },
        },
        {
            "name": "submit_findings",
            "description": "Submits the final audit result; calling this tool ends the audit",
            "input_schema": {
                "type": "object",
                "properties": {
                    "findings": {
                        "type": "array",
                        "description": "List of findings",
                        "items": {
                            "type": "object",
                            "properties": {
                                "severity": {"type": "string", "enum": ["critical", "warning", "info"]},
                                "category": {"type": "string"},
                                "title": {"type": "string"},
                                "description": {"type": "string"},
                                "affected_items": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["severity", "category", "title", "description", "affected_items"],
                        },
                    }
                },
                "required": ["findings"],
            },
        },
    ]


# ── 工具执行（纯 Python，不调用 LLM）────────────────────────────────────────

def _execute_tool(tool_name: str, tool_args: dict, snapshot: dict) -> str:
    entities = snapshot["entities"]
    relations = snapshot["relations"]
    logic_rules = snapshot["logic_rules"]
    actions = snapshot["actions"]

    entity_ids = {e["id"] for e in entities}
    entity_names = {e["name_cn"] for e in entities}
    logic_ids = {r["id"] for r in logic_rules}

    if tool_name == "get_ontology_summary":
        in_relation = set()
        for rel in relations:
            in_relation.add(rel["source_entity"])
            in_relation.add(rel["target_entity"])
        isolated_count = sum(1 for e in entities if e["id"] not in in_relation)

        type_dist: dict = {}
        for e in entities:
            t = e.get("type") or "Unknown"
            type_dist[t] = type_dist.get(t, 0) + 1

        n = len(entities)
        density = round(len(relations) / (n * (n - 1)), 4) if n > 1 else 0

        return json.dumps({
            "entity_count": n,
            "relation_count": len(relations),
            "logic_rule_count": len(logic_rules),
            "action_count": len(actions),
            "type_distribution": type_dist,
            "relation_density": density,
            "isolated_entity_count": isolated_count,
        }, ensure_ascii=False)

    elif tool_name == "list_isolated_entities":
        in_relation = set()
        for rel in relations:
            in_relation.add(rel["source_entity"])
            in_relation.add(rel["target_entity"])
        isolated = [
            {"name_cn": e["name_cn"], "type": e.get("type", "Unknown")}
            for e in entities if e["id"] not in in_relation
        ]
        return json.dumps({"isolated_entities": isolated, "count": len(isolated)}, ensure_ascii=False)

    elif tool_name == "check_relation_refs":
        broken = []
        for rel in relations:
            issues = []
            if rel["source_entity"] not in entity_ids:
                issues.append(f"source '{rel['source_name']}' does not exist")
            if rel["target_entity"] not in entity_ids:
                issues.append(f"target '{rel['target_name']}' does not exist")
            if issues:
                broken.append({
                    "relation_type": rel["type"],
                    "source": rel["source_name"],
                    "target": rel["target_name"],
                    "issues": issues,
                })
        return json.dumps({"broken_relations": broken, "count": len(broken)}, ensure_ascii=False)

    elif tool_name == "check_logic_refs":
        broken = []
        for rule in logic_rules:
            missing = [e for e in rule.get("linked_entities", []) if e not in entity_names]
            if missing:
                broken.append({"rule_name": rule["name_cn"], "missing_entities": missing})
        return json.dumps({"broken_logic_refs": broken, "count": len(broken)}, ensure_ascii=False)

    elif tool_name == "check_action_refs":
        broken = []
        for action in actions:
            missing_entities = [e for e in action.get("linked_entities", []) if e not in entity_names]
            missing_logic = [lid for lid in action.get("linked_logic_ids", []) if lid not in logic_ids]
            if missing_entities or missing_logic:
                broken.append({
                    "action_name": action["name_cn"],
                    "missing_entities": missing_entities,
                    "missing_logic_ids": missing_logic,
                })
        return json.dumps({"broken_action_refs": broken, "count": len(broken)}, ensure_ascii=False)

    elif tool_name == "get_entity_coverage":
        in_relation: dict = {}
        for rel in relations:
            in_relation[rel["source_entity"]] = True
            in_relation[rel["target_entity"]] = True

        by_type: dict = {}
        for e in entities:
            t = e.get("type") or "Unknown"
            if t not in by_type:
                by_type[t] = {"total": 0, "in_relation": 0, "names": []}
            by_type[t]["total"] += 1
            if e["id"] in in_relation:
                by_type[t]["in_relation"] += 1
            else:
                by_type[t]["names"].append(e["name_cn"])

        low_coverage = []
        for t, stats in by_type.items():
            rate = stats["in_relation"] / stats["total"] if stats["total"] > 0 else 0
            if rate < 0.5:
                low_coverage.append({
                    "type": t,
                    "total": stats["total"],
                    "in_relation": stats["in_relation"],
                    "coverage_rate": round(rate, 2),
                    "isolated_names": stats["names"][:10],
                })
        return json.dumps({"low_coverage_types": low_coverage}, ensure_ascii=False)

    elif tool_name == "find_missing_relations":
        names = tool_args.get("entity_names", [])
        name_to_type = {e["name_cn"]: e.get("type", "") for e in entities}
        existing_pairs = {(rel["source_name"], rel["target_name"]) for rel in relations}

        suggestions = []
        for name_a in names:
            type_a = name_to_type.get(name_a, "")
            for name_b in names:
                if name_a == name_b:
                    continue
                type_b = name_to_type.get(name_b, "")
                for ta, tb, rel_type in DOMAIN_RELATION_PATTERNS:
                    if ta.lower() in type_a.lower() and tb.lower() in type_b.lower():
                        if (name_a, name_b) not in existing_pairs:
                            suggestions.append({
                                "from": name_a, "to": name_b,
                                "suggested_type": rel_type,
                                "reason": f"{type_a} → {rel_type} → {type_b} is a common pattern",
                            })
        return json.dumps({"suggested_relations": suggestions[:20]}, ensure_ascii=False)

    elif tool_name == "submit_findings":
        return json.dumps({"status": "accepted", "count": len(tool_args.get("findings", []))})

    return json.dumps({"error": f"Unknown tool: {tool_name}"})


# ── LLM 调用（OpenAI / Anthropic 各自实现）──────────────────────────────────

def _call_openai_with_tools(api_key: str, api_base: str | None, model_name: str,
                             system: str, turns: list) -> dict:
    import openai
    kwargs: dict = {"api_key": api_key}
    if api_base:
        kwargs["base_url"] = api_base
    client = openai.OpenAI(**kwargs)

    messages = [{"role": "system", "content": system}]
    for turn in turns:
        if turn["role"] == "tool_result":
            messages.append({
                "role": "tool",
                "tool_call_id": turn["tool_call_id"],
                "content": turn["content"],
            })
        elif turn["role"] == "assistant_tool_call":
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": turn["tool_call_id"],
                    "type": "function",
                    "function": {
                        "name": turn["tool_name"],
                        "arguments": json.dumps(turn["tool_args"]),
                    },
                }],
            }
            if turn.get("reasoning_content"):
                msg["reasoning_content"] = turn["reasoning_content"]
            messages.append(msg)
        else:
            messages.append({"role": turn["role"], "content": turn["content"]})

    resp = client.chat.completions.create(
        model=model_name,
        messages=messages,
        tools=_tools_for_openai(),
        tool_choice="auto",
        max_tokens=4096,
        timeout=120,
    )

    choice = resp.choices[0]

    # Extract reasoning_content if present (DeepSeek thinking mode etc.)
    reasoning_content = None
    if hasattr(choice.message, 'reasoning_content'):
        reasoning_content = choice.message.reasoning_content
    elif choice.message.model_extra and 'reasoning_content' in choice.message.model_extra:
        reasoning_content = choice.message.model_extra['reasoning_content']

    if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
        tc = choice.message.tool_calls[0]
        try:
            args = json.loads(tc.function.arguments)
        except Exception:
            args = {}
        return {
            "type": "tool_call",
            "tool_name": tc.function.name,
            "tool_args": args,
            "tool_call_id": tc.id,
            "thought": choice.message.content or "",
            "reasoning_content": reasoning_content,
        }

    return {"type": "text", "content": choice.message.content or "", "reasoning_content": reasoning_content}


def _call_anthropic_with_tools(api_key: str, model_name: str,
                                system: str, turns: list) -> dict:
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)

    messages: list = []
    i = 0
    while i < len(turns):
        turn = turns[i]
        if turn["role"] == "user":
            messages.append({"role": "user", "content": turn["content"]})
        elif turn["role"] == "assistant_tool_call":
            messages.append({
                "role": "assistant",
                "content": [
                    *([{"type": "text", "text": turn.get("thought", "")}] if turn.get("thought") else []),
                    {
                        "type": "tool_use",
                        "id": turn["tool_call_id"],
                        "name": turn["tool_name"],
                        "input": turn["tool_args"],
                    },
                ],
            })
            # Anthropic requires tool_result immediately after tool_use in a user message
            if i + 1 < len(turns) and turns[i + 1]["role"] == "tool_result":
                nxt = turns[i + 1]
                messages.append({
                    "role": "user",
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": nxt["tool_call_id"],
                        "content": nxt["content"],
                    }],
                })
                i += 1
        i += 1

    resp = client.messages.create(
        model=model_name,
        max_tokens=4096,
        system=system,
        messages=messages,
        tools=_tools_for_anthropic(),
    )

    thought = ""
    for block in resp.content:
        if hasattr(block, "type") and block.type == "text":
            thought = block.text
        if hasattr(block, "type") and block.type == "tool_use":
            return {
                "type": "tool_call",
                "tool_name": block.name,
                "tool_args": block.input,
                "tool_call_id": block.id,
                "thought": thought,
            }

    text = " ".join(
        block.text for block in resp.content
        if hasattr(block, "type") and block.type == "text"
    )
    return {"type": "text", "content": text}


# ── 主入口 ───────────────────────────────────────────────────────────────────

def run_react_audit(
    ontology_snapshot: dict,
    model_config: dict,
    model_name: str,
    on_step: Callable[[int, int], None] | None = None,
    on_trace_step: Callable[[list], None] | None = None,
    max_steps: int = 12,
    language: str | None = None,
) -> tuple[list, list]:
    """
    Run the ReAct audit loop.
    `language` is the UI language code (it/en/zh) of the user who asked for the
    audit: the findings are a report for them, so they are written in it.
    Returns (findings, trace).
    """
    provider = model_config.get("provider", "openai")
    api_key = model_config["api_key"]
    api_base = model_config.get("api_base")

    summary_str = _execute_tool("get_ontology_summary", {}, ontology_snapshot)

    turns: list = [
        {
            "role": "user",
            "content": f"Start the ontology quality audit. Basic information:\n{summary_str}\n\nCheck all quality dimensions systematically and finish by calling submit_findings.",
        }
    ]

    language_rule = output_language_rule(
        'entity, rule and action names of the ontology', language=LANGUAGE_NAMES.get(language or ""),
    )
    system_prompt = (
        f"{SYSTEM_PROMPT}\n\n{language_rule}\n"
        "This applies to the title and description of every finding. Quote the names of "
        "entities, rules and actions exactly as they appear in the ontology, without translating them."
    )

    trace: list = []
    findings: list = []

    for step in range(max_steps):
        if on_step:
            on_step(step, max_steps)

        try:
            if provider == "anthropic":
                response = _call_anthropic_with_tools(api_key, model_name, system_prompt, turns)
            else:
                response = _call_openai_with_tools(api_key, api_base, model_name, system_prompt, turns)
        except Exception as e:
            trace.append({"step": step, "error": str(e)})
            if on_trace_step:
                on_trace_step(trace)
            break

        if response["type"] == "tool_call":
            tool_name = response["tool_name"]
            tool_args = response["tool_args"]
            tool_call_id = response.get("tool_call_id", str(uuid.uuid4()))
            thought = response.get("thought", "")

            observation = _execute_tool(tool_name, tool_args, ontology_snapshot)

            trace.append({
                "step": step,
                "thought": thought,
                "tool_name": tool_name,
                "tool_args": tool_args,
                "observation": observation,
            })
            if on_trace_step:
                on_trace_step(trace)

            turns.append({
                "role": "assistant_tool_call",
                "tool_name": tool_name,
                "tool_args": tool_args,
                "tool_call_id": tool_call_id,
                "thought": thought,
                "reasoning_content": response.get("reasoning_content"),

            })
            turns.append({
                "role": "tool_result",
                "tool_call_id": tool_call_id,
                "content": observation,
            })

            if tool_name == "submit_findings":
                findings = tool_args.get("findings", [])
                break

        else:
            trace.append({"step": step, "text": response.get("content", "")})
            if on_trace_step:
                on_trace_step(trace)
            break

    return findings, trace
