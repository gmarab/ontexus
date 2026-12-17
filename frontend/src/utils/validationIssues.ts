import type { TFunction } from 'i18next'

export interface ValidationIssue {
  code?: string
  message: string
  location?: Record<string, unknown>
}

/** Localized text of an issue found by the backend's PostHarnessValidator.
 * The stored `message` is only a fallback for codes missing from the locales;
 * the `_generic` variants cover reports saved without the values to fill in. */
export function issueMessage(t: TFunction, issue: ValidationIssue): string {
  if (!issue.code) return issue.message
  return t(`extract.issue.${issue.code}`, {
    ...issue.location,
    context: issue.location ? undefined : 'generic',
    defaultValue: issue.message,
  })
}
