import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import it from './i18n/it.json'
import zh from './i18n/zh.json'
import en from './i18n/en.json'

i18n.use(initReactI18next).init({
  resources: {
    it: { translation: it },
    zh: { translation: zh },
    en: { translation: en },
  },
  lng: localStorage.getItem('lang') || 'it',
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
})

export default i18n
