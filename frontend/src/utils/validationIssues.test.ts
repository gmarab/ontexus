import { describe, expect, it } from 'vitest'
import i18n from '@/i18n'
import { issueMessage } from './validationIssues'

const t = i18n.getFixedT('it')

describe('issueMessage', () => {
  it('translates a stored Chinese message from its code and location', () => {
    expect(issueMessage(t, {
      code: 'LOGIC_BROKEN_ENTITY_REF',
      message: '逻辑规则「Consumo」的 linked_entities 中「SAC/RMV」不存在于 entities',
      location: { rule: 'Consumo', missing: 'SAC/RMV' },
    })).toBe('La regola logica «Consumo» è collegata a «SAC/RMV», che non è tra le entità estratte')
  })

  it('uses the generic text when the report has no values to fill in', () => {
    expect(issueMessage(t, { code: 'RELATION_DUPLICATE', message: '重复' }))
      .toBe('Relazione duplicata: rimossa automaticamente')
    expect(issueMessage(t, { code: 'EMPTY_ENTITIES', message: '为空' })).toMatch(/^L'LLM non ha estratto/)
  })

  it('falls back to the stored message for unknown codes', () => {
    expect(issueMessage(t, { code: 'SOMETHING_NEW', message: 'New issue' })).toBe('New issue')
  })
})
