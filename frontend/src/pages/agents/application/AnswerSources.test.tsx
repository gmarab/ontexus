import '@/i18n'
import i18n from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import AnswerSources from './AnswerSources'
import { apiClient } from '@/api/client'
import type { AnswerCitation } from '@/api/agentSessions'

const citation = (over: Partial<AnswerCitation> = {}): AnswerCitation => ({
  n: 1, ontology_id: 'o-1', file_id: 'f-1', filename: 'contratto.pdf', page: 7, page_kind: 'page',
  quotes: ['scade il 31 maggio'], ...over,
})

describe('AnswerSources', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('it')
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
  })
  afterEach(() => { vi.restoreAllMocks() })

  it('shows file, page or slide, and quote', () => {
    render(<AnswerSources citations={[citation(),
      citation({ n: 2, filename: 'piano.pptx', page: 3, page_kind: 'slide', quotes: [] }),
      citation({ n: 3, filename: 'nota.docx', page: null, page_kind: null, quotes: [] })]} />)
    expect(screen.getByText('Fonti')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'contratto.pdf, p. 7' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'piano.pptx, slide 3' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'nota.docx' })).toBeTruthy()
    expect(screen.getByText('“scade il 31 maggio”')).toBeTruthy()
  })

  it('shows nothing for an answer without sources', () => {
    const { container } = render(<><AnswerSources citations={null} /><AnswerSources citations={[]} /></>)
    expect(container.innerHTML).toBe('')
  })

  it('keeps the name of a deleted file without a link', () => {
    render(<AnswerSources citations={[citation({ file_id: null })]} />)
    expect(screen.getByText('contratto.pdf, p. 7')).toBeTruthy()
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('opens a PDF at the cited page', async () => {
    const tab = { location: { href: '' }, opener: window, close: vi.fn() }
    vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window)
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue(new Blob(['%PDF']))
    render(<AnswerSources citations={[citation()]} />)
    fireEvent.click(screen.getByRole('button'))
    await waitFor(() => expect(tab.location.href).toBe('blob:x#page=7'))
    expect(get).toHaveBeenCalledWith('/ontologies/o-1/files/f-1/content', { responseType: 'blob' })
    expect(tab.opener).toBeNull()
  })

  it('downloads other formats instead of opening them', async () => {
    const open = vi.spyOn(window, 'open')
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    vi.spyOn(apiClient, 'get').mockResolvedValue(new Blob(['x']))
    render(<AnswerSources citations={[citation({ filename: 'nota.docx', page: null })]} />)
    fireEvent.click(screen.getByRole('button'))
    await waitFor(() => expect(click).toHaveBeenCalled())
    expect(open).not.toHaveBeenCalled()
  })

  it('tells when the document cannot be opened', async () => {
    const tab = { location: { href: '' }, opener: null, close: vi.fn() }
    vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window)
    vi.spyOn(apiClient, 'get').mockRejectedValue(new Error('404'))
    render(<AnswerSources citations={[citation()]} />)
    fireEvent.click(screen.getByRole('button'))
    expect((await screen.findByRole('alert')).textContent).toBe('Impossibile aprire il documento')
    expect(tab.close).toHaveBeenCalled()
  })
})
