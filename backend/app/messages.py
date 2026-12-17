"""Catalog of the text written by the backend, read through `app.i18n`.

Keep the same keys and the same `{placeholders}` in every language. The
`rule.*` and `action.*` names identify the generated rows: when changing one,
rows saved with the old text are no longer recognized and get duplicated.
"""


def _m(it: str, en: str, zh: str) -> dict[str, str]:
    return {"it": it, "en": en, "zh": zh}


MESSAGES: dict[str, dict[str, str]] = {
    # ── Files ────────────────────────────────────────────────────────────
    "file.unsupported_type": _m(
        "Tipo di file non supportato: .{ext} (ammessi: {allowed})",
        "Unsupported file type: .{ext} (allowed: {allowed})",
        "不支持的文件类型: .{ext} (允许: {allowed})"),
    "file.too_large": _m(
        "Il file supera il limite di {max_mb} MB",
        "The file exceeds the {max_mb} MB limit",
        "文件超过大小限制 {max_mb}MB"),
    "file.too_large_generic": _m(
        "Il file supera la dimensione massima consentita",
        "The file exceeds the maximum allowed size",
        "文件超过大小限制"),
    "file.none_uploaded": _m("Carica prima un file", "Upload a file first", "请先上传文件"),
    "file.conversion_failed_or_empty": _m(
        "Conversione del file non riuscita o file senza testo",
        "File conversion failed or the file has no text",
        "文件转换失败或无文本内容"),
    "file.office_conversion_failed": _m(
        "Conversione DOCX/PDF non riuscita: ricarica il file o usa .md / .txt",
        "DOCX/PDF conversion failed: upload the file again or use .md / .txt",
        "DOCX/PDF 转换失败，请重新上传或改用 .md / .txt"),
    "file.conversion_failed": _m(
        "Conversione del file non riuscita", "File conversion failed", "文件转换失败"),
    "file.conversion_failed_reason": _m(
        "Conversione del file non riuscita: {reason}", "File conversion failed: {reason}", "文件转换失败：{reason}"),
    "file.conversion_empty": _m(
        "Il file convertito non contiene testo utilizzabile",
        "The converted file has no usable text",
        "文件转换后没有可用文本内容"),
    "file.unusable_files": _m(
        "Questi file non si possono usare per l'estrazione (conversione non riuscita o nessun testo): {names}",
        "These files cannot be used for extraction (conversion failed or no text): {names}",
        "以下文件无法用于提取（转换失败或无文本内容）：{names}"),
    "file.no_text": _m(
        "I file caricati non contengono testo utilizzabile per l'estrazione",
        "The uploaded files contain no text usable for extraction",
        "上传的文件中没有可用于提取的文本内容"),
    "file.unknown_encoding": _m(
        "codifica del file non riconosciuta (provate UTF-8 e GB18030)",
        "unrecognized file encoding (tried UTF-8 and GB18030)",
        "无法识别文件编码（已尝试 UTF-8、GB18030）"),
    "file.empty": _m("Il file è vuoto", "The file is empty", "文件为空"),
    "file.text_read_failed": _m(
        "Lettura del testo non riuscita: {reason}", "Text read failed: {reason}", "文本读取失败：{reason}"),
    "file.csv_read_failed": _m(
        "Lettura del CSV non riuscita: {reason}", "CSV read failed: {reason}", "CSV 读取失败：{reason}"),
    "file.csv_empty": _m("Il file CSV è vuoto", "The CSV file is empty", "CSV 文件为空"),
    "file.xls_empty": _m(
        "Il file XLS non contiene dati da estrarre", "The XLS file has no data to extract", "XLS 文件中没有可提取的数据"),
    "file.xls_failed": _m(
        "Lettura del file XLS non riuscita: {reason}", "XLS parsing failed: {reason}", "XLS 解析失败：{reason}"),
    "file.xml_empty": _m(
        "Il file XML non contiene testo da estrarre", "The XML file has no text to extract", "XML 文件中没有可提取的文本"),
    "file.xml_failed": _m(
        "Lettura del file XML non riuscita: {reason}", "XML parsing failed: {reason}", "XML 解析失败：{reason}"),
    "file.docx_empty": _m(
        "Il file DOCX non contiene testo da estrarre", "The DOCX file has no text to extract", "DOCX 文件中没有可提取的文本"),
    "file.docx_failed": _m(
        "Lettura del file DOCX non riuscita: {reason}", "DOCX parsing failed: {reason}", "DOCX 解析失败：{reason}"),
    "file.legacy_office_failed": _m(
        "Conversione dal vecchio formato Office non riuscita: {reason}",
        "Conversion from the legacy Office format failed: {reason}",
        "旧版 Office 格式转换失败：{reason}"),
    "file.soffice_missing": _m(
        "LibreOffice non è installato (soffice non disponibile)",
        "LibreOffice is not installed (soffice not available)",
        "未安装 LibreOffice（soffice 不可用）"),
    "file.soffice_no_output": _m(
        "LibreOffice non ha generato alcun file", "LibreOffice produced no file", "LibreOffice 未生成输出文件"),
    "file.soffice_timeout": _m(
        "LibreOffice ha superato il tempo massimo", "LibreOffice timed out", "LibreOffice 转换超时"),

    # ── Ontologies, extraction, connections ──────────────────────────────
    "ontology.duplicate_name": _m(
        "Esiste già un'ontologia con il nome «{name}»",
        "An ontology named \"{name}\" already exists",
        "Ontology 名称「{name}」已存在"),
    "extraction.interrupted": _m(
        "Il servizio è stato riavviato e l'attività si è interrotta. Avvia di nuovo l'estrazione.",
        "The service restarted and the task was interrupted. Start the extraction again.",
        "服务重启，任务中断。请重新触发提取。"),
    "task.dispatch_failed": _m(
        "Avvio dell'attività non riuscito (Celery/Redis non disponibile?): {reason}",
        "Could not start the task (Celery/Redis unavailable?): {reason}",
        "任务派发失败 (Celery/Redis 不可用?): {reason}"),
    "connection.missing_package": _m(
        "{package} non è installato: esegui pip install {package}",
        "{package} is not installed: run pip install {package}",
        "{package} 未安装, 请执行 pip install {package}"),

    # ── Pipelines ────────────────────────────────────────────────────────
    "pipeline.duplicate_name": _m(
        "Esiste già una pipeline con questo nome: scegline un altro.",
        "A pipeline with this name already exists: choose another one.",
        "已存在同名 Pipeline，请更换名称。"),
    "pipeline.no_nodes": _m(
        "La pipeline deve avere almeno un nodo.", "The pipeline needs at least one node.", "Pipeline 至少需要一个节点。"),
    "pipeline.missing_source": _m(
        "Un collegamento parte da un nodo che non esiste: {node}",
        "An edge starts from a node that does not exist: {node}",
        "边引用了不存在的源节点: {node}"),
    "pipeline.missing_target": _m(
        "Un collegamento arriva a un nodo che non esiste: {node}",
        "An edge points to a node that does not exist: {node}",
        "边引用了不存在的目标节点: {node}"),
    "pipeline.connector_to_transform": _m(
        "Un Connector non si può collegare direttamente a un Transform: serve uno Storage in mezzo.",
        "A Connector cannot be linked directly to a Transform: it must go through a Storage.",
        "Connector 不能直接连接 Transform，需要经过 Storage。"),
    "pipeline.connector_to_output": _m(
        "Un Connector non si può collegare direttamente a un Output.",
        "A Connector cannot be linked directly to an Output.",
        "Connector 不能直接连接 Output。"),
    "pipeline.output_as_source": _m(
        "Un nodo Output non può essere l'inizio di un collegamento.",
        "An Output node cannot be the start of an edge.",
        "Output 节点不能作为边的起点。"),
    "pipeline.no_output": _m(
        "C'è un Connector ma nessun nodo Output: la pipeline non produrrà risultati.",
        "There is a Connector but no Output node: the pipeline will produce no output.",
        "存在 Connector 但没有 Output 节点，Pipeline 不会产生输出。"),
    "pipeline.publish_invalid": _m(
        "Validazione della pipeline non riuscita, impossibile pubblicarla: {errors}",
        "Pipeline validation failed, it cannot be published: {errors}",
        "Pipeline 校验失败，无法发布: {errors}"),

    # ── Dataset quality ──────────────────────────────────────────────────
    "quality.empty_dataset": _m("Il dataset è vuoto", "The dataset is empty", "数据集为空"),
    "quality.high_null_rate": _m(
        "Colonna '{column}': troppi valori vuoti ({percent}%)",
        "Column '{column}': too many empty values ({percent}%)",
        "列 '{column}' 空值率过高：{percent}%"),
    "quality.duplicate_rows": _m(
        "Righe duplicate trovate: {count}", "Duplicate rows found: {count}", "发现 {count} 行重复数据"),

    # ── Schedules ────────────────────────────────────────────────────────
    "cron.invalid": _m("Espressione cron non valida", "Invalid cron expression", "无效的 cron 表达式"),
    "cron.invalid_expression": _m(
        "Espressione cron non valida: {expression}",
        "Invalid cron expression: {expression}",
        "无效的 cron 表达式：{expression}"),
    "cron.every_minute": _m("Ogni minuto", "Every minute", "每分钟"),
    "cron.every_n_minutes": _m("Ogni {n} minuti", "Every {n} minutes", "每 {n} 分钟"),
    "cron.hourly": _m("Ogni ora, allo scoccare dell'ora", "Every hour, on the hour", "每小时整点"),
    "cron.daily": _m("Ogni giorno alle {time}", "Every day at {time}", "每天 {time}"),
    "cron.custom": _m("Secondo pianificazione ({expression})", "On schedule ({expression})", "按计划执行 ({expression})"),

    # ── Graph ────────────────────────────────────────────────────────────
    "graph.no_path": _m("Nessun percorso tra i due nodi", "No path between the two nodes", "两节点间无路径"),
    "graph.keyword_match": _m(
        "Corrispondenza per regola: contiene la parola chiave «{keyword}»",
        "Rule match: contains the keyword \"{keyword}\"",
        "规则匹配：包含关键词「{keyword}」"),
    "graph.default_query": _m(
        "Query predefinita: restituisce tutti i nodi", "Default query: returns all nodes", "默认查询：返回所有节点"),
    "graph.write_blocked": _m(
        "La query Cypher contiene l'operazione di scrittura {keyword}: bloccata",
        "The Cypher query contains the write operation {keyword}: blocked",
        "Cypher 包含写操作关键词 {keyword}，已阻断"),

    # ── Agents ───────────────────────────────────────────────────────────
    "agent.status.query": _m("Consulto i dati dell'ontologia…", "Querying the ontology data…", "正在查询本体数据…"),
    "agent.status.logic": _m("Applico le regole logiche…", "Running the logic rules…", "正在执行逻辑规则…"),
    "agent.status.action": _m("Preparo l'anteprima dell'azione…", "Previewing the action…", "正在预览动作…"),
    "agent.status.traverse": _m(
        "Esploro le relazioni tra le entità…", "Exploring the entity relations…", "正在遍历实体关系…"),
    "agent.status.playwright": _m("Navigo sul web…", "Browsing the web…", "正在浏览网页…"),
    "agent.status.search": _m("Cerco sul web…", "Searching the web…", "正在搜索网页…"),
    "agent.status.mcp": _m("Uso uno strumento esterno…", "Calling an external tool…", "正在调用外部工具…"),
    "agent.status.browser_use": _m(
        "Affido il compito all'agente browser…", "Handing the task to the browser agent…", "正在委托浏览器代理执行任务…"),
    "agent.status.skill": _m("Eseguo una skill firmata…", "Running a signed skill…", "正在执行签名技能…"),
    "agent.status.tool": _m("Uso uno strumento…", "Calling a tool…", "正在调用工具…"),
    "agent.status.separator": _m(" ", " ", "、"),
    "agent.approval.approved": _m(
        "[Sistema] L'operazione che avevi proposto è stata approvata (execution_id={execution_id}, "
        "result_hash={result_hash}). È stata registrata per la governance; questa versione non ha ancora "
        "modificato i dati dell'ontologia.",
        "[System] The operation you proposed was approved (execution_id={execution_id}, "
        "result_hash={result_hash}). A governance record was created; this version has not written any "
        "change to the ontology data yet.",
        "[系统] 你之前提议的操作已获批准（execution_id={execution_id}, "
        "result_hash={result_hash}）。治理记录已生成；此版本尚未对本体数据做实际写入变更。"),
    "agent.approval.rejected": _m(
        "[Sistema] L'operazione che avevi proposto è stata rifiutata e non è stata eseguita.",
        "[System] The operation you proposed was rejected and was not executed.",
        "[系统] 你之前提议的操作被拒绝了，未执行。"),
    "agent.approval.other": _m(
        "[Sistema] L'operazione che avevi proposto è nello stato {status}: impossibile continuare.",
        "[System] The operation you proposed is in status {status}: it cannot continue.",
        "[系统] 你之前提议的操作当前状态为 {status}，无法继续。"),
    "agent.continue": _m("Continua.", "Please continue.", "请继续。"),
    "agent.empty_answer": _m(
        "(Il modello non ha restituito testo leggibile)",
        "(The model returned no readable text)",
        "（模型未返回可读内容）"),

    # ── HTML export ──────────────────────────────────────────────────────
    "export.entities": _m("Entità", "Entities", "实体"),
    "export.relations": _m("Relazioni", "Relations", "关系"),
    "export.logic_rules": _m("Regole logiche", "Logic rules", "逻辑规则"),
    "export.actions": _m("Azioni", "Actions", "动作"),
    "export.name": _m("Nome", "Name", "中文名"),
    "export.name_en": _m("Nome inglese", "English name", "英文名"),
    "export.type": _m("Tipo", "Type", "类型"),
    "export.confidence": _m("Confidenza", "Confidence", "置信度"),
    "export.source": _m("Entità di origine", "Source entity", "源实体"),
    "export.target": _m("Entità di destinazione", "Target entity", "目标实体"),
    "export.relation_type": _m("Tipo di relazione", "Relation type", "关系类型"),
    "export.definition": _m("Definizione", "Definition", "定义"),
    "export.rules": _m("Regole", "Rules", "规则"),
    "export.none": _m("Nessuna", "None", "无"),

    # ── Mapping: suggestions and concept entities ────────────────────────
    "mapping.rule_based": _m("Dedotto da regole", "Inferred by rules", "规则推断"),
    "mapping.entity_desc": _m("Entità {name}", "{name} entity", "{name} 实体"),
    "mapping.concept_desc": _m(
        "{name} — concetto creato automaticamente dal mapping della pipeline",
        "{name} — concept created automatically by the pipeline mapping",
        "{name} — Pipeline Mapping 自动创建的概念实体"),

    # ── Mapping: generated logic rules ───────────────────────────────────
    "rule.mapping.name": _m("Regola di mapping: {entity}", "Mapping rule: {entity}", "映射规则: {entity}"),
    "rule.mapping.desc": _m(
        "Il tipo di oggetto {entity} è costruito dal Curated Dataset.",
        "The {entity} object type is built from the Curated Dataset.",
        "{entity} 对象类型由 Curated Dataset 构建而成。"),
    "rule.completeness.name": _m(
        "Controllo di completezza: {entity}.{column}",
        "Completeness check: {entity}.{column}",
        "完整性校验: {entity}.{column}"),
    "rule.completeness.desc": _m(
        "Controlla che il campo {entity}.{column} sia compilato; righe mancanti: {missing}.",
        "Checks that the {entity}.{column} field is filled in; missing rows: {missing}.",
        "校验 {entity}.{column} 字段完整性；缺失行数: {missing}。"),
    "rule.completeness.formula": _m(
        "{column} obbligatorio (mancante in {missing} righe)",
        "{column} required (missing in {missing} rows)",
        "{column} 必填（缺失 {missing} 行）"),
    "rule.types.name": _m("Tipi dei campi: {entity}", "Field types: {entity}", "字段类型契约: {entity}"),
    "rule.types.desc": _m(
        "Tipi dei campi di {entity}, dedotti dalle colonne del Curated Dataset.",
        "Field types of {entity}, inferred from the columns of the Curated Dataset.",
        "{entity} 的字段类型契约，根据 Curated Dataset 列推断得出。"),
    "rule.types.formula": _m(
        "Tipi dei campi di {entity} ({count} proprietà)",
        "Field types of {entity} ({count} properties)",
        "{entity} 字段类型契约（{count} 个属性）"),
    "rule.quality.formula": _m(
        "Controllo qualità dei dati di {entity}", "Data quality check of {entity}", "{entity} 数据质量校验"),
    "rule.state.name": _m(
        "Regola di stato: {entity}.{column}", "State rule: {entity}.{column}", "状态规则: {entity}.{column}"),
    "rule.state.desc": _m(
        "Campo di stato trovato in {entity}.{column}; valori: {states}.",
        "State field found in {entity}.{column}; values: {states}.",
        "在 {entity}.{column} 上发现状态字段，取值: {states}。"),
    "rule.relation.name": _m(
        "Relazione dedotta: {source} → {target} ({type})",
        "Inferred relation: {source} → {target} ({type})",
        "关系推断规则: {source} → {target}（{type}）"),
    "rule.relation.desc": _m(
        "Relazione {type} dedotta da {source} a {target}.",
        "{type} relation inferred from {source} to {target}.",
        "从 {source} 推断出到 {target} 的 {type} 关联关系。"),
    "rule.automation.name": _m(
        "Regola di automazione: un Curated Dataset approvato avvia la sincronizzazione del mapping",
        "Automation rule: an approved Curated Dataset triggers the mapping sync",
        "自动化规则: 已批准的 Curated Dataset 触发映射同步"),
    "rule.automation.desc": _m(
        "Quando un Curated Dataset viene approvato, il mapping incrementale può aggiornare oggetti, "
        "relazioni, vettori, regole logiche e azioni.",
        "When a Curated Dataset is approved, the incremental mapping can update objects, relations, "
        "vectors, logic rules and actions.",
        "当 Curated Dataset 被批准后，增量本体映射可更新对象、关系、向量、逻辑规则与动作。"),
    "rule.business.name": _m("Regola di business: {name}", "Business rule: {name}", "业务规则: {name}"),

    # ── Mapping: generated actions ───────────────────────────────────────
    "action.queued": _m("{name}: esecuzione in coda", "{name}: queued for execution", "{name} 已排队执行"),
    "action.create.name": _m("Crea record {entity}", "Create {entity} record", "创建{entity}"),
    "action.create.desc": _m(
        "Crea un record dell'oggetto {entity}.", "Creates an object record of {entity}.", "创建{entity}的对象记录。"),
    "action.update.name": _m("Aggiorna record {entity}", "Update {entity} record", "更新{entity}"),
    "action.update.desc": _m(
        "Aggiorna un record dell'oggetto {entity}.", "Updates an object record of {entity}.", "更新{entity}的对象记录。"),
    "action.state.name": _m("Cambia {property} di {entity}", "Change {property} of {entity}", "变更{entity}的{property}"),
    "action.state.desc": _m(
        "Cambia il campo di stato {property} di {entity}.",
        "Changes the state field {property} of {entity}.",
        "变更{entity}的状态字段 {property}。"),
    "action.timestamp.name": _m(
        "Aggiorna {property} di {entity}", "Update {property} of {entity}", "更新{entity}的{property}"),
    "action.timestamp.desc": _m(
        "Aggiorna il campo data/ora {property} di {entity}.",
        "Updates the timestamp field {property} of {entity}.",
        "更新{entity}的时间戳字段 {property}。"),
    "action.link.name": _m("Collega {source} a {target}", "Link {source} to {target}", "关联{source}与{target}"),
    "action.link.desc": _m(
        "Crea la relazione {type} tra {source} e {target}.",
        "Creates the {type} relation between {source} and {target}.",
        "关联 {source} 与 {target} 之间的 {type} 关系。"),
    "action.unlink.name": _m(
        "Scollega {source} da {target}", "Unlink {source} from {target}", "取消关联{source}与{target}"),
    "action.unlink.desc": _m(
        "Rimuove la relazione {type} tra {source} e {target}.",
        "Removes the {type} relation between {source} and {target}.",
        "取消关联 {source} 与 {target} 之间的 {type} 关系。"),
    "action.review.name": _m(
        "Revisiona i mapping proposti", "Review the proposed mappings", "审核映射候选结果"),
    "action.review.desc": _m(
        "Revisiona e approva i mapping, le regole logiche e le azioni generati automaticamente.",
        "Review and approve the automatically generated mappings, logic rules and actions.",
        "审核并批准自动生成的映射、逻辑规则与动作候选。"),
    "action.repair.name": _m(
        "Correggi i problemi di qualità dei dati", "Fix data quality problems", "修复数据质量问题"),
    "action.repair.desc": _m(
        "Corregge le proprietà mancanti, duplicate o non valide degli oggetti mappati.",
        "Fixes missing, duplicate or invalid properties of the mapped objects.",
        "修复缺失、重复或无效的映射对象属性。"),
    "action.writeback.name": _m(
        "Sincronizza gli oggetti approvati con i sistemi esterni",
        "Sync approved objects to external systems",
        "同步已批准对象到外部系统"),
    "action.writeback.desc": _m(
        "Riporta nei sistemi esterni le modifiche agli oggetti approvate.",
        "Writes the approved object changes back to external systems.",
        "将已批准的对象变更写回外部系统。"),

    # ── "Discover" templates (logic rules and actions) ───────────────────
    "rule.discover.validation.name": _m(
        "Validazione: completezza dei dati", "Validation: data completeness", "Validation: 数据完整性检查"),
    "rule.discover.validation.desc": _m(
        "Completezza: controlla i campi obbligatori e la percentuale di valori vuoti",
        "Completeness: checks required fields and the share of empty values",
        "完整性: 检查必填字段和 null 率"),
    "rule.discover.quality.name": _m(
        "Qualità: monitoraggio dei dati", "Quality: data monitoring", "Quality: 数据质量监控"),
    "rule.discover.quality.desc": _m(
        "Qualità: tiene sotto controllo duplicati e valori anomali",
        "Quality: monitors duplicates and outliers",
        "质量: 监控重复率和异常值"),
    "rule.discover.business.name": _m(
        "Business: regole di dominio", "Business: domain rules", "Business: 业务规则推导"),
    "rule.discover.business.desc": _m(
        "Business: regole basate sulla conoscenza del dominio",
        "Business: rules based on domain knowledge",
        "业务: 基于领域知识的业务规则"),
    "rule.discover.inference.name": _m(
        "Inferenza: relazioni dal grafo", "Inference: relations from the graph", "Inference: 图推导关系"),
    "rule.discover.inference.desc": _m(
        "Inferenza: deduce i legami impliciti dalle relazioni tra entità",
        "Inference: derives implicit links from the entity relations",
        "推导: 基于实体关系推导隐含关联"),
    "rule.discover.state.name": _m(
        "Stato: regole di transizione", "State: transition rules", "State: 状态流转规则"),
    "rule.discover.state.desc": _m(
        "Stato: passaggi di stato dei dati e processo di revisione",
        "State: data state transitions and review process",
        "状态: 数据状态流转和审核流程"),
    "rule.discover.security.name": _m(
        "Sicurezza: controllo degli accessi", "Security: access control", "Security: 访问控制"),
    "rule.discover.security.desc": _m(
        "Sicurezza: limita lettura e scrittura in base al ruolo",
        "Security: restricts reads and writes by role",
        "安全: 基于角色限制读写权限"),
    "rule.discover.automation.name": _m(
        "Automazione: sincronizzazione automatica", "Automation: automatic sync", "Automation: 自动同步触发"),
    "rule.discover.automation.desc": _m(
        "Automazione: avvia l'aggiornamento incrementale dopo l'approvazione del Curated Dataset",
        "Automation: triggers the incremental update once the Curated Dataset is approved",
        "自动化: Curated 审批通过后触发增量更新"),
    "action.discover.create.desc": _m(
        "Crea un'entità {entity}", "Creates a {entity} entity", "创建 {entity} 实体"),
    "action.discover.link.name": _m(
        "Collegamento: gestione delle relazioni", "Link: relation maintenance", "Link: 关系维护"),
    "action.discover.link.desc": _m(
        "Gestisce i collegamenti tra le entità", "Maintains the links between entities", "维护实体间的关系链接"),
    "action.discover.state.name": _m("Stato: transizione", "State: transition", "State: 状态流转"),
    "action.discover.state.desc": _m(
        "Esegue il cambio di stato di un'entità", "Performs the state change of an entity", "执行实体状态迁移操作"),
    "action.discover.review.name": _m(
        "Revisione: conferma manuale", "Review: manual confirmation", "Review: 人工审核确认"),
    "action.discover.review.desc": _m(
        "Revisione manuale dei dati in stato pending_review",
        "Manual review of the data in pending_review",
        "对 pending_review 数据进行人工审核"),
    "action.discover.repair.name": _m(
        "Correzione: qualità dei dati", "Repair: data quality", "Repair: 数据质量修复"),
    "action.discover.repair.desc": _m(
        "Corregge i dati anomali segnalati dal report di qualità",
        "Fixes the anomalies flagged by the quality report",
        "修复质量报告中标记的异常数据"),
    "action.discover.writeback.name": _m(
        "Scrittura esterna: invio ai sistemi", "Writeback: external systems", "Writeback: 外部写回"),
    "action.discover.writeback.desc": _m(
        "Riporta nei sistemi esterni i dati approvati",
        "Writes the approved data back to external systems",
        "将审核通过的数据写回外部系统"),
}
