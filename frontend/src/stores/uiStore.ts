import { create } from 'zustand'
import i18n from '@/i18n'

export type Lang = 'it' | 'en' | 'zh'

interface UIState {
  lang: Lang
  setLang: (lang: Lang) => void
}

// i18n reads the persisted `lang` key at startup, so it is the single source of truth.
export const useUIStore = create<UIState>()(set => ({
  lang: i18n.language as Lang,
  setLang: (lang) => {
    localStorage.setItem('lang', lang)
    i18n.changeLanguage(lang)
    set({ lang })
  },
}))
