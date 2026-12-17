from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from app.deps import get_db, get_current_user, require_editor
from app.models.prompt import Prompt
from app.models.extraction_task import ExtractionTask
from app.models.user import User
from app.models.model_config import ModelConfig
from app.schemas.prompt import PromptCreate, PromptUpdate, PromptOut
import uuid

router = APIRouter()

# The templates are written once, in English, and work for documents in any
# language: the output language is decided by `output_language_rule`, which the
# extraction service appends to whichever prompt is used.
#
# Shared instruction blocks (Palantir Ontology Functions/Action model) so every
# domain template asks the LLM for the same typed structure instead of an
# ad-hoc IF-THEN string or a guessed Python function body.
_LOGIC_INSTRUCTIONS = """[LOGIC RULES / Functions] Classify each rule following the Palantir Ontology Functions model. function_type must be one of:
- derived_property: computes a new property from existing ones in real time; definition holds the expression, e.g. "delay_minutes = actual_departure - scheduled_departure"
- aggregation: a statistic across objects; definition holds the aggregation expression, e.g. "AVG(Flight.delay_minutes) GROUP BY airline"
- complex_edit: logic that edits several objects when triggered; definition describes the concrete edit steps
- external_query: queries an external system to enrich the ontology; definition describes the system and what is queried
Do not output old-style IF-THEN natural-language "formulas". Every rule must fill in linked_entities (name_cn of the 1-5 directly related entities); it must not be empty."""

_ACTION_INSTRUCTIONS = """[ACTIONS] Extract the four components of the Palantir Ontology Action model:
- parameters: list of typed input fields, e.g. [{"name": "field_name", "type": "object_reference|string|number|boolean|enum|date", "description": "explanation"}]
- rules: the edits made to the ontology, e.g. [{"operation": "Modify|Create Object|Delete Object|Create Link|Delete Link", "target": "Entity.field", "value": "value or its source"}]
- submission_criteria: list of precondition expressions; the action cannot be submitted unless they hold, e.g. ["new_flight.status != Cancelled", "current_user.role in [agent, supervisor]"]
- side_effects: external effects triggered after execution, e.g. [{"type": "Notification|Webhook", "target": "...", "detail": "..."}]
Do not output an old-style natural-language execution_rule or function_code in Python. Every action must fill in linked_entities and linked_logic_names."""

# Relations with a vague or non-English type are discarded after extraction
# (see VAGUE_RELATION_TYPES), so the templates must never ask for one.
_RELATION_TYPE_RULE = (
    "Relation types must be specific and in English. Never use vague types such as "
    "\"related_to\", \"associated_with\" or \"关联\": relations with a vague type are discarded."
)


def _output_format(entity_types: str, relation_types: str, *, abbreviation: bool = False) -> str:
    """JSON skeleton shared by the full domain templates."""
    abbr = '"name_abbr": "abbreviation, if any", ' if abbreviation else ""
    return """Return JSON only, with no extra text:
{
  "entities": [{"name_cn": "entity name", """ + abbr + """"name_en": "EnglishName", "type": \"""" + entity_types + """\", "description": "description", "properties": {"property name": "value"}, "confidence": 0.9}],
  "relations": [{"source": "name_cn of entity A", "target": "name_cn of entity B", "type": \"""" + relation_types + """\", "confidence": 0.85}],
  "logic_rules": [{"name_cn": "rule name", "name_en": "RuleName", "function_type": "derived_property|aggregation|complex_edit|external_query", "definition": "expression or description", "description": "description", "confidence": 0.9, "linked_entities": ["entity name_cn"]}],
  "actions": [{"name_cn": "action name", "name_en": "ActionName", "parameters": [{"name": "field_name", "type": "object_reference", "description": "explanation"}], "rules": [{"operation": "Modify", "target": "Entity.field", "value": "new value"}], "submission_criteria": ["precondition expression"], "side_effects": [{"type": "Notification", "target": "recipient", "detail": "message"}], "description": "description", "confidence": 0.9, "linked_entities": ["entity name_cn"], "linked_logic_names": ["logic rule name_cn"]}]
}"""


BUILTIN_PROMPTS = [
    {"name": "General Ontology Extraction", "domain": "其他", "content": """You are an ontology engineering expert. Extract the ontology described by the document below.

Entity types: Organization, Product, Material, Category, Document (documents, orders), Process, Facility, Concept

Relation types: IS-A, PART-OF, INSTANCE-OF, supply, stores, processes, or another specific English type when none of these fits

Extraction discipline (mandatory):
- Extract only the core concepts directly related to the subject of the document; skip passing mentions and noise (slogans, copyright lines, purely numeric paragraphs, file names)
- Give every entity a one-sentence description grounded in this document (used for disambiguation). When the same concept is written in several ways (including side-by-side translations), keep a single canonical entity; never create duplicate entities for synonyms
- """ + _RELATION_TYPE_RULE + """
- The source and target of every relation must be the name_cn of an extracted entity; never reference an entity you did not extract
- Pay special attention to hierarchical relations between concepts (IS-A, PART-OF)

Every entity must fill in properties (at most 3 key properties, never empty).

""" + _LOGIC_INSTRUCTIONS + "\n\n" + _ACTION_INSTRUCTIONS + "\n\n" + _output_format(
        "Organization|Product|Material|Category|Document|Process|Facility|Concept",
        "IS-A|PART-OF|INSTANCE-OF|supply|stores|processes")},
    {"name": "Supply Chain Ontology Extraction", "domain": "供应链", "content": """You are an ontology engineering expert in the supply chain domain. Extract the complete supply chain ontology from the document.

[ENTITY TYPES] Identify entities of all of these types:
- Supplier: companies, vendors, partners
- Product: finished goods, semi-finished goods, specific merchandise
- Material: raw materials, auxiliary materials, components
- Warehouse: storage centres, distribution centres, logistics nodes
- Document: purchase orders, contracts, orders and similar documents
- Category: product categories, supplier categories
- Process: production processes, purchasing processes, quality inspection processes

Every entity must fill in properties (at most the 3 most important ones, e.g. rating, capacity, lead time); never omit it.

[RELATION TYPES] Extract as many as the document supports: supply, IS-A, PART-OF, INSTANCE-OF, stores, processes
""" + _RELATION_TYPE_RULE + """

""" + _LOGIC_INSTRUCTIONS + "\n\n" + _ACTION_INSTRUCTIONS + """

Supply chain examples (they show the structure; write the text in the output language):
- Logic: {"name_cn": "Safety stock alert", "name_en": "SafetyStockAlert", "function_type": "derived_property", "definition": "stock_gap = safety_stock - current_stock", "description": "Shortfall when stock drops below the safety level", "confidence": 0.9, "linked_entities": ["Material", "Warehouse"]}
- Action: {"name_cn": "Create purchase request automatically", "name_en": "TriggerPurchaseRequest", "parameters": [{"name": "material", "type": "object_reference", "description": "Material to replenish"}], "rules": [{"operation": "Create Object", "target": "PurchaseOrder", "value": "material=material, qty=safety_stock-current_stock"}], "submission_criteria": ["material.current_stock < material.safety_stock"], "side_effects": [{"type": "Notification", "target": "Purchasing manager", "detail": "Replenishment request created for {material}"}], "description": "Creates a purchase request when stock falls below the safety level", "confidence": 0.9, "linked_entities": ["Material"], "linked_logic_names": ["Safety stock alert"]}

""" + _output_format(
        "Supplier|Product|Material|Warehouse|Document|Category|Process",
        "supply|IS-A|PART-OF|INSTANCE-OF|stores|processes")},
    {"name": "Healthcare Ontology Extraction", "domain": "医疗", "content": """You are an ontology engineering expert in the healthcare domain. Extract the complete healthcare ontology from the document.

[FILE NAME AND MAIN DISEASE ENTITY] (important)
A document section may start with a header line "【来源文件】{file name}". The file name usually looks like:
  1. Post-Traumatic Stress Disorder (PTSD).docx
  2. Generalized Anxiety Disorder (GAD).docx
that is: {number}. {disease name} ({abbreviation}).extension

For each section with such a header, extract exactly 1 main disease entity with type=Disease, whose name and abbreviation **follow that file name**:
1. Remove the extension (.docx etc.) and the leading number
2. name_cn: the disease name only, without parentheses or abbreviation (wrong: Post-Traumatic Stress Disorder (PTSD); right: Post-Traumatic Stress Disorder)
3. name_abbr: the abbreviation in parentheses (e.g. PTSD, GAD, OCD), alongside name_cn and name_en; omit it if there is none
4. If the parentheses contain an alias rather than an abbreviation, leave name_abbr empty; the alias may go in properties.alias
5. name_en: the full English disease name given in the text; if the text does not give it, complete it from medical knowledge. **Never** put the abbreviation in name_en
6. If the file name does not contain a single disease name (e.g. a table of commonly used drugs, a .json file), do not force a main Disease; extract from the text as usual
7. The main disease name_cn must match the name in the file name; do not replace it with a near-synonym used in the text
If there is no header, extract diseases from the text as usual.

[ENTITY TYPES] Identify entities of all of these types:
- Disease: diagnoses, conditions, syndromes
- Drug: medicines, compounds, preparations
- Symptom: signs, symptoms, abnormal test results
- Treatment: therapies, surgery, rehabilitation plans
- Facility: hospitals, departments, clinics
- Category: disease categories, drug categories
- Process: care pathways, medication procedures, surgical procedures
- RiskFactor: age, genetics, obesity, smoking, high-salt diet
- Pathogenesis: disease mechanisms, pathophysiological processes
- Subtype: disease subtypes, variants, complications
- Scale: disease scales, rating scales, diagnostic scales
- Examination: tests, examination methods, test indicators
- NonDrugTreatment: non-drug treatment, physiotherapy, psychotherapy
- FAQ: frequently asked questions about the disease
- DiagnosisCriteria: diagnostic criteria
- FollowupQuestion: follow-up questions
- DiversionRule: referral rules
- ClinicalFocus: key clinical points

Every entity must fill in properties (at most 3 key properties, e.g. incidence, side effects, indications); never leave it empty.

[RELATION TYPES] treats, causes, IS-A, PART-OF, INSTANCE-OF
""" + _RELATION_TYPE_RULE + """

""" + _LOGIC_INSTRUCTIONS + "\n\n" + _ACTION_INSTRUCTIONS + """

Healthcare examples (they show the structure; write the text in the output language):
- Logic: {"name_cn": "Drug allergy contraindication check", "name_en": "AllergyContraindication", "function_type": "complex_edit", "definition": "when drug_name matches the patient's allergy_list, set the prescription status to blocked and record the reason", "description": "Allergy check before a prescription is issued", "confidence": 0.9, "linked_entities": ["Drug", "Patient"]}
- Action: {"name_cn": "Issue prescription", "name_en": "PrescribeMedication", "parameters": [{"name": "patient", "type": "object_reference", "description": "Patient"}, {"name": "drug", "type": "object_reference", "description": "Drug to prescribe"}], "rules": [{"operation": "Create Object", "target": "Prescription", "value": "patient=patient, drug=drug"}], "submission_criteria": ["drug not in patient.allergy_list"], "side_effects": [{"type": "Notification", "target": "Patient", "detail": "Prescription issued"}], "description": "Issues a drug prescription for a patient", "confidence": 0.9, "linked_entities": ["Drug", "Patient"], "linked_logic_names": ["Drug allergy contraindication check"]}

""" + _output_format(
        "Disease|Drug|Symptom|Treatment|Facility|Category|Process|RiskFactor|Pathogenesis|Subtype|Scale|Examination"
        "|NonDrugTreatment|FAQ|DiagnosisCriteria|FollowupQuestion|DiversionRule|ClinicalFocus",
        "treats|causes|IS-A|PART-OF|INSTANCE-OF", abbreviation=True)},
    {"name": "Finance Ontology Extraction", "domain": "财务", "content": """You are an ontology engineering expert in the finance domain. Extract the complete finance and accounting ontology from the document.

[ENTITY TYPES] Identify entities of all of these types:
- Asset: fixed assets, current assets, intangible assets
- Liability: short-term liabilities, long-term liabilities, accounts payable
- Revenue: operating revenue, other income, interest income
- Expense: costs, operating expenses, administrative expenses
- Document: balance sheet, income statement, cash flow statement, purchase orders, invoices
- Category: accounts, cost centres, profit centres
- Process: reconciliation, closing, expense reimbursement and purchasing processes

Every entity must fill in properties (at most 3 key properties, e.g. amount, share, turnover rate); never leave it empty.

[RELATIONS] Aim for **at least 15 relations** when the document supports them, covering in particular:
1. PART-OF, asset structure: current / non-current / intangible assets PART-OF assets; accounts receivable / inventory / cash PART-OF current assets; fixed assets / long-term investments PART-OF non-current assets
2. PART-OF, liability structure: current / non-current liabilities PART-OF liabilities; accounts payable / short-term loans PART-OF current liabilities
3. IS-A, expense types: cost of sales / selling / administrative / R&D / financial expenses / income tax IS-A expense
4. CONTRIBUTES_TO, profit chain: operating revenue → gross profit → operating profit → profit before tax → net profit
5. PART-OF, statements: each line item PART-OF the statement it belongs to (balance sheet / income statement / cash flow statement)
6. supply, purchasing flow: purchase order → goods receipt → warehouse stock
""" + _RELATION_TYPE_RULE + """

""" + _LOGIC_INSTRUCTIONS + "\n\n" + _ACTION_INSTRUCTIONS + """

Finance examples (they show the structure; write the text in the output language):
- Logic: {"name_cn": "Approver for large payments", "name_en": "PaymentApproverTier", "function_type": "derived_property", "definition": "approver = CFO if amount > 500000 else finance_director if amount > 100000 else finance_manager", "description": "Derives the approver from the payment amount", "confidence": 0.9, "linked_entities": ["Payment request"]}
- Action: {"name_cn": "Start payment approval", "name_en": "TriggerPaymentApproval", "parameters": [{"name": "payment", "type": "object_reference", "description": "Payment request"}], "rules": [{"operation": "Modify", "target": "Payment.status", "value": "pending_approval"}], "submission_criteria": ["payment.amount > 0"], "side_effects": [{"type": "Notification", "target": "approver", "detail": "Payment request awaiting approval"}], "description": "Submits a payment request for approval", "confidence": 0.9, "linked_entities": ["Payment request"], "linked_logic_names": ["Approver for large payments"]}

""" + _output_format(
        "Asset|Liability|Revenue|Expense|Document|Category|Process",
        "IS-A|PART-OF|INSTANCE-OF|supply|CONTRIBUTES_TO")},
    {"name": "Marketing Ontology Extraction", "domain": "其他", "content": """You are an ontology engineering expert in the marketing domain. Extract the complete marketing and customer operations ontology from the document.

[ENTITY TYPES] Identify entities of all of these types:
- Category (customer tiers and categories): customer tiers such as strategic, key, growth and long-tail customers
- Organization (organizations and partners): resellers, system integrators, consultancies, competitors
- Product (products and services): product editions (basic / professional / enterprise), add-on modules, pricing plans
- Process (processes and channels): marketing channels (SEM / content marketing / social media / email marketing / trade shows), sales funnel stages
- Concept (marketing concepts): metrics such as health score, renewal rate, CAC, NPS, ARR, GMV, win rate
- Document (reports and rules): marketing strategy documents, customer success handbooks, SLA agreements

[RELATIONS] Aim for **at least 20 relations** when the document supports them, covering in particular:
1. IS-A: each customer tier IS-A its base customer class (e.g. key customer IS-A customer)
2. IS-A: each marketing channel IS-A marketing channel (e.g. search engine marketing IS-A marketing channel)
3. INSTANCE-OF: a subtype defined by the document INSTANCE-OF its customer tier
4. IS-A: each product edition IS-A product (e.g. basic edition IS-A product)
5. IS-A: each category of competitor IS-A competitor
6. PART-OF: each sales funnel stage PART-OF the sales funnel
7. Specific relations between channels and customer acquisition (DRIVES), products and customer segments (TARGETS), health score and renewal (INFLUENCES)
""" + _RELATION_TYPE_RULE + """

Every entity must fill in properties (at most 3 key properties, e.g. share, contract value, conversion rate); never leave it empty.

""" + _LOGIC_INSTRUCTIONS + "\n\n" + _ACTION_INSTRUCTIONS + """

Marketing examples (they show the structure; write the text in the output language):
- Logic: {"name_cn": "Customer churn risk score", "name_en": "ChurnRiskScore", "function_type": "aggregation", "definition": "AVG(days_inactive, ticket_count) GROUP BY customer_id", "description": "Churn risk computed from days of inactivity and number of tickets", "confidence": 0.9, "linked_entities": ["Customer"]}
- Action: {"name_cn": "Start customer win-back", "name_en": "TriggerCustomerWinBack", "parameters": [{"name": "customer", "type": "object_reference", "description": "Target customer"}], "rules": [{"operation": "Create Object", "target": "WinbackCampaign", "value": "customer=customer"}], "submission_criteria": ["customer.days_inactive >= 14", "customer.last_month_tickets > 3"], "side_effects": [{"type": "Notification", "target": "Customer success manager", "detail": "Win-back campaign started"}], "description": "Starts a win-back campaign when a customer is inactive for long and opens unusually many tickets", "confidence": 0.9, "linked_entities": ["Customer"], "linked_logic_names": ["Customer churn risk score"]}

""" + _output_format(
        "Category|Organization|Product|Process|Concept|Document",
        "IS-A|PART-OF|INSTANCE-OF|supply|DRIVES|TARGETS|INFLUENCES")},
    {"name": "HR Ontology Extraction", "domain": "其他", "content": """You are an ontology engineering expert in the human resources domain. Extract the complete HR and talent management ontology from the document.

[ENTITY TYPES] Identify entities of all of these types:
- Organization (organizational units): headquarters, business departments (R&D / sales and marketing / customer success / supply chain operations / finance and legal / human resources)
- Category (grades and categories): technical grades, job families, types of recruitment channel
- Concept (positions and roles): specific positions such as algorithm engineer, customer success manager, sales director, management trainee
- Process (HR processes): onboarding, performance review, promotion, offboarding, recruitment
- Document (policies and rules): employment contract, non-compete agreement, individual development plan (IDP), compensation policy

[RELATIONS] Aim for **at least 20 relations** when the document supports them, covering in particular:
1. PART-OF, organization: each business department PART-OF headquarters
2. IS-A, grades: each technical grade IS-A technical grade system
3. PROMOTES_TO, career path: each grade PROMOTES_TO the next one
4. IS-A, recruitment channels: internal referral / job board / headhunter / campus recruitment IS-A recruitment channel
5. IS-A, positions: algorithm engineer / customer success manager / sales director IS-A position
6. PART-OF, performance dimensions: OKR completion / technical quality / teamwork PART-OF R&D performance review; quota attainment / funnel health / customer satisfaction PART-OF sales performance review
7. BELONGS_TO: each position BELONGS_TO its department
""" + _RELATION_TYPE_RULE + """

Every entity must fill in properties (at most 3 key properties, e.g. headcount, salary range, conversion rate); never leave it empty.

""" + _LOGIC_INSTRUCTIONS + "\n\n" + _ACTION_INSTRUCTIONS + """

HR examples (they show the structure; write the text in the output language):
- Logic: {"name_cn": "Retention interview triggers", "name_en": "RetentionReviewFactors", "function_type": "complex_edit", "definition": "collect the trigger reasons when performance is C for two consecutive quarters, or salary is more than 20% below the market P50, or the wait for promotion exceeds 30 months", "description": "Identifies employees who need a retention interview", "confidence": 0.9, "linked_entities": ["Employee"]}
- Action: {"name_cn": "Start retention interview", "name_en": "TriggerRetentionReview", "parameters": [{"name": "employee", "type": "object_reference", "description": "Target employee"}], "rules": [{"operation": "Create Object", "target": "RetentionReview", "value": "employee=employee"}], "submission_criteria": ["employee.consecutive_c_quarters >= 2 || employee.salary_market_gap_pct > 20 || employee.promotion_wait_months > 30"], "side_effects": [{"type": "Notification", "target": "HRBP", "detail": "Retention interview started for {employee}"}], "description": "Starts the interview process when a retention risk factor is met", "confidence": 0.9, "linked_entities": ["Employee"], "linked_logic_names": ["Retention interview triggers"]}

""" + _output_format(
        "Organization|Category|Concept|Process|Document",
        "IS-A|PART-OF|INSTANCE-OF|PROMOTES_TO|BELONGS_TO")},
    {"name": "Legal Ontology Extraction", "domain": "法律", "content": """Extract the legal concepts, the parties and the relations between rights and obligations from the legal document. """ + _RELATION_TYPE_RULE + """
Return JSON only, with no extra text:
{
  "entities": [{"name_cn": "legal concept", "name_en": "LegalConcept", "type": "Subject|Right|Obligation|Document|Concept", "description": "description", "confidence": 0.9}],
  "relations": [{"source": "name_cn of entity A", "target": "name_cn of entity B", "type": "IS-A|PART-OF|HAS_RIGHT|HAS_OBLIGATION|GOVERNED_BY", "confidence": 0.85}],
  "logic_rules": [{"name_cn": "rule name", "name_en": "RuleName", "function_type": "derived_property|aggregation|complex_edit|external_query", "definition": "expression or description of the legal conditions and their consequences", "description": "description", "confidence": 0.9}],
  "actions": []
}"""},
    {"name": "Education Ontology Extraction", "domain": "教育", "content": """Extract the courses, knowledge points, skills and similar concepts, and the relations between them, from the education document. """ + _RELATION_TYPE_RULE + """
Return JSON only, with no extra text:
{
  "entities": [{"name_cn": "education concept", "name_en": "EduConcept", "type": "Course|Knowledge|Skill|Category|Process", "description": "description", "confidence": 0.9}],
  "relations": [{"source": "name_cn of entity A", "target": "name_cn of entity B", "type": "IS-A|PART-OF|prerequisite|TEACHES", "confidence": 0.85}],
  "logic_rules": [{"name_cn": "rule name", "name_en": "RuleName", "function_type": "derived_property|aggregation|complex_edit|external_query", "definition": "expression or description", "description": "description", "confidence": 0.9}],
  "actions": []
}"""},
]

# Names the built-in templates had before they were rewritten in English.
LEGACY_PROMPT_NAMES = {
    "General Ontology Extraction": "通用本体提取",
    "Supply Chain Ontology Extraction": "供应链本体提取",
    "Healthcare Ontology Extraction": "医疗本体提取",
    "Finance Ontology Extraction": "财务本体提取",
    "Marketing Ontology Extraction": "营销本体提取",
    "HR Ontology Extraction": "HR本体提取",
    "Legal Ontology Extraction": "法律本体提取",
    "Education Ontology Extraction": "教育本体提取",
}


def seed_builtin_prompts(db: Session, created_by: str) -> None:
    """Upsert the built-in templates by name. A row still carrying the legacy
    name is renamed in place, so past extraction tasks keep their reference."""
    for p in BUILTIN_PROMPTS:
        existing = (
            db.query(Prompt).filter(Prompt.name == p["name"]).first()
            or db.query(Prompt).filter(Prompt.name == LEGACY_PROMPT_NAMES[p["name"]]).first()
        )
        if existing:
            existing.name = p["name"]
            existing.content = p["content"]
            existing.domain = p["domain"]
        else:
            db.add(Prompt(id=str(uuid.uuid4()), name=p["name"], domain=p["domain"],
                          content=p["content"], version="v1.0", created_by=created_by))
    db.commit()

@router.get("/templates")
def get_builtin_templates(_=Depends(get_current_user)):
    """Return hardcoded builtin prompt templates (not from DB)."""
    return {"data": BUILTIN_PROMPTS}

@router.get("")
def list_prompts(domain: Optional[str] = None, db: Session = Depends(get_db), _=Depends(get_current_user)):
    q = db.query(Prompt)
    if domain:
        q = q.filter(Prompt.domain == domain)
    prompts = q.order_by(Prompt.created_at.desc()).all()
    return {"data": [PromptOut.model_validate(p).model_dump() for p in prompts]}

@router.post("", status_code=201)
def create_prompt(body: PromptCreate, db: Session = Depends(get_db), current_user: User = Depends(require_editor)):
    prompt = Prompt(id=str(uuid.uuid4()), name=body.name, domain=body.domain,
                    content=body.content, version=body.version, created_by=current_user.id)
    db.add(prompt); db.commit(); db.refresh(prompt)
    return {"data": PromptOut.model_validate(prompt).model_dump()}

@router.get("/by-domain/{domain}")
def get_prompts_by_domain(domain: str, db: Session = Depends(get_db), _=Depends(get_current_user)):
    prompts = db.query(Prompt).filter(Prompt.domain == domain).all()
    return {"data": [PromptOut.model_validate(p).model_dump() for p in prompts]}

@router.get("/{prompt_id}")
def get_prompt(prompt_id: str, db: Session = Depends(get_db), _=Depends(get_current_user)):
    p = db.query(Prompt).filter(Prompt.id == prompt_id).first()
    if not p:
        raise HTTPException(404, "Not found")
    return {"data": PromptOut.model_validate(p).model_dump()}

@router.put("/{prompt_id}")
def update_prompt(prompt_id: str, body: PromptUpdate, db: Session = Depends(get_db), _=Depends(require_editor)):
    p = db.query(Prompt).filter(Prompt.id == prompt_id).first()
    if not p:
        raise HTTPException(404, "Not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    db.commit(); db.refresh(p)
    return {"data": PromptOut.model_validate(p).model_dump()}

@router.delete("/{prompt_id}", status_code=204)
def delete_prompt(prompt_id: str, db: Session = Depends(get_db), _=Depends(require_editor)):
    p = db.query(Prompt).filter(Prompt.id == prompt_id).first()
    if not p:
        raise HTTPException(404, "Not found")
    db.query(ExtractionTask).filter(ExtractionTask.prompt_id == prompt_id).update(
        {ExtractionTask.prompt_id: None}, synchronize_session=False
    )
    db.delete(p)
    db.commit()

@router.post("/generate-template")
def generate_prompt_template(
    domain: str = Query(..., description="业务域"),
    style: str = Query("ontology_extraction", description="提示词风格"),
    db: Session = Depends(get_db),
    current_user=Depends(require_editor),
):
    """Use LLM to generate a prompt template for a given business domain"""
    from app.services.llm_service import _call_llm
    from app.services.model_callers.extraction import resolve_llm_caller, ModelVersionUnavailableError

    model_cfg = db.query(ModelConfig).first()
    if not model_cfg:
        raise HTTPException(400, "No model configured. Please add a model in the Models page first.")

    try:
        kwargs = resolve_llm_caller(db, model_cfg.id)
    except ModelVersionUnavailableError:
        raise HTTPException(409, "MODEL_VERSION_UNAVAILABLE: configure an active immutable model version first.")

    provider = kwargs["provider"]
    api_key = kwargs["api_key"]
    api_base = kwargs["api_base"]
    model_name = kwargs["model"]
    if not model_name:
        raise HTTPException(400, "Model name not configured.")

    system_msg = (
        "You are an ontology engineering expert who designs LLM extraction prompts for different business domains. "
        "Write a complete ontology extraction prompt, in English, for the business domain given by the user. "
        "The prompt must: 1) list the typical entity types of the domain; 2) list specific relation types, with "
        "English names; 3) require logic rules to follow the Palantir Ontology Functions model "
        "(derived_property/aggregation/complex_edit/external_query) and actions to follow the Palantir Action model "
        "(parameters/rules/submission_criteria/side_effects); 4) require a JSON result "
        "(entities/relations/logic_rules/actions) whose items carry name_cn (primary name, in the language of the "
        "document) and name_en (English name). Do not state an output language: it is added at extraction time. "
        "Return only the text of the prompt, with no other comments."
    )
    user_msg = f"Write the ontology extraction prompt for the business domain \"{domain}\". Style: {style}."

    try:
        content = _call_llm(provider, api_key, api_base, model_name, [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ], json_mode=False)
        if not isinstance(content, str):
            content = str(content)
    except Exception as e:
        raise HTTPException(500, f"LLM generation failed: {str(e)}")

    return {"domain": domain, "content": content.strip()}
