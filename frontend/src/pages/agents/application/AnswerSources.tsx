import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { AnswerCitation } from '@/api/agentSessions'
import { ontologyApi } from '@/api/ontologies'

/** Documents an Agent answer is based on, numbered like the `[n]` in its text.
 * The backend only stores sources it handed to the model, so nothing here is
 * written by the model itself. */
export default function AnswerSources({ citations }: { citations?: AnswerCitation[] | null }) {
  const { t } = useTranslation()
  const [failed, setFailed] = useState<number | null>(null)
  if (!Array.isArray(citations) || citations.length === 0) return null

  const label = (c: AnswerCitation) => {
    if (c.page == null) return c.filename
    const page = c.page_kind === 'slide'
      ? t('agent.app.source_slide', { page: c.page })
      : t('agent.app.source_page', { page: c.page })
    return `${c.filename}, ${page}`
  }

  const open = async (c: AnswerCitation) => {
    setFailed(null)
    const isPdf = c.filename.toLowerCase().endsWith('.pdf')
    // opened before the request: a tab opened after it is blocked as a popup
    const tab = isPdf ? window.open('', '_blank') : null
    if (tab) tab.opener = null
    try {
      await ontologyApi.openFile(c.ontology_id, c.file_id as string, c.filename, tab, c.page)
    } catch {
      tab?.close()
      setFailed(c.n)
    }
  }

  return (
    <div className="mt-2 border-t border-gray-300 pt-2 text-xs text-gray-600" data-testid="answer-sources">
      <p className="font-medium">{t('agent.app.sources')}</p>
      <ul className="mt-1 space-y-1">
        {citations.map(c => (
          <li key={c.n}>
            <span>[{c.n}] </span>
            {c.file_id ? (
              <button type="button" onClick={() => { void open(c) }} className="text-blue-600 hover:underline text-left">
                {label(c)}
              </button>
            ) : <span>{label(c)}</span>}
            {c.quotes.length > 0 && (
              <p className="pl-5 text-gray-500 line-clamp-2" title={c.quotes.join('\n\n')}>“{c.quotes[0]}”</p>
            )}
            {failed === c.n && (
              <p className="pl-5 text-red-600" role="alert">{t('agent.app.source_open_failed')}</p>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
