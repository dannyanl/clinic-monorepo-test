import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import es from './locales/es'
import en from './locales/en'
import pt from './locales/pt'
import fr from './locales/fr'

type FlatDict = Record<string, string>

const legacyToV6: Record<string, string> = {
  'appointmentType.consulta': 'appointmentType.consultation',
  'appointmentType.cirugia': 'appointmentType.surgery',
  'appointmentType.procedimiento': 'appointmentType.procedure',
  'appointmentType.seguimiento': 'appointmentType.follow_up',
  'appointmentType.urgencia': 'appointmentType.emergency',
  'appointmentType.telemedicina': 'appointmentType.telemedicine',
  'appointmentType.estudio': 'appointmentType.study',
}

function mergeLegacy(dict: FlatDict): FlatDict {
  const merged = { ...dict }
  for (const [legacy, v6] of Object.entries(legacyToV6)) {
    if (merged[v6] && !merged[legacy]) {
      merged[legacy] = merged[v6]
    }
  }
  return merged
}

const dictionaries = {
  es: mergeLegacy(es as FlatDict),
  en: mergeLegacy(en as FlatDict),
  pt: mergeLegacy(pt as FlatDict),
  fr: mergeLegacy(fr as FlatDict),
}

type Lang = keyof typeof dictionaries
type Key = keyof (typeof dictionaries)['en']

interface I18nState {
  lang: Lang
  setLang: (l: Lang) => void
  t: (k: Key, vars?: Record<string, string>) => string
}

export const SUPPORTED_LANGS: { code: Lang; label: string; flag: string }[] = [
  { code: 'en', label: 'English', flag: '🇺🇸' },
  { code: 'es', label: 'Español', flag: '🇪🇸' },
  { code: 'pt', label: 'Português', flag: '🇧🇷' },
  { code: 'fr', label: 'Français', flag: '🇫🇷' },
]

function getBrowserLang(): Lang {
  const browserLang = navigator.language?.slice(0, 2) as Lang
  const supported: Lang[] = ['en', 'es', 'pt', 'fr']
  return supported.includes(browserLang) ? browserLang : 'en'
}

const initialLang: Lang = getBrowserLang()
if (typeof document !== 'undefined') {
  document.documentElement.lang = initialLang
}

export const useI18n = create<I18nState>()(
  persist(
    (set, get) => ({
      lang: initialLang,
      setLang: (l) => {
        document.documentElement.lang = l
        set({ lang: l })
      },
      t: (k, vars) => {
        const dict = dictionaries[get().lang] as Record<string, string>
        const fallback = (dictionaries['en'] as Record<string, string>)[k] ?? k
        let str = dict[k] ?? fallback
        if (import.meta.env.DEV && !dict[k]) {
          console.warn(`[i18n] Missing key "${k}" in lang "${get().lang}"`)
        }
        if (vars) {
          for (const [key, val] of Object.entries(vars)) {
            str = str.replace(`{${key}}`, val)
          }
        }
        return str
      },
    }),
    {
      name: 'clinic-lang',
      partialize: (state) => ({ lang: state.lang }),
      onRehydrateStorage: () => (state) => {
        if (state && typeof document !== 'undefined') {
          document.documentElement.lang = state.lang
        }
      },
    }
  )
)
