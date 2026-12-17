export interface ExtractionRuleDef {
  id: string
  label_cn: string
  label_en: string
  label_it: string
  description_cn: string
  description_en: string
  description_it: string
  has_value: boolean
  default_enabled: boolean
  default_value?: number
  constraint_fn: (value?: number) => string
}

export interface ExtractionRuleState {
  enabled: boolean
  value?: number
}

export const EXTRACTION_RULES: ExtractionRuleDef[] = [
  {
    id: 'cross_doc_entity',
    label_cn: '多文档实体验证',
    label_en: 'Cross-Document Entity Verification',
    label_it: 'Verifica entità su più documenti',
    description_cn: '同一实体需在 N 个或以上独立文档中均有体现才提取',
    description_en: 'Only extract an entity if it appears in N or more independent documents',
    description_it: "Estrae un'entità solo se compare in almeno N documenti indipendenti",
    has_value: true,
    default_enabled: false,
    default_value: 2,
    constraint_fn: (n = 2) =>
      `[CONSTRAINT] Output an entity only if you are confident that the concept appears in ${n} or more independent source documents; otherwise leave it out.`,
  },
  {
    id: 'cross_doc_logic',
    label_cn: '多文档规则验证',
    label_en: 'Cross-Document Rule Verification',
    label_it: 'Verifica regole su più documenti',
    description_cn: '同一逻辑规则需在 N 个或以上独立文档中均有体现才提取',
    description_en: 'Only extract a logic rule if it appears in N or more independent documents',
    description_it: 'Estrae una regola logica solo se compare in almeno N documenti indipendenti',
    has_value: true,
    default_enabled: false,
    default_value: 2,
    constraint_fn: (n = 2) =>
      `[CONSTRAINT] Output a logic rule only if you are confident that the business rule appears in ${n} or more independent source documents; otherwise leave it out.`,
  },
  {
    id: 'cross_doc_action',
    label_cn: '多文档动作验证',
    label_en: 'Cross-Document Action Verification',
    label_it: 'Verifica azioni su più documenti',
    description_cn: '同一动作需在 N 个或以上独立文档中均有体现才提取',
    description_en: 'Only extract an action if it appears in N or more independent documents',
    description_it: "Estrae un'azione solo se compare in almeno N documenti indipendenti",
    has_value: true,
    default_enabled: false,
    default_value: 2,
    constraint_fn: (n = 2) =>
      `[CONSTRAINT] Output an action only if you are confident that the action appears in ${n} or more independent source documents; otherwise leave it out.`,
  },
  {
    id: 'no_duplicate',
    label_cn: '实体去重',
    label_en: 'Entity Deduplication',
    label_it: 'Deduplicazione entità',
    description_cn: '避免提取语义相同但名称略有不同的重复实体',
    description_en: 'Avoid extracting duplicate entities that are semantically the same but named slightly differently',
    description_it: 'Evita di estrarre entità duplicate con lo stesso significato ma nomi leggermente diversi',
    has_value: false,
    default_enabled: false,
    constraint_fn: () =>
      '[CONSTRAINT] Never extract duplicate entities with the same meaning. When several names refer to the same thing, keep only the most complete and accurate one.',
  },
  {
    id: 'strict_type',
    label_cn: '严格类型校验',
    label_en: 'Strict Type Validation',
    label_it: 'Validazione rigorosa dei tipi',
    description_cn: '实体必须归属于 Prompt 中定义的预设类型，不允许自定义类型',
    description_en: 'Entities must belong to a preset type defined in the prompt; custom types are not allowed',
    description_it: 'Le entità devono appartenere a un tipo predefinito nel prompt; i tipi personalizzati non sono ammessi',
    has_value: false,
    default_enabled: false,
    constraint_fn: () =>
      '[CONSTRAINT] The type of an entity must be one of the types predefined in the prompt; custom types are not allowed.',
  },
  {
    id: 'min_confidence',
    label_cn: '最低置信度阈值',
    label_en: 'Minimum Confidence Threshold',
    label_it: 'Soglia minima di confidenza',
    description_cn: '置信度低于阈值的实体、规则、动作不输出',
    description_en: 'Entities, rules, and actions below the confidence threshold are not output',
    description_it: 'Entità, regole e azioni con confidenza inferiore alla soglia non vengono incluse',
    has_value: true,
    default_enabled: false,
    default_value: 0.8,
    constraint_fn: (n = 0.8) =>
      `[CONSTRAINT] The confidence field must honestly reflect how certain you are. Do not output anything with a confidence below ${n}.`,
  },
]

export function ruleText(
  rule: ExtractionRuleDef | ValidationRuleDef, lang: string,
): { label: string; description: string } {
  if (lang === 'it') return { label: rule.label_it, description: rule.description_it }
  if (lang === 'zh') return { label: rule.label_cn, description: rule.description_cn }
  return { label: rule.label_en, description: rule.description_en }
}

interface EntityLike {
  name_cn?: string
  properties?: Record<string, unknown>
}

interface LogicLike {
  name_cn?: string
  linked_entities?: string[]
}

interface ActionLike {
  linked_logic_ids?: unknown[]
  linked_entities?: unknown[]
}

export interface ValidationRuleDef {
  id: string
  label_cn: string
  label_en: string
  label_it: string
  description_cn: string
  description_en: string
  description_it: string
  check_fn: (entities: EntityLike[], logic: LogicLike[], actions: ActionLike[]) => { pass: boolean; detail: string }
}

export const VALIDATION_RULES: ValidationRuleDef[] = [
  {
    id: 'bidirectional_links',
    label_cn: '双向关联完整性',
    label_en: 'Bidirectional Link Integrity',
    label_it: 'Integrità dei collegamenti bidirezionali',
    description_cn: '逻辑规则的 linked_entities 中引用的实体，在该实体详情页应能看到此逻辑规则',
    description_en: 'Entities referenced in a logic rule\'s linked_entities should show that rule on their own detail page',
    description_it: 'Le entità citate in linked_entities di una regola logica devono mostrare quella regola nella propria pagina di dettaglio',
    check_fn: (entities, logic) => {
      const entityNames = new Set(entities.map(e => e.name_cn).filter(Boolean))
      const broken: string[] = []
      logic.forEach(r => {
        (r.linked_entities ?? []).forEach((name: string) => {
          if (!entityNames.has(name)) broken.push(`「${r.name_cn}」引用了不存在的实体「${name}」`)
        })
      })
      return broken.length === 0
        ? { pass: true, detail: '所有逻辑规则的关联实体均存在' }
        : { pass: false, detail: broken.slice(0, 3).join('；') + (broken.length > 3 ? `...等 ${broken.length} 处` : '') }
    },
  },
  {
    id: 'entity_properties',
    label_cn: '实体属性完整性',
    label_en: 'Entity Property Completeness',
    label_it: 'Completezza delle proprietà delle entità',
    description_cn: '所有提取的实体都应包含至少一个属性（properties 字段不为空）',
    description_en: 'Every extracted entity should have at least one property (a non-empty properties field)',
    description_it: 'Ogni entità estratta deve avere almeno una proprietà (campo properties non vuoto)',
    check_fn: (entities) => {
      const empty = entities.filter(e => !e.properties || Object.keys(e.properties).length === 0)
      return empty.length === 0
        ? { pass: true, detail: `全部 ${entities.length} 个实体均有属性` }
        : { pass: false, detail: `${empty.length}/${entities.length} 个实体缺少属性` }
    },
  },
  {
    id: 'logic_linked_entities',
    label_cn: '逻辑规则实体关联',
    label_en: 'Logic Rule Entity Linkage',
    label_it: 'Collegamento regole logiche-entità',
    description_cn: '所有逻辑规则都应关联至少一个实体（linked_entities 不为空）',
    description_en: 'Every logic rule should be linked to at least one entity (a non-empty linked_entities)',
    description_it: "Ogni regola logica deve essere collegata ad almeno un'entità (linked_entities non vuoto)",
    check_fn: (_, logic) => {
      const empty = logic.filter(r => !(r.linked_entities ?? []).length)
      return empty.length === 0
        ? { pass: true, detail: `全部 ${logic.length} 条逻辑规则均有关联实体` }
        : { pass: false, detail: `${empty.length}/${logic.length} 条逻辑规则缺少关联实体` }
    },
  },
  {
    id: 'action_logic_links',
    label_cn: '动作逻辑关联',
    label_en: 'Action-Logic Linkage',
    label_it: 'Collegamento azioni-regole logiche',
    description_cn: '所有动作都应关联至少一条逻辑规则（linked_logic_ids 不为空）',
    description_en: 'Every action should be linked to at least one logic rule (a non-empty linked_logic_ids)',
    description_it: 'Ogni azione deve essere collegata ad almeno una regola logica (linked_logic_ids non vuoto)',
    check_fn: (_, __, actions) => {
      const empty = actions.filter(a => !(a.linked_logic_ids ?? []).length)
      return empty.length === 0
        ? { pass: true, detail: `全部 ${actions.length} 个动作均有关联逻辑规则` }
        : { pass: false, detail: `${empty.length}/${actions.length} 个动作缺少关联逻辑规则` }
    },
  },
  {
    id: 'action_linked_entities',
    label_cn: '动作实体关联',
    label_en: 'Action-Entity Linkage',
    label_it: 'Collegamento azioni-entità',
    description_cn: '所有动作都应关联至少一个实体（linked_entities 不为空）',
    description_en: 'Every action should be linked to at least one entity (a non-empty linked_entities)',
    description_it: "Ogni azione deve essere collegata ad almeno un'entità (linked_entities non vuoto)",
    check_fn: (_, __, actions) => {
      const empty = actions.filter(a => !(a.linked_entities ?? []).length)
      return empty.length === 0
        ? { pass: true, detail: `全部 ${actions.length} 个动作均有关联实体` }
        : { pass: false, detail: `${empty.length}/${actions.length} 个动作缺少关联实体` }
    },
  },
]

const VALIDATION_STORAGE_KEY = 'ontexus_validation_rules'

export function loadValidationStates(): Record<string, boolean> {
  try {
    const saved = localStorage.getItem(VALIDATION_STORAGE_KEY)
    if (saved) return JSON.parse(saved)
  } catch { /* ignore */ }
  return Object.fromEntries(VALIDATION_RULES.map(r => [r.id, true]))
}

export function saveValidationStates(states: Record<string, boolean>): void {
  localStorage.setItem(VALIDATION_STORAGE_KEY, JSON.stringify(states))
}

const STORAGE_KEY = 'ontexus_extraction_rules'

export function loadRuleStates(): Record<string, ExtractionRuleState> {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved) return JSON.parse(saved)
  } catch { /* ignore */ }
  return Object.fromEntries(
    EXTRACTION_RULES.map(r => [r.id, { enabled: r.default_enabled, value: r.default_value }])
  )
}

export function saveRuleStates(states: Record<string, ExtractionRuleState>): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(states))
}

export function getActiveConstraints(states: Record<string, ExtractionRuleState>): string[] {
  return EXTRACTION_RULES
    .filter(r => states[r.id]?.enabled)
    .map(r => r.constraint_fn(states[r.id]?.value))
}
