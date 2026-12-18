"""Output-language rule shared by every prompt that generates ontology text.

The prompts themselves are written once, in English. The language of what the
model *writes* is decided here: by default the language of the source content,
or a fixed one when `LLM_OUTPUT_LANGUAGE` is set (e.g. `Italian`).
"""
from app.config import settings


def output_language_rule(
    source: str = "document", *, ontology_fields: bool = False, language: str | None = None,
) -> str:
    """Prompt block stating which language to write in.

    `source` names the content whose language is followed in automatic mode.
    `ontology_fields` adds the rules for the extraction JSON, where `name_cn`
    is a legacy key holding the primary name in any language.
    `language` (e.g. `Italian`) fixes the language for text written for one user,
    such as a report shown in their UI; it wins over `LLM_OUTPUT_LANGUAGE`.
    """
    language = (language or settings.llm_output_language).strip()
    if language and language.lower() != "auto":
        target = (
            f"Write all generated text in {language}, whatever the language of the {source}. "
            "This overrides any other language instruction."
        )
    else:
        target = (
            f"Write all generated text in the main language of the {source}. These instructions are in "
            "English, but that does not make English the output language. Only use another language if "
            "the instructions explicitly ask for one."
        )
    rule = (
        "[OUTPUT LANGUAGE]\n"
        f"{target}\n"
        "Never translate JSON keys, enumerated values, relation types or identifiers."
    )
    if ontology_fields:
        rule += (
            "\n`name_cn` is a legacy key: it holds the primary name in the output language and does NOT "
            "ask for a Chinese name. `name_en` is always the English name.\n"
            "Every reference to another item (source, target, entity_type, linked_entities, "
            "linked_logic_names) must repeat that item's name_cn exactly, character for character."
        )
    return rule
