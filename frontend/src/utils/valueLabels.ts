import type { TFunction } from 'i18next'

/** Values persisted in Chinese (domains, usage tags, relation types, built-in
 * tool names). Only their on-screen label is localized; the stored value
 * must stay untouched. */
const VALUE_KEYS: Record<string, string> = {
  '供应链': 'supply_chain',
  '采购': 'procurement',
  '财务': 'finance',
  '医疗': 'healthcare',
  '金融': 'banking',
  '法律': 'legal',
  '教育': 'education',
  '科技': 'technology',
  '制造': 'manufacturing',
  '能源': 'energy',
  '通用': 'general',
  '其他': 'other',
  'VLM提取': 'vlm_extraction',
  '结构化提取': 'structured_extraction',
  '宽表分析': 'wide_table_analysis',
  'OCR文字提取': 'ocr_extraction',
  '关联': 'related_to',
  '供应': 'supplies',
  '存储': 'stores',
  '处理': 'processes',
  '网页查询': 'web_search',
}

/** Localized label for a known stored value; anything else is returned as is. */
export function valueLabel(t: TFunction, value: string): string {
  const key = VALUE_KEYS[value]
  return key ? t(`values.${key}`) : value
}

const DATE_LOCALES: Record<string, string> = { it: 'it-IT', zh: 'zh-CN', en: 'en-US' }

export function dateLocale(lang: string): string {
  return DATE_LOCALES[lang] ?? 'en-US'
}
