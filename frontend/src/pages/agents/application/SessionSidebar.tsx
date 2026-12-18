import { Trash2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { AgentSession } from '@/api/agentSessions'

interface Props {
  sessions: AgentSession[]
  activeSessionId: string | null
  onSelect: (sessionId: string) => void
  onNew: () => void
  onDelete?: (sessionId: string) => void
}

export default function SessionSidebar({ sessions, activeSessionId, onSelect, onNew, onDelete }: Props) {
  const { t } = useTranslation()

  return (
    <div className="border-r w-56 shrink-0 flex flex-col" data-testid="session-sidebar">
      <div className="p-3 border-b">
        <button type="button" data-testid="session-new" onClick={onNew}
          className="w-full bg-black text-white rounded-lg px-3 py-1.5 text-sm hover:bg-gray-800">
          {t('agent.app.new_session', '+ New')}
        </button>
      </div>
      <div className="flex-1 overflow-auto p-2 space-y-1">
        {sessions.map(s => (
          <div key={s.id}
            className={`group flex items-center rounded-lg ${activeSessionId === s.id ? 'bg-black text-white' : 'hover:bg-gray-100'}`}>
            <button type="button"
              onClick={() => onSelect(s.id)}
              title={s.title || undefined}
              className="flex-1 min-w-0 text-left px-3 py-2 text-sm truncate">
              {s.title || t('agent.app.new_chat', '新对话')}
              {s.status === 'closed' && <span className="ml-2 text-xs opacity-60">closed</span>}
            </button>
            {onDelete && (
              <button type="button" onClick={() => onDelete(s.id)}
                aria-label={t('agent.app.delete_session')} title={t('agent.app.delete_session')}
                data-testid={`session-delete-${s.id}`}
                className="shrink-0 p-1.5 mr-1 rounded opacity-0 group-hover:opacity-100 focus:opacity-100 hover:bg-red-100 hover:text-red-700">
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        ))}
        {sessions.length === 0 && (
          <p className="text-xs text-gray-400 p-3">{t('agent.app.no_sessions', '暂无会话')}</p>
        )}
      </div>
    </div>
  )
}
