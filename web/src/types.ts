export type Page = 'home' | 'chart' | 'knowledge' | 'method' | 'history' | 'admin' | 'suspended'

export type Pillar = {
  name: string
  value: string
  stem: string
  branch: string
  wuxing: string
  na_yin: string
  stem_relation: string
  branch_relation: string
  hidden_stems: string[]
  hidden_stem_relations?: string[]
  auxiliary_relations?: string[]
  di_shi?: string
  xing_yun?: string
  self_seat?: string
  xun?: string
  xun_kong?: string
}

export type LuckYear = {
  index: number
  age: number
  year: number
  gan_zhi: string
  xun?: string
  xun_kong?: string
}

export type NoviceSummaryItem = {
  key: string
  label: string
  value: string
  explanation: string
}

export type Chart = {
  engine: { name: string; version: string; policy: string }
  input: {
    calendar: string
    local_datetime: string
    time_unknown?: boolean
    hour?: number | null
    minute?: number | null
    representative_time?: string
    civil_local_datetime?: string
    calculated_local_datetime?: string
    timezone: string
    location: string
    location_profile?: string | null
    latitude?: number | null
    longitude?: number | null
    gender: string
    true_solar_time_requested: boolean
    true_solar_time_applied?: boolean
    true_solar_correction_minutes?: number
    lunar_year?: number
    lunar_month?: number
    lunar_day?: number
    leap_month?: boolean
  }
  solar: { date: string; time: string; civil_date?: string; civil_time?: string }
  lunar: { text: string; year: string; month: string; day: string; animal: string }
  pillars: Pillar[]
  day_master: { stem: string; wuxing: string; yin_yang: string }
  elements: { name: string; count: number }[]
  nearby_solar_terms: { name: string; at: string }[]
  dayun: {
    gender_rule: string
    direction?: string
    start_year: number
    start_month: number
    start_day: number
    start_hour?: number
    start_solar: string
    periods: {
      index: number
      gan_zhi: string
      start_year: number
      end_year: number
      start_age: number
      end_age: number
      xun?: string
      xun_kong?: string
      xiaoyun?: LuckYear[]
      liunian?: LuckYear[]
    }[]
  } | null
  extra_pillars?: { key: string; label: string; value: string; na_yin: string; explanation: string }[]
  kong_wang?: { year: string; month: string; day: string; time: string }
  shen_sha?: { status: string; rule_set?: string; basis?: string; items: { id?: string; name?: string; basis?: string; target_branch?: string; matched_pillars?: string[]; rule_version?: string; source_note?: string }[]; note: string }
  warnings: string[]
  novice_summary?: NoviceSummaryItem[]
  field_explanations?: Record<string, string>
  time_candidates?: {
    branch: string
    label: string
    representative_time: string
    pillars: string[]
    day_master: { stem: string; wuxing: string; yin_yang: string }
    dayun_start?: string | null
  }[]
}

export type Source = {
  id: string
  title: string
  provider: string
  kind: string
  license: string
  url: string
  local_path: string | null
  sha256: string | null
  accessed_at?: string
  notes?: string
}

export type Track = {
  slug: string
  title: string
  stage: string
  status: string
  description: string
  next_action: string
}

export type Term = {
  slug: string
  name: string
  aliases: string[]
  category: string
  system: string
  definition: string
  interpretation: string
  source_id: string
}

export type Overview = {
  counts: {
    source_documents: number
    terms: number
    solar_terms: number
    calendar_rows: number
    content_tracks: number
    reference_documents?: number
    reference_chunks?: number
  }
  sources: Source[]
  tracks: Track[]
  example_chart: Chart | null
}

export type ChartForm = {
  calendar: 'gregorian' | 'lunar'
  year: string
  month: string
  day: string
  hour: string
  minute: string
  time_unknown: boolean
  gender: '' | 'male' | 'female' | 'unspecified'
  timezone: string
  location: string
  true_solar_time: boolean
  leap_month: boolean
}

export type User = {
  id: number
  email: string
  username?: string | null
  role: 'user' | 'admin'
  status: 'active' | 'suspended'
  ai_analysis_enabled: boolean
  suspension_reason_code?: string | null
  suspension_reason?: string | null
  suspended_at?: string | null
  created_at?: string
  last_login_at?: string | null
}

export type AuthState = { user: User | null; tier: 'guest' | 'registered'; max_tokens: number }

export type SuspensionInfo = {
  code: 'account_suspended'
  message: string
  reason_code: string
  reason_label: string
  reason: string
  suspended_at: string | null
  contact: string
}

export type AIConfig = {
  configured: boolean
  source: 'account' | 'server' | 'none'
  provider: string
  base_url: string
  model: string
  api_key_set: boolean
  updated_at: string | null
}

export type AIAnalysis = {
  overview: string
  research_position?: { independent_thesis: string; reference_use: string }
  sections: { title: string; conclusion: string; evidence: string[]; reference_notes?: string[]; uncertainty: string }[]
  questions_to_refine: string[]
  limitations: string[]
  disclaimer: string
}

export type HistoryItem = {
  id: number
  created_at: string
  source: string
  user_id: number | null
  label: string
  input: Record<string, unknown>
  chart?: Chart
  account_email?: string | null
  visitor_record?: boolean
}

export type AdminUser = User & {
  is_primary_admin?: boolean
  chart_count: number
  ai_analysis_count: number
}

export type AdminAIAnalysis = {
  id: number
  history_id: number
  user_id: number
  account_email: string
  model: string
  prompt_version: string
  request: Record<string, unknown> | null
  analysis: AIAnalysis | null
  raw_text: string | null
  status: string
  error: string | null
  chart_label: string
  created_at: string
  total_tokens: number | null
}
