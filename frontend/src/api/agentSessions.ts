import { apiClient } from './client'

export interface AgentSession {
  id: string
  agent_id: string
  owner_user_id: string
  status: string
  active_turn_id?: string | null
  title?: string | null
  created_at?: string | null
  updated_at?: string | null
}

/** A document the answer is based on; `n` is the `[n]` written in its text. */
export interface AnswerCitation {
  n: number
  ontology_id: string
  /** null once the file has been deleted */
  file_id: string | null
  filename: string
  /** null when the format has no pages or the passage was not located */
  page: number | null
  page_kind: 'page' | 'slide' | null
  quotes: string[]
}

export interface AgentMessage {
  id: string
  session_id: string
  turn_id?: string | null
  role: 'user' | 'assistant' | 'system' | 'tool'
  ordinal: number
  content?: string | null
  citations?: AnswerCitation[] | null
  created_at?: string | null
}

export const agentSessionsApi = {
  list: (agentId: string) =>
    apiClient.get<{ items: AgentSession[]; next_cursor: string | null; has_more: boolean }>(`/agents/${agentId}/sessions`),
  create: (agentId: string, title?: string) =>
    apiClient.post<AgentSession>(`/agents/${agentId}/sessions`, { title }),
  /** Closes the session: it leaves the list and its messages follow the retention policy. */
  remove: (sessionId: string) => apiClient.delete(`/agent-sessions/${sessionId}`),
  messages: (sessionId: string) =>
    apiClient.get<{ items: AgentMessage[]; next_cursor: string | null; has_more: boolean }>(`/agent-sessions/${sessionId}/messages`),
}
