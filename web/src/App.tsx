import { FormEvent, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Ban,
  BookOpen,
  CalendarDays,
  Check,
  ChevronRight,
  CircleHelp,
  CheckCircle2,
  Clock3,
  Compass,
  Database,
  ExternalLink,
  Eye,
  GitBranch,
  Layers3,
  Library,
  KeyRound,
  MapPin,
  Menu,
  RefreshCw,
  ScrollText,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserCog,
  X,
} from 'lucide-react'
import type { AdminAIAnalysis, AdminUser, AIAnalysis, AIConfig, AuthState, Chart, ChartForm, HistoryItem, Overview, Page, Source, SuspensionInfo, Term, User } from './types'

const API_BASE = import.meta.env.VITE_API_BASE ?? '/api'
type AnalyzeHandler = (question: string, previousAnalysis?: AIAnalysis | null) => void

const fallbackForm: ChartForm = {
  calendar: 'gregorian',
  year: '',
  month: '',
  day: '',
  hour: '',
  minute: '',
  time_unknown: false,
  gender: '',
  timezone: 'Asia/Shanghai',
  location: '北京',
  true_solar_time: false,
  leap_month: false,
}
const fallbackChart: Chart = {
  engine: { name: 'lunar-python', version: '1.4.8', policy: 'solar-calendar-v1' },
  input: { calendar: 'gregorian', local_datetime: '1994-08-16T14:30:00', timezone: 'Asia/Shanghai', location: '香港', gender: 'male', true_solar_time_requested: false },
  solar: { date: '1994-08-16', time: '1994-08-16 14:30:00' },
  lunar: { text: '一九九四年七月初十', year: '一九九四', month: '七', day: '初十', animal: '狗' },
  pillars: [
    { name: '年柱', value: '甲戌', stem: '甲', branch: '戌', wuxing: '木土', na_yin: '山头火', stem_relation: '比肩', branch_relation: '偏财', hidden_stems: ['戊', '辛', '丁'] },
    { name: '月柱', value: '壬申', stem: '壬', branch: '申', wuxing: '水金', na_yin: '剑锋金', stem_relation: '偏印', branch_relation: '七杀', hidden_stems: ['庚', '壬', '戊'] },
    { name: '日柱', value: '甲戌', stem: '甲', branch: '戌', wuxing: '木土', na_yin: '山头火', stem_relation: '日主', branch_relation: '偏财', hidden_stems: ['戊', '辛', '丁'] },
    { name: '时柱', value: '辛未', stem: '辛', branch: '未', wuxing: '金土', na_yin: '路旁土', stem_relation: '正官', branch_relation: '正财', hidden_stems: ['己', '丁', '乙'] },
  ],
  day_master: { stem: '甲', wuxing: '木', yin_yang: '阳' },
  elements: [{ name: '木', count: 2 }, { name: '火', count: 0 }, { name: '土', count: 3 }, { name: '金', count: 2 }, { name: '水', count: 1 }],
  nearby_solar_terms: [{ name: '大暑', at: '1994-07-23 09:41:00' }, { name: '立秋', at: '1994-08-08 02:04:22' }, { name: '处暑', at: '1994-08-23 16:43:45' }, { name: '白露', at: '1994-09-08 04:55:07' }],
  dayun: null,
  warnings: ['示例数据仅用于展示结构化结果。', '第一阶段按输入的当地民用时间计算；尚未启用真太阳时、夏令时和经度修正。'],
 }
const fallbackTracks: Overview['tracks'] = [
  { slug: 'bazi-foundation', title: '八字基础', stage: '一期', status: 'active', description: '四柱、节气、藏干、十神与五行的可追溯基础内容。', next_action: '补齐边界样本与规则争议说明' },
  { slug: 'calendar-lab', title: '历法实验室', stage: '一期', status: 'active', description: '公历/农历、节气和时区校正的资料与回归测试。', next_action: '接入 1901–2100 年完整快照并记录版本' },
  { slug: 'knowledge-cards', title: '术语卡片', stage: '一期', status: 'active', description: '以术语、定义、流派、出处和现代解释组成知识库。', next_action: '人工审核当前 62 条条目并记录争议' },
]

const fallbackTerms: Term[] = [
  { slug: 'wuxing', name: '五行', aliases: ['五材'], category: '基础概念', system: 'bazi', definition: '木、火、土、金、水五类象征性分类，用于描述传统术数中的生克与气势关系。', interpretation: '仅作为传统文化描述语言。', source_id: 'term-foundation' },
  { slug: 'jieqi', name: '节气', aliases: ['二十四节气'], category: '历法', system: 'calendar', definition: '太阳周年运动在传统历法中的二十四个时序节点。', interpretation: '边界时刻需要复核。', source_id: 'hko-calendar' },
  { slug: 'shishen', name: '十神', aliases: ['十神关系'], category: '关系系统', system: 'bazi', definition: '以日主为参照，将其他干支映射为十类关系名称。', interpretation: '关系命名不等于现实预言。', source_id: 'term-foundation' },
]

const fallbackSources: Overview['sources'] = [
  { id: 'hko-calendar', title: '香港天文台公历与农历对照表', provider: 'Hong Kong Observatory', kind: 'official_calendar', license: 'HKO open data terms', url: 'https://www.hko.gov.hk/en/gts/time/conversion.htm', local_path: null, sha256: null },
  { id: 'lunar-python', title: 'lunar-python 历法与八字计算库', provider: '6tail', kind: 'dependency', license: 'MIT', url: 'https://github.com/6tail/lunar-python', local_path: null, sha256: null },
]

const elementColors: Record<string, string> = {
  木: '#4f8065',
  火: '#b4513d',
  土: '#9b7745',
  金: '#788286',
  水: '#41677a',
}

const navItems: { id: Page; label: string }[] = [
  { id: 'home', label: '首页' },
  { id: 'chart', label: '在线排盘' },
  { id: 'knowledge', label: '术语库' },
  { id: 'method', label: '资料说明' },
  { id: 'history', label: '历史记录' },
]

function pageFromLocation(): Page {
  const value = new URLSearchParams(window.location.search).get('page')
  return value === 'chart' || value === 'knowledge' || value === 'method' || value === 'history' || value === 'admin' || value === 'suspended' ? value : 'home'
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`)
  if (!response.ok) throw new Error(`请求失败（${response.status}）`)
  return response.json() as Promise<T>
}

type BirthField = 'year' | 'month' | 'day' | 'hour' | 'minute' | 'gender' | 'timezone' | 'location'
type BirthFormErrors = Partial<Record<BirthField, string>>

const birthFields: BirthField[] = ['year', 'month', 'day', 'hour', 'minute', 'gender', 'timezone', 'location']

function validateBirthForm(form: ChartForm): BirthFormErrors {
  const errors: BirthFormErrors = {}
  const integer = (field: BirthField, label: string, min: number, max: number) => {
    const raw = String(form[field] ?? '').trim()
    if (!raw) {
      errors[field] = `请填写${label}`
      return
    }
    if (!/^\d+$/.test(raw)) {
      errors[field] = `${label}应为 ${String(min).padStart(2, '0')}–${String(max).padStart(2, '0')} 之间的整数`
      return
    }
    const value = Number(raw)
    if (!Number.isInteger(value) || value < min || value > max) {
      errors[field] = `${label}应为 ${String(min).padStart(2, '0')}–${String(max).padStart(2, '0')} 之间的数值`
    }
  }

  integer('year', '出生年份', 1901, 2100)
  integer('month', form.calendar === 'lunar' ? '农历月份' : '月份', 1, 12)
  integer('day', form.calendar === 'lunar' ? '农历日期' : '日期', 1, 31)
  if (!form.time_unknown) {
    integer('hour', '时辰', 0, 23)
    integer('minute', '分钟', 0, 59)
  }
  if (form.calendar === 'gregorian' && !errors.year && !errors.month && !errors.day) {
    const year = Number(form.year)
    const month = Number(form.month)
    const day = Number(form.day)
    const candidate = new Date(Date.UTC(year, month - 1, day))
    if (candidate.getUTCFullYear() !== year || candidate.getUTCMonth() !== month - 1 || candidate.getUTCDate() !== day) {
      errors.day = '这个公历日期不存在，请检查月份和日期'
    }
  }
  if (!form.gender) errors.gender = '请选择性别（用于排大运）'
  if (!form.timezone) errors.timezone = '请选择出生时使用的时区'
  if (form.location.length > 120) errors.location = '出生地不能超过 120 个字符'
  return errors
}

function formatApiError(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== 'object') return fallback
  const detail = (payload as { detail?: unknown }).detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
    const message = (detail as { message?: unknown }).message
    if (typeof message === 'string' && message.trim()) return message
  }
  if (!Array.isArray(detail)) return fallback
  const labels: Record<string, string> = { year: '出生年份', month: '月份', day: '日期', hour: '时辰', minute: '分钟', gender: '性别', timezone: '时区', location: '出生地' }
  const messages = detail.map((item) => {
    if (!item || typeof item !== 'object') return ''
    const entry = item as { loc?: unknown; msg?: unknown }
    const loc = Array.isArray(entry.loc) ? String(entry.loc[entry.loc.length - 1] ?? '') : ''
    const message = typeof entry.msg === 'string' ? entry.msg : ''
    if (loc === 'hour') return '时辰应为 00–23 之间的数值'
    if (loc === 'minute') return '分钟应为 00–59 之间的数值'
    if (loc === 'year') return '出生年份应为 1901–2100 之间的数值'
    if (loc === 'month') return '月份应为 01–12 之间的数值'
    if (loc === 'day') return '日期应为 01–31 之间的数值'
    return loc && message ? `${labels[loc] ?? loc}：${message}` : message
  }).filter(Boolean)
  return messages.length ? messages.join('；') : fallback
}

function SectionKicker({ children, icon: Icon = Compass }: { children: string; icon?: typeof Compass }) {
  return <div className="section-kicker"><Icon size={14} strokeWidth={1.8} /> <span>{children}</span></div>
}

function SourceBadge({ children = '规则计算' }: { children?: string }) {
  return <span className="source-badge"><span className="source-dot" />{children}</span>
}

function PillarGrid({ chart, compact = false }: { chart: Chart; compact?: boolean }) {
  return (
    <div className={`pillar-grid ${compact ? 'pillar-grid--compact' : ''}`}>
      {chart.pillars.map((pillar) => (
        <article className="pillar-card" key={pillar.name}>
          <div className="pillar-label">{pillar.name}</div>
          <div className="pillar-glyphs">
            <span className="pillar-stem">{pillar.stem}</span>
            <span className="pillar-branch">{pillar.branch}</span>
          </div>
          <div className="pillar-value">{pillar.value}</div>
          {!compact && <>
            <div className="pillar-relations"><span>主星 {pillar.stem_relation}</span><span>地支 {pillar.branch_relation}</span></div>
            <div className="hidden-stems">藏干 {pillar.hidden_stems.join(' · ')}</div>
            {(pillar.auxiliary_relations ?? pillar.hidden_stem_relations)?.length ? <div className="hidden-relations">副星 {(pillar.auxiliary_relations ?? pillar.hidden_stem_relations ?? []).join(' · ')}</div> : null}
            <div className="pillar-detail-grid">
              <span>星运 <b>{pillar.xing_yun ?? pillar.di_shi ?? '—'}</b></span>
              <span>自坐 <b>{pillar.self_seat ?? '—'}</b></span>
              <span>空亡 <b>{pillar.xun_kong ?? '—'}</b></span>
              <span>纳音 <b>{pillar.na_yin || '—'}</b></span>
            </div>
          </>}
        </article>
      ))}
    </div>
  )
}

function ElementBars({ chart }: { chart: Chart }) {
  const max = Math.max(...chart.elements.map((item) => item.count), 1)
  return (
    <div className="element-bars" aria-label="五行分布">
      {chart.elements.map((item) => (
        <div className="element-row" key={item.name}>
          <div className="element-name"><span className="element-marker" style={{ backgroundColor: elementColors[item.name] }} />{item.name}</div>
          <div className="element-track"><span style={{ width: `${(item.count / max) * 100}%`, backgroundColor: elementColors[item.name] }} /></div>
          <span className="element-count">{item.count}</span>
        </div>
      ))}
    </div>
  )
}

function BirthForm({ form, setForm, onSubmit, busy }: { form: ChartForm; setForm: (next: ChartForm) => void; onSubmit: (event: FormEvent<HTMLFormElement>) => void; busy: boolean }) {
  const [touched, setTouched] = useState<Set<BirthField>>(new Set())
  const update = <K extends keyof ChartForm>(key: K, value: ChartForm[K]) => setForm({ ...form, [key]: value })
  const selectCalendar = (calendar: ChartForm['calendar']) => setForm({ ...form, calendar, leap_month: calendar === 'lunar' ? form.leap_month : false })
  const locationTimezones: Record<string, string> = {
    香港: 'Asia/Hong_Kong', 北京: 'Asia/Shanghai', 沈阳: 'Asia/Shanghai', 上海: 'Asia/Shanghai', 台北: 'Asia/Taipei',
    新加坡: 'Asia/Singapore', 珀斯: 'Australia/Perth', 伦敦: 'Europe/London', 洛杉矶: 'America/Los_Angeles',
  }
  const changeLocation = (value: string) => setForm({ ...form, location: value, timezone: locationTimezones[value] ?? form.timezone })
  const errors = validateBirthForm(form)
  const visibleErrors: BirthFormErrors = {}
  birthFields.forEach((field) => {
    if (touched.has(field) && errors[field]) visibleErrors[field] = errors[field]
  })
  const touch = (field: BirthField) => setTouched((previous) => new Set(previous).add(field))
  const hint = (field: BirthField, text: string) => <small id={`${field}-hint`} className={visibleErrors[field] ? 'field-error' : undefined} role={visibleErrors[field] ? 'alert' : undefined}>{visibleErrors[field] ?? text}</small>
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    const nextErrors = validateBirthForm(form)
    if (Object.keys(nextErrors).length) {
      event.preventDefault()
      setTouched(new Set(birthFields))
      return
    }
    onSubmit(event)
  }
  return (
    <form className="birth-form" noValidate onSubmit={handleSubmit}>
      <div className="calendar-switch" role="tablist" aria-label="历法类型">
        <button className={`calendar-tab ${form.calendar === 'gregorian' ? 'calendar-tab--active' : ''}`} type="button" role="tab" aria-selected={form.calendar === 'gregorian'} onClick={() => selectCalendar('gregorian')}><CalendarDays size={15} /> 公历</button>
        <button className={`calendar-tab ${form.calendar === 'lunar' ? 'calendar-tab--active' : ''}`} type="button" role="tab" aria-selected={form.calendar === 'lunar'} onClick={() => selectCalendar('lunar')}>农历</button>
      </div>
      {Object.keys(visibleErrors).length > 0 && <div className="form-error-summary" role="alert"><AlertTriangle size={15} /><span>请先修正标红的输入，再生成命盘。</span></div>}
      <div className="form-grid form-grid--date">
        <label><span>{form.calendar === 'lunar' ? '农历年份' : '出生年份'}</span><input className={visibleErrors.year ? 'field-invalid' : undefined} aria-invalid={Boolean(visibleErrors.year)} aria-describedby="year-hint" type="number" required min="1901" max="2100" step="1" inputMode="numeric" value={form.year} onBlur={() => touch('year')} onChange={(event) => update('year', event.target.value)} />{hint('year', '1901–2100')}</label>
        <label><span>{form.calendar === 'lunar' ? '农历月份' : '月份'}</span><input className={visibleErrors.month ? 'field-invalid' : undefined} aria-invalid={Boolean(visibleErrors.month)} aria-describedby="month-hint" type="number" required min="1" max="12" step="1" inputMode="numeric" value={form.month} onBlur={() => touch('month')} onChange={(event) => update('month', event.target.value)} />{hint('month', form.calendar === 'lunar' ? '数字 1–12' : '公历月')}</label>
        <label><span>{form.calendar === 'lunar' ? '农历日期' : '日期'}</span><input className={visibleErrors.day ? 'field-invalid' : undefined} aria-invalid={Boolean(visibleErrors.day)} aria-describedby="day-hint" type="number" required min="1" max="31" step="1" inputMode="numeric" value={form.day} onBlur={() => touch('day')} onChange={(event) => update('day', event.target.value)} />{hint('day', form.calendar === 'lunar' ? '初一填 1' : '当地日期')}</label>
        <label><span>时</span><input className={visibleErrors.hour ? 'field-invalid' : undefined} aria-invalid={Boolean(visibleErrors.hour)} aria-describedby="hour-hint" type="number" required={!form.time_unknown} disabled={form.time_unknown} min="0" max="23" step="1" inputMode="numeric" value={form.hour} onBlur={() => touch('hour')} onChange={(event) => update('hour', event.target.value)} />{hint('hour', form.time_unknown ? '已标记未知' : '应填 00–23')}</label>
        <label><span>分</span><input className={visibleErrors.minute ? 'field-invalid' : undefined} aria-invalid={Boolean(visibleErrors.minute)} aria-describedby="minute-hint" type="number" required={!form.time_unknown} disabled={form.time_unknown} min="0" max="59" step="1" inputMode="numeric" value={form.minute} onBlur={() => touch('minute')} onChange={(event) => update('minute', event.target.value)} />{hint('minute', form.time_unknown ? '已标记未知' : '应填 00–59')}</label>
      </div>
      <label className="check-row check-row--inline time-unknown-row"><input type="checkbox" checked={form.time_unknown} onChange={(event) => setForm({ ...form, time_unknown: event.target.checked, hour: event.target.checked ? '' : form.hour, minute: event.target.checked ? '' : form.minute, true_solar_time: event.target.checked ? false : form.true_solar_time })} /><span>出生时辰未知</span><CircleHelp size={15} /><small>只知道日期时，保留前三柱并列出 12 个时辰候选</small></label>
      {form.calendar === 'lunar' && <label className="check-row check-row--inline"><input type="checkbox" checked={form.leap_month} onChange={(event) => update('leap_month', event.target.checked)} /><span>这是闰月</span><CircleHelp size={15} /><small>只有出生日期明确写作“闰某月”时才勾选</small></label>}
      <div className="form-grid form-grid--details">
        <label className="field-with-icon"><span>出生地</span><span className="input-icon"><MapPin size={15} /></span><input className={visibleErrors.location ? 'field-invalid' : undefined} aria-invalid={Boolean(visibleErrors.location)} aria-describedby="location-hint" list="known-locations" placeholder="例如：北京、香港" value={form.location} onBlur={() => touch('location')} onChange={(event) => changeLocation(event.target.value)} /><datalist id="known-locations">{Object.keys(locationTimezones).map((name) => <option value={name} key={name} />)}</datalist>{hint('location', '默认北京；可按实际地点修改')}</label>
        <label><span>性别</span><select className={visibleErrors.gender ? 'field-invalid' : undefined} aria-invalid={Boolean(visibleErrors.gender)} aria-describedby="gender-hint" required value={form.gender} onBlur={() => touch('gender')} onChange={(event) => update('gender', event.target.value as ChartForm['gender'])}><option value="" disabled>请选择</option><option value="female">女</option><option value="male">男</option></select>{hint('gender', '用于排大运')}</label>
        <label><span>输入时区</span><select className={visibleErrors.timezone ? 'field-invalid' : undefined} aria-invalid={Boolean(visibleErrors.timezone)} aria-describedby="timezone-hint" value={form.timezone} onBlur={() => touch('timezone')} onChange={(event) => update('timezone', event.target.value)}><option value="Asia/Hong_Kong">Asia/Hong_Kong（香港）</option><option value="Asia/Shanghai">Asia/Shanghai（中国内地）</option><option value="Asia/Taipei">Asia/Taipei</option><option value="Asia/Singapore">Asia/Singapore</option><option value="Australia/Perth">Australia/Perth</option><option value="Europe/London">Europe/London</option><option value="America/Los_Angeles">America/Los_Angeles</option><option value="UTC">UTC</option></select>{hint('timezone', '应选出生地在出生时使用的民用时区')}</label>
      </div>
      <label className={`check-row ${form.time_unknown ? 'check-row--disabled' : ''}`}><input type="checkbox" disabled={form.time_unknown} checked={form.true_solar_time} onChange={(event) => update('true_solar_time', event.target.checked)} /><span>应用真太阳时近似校正</span><CircleHelp size={15} /><small>{form.time_unknown ? '时辰未知时暂不校正' : '仅在出生地能匹配经度时生效；结果会显示分钟数与是否应用'}</small></label>
      <div className="form-foot"><span><ShieldCheck size={15} /> 作为私有历史保存</span><button className="button button--primary" type="submit" disabled={busy}>{busy ? '正在校验…' : '生成结构化命盘'} <ArrowUpRight size={16} /></button></div>
    </form>
  )
}

const noviceGlossary: Record<string, string> = {
  pillars: '四柱就是把出生年、月、日、时分别用两个传统历法符号表示；它是这张资料卡的计算结果，不是直接的吉凶评分。',
  day_master: '日主是日柱上方的天干，在传统八字体系里常被当作观察其他字段的参照点。',
  elements: '五行分布只是当前四柱显性干支的数量统计，不能单独推出“好”或“坏”。',
  solar_terms: '节气是太阳周年运动在历法中的时间节点，靠近交界时不同规则可能得到不同月柱。',
  dayun: '大运是传统命理中的时间分段序列；本页只展示计算出的年份区间，不对具体事件做预测。',
}

function Explain({ title, children }: { title: string; children: string }) {
  return <details className="novice-explain"><summary>{title}<CircleHelp size={14} /></summary><p>{children}</p></details>
}

function LegacyChartResult({ chart, full = false, historyId = null, analysis = null, aiBusy = false, tier = 'guest', maxTokens = 2000, onAnalyze }: { chart: Chart; full?: boolean; historyId?: number | null; analysis?: AIAnalysis | null; aiBusy?: boolean; tier?: 'guest' | 'registered'; maxTokens?: number; onAnalyze?: AnalyzeHandler }) {
  const warnings = chart.warnings.length ? chart.warnings : ['当前没有额外边界提醒。']
  const civilTime = (chart.input.civil_local_datetime ?? chart.input.local_datetime).replace('T', ' ')
  const calculatedTime = (chart.input.calculated_local_datetime ?? chart.solar.time).replace('T', ' ')
  const calendarLabel = chart.input.calendar === 'lunar' ? `农历输入${chart.input.leap_month ? '（闰月）' : ''}` : '公历输入'
  return (
    <section className={`chart-result ${full ? 'chart-result--full' : ''} chart-result--advanced`}>
      <div className="result-head">
        <div><SectionKicker icon={ScrollText}>排盘结果</SectionKicker><h2>{chart.lunar.text} <em>· {chart.lunar.animal}年</em></h2><p>{chart.input.location || '地点未指定'} · {civilTime} · {chart.input.timezone}</p></div>
      </div>
      <div className="result-alert result-alert--stacked"><AlertTriangle size={16} /><div>{warnings.map((warning, index) => <p key={`${warning}-${index}`}>{warning}</p>)}</div></div>
      {onAnalyze && <AIWorkbench historyId={historyId} analysis={analysis} busy={aiBusy} tier={tier} maxTokens={maxTokens} onAnalyze={onAnalyze} />}
      <div className="calculation-boundary">
        <div><span>输入历法</span><strong>{calendarLabel}</strong></div>
        <div><span>民用时间</span><strong>{civilTime}</strong></div>
        <div><span>实际计算时间</span><strong>{calculatedTime}</strong></div>
        <div><span>真太阳时校正</span><strong>{chart.input.true_solar_time_applied ? `已应用 ${Number(chart.input.true_solar_correction_minutes ?? 0) >= 0 ? '+' : ''}${chart.input.true_solar_correction_minutes ?? 0} 分钟` : chart.input.true_solar_time_requested ? '请求过，但未应用' : '未启用'}</strong></div>
      </div>
      <PillarGrid chart={chart} />
      <Explain title="四柱是什么？">{chart.field_explanations?.pillars ?? noviceGlossary.pillars}</Explain>
      <div className="result-columns">
        <div className="result-card result-card--element"><div className="result-card-head"><div><span className="eyebrow">ELEMENT BALANCE</span><h3>五行分布</h3></div><span className="day-master">日主 {chart.day_master.stem} · {chart.day_master.yin_yang}{chart.day_master.wuxing}</span></div><ElementBars chart={chart} /><p className="card-note">数量仅是四柱显性干支的结构化计数，不等同于旺衰结论。</p><Explain title="五行分布怎么看？">{chart.field_explanations?.elements ?? noviceGlossary.elements}</Explain></div>
        <div className="result-card"><div className="result-card-head"><div><span className="eyebrow">SOLAR TERMS</span><h3>节气邻近</h3></div><CalendarDays size={19} /></div><div className="term-list">{chart.nearby_solar_terms.slice(-4).map((term) => <div className="term-line" key={`${term.name}-${term.at}`}><span>{term.name}</span><time>{term.at}</time></div>)}</div><p className="card-note">节气是月柱边界的关键数据，临界时刻需要人工复核。</p><Explain title="节气为什么重要？">{chart.field_explanations?.solar_terms ?? noviceGlossary.solar_terms}</Explain></div>
      </div>
      <div className="advanced-fields">
        <div className="result-card"><div className="result-card-head"><div><span className="eyebrow">AUXILIARY FIELDS</span><h3>辅助字段</h3></div><Layers3 size={19} /></div><div className="auxiliary-grid">{chart.extra_pillars?.map((item) => <article key={item.key}><span>{item.label}</span><strong>{item.value}</strong><small>{item.na_yin}</small><p>{item.explanation}</p></article>) ?? <p className="card-note">旧版示例未包含辅助字段，请重新生成命盘。</p>}</div></div>
        <div className="result-card"><div className="result-card-head"><div><span className="eyebrow">BOUNDARY LABELS</span><h3>空亡与神煞状态</h3></div><CircleHelp size={19} /></div>{chart.kong_wang && <div className="kongwang-row"><span>年 {chart.kong_wang.year}</span><span>月 {chart.kong_wang.month}</span><span>日 {chart.kong_wang.day}</span><span>时 {chart.kong_wang.time}</span></div>}<p className="card-note">{chart.shen_sha?.note ?? '当前没有返回神煞状态。不同流派口径并不统一，页面只展示已登记规则的可复算结果。'}</p><Explain title="神煞如何使用？">本页按 common-v3 基准规则展示命中项目、基础柱位和目标。它不是所有流派的统一全表；如需比较传统观点，请单独打开古籍参考。</Explain></div>
      </div>
      {chart.dayun ? <div className="result-card dayun-card"><div className="result-card-head"><div><span className="eyebrow">时间序列</span><h3>大运</h3></div><span className="muted-tag">{chart.dayun.direction ? `${chart.dayun.direction} · ` : ''}{chart.dayun.start_solar.slice(0, 10)} 起运</span></div><div className="dayun-track">{chart.dayun.periods.map((period) => <article className="dayun-item" key={period.index}><span>{period.start_age}–{period.end_age} 岁</span><strong>{period.gan_zhi}</strong><small>{period.start_year}–{period.end_year}</small><details className="luck-years"><summary>展开流年</summary><div>{period.liunian?.map((item) => <span key={`${item.year}-${item.gan_zhi}`}>{item.year} · {item.gan_zhi} · {item.age} 岁</span>) ?? '暂无流年明细'}</div></details></article>)}</div><p className="card-note">起运间隔约 {chart.dayun.start_year} 年 {chart.dayun.start_month} 月 {chart.dayun.start_day} 天；{chart.dayun.gender_rule}。</p></div> : <div className="result-card dayun-card dayun-empty"><h3>大运暂未生成</h3><p>选择性别后即可生成大运序列。</p></div>}
      {full && <div className="result-disclaimer"><ShieldCheck size={17} /><span>本结果用于传统历法与民俗文化的研究、学习和娱乐，不构成医疗、法律、投资、婚恋、职业或其他现实决策建议。</span></div>}
    </section>
  )
}

function LegacyHome({ chart, overview, form, setForm, onGenerate, busy, goTo }: { chart: Chart; overview: Overview | null; form: ChartForm; setForm: (next: ChartForm) => void; onGenerate: (event: FormEvent<HTMLFormElement>) => void; busy: boolean; goTo: (page: Page) => void }) {
  const counts = overview?.counts ?? { source_documents: fallbackSources.length, terms: fallbackTerms.length, solar_terms: 24, calendar_rows: 1096, content_tracks: fallbackTracks.length }
  return <>
    <main>
      <section className="hero shell">
        <div className="hero-copy">
          <div className="eyebrow-row"><span className="live-dot" /> RESEARCH PREVIEW <span className="eyebrow-divider" /> V0.1</div>
          <h1>把复杂排盘，<span>讲清楚。</span></h1>
          <p className="hero-lede">观象把传统历法的计算、术语与出处整理成可以阅读的结构，再让 AI 辅助解释。先看清依据，再谈个人感受。</p>
          <div className="hero-actions"><button className="button button--primary" onClick={() => goTo('chart')}>开始排盘 <ArrowUpRight size={17} /></button><button className="button button--quiet" onClick={() => goTo('method')}>了解方法 <ChevronRight size={16} /></button></div>
          <div className="hero-footnote"><ShieldCheck size={15} /><span>访客记录会留存但仅当前访客身份可见 · 账户记录归属账户</span></div>
        </div>
        <div className="hero-art" aria-label="节气与四柱抽象图示">
          <div className="art-wash" /><div className="orbit orbit--outer" /><div className="orbit orbit--inner" /><div className="orbit-label orbit-label--top">节 · 气</div><div className="orbit-label orbit-label--right">时序</div><div className="orbit-label orbit-label--bottom">观其象</div><div className="art-seal"><span>观</span><small>XIANG</small></div><div className="art-pillar art-pillar--one">甲</div><div className="art-pillar art-pillar--two">壬</div><div className="art-pillar art-pillar--three">辛</div><div className="art-coordinates">24 SOLAR TERMS<br /><span>DETERMINISTIC FIRST</span></div>
        </div>
      </section>

      <section className="trust-strip shell"><div><Database size={18} /><span><strong>{counts.calendar_rows.toLocaleString()}</strong> 条历法快照</span></div><div><BookOpen size={18} /><span><strong>{counts.terms}</strong> 条首批术语</span></div><div><GitBranch size={18} /><span><strong>{counts.source_documents}</strong> 个来源记录</span></div><div><Eye size={18} /><span>计算与解读分层</span></div></section>

      <section className="section shell" id="chart-entry"><div className="section-heading"><div><SectionKicker icon={CalendarDays}>START WITH THE CALENDAR</SectionKicker><h2>先输入一段时间，<br /><span>再让结构自己说话。</span></h2></div><p>支持公历与农历输入，也可按地点近似校正真太阳时。靠近节气、子时或时区边界时，页面会把不确定性逐条写出来。</p></div><div className="chart-entry-grid"><div className="paper-card form-card"><div className="card-topline"><span className="card-index">01</span><span>出生资料</span><span className="card-rule" /></div><BirthForm form={form} setForm={setForm} onSubmit={onGenerate} busy={busy} /></div><div className="preview-card"><div className="preview-top"><div><span className="eyebrow">SAMPLE CHART / 示例数据</span><h3>一份可阅读的结构</h3></div><span className="round-icon"><Layers3 size={18} /></span></div><PillarGrid chart={chart} compact /><div className="preview-divider" /><div className="preview-elements"><span className="eyebrow">五行显性计数</span><ElementBars chart={chart} /></div><button className="text-button text-button--wide" onClick={() => goTo('chart')}>打开完整示例 <ArrowUpRight size={15} /></button></div></div></section>

      <section className="section section--tint"><div className="shell"><div className="section-heading section-heading--center"><div><SectionKicker icon={ShieldCheck}>WHY THIS PLATFORM</SectionKicker><h2>把可信度做成体验的一部分。</h2></div><p>传统术数有流派差异，AI 也会犯错。观象把计算版本、边界提醒和来源入口放到用户看得见的地方。</p></div><div className="principle-grid"><article><div className="principle-number">01</div><Compass size={23} /><h3>计算先于解释</h3><p>四柱、节气、五行由固定引擎生成，模型不负责“猜”出生盘。</p></article><article><div className="principle-number">02</div><Library size={23} /><h3>每段话有出处</h3><p>术语、规则和古籍原文进入同一条依据链，争议也被明确标注。</p></article><article><div className="principle-number">03</div><ShieldCheck size={23} /><h3>边界不被隐藏</h3><p>子时、节气、时区和真太阳时的未决问题，会在结果页直接提示。</p></article></div></div></section>

      <section className="section shell"><div className="section-heading"><div><SectionKicker icon={BookOpen}>KNOWLEDGE, IN LAYERS</SectionKicker><h2>从一个术语，<br /><span>走到一段可核对的解释。</span></h2></div><button className="button button--quiet" onClick={() => goTo('knowledge')}>浏览术语库 <ArrowUpRight size={16} /></button></div><div className="knowledge-preview">{(overview?.tracks ?? fallbackTracks).slice(0, 3).map((track, index) => <article key={track.slug} className="knowledge-card"><span className="card-index">0{index + 1}</span><div className="knowledge-card-icon">{index === 0 ? <ScrollText size={19} /> : index === 1 ? <Clock3 size={19} /> : <BookOpen size={19} />}</div><span className="eyebrow">{track.stage} · {track.status === 'active' ? '正在整理' : '规划中'}</span><h3>{track.title}</h3><p>{track.description}</p><span className="knowledge-next">下一步 <ArrowDownRight size={14} /> {track.next_action}</span></article>)}</div></section>

      <section className="section method-band"><div className="shell"><div className="section-heading"><div><SectionKicker icon={GitBranch}>HOW IT WORKS</SectionKicker><h2>从出生资料到<br /><span>清晰的盘面与阅读。</span></h2></div><p>先得到可核对的排盘结果；AI 解读和古籍原文是两个独立入口，用户可按需要分别使用。</p></div><div className="pipeline"><div className="pipeline-node"><span>01</span><strong>填写出生资料</strong><small>日期 · 时间 · 地点</small></div><div className="pipeline-arrow">→</div><div className="pipeline-node"><span>02</span><strong>生成命盘</strong><small>节气 · 时区 · 四柱</small></div><div className="pipeline-arrow">→</div><div className="pipeline-node pipeline-node--focus"><span>03</span><strong>查看盘面</strong><small>副星 · 星运 · 神煞</small></div><div className="pipeline-arrow">→</div><div className="pipeline-node"><span>04</span><strong>按需阅读</strong><small>AI 解读 或 原文参考</small></div></div></div></section>
    </main>
    <Footer goTo={goTo} />
  </>
}

function LegacyFooter({ goTo }: { goTo: (page: Page) => void }) {
  return <footer className="footer"><div className="shell footer-grid"><div><div className="brand brand--footer"><span className="brand-mark">觀</span><span>观象<small>TRADITIONAL CALENDAR LAB</small></span></div><p>给传统文化一张清楚、克制、可追溯的数字书桌。</p></div><div><span className="footer-label">探索</span><button onClick={() => goTo('chart')}>在线排盘</button><button onClick={() => goTo('knowledge')}>术语库</button><button onClick={() => goTo('method')}>方法与来源</button><button onClick={() => goTo('history')}>历史记录</button></div><div><span className="footer-label">边界说明</span><p className="footer-note">本平台用于传统历法与民俗文化研究、学习和娱乐，不构成医疗、法律、投资、婚恋或职业建议。</p></div></div><div className="shell footer-bottom"><span>© 2026 观象研究预览</span><span>算法与解释分离 · 访客记录私有可见</span></div></footer>
}

function LegacyChartPage({ chart, form, setForm, onGenerate, busy, historyId, analysis, aiBusy, auth, onAnalyze }: { chart: Chart; form: ChartForm; setForm: (next: ChartForm) => void; onGenerate: (event: FormEvent<HTMLFormElement>) => void; busy: boolean; historyId: number | null; analysis: AIAnalysis | null; aiBusy: boolean; auth: AuthState; onAnalyze: AnalyzeHandler }) {
  const [advanced, setAdvanced] = useState(false)
  return <main className="page-shell shell"><div className="page-intro"><SectionKicker icon={CalendarDays}>ONLINE CHART / 在线排盘</SectionKicker><h1>把出生时间整理成<br /><span>一份可核对的结构。</span></h1><p>不需要先学命理：默认只看输入确认、四柱和通俗说明；十二长生、空亡、辅助柱与完整大运都收进技术字段。</p></div><div className="chart-layout"><div className="paper-card form-card form-card--sticky"><div className="card-topline"><span className="card-index">INPUT</span><span>出生资料</span><span className="card-rule" /></div><BirthForm form={form} setForm={setForm} onSubmit={onGenerate} busy={busy} /><div className="privacy-mini"><ShieldCheck size={15} /><span>{auth.user ? '该记录会保存在当前账户历史中。' : '访客记录会留存，但只能由本浏览器本次访客身份查看。'}</span></div></div><ChartResult chart={chart} full advanced={advanced} onToggleAdvanced={() => setAdvanced((value) => !value)} historyId={historyId} analysis={analysis} aiBusy={aiBusy} tier={auth.tier} maxTokens={auth.max_tokens} onAnalyze={onAnalyze} /></div></main>
}

function SuspendedPage({ info, onBack }: { info: SuspensionInfo; onBack: () => void }) {
  const customReason = info.reason_code === 'custom' && info.reason.trim()
  return <main className="page-shell shell suspended-page"><section className="suspended-card"><div className="suspended-icon"><Ban size={28} /></div><SectionKicker icon={ShieldAlert}>ACCOUNT STATUS / 账户状态</SectionKicker><h1>账户已停用</h1><p className="suspended-lede">当前账户暂时不能登录使用；排盘与 AI 分析权限均已暂停。</p><div className="suspended-reason"><span>停用原因</span>{customReason ? <p className="suspended-reason-custom">{info.reason}</p> : <><strong>{info.reason_label}</strong>{info.reason && <p>{info.reason}</p>}</>}</div><p>如需核实或申请恢复，请联系管理员：</p><a className="suspended-contact" href={`mailto:${info.contact}`}>{info.contact}</a><button className="button button--quiet" type="button" onClick={onBack}>返回登录页面</button></section></main>
}

const adminReasonOptions = [
  { value: 'improper_use', label: '不正当使用账户' },
  { value: 'owner_request', label: '应账号所有者要求' },
  { value: 'necessary', label: '其他必要原因' },
  { value: 'custom', label: '手动填写原因' },
] as const

type AdminDraft = {
  role: 'user' | 'admin'
  status: 'active' | 'suspended'
  ai_analysis_enabled: boolean
  suspension_reason_code: string
  suspension_reason: string
  password: string
}

async function adminRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init)
  const payload = await response.json().catch(() => ({})) as unknown
  if (!response.ok) throw new Error(formatApiError(payload, `管理员请求失败（${response.status}）`))
  return payload as T
}

function AdminPanel() {
  const [users, setUsers] = useState<AdminUser[]>([])
  const [analyses, setAnalyses] = useState<AdminAIAnalysis[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [draft, setDraft] = useState<AdminDraft | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [canManageRoles, setCanManageRoles] = useState(false)
  const [primaryAdminEmail, setPrimaryAdminEmail] = useState('ayuegege26@gmail.com')
  const [actorUserId, setActorUserId] = useState<number | null>(null)

  const load = async () => {
    setBusy(true); setError('')
    try {
      const [userPayload, analysisPayload] = await Promise.all([
        adminRequest<{ items: AdminUser[]; can_manage_roles?: boolean; primary_admin_email?: string; actor_user_id?: number }>('/admin/users'),
        adminRequest<{ items: AdminAIAnalysis[] }>('/admin/ai-analyses?limit=200'),
      ])
      setUsers(userPayload.items)
      setCanManageRoles(Boolean(userPayload.can_manage_roles))
      setPrimaryAdminEmail(userPayload.primary_admin_email ?? 'ayuegege26@gmail.com')
      setActorUserId(userPayload.actor_user_id ?? null)
      setAnalyses(analysisPayload.items)
      if (selectedId === null && userPayload.items[0]) setSelectedId(userPayload.items[0].id)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '管理员数据加载失败')
    } finally { setBusy(false) }
  }

  useEffect(() => { void load() }, [])
  useEffect(() => {
    const selected = users.find((item) => item.id === selectedId)
    if (selected) setDraft({ role: selected.role, status: selected.status, ai_analysis_enabled: selected.ai_analysis_enabled, suspension_reason_code: selected.suspension_reason_code ?? 'necessary', suspension_reason: selected.suspension_reason ?? '', password: '' })
  }, [selectedId, users])

  const selectedUser = users.find((item) => item.id === selectedId) ?? null
  const canEditRole = canManageRoles && Boolean(selectedUser) && !selectedUser?.is_primary_admin
  const isSelectedActor = Boolean(selectedUser && actorUserId === selectedUser.id)
  const statusLocked = Boolean(selectedUser?.is_primary_admin) || isSelectedActor
  const canDelete = Boolean(selectedUser) && !selectedUser?.is_primary_admin && !isSelectedActor
  const canResetPassword = Boolean(selectedUser) && !selectedUser?.is_primary_admin
  const updateDraft = (patch: Partial<AdminDraft>) => setDraft((current) => current ? { ...current, ...patch } : current)

  const saveUser = async () => {
    if (!selectedUser || !draft) return
    setBusy(true); setError(''); setMessage('')
    try {
      const body: Record<string, unknown> = {
        status: statusLocked ? 'active' : draft.status,
        ai_analysis_enabled: draft.ai_analysis_enabled,
        suspension_reason_code: !statusLocked && draft.status === 'suspended' ? draft.suspension_reason_code : null,
        suspension_reason: !statusLocked && draft.status === 'suspended' ? draft.suspension_reason : null,
      }
      if (canEditRole) body.role = draft.role
      await adminRequest(`/admin/users/${selectedUser.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      setMessage('账户权限与状态已保存。')
      await load()
    } catch (cause) { setError(cause instanceof Error ? cause.message : '账户更新失败') } finally { setBusy(false) }
  }

  const resetPassword = async () => {
    if (!selectedUser || selectedUser.is_primary_admin || !draft?.password.trim()) { setError('请先填写至少 8 位的新密码。'); return }
    setBusy(true); setError(''); setMessage('')
    try {
      await adminRequest(`/admin/users/${selectedUser.id}/reset-password`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: draft.password }) })
      updateDraft({ password: '' }); setMessage('密码已更改，原有登录会话已失效。')
    } catch (cause) { setError(cause instanceof Error ? cause.message : '密码更改失败') } finally { setBusy(false) }
  }

  const deleteUser = async () => {
    if (!selectedUser || !window.confirm(`确定删除账户 ${selectedUser.email} 及其排盘、AI记录和接口配置吗？此操作不可恢复。`)) return
    setBusy(true); setError(''); setMessage('')
    try {
      await adminRequest(`/admin/users/${selectedUser.id}`, { method: 'DELETE' })
      setSelectedId(null); setDraft(null); setMessage('账户及其关联数据已删除。'); await load()
    } catch (cause) { setError(cause instanceof Error ? cause.message : '账户删除失败') } finally { setBusy(false) }
  }

  const deleteAnalysis = async (analysisId: number) => {
    if (!window.confirm('确定删除这条 AI 分析记录吗？')) return
    setBusy(true); setError('')
    try {
      await adminRequest(`/admin/ai-analyses/${analysisId}`, { method: 'DELETE' })
      setAnalyses((current) => current.filter((item) => item.id !== analysisId)); setMessage('AI 分析记录已删除。')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'AI 分析记录删除失败') } finally { setBusy(false) }
  }

  return <section className="admin-panel">
    <div className="admin-panel-head"><div><SectionKicker icon={UserCog}>ADMIN CONSOLE / 管理员后台</SectionKicker><h2>账户与 AI 权限管理</h2><p>管理员可以查看账户、改密码、停用或删除其他账户，并单独关闭 AI 分析权限。权限等级调整入口仅主管理员可见；主管理员不能停用或删除，管理员不能停用自己。</p></div><button className="button button--quiet" type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={15} /> 刷新数据</button></div>
    {message && <p className="admin-status admin-status--ok" role="status"><CheckCircle2 size={15} />{message}</p>}
    {error && <p className="admin-status admin-status--error" role="alert"><AlertTriangle size={15} />{error}</p>}
    <div className="admin-users-layout"><div className="admin-users-table"><div className="admin-table-head"><span>账户</span><span>角色</span><span>状态</span><span>AI</span><span>记录</span><span /></div>{users.map((user) => <button className={`admin-user-row ${selectedId === user.id ? 'admin-user-row--selected' : ''}`} type="button" key={user.id} onClick={() => setSelectedId(user.id)}><span><strong>{user.email}</strong>{user.username && <small>用户名：{user.username}</small>}<small>ID {user.id} · 注册 {user.created_at?.slice(0, 10) ?? '—'}</small>{user.is_primary_admin && <span className="admin-protected-tag">主管理员</span>}</span><span>{user.role === 'admin' ? '管理员' : '普通账户'}</span><span className={user.status === 'suspended' ? 'admin-state admin-state--danger' : 'admin-state'}>{user.status === 'suspended' ? '已停用' : '正常'}</span><span>{user.ai_analysis_enabled ? '允许' : '关闭'}</span><span>{user.chart_count} / {user.ai_analysis_count}</span><span><ChevronRight size={16} /></span></button>)}{users.length === 0 && <div className="empty-state"><UserCog size={22} /><p>暂无账户数据。</p></div>}</div>
      <div className="admin-editor"><div className="admin-editor-head"><div><span className="eyebrow">SELECTED ACCOUNT</span><h3>{selectedUser?.email ?? '选择一个账户'}</h3>{selectedUser?.username && <p className="admin-editor-username">用户名：{selectedUser.username}</p>}</div><span className="muted-tag">{selectedUser ? `ID ${selectedUser.id}` : '—'}</span></div>{selectedUser && draft ? <><div className={canEditRole ? 'admin-form-grid' : 'admin-form-grid admin-form-grid--single'}>{canEditRole && <label><span>账户角色</span><select value={draft.role} onChange={(event) => updateDraft({ role: event.target.value as AdminDraft['role'] })}><option value="user">普通账户</option><option value="admin">管理员</option></select><small className="admin-field-note">可由 {primaryAdminEmail} 调整权限等级。</small></label>}<label><span>账户状态</span><select value={statusLocked ? 'active' : draft.status} disabled={statusLocked} onChange={(event) => updateDraft({ status: event.target.value as AdminDraft['status'] })}><option value="active">正常</option>{!statusLocked && <option value="suspended">停用</option>}</select>{statusLocked && <small className="admin-field-note">{selectedUser.is_primary_admin ? '主管理员账户始终保持正常，不能停用。' : '不能停用当前登录账户。'}</small>}</label></div><label className="check-row admin-ai-toggle"><input type="checkbox" checked={draft.ai_analysis_enabled} onChange={(event) => updateDraft({ ai_analysis_enabled: event.target.checked })} /><span>允许该账户使用 AI 分析</span></label>{!statusLocked && draft.status === 'suspended' && <div className="admin-suspension-fields"><label><span>停用原因</span><select value={draft.suspension_reason_code} onChange={(event) => updateDraft({ suspension_reason_code: event.target.value })}>{adminReasonOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label><label><span>{draft.suspension_reason_code === 'custom' ? '手动填写原因（必填）' : '补充说明（可选）'}</span><textarea value={draft.suspension_reason} onChange={(event) => updateDraft({ suspension_reason: event.target.value })} maxLength={500} placeholder="填写停用说明，登录停用账户时会展示。" /></label></div>}<div className="admin-editor-actions"><button className="button button--primary" type="button" disabled={busy} onClick={() => void saveUser()}><CheckCircle2 size={15} /> 保存账户设置</button>{canDelete ? <button className="button button--danger" type="button" disabled={busy} onClick={() => void deleteUser()}><Trash2 size={15} /> 删除账户</button> : <small className="admin-field-note admin-protection-note">{selectedUser.is_primary_admin ? '主管理员账户不可删除。' : '当前登录账户不可删除。'}</small>}</div>{canResetPassword ? <div className="admin-password-reset"><div><span className="eyebrow">PASSWORD RESET</span><h4>帮助更改密码</h4></div><div><input type="password" value={draft.password} onChange={(event) => setDraft({ ...draft, password: event.target.value })} placeholder="新密码，至少 8 位" autoComplete="new-password" /><button className="button button--quiet" type="button" disabled={busy || !draft.password.trim()} onClick={() => void resetPassword()}><KeyRound size={15} /> 更改密码</button></div></div> : <small className="admin-field-note admin-protection-note">主管理员密码不能由其他管理员修改。</small>}</> : <p className="card-note">从左侧选择账户后，可以编辑可用的状态、AI权限或密码。</p>}</div></div>
    <div className="admin-analyses"><div className="section-heading section-heading--compact"><div><SectionKicker icon={Sparkles}>AI AUDIT LOG / AI 分析记录</SectionKicker><h3>所有账户的 AI 分析</h3></div><span className="muted-tag">{analyses.length} 条当前记录</span></div>{analyses.map((item) => <article className="admin-analysis-row" key={item.id}><div className="admin-analysis-meta"><strong>{item.account_email}</strong><span>#{item.id} · 排盘 {item.chart_label} · {item.model} · {item.status}</span><small>{new Date(item.created_at).toLocaleString()} {item.total_tokens ? `· ${item.total_tokens} tokens` : ''}</small></div><button className="text-button admin-delete-analysis" type="button" disabled={busy} onClick={() => void deleteAnalysis(item.id)}><Trash2 size={15} /> 删除</button><details><summary>查看分析内容</summary>{item.error && <p className="reference-error">错误：{item.error}</p>}<pre>{JSON.stringify({ question: item.request?.messages ?? null, analysis: item.analysis, raw_text: item.raw_text }, null, 2)}</pre></details></article>)}{analyses.length === 0 && <div className="empty-state"><Sparkles size={22} /><p>暂无账户 AI 分析记录。</p></div>}</div>
  </section>
}

function AdminPage({ onBack }: { onBack: () => void }) {
  return <main className="page-shell shell"><div className="page-intro page-intro--split"><div><SectionKicker icon={UserCog}>ACCOUNT ADMINISTRATION / 账户管理</SectionKicker><h1>把账户权限，<br /><span>放在管理员手里。</span></h1><p>角色、停用状态、AI权限和分析记录分开管理；删除账户则同时删除其关联的排盘、AI记录与接口配置。</p></div><button className="button button--quiet" type="button" onClick={onBack}>返回我的账户</button></div><AdminPanel /></main>
}

function HistoryPage({ auth, items, adminItems, onRefresh, onAuth, onUserUpdated, onLogout, onAdmin }: { auth: AuthState; items: HistoryItem[]; adminItems: HistoryItem[]; onRefresh: () => void; onAuth: (mode: 'register' | 'login', identifier: string, username: string, password: string, rememberDevice: boolean) => void; onUserUpdated?: (user: User) => void; onLogout: () => void; onAdmin: () => void }) {
  const [identifier, setIdentifier] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [authMode, setAuthMode] = useState<'register' | 'login'>('login')
  const [rememberDevice, setRememberDevice] = useState(true)
  const [profileUsername, setProfileUsername] = useState('')
  const [profileBusy, setProfileBusy] = useState(false)
  const [profileMessage, setProfileMessage] = useState('')
  const [profileError, setProfileError] = useState('')
  const [aiConfig, setAiConfig] = useState<AIConfig | null>(null)
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [clearApiKey, setClearApiKey] = useState(false)
  const [configBusy, setConfigBusy] = useState(false)
  const [configTesting, setConfigTesting] = useState(false)
  const [configMessage, setConfigMessage] = useState('')
  const [configError, setConfigError] = useState('')
  const records = auth.user?.role === 'admin' ? adminItems : items

  useEffect(() => {
    let active = true
    setConfigMessage('')
    setConfigError('')
    if (!auth.user) {
      setAiConfig(null)
      setBaseUrl('')
      setModel('')
      setApiKey('')
      setClearApiKey(false)
      return () => { active = false }
    }
    setProfileUsername(auth.user.username ?? '')
    setProfileMessage('')
    setProfileError('')
    void getJson<AIConfig>('/account/ai-config').then((data) => {
      if (!active) return
      setAiConfig(data)
      setBaseUrl(data.base_url)
      setModel(data.model)
      setApiKey('')
      setClearApiKey(false)
    }).catch((error) => {
      if (active) setConfigError(error instanceof Error ? error.message : '读取 AI 配置失败')
    })
    return () => { active = false }
  }, [auth.user?.id])

  const submit = () => {
    if (identifier.trim() && password) onAuth(authMode, identifier, authMode === 'register' ? username : '', password, rememberDevice)
  }

  const saveProfile = async () => {
    setProfileBusy(true)
    setProfileMessage('')
    setProfileError('')
    try {
      const response = await fetch(`${API_BASE}/account/profile`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: profileUsername.trim() || null }) })
      const payload = await response.json().catch(() => ({})) as { user?: User; detail?: string }
      if (!response.ok || !payload.user) throw new Error(payload.detail ?? '用户名保存失败')
      setProfileUsername(payload.user.username ?? '')
      setProfileMessage('用户名已保存。')
      onUserUpdated?.(payload.user)
    } catch (error) {
      setProfileError(error instanceof Error ? error.message : '用户名保存失败')
    } finally {
      setProfileBusy(false)
    }
  }

  const configPayload = () => ({
    base_url: baseUrl.trim(),
    model: model.trim(),
    ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
    clear_api_key: clearApiKey,
  })

  const saveAiConfig = async () => {
    setConfigBusy(true)
    setConfigMessage('')
    setConfigError('')
    try {
      const response = await fetch(`${API_BASE}/account/ai-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(configPayload()),
      })
      const payload = await response.json().catch(() => ({})) as AIConfig & { detail?: string }
      if (!response.ok) throw new Error(payload.detail ?? '保存 AI 配置失败')
      setAiConfig(payload)
      setApiKey('')
      setClearApiKey(false)
      setConfigMessage(payload.source === 'account' ? '账户 API 配置已保存，后续分析会使用它。' : '已恢复使用服务器默认配置。')
    } catch (error) {
      setConfigError(error instanceof Error ? error.message : '保存 AI 配置失败')
    } finally {
      setConfigBusy(false)
    }
  }

  const testAiConfig = async () => {
    setConfigTesting(true)
    setConfigMessage('')
    setConfigError('')
    try {
      const response = await fetch(`${API_BASE}/account/ai-config/test`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...configPayload(), clear_api_key: false }),
      })
      const payload = await response.json().catch(() => ({})) as { message?: string; detail?: string }
      if (!response.ok) throw new Error(payload.detail ?? 'AI 连接测试失败')
      setConfigMessage(payload.message ?? '连接成功，模型已响应。')
    } catch (error) {
      setConfigError(error instanceof Error ? error.message : 'AI 连接测试失败')
    } finally {
      setConfigTesting(false)
    }
  }

  return <main className="page-shell shell">
    <div className="page-intro page-intro--split">
      <div><SectionKicker icon={Clock3}>PRIVATE HISTORY / 历史记录</SectionKicker><h1>{auth.user ? '你的排盘记录，' : '本次访客记录，'}<br /><span>按身份分开保存。</span></h1><p>{auth.user ? '登录账户可查看账户下全部记录；管理员账户可查看所有记录、账户 ID 与时间戳。' : '访客记录会被服务器保留，但仅持有当前浏览器访客 Cookie 时可查询，不会向其他访客公开。'}</p></div>
      <button className="button button--quiet" onClick={onRefresh}>刷新记录 <Clock3 size={15} /></button>
    </div>
    {!auth.user ? <section className="auth-panel"><h2>注册或登录</h2><p>注册后，新生成的排盘会归属到你的账户；既有访客记录不会自动迁移。</p><div className="auth-mode-tabs" role="tablist" aria-label="账户操作"><button className={authMode === 'login' ? 'auth-mode-tab auth-mode-tab--active' : 'auth-mode-tab'} type="button" role="tab" aria-selected={authMode === 'login'} onClick={() => setAuthMode('login')}>登录</button><button className={authMode === 'register' ? 'auth-mode-tab auth-mode-tab--active' : 'auth-mode-tab'} type="button" role="tab" aria-selected={authMode === 'register'} onClick={() => setAuthMode('register')}>注册</button></div><input value={identifier} onChange={(event) => setIdentifier(event.target.value)} placeholder={authMode === 'register' ? '邮箱' : '邮箱或用户名'} type={authMode === 'register' ? 'email' : 'text'} autoComplete="username" />{authMode === 'register' && <input value={username} onChange={(event) => setUsername(event.target.value)} placeholder="用户名（可选，2-32 个字符）" type="text" autoComplete="nickname" />}<input value={password} onChange={(event) => setPassword(event.target.value)} placeholder="密码（至少 8 位）" type="password" autoComplete={authMode === 'register' ? 'new-password' : 'current-password'} /><label className="check-row auth-remember"><input type="checkbox" checked={rememberDevice} onChange={(event) => setRememberDevice(event.target.checked)} /><span>记住此设备，下次访问自动保持登录</span></label><div><button className="button button--primary" type="button" disabled={!identifier.trim() || !password} onClick={submit}>{authMode === 'login' ? '登录' : '注册'}</button></div></section> : <section className="history-account"><div><strong>{auth.user.username ? `${auth.user.username} · ${auth.user.email}` : auth.user.email}</strong><span>账户 ID {auth.user.id} · {auth.user.role === 'admin' ? '管理员' : '注册用户'} · AI 上限 {auth.max_tokens.toLocaleString()} tokens</span></div><div className="history-account-actions">{auth.user.role === 'admin' && <button className="button button--quiet" type="button" onClick={onAdmin}><UserCog size={15} /> 管理员后台</button>}<button className="text-button" onClick={onLogout}>退出登录</button></div></section>}
    {auth.user && <section className="account-profile"><div className="account-settings-head"><div><span className="eyebrow">ACCOUNT PROFILE / 账户资料</span><h2>设置用户名</h2></div><span className="muted-tag">登录时可使用邮箱或用户名</span></div><p className="account-settings-note">用户名可以随时修改或清空；建议使用 2-32 个不含空格和 @ 的字符。</p><div className="account-profile-row"><input value={profileUsername} onChange={(event) => setProfileUsername(event.target.value)} placeholder="填写用户名（可选）" autoComplete="nickname" /><button className="button button--primary" type="button" disabled={profileBusy} onClick={() => void saveProfile()}>{profileBusy ? '正在保存…' : '保存用户名'}</button></div>{profileMessage && <p className="account-settings-status account-settings-status--ok" role="status">{profileMessage}</p>}{profileError && <p className="account-settings-status account-settings-status--error" role="alert">{profileError}</p>}</section>}
    {auth.user && <section className="account-settings">
      <div className="account-settings-head"><div><span className="eyebrow">ACCOUNT AI CONFIG</span><h2>模型接口配置</h2></div><span className={aiConfig?.source === 'account' ? 'status-pill status-pill--active' : 'status-pill status-pill--muted'}>{aiConfig?.source === 'account' ? '使用账户配置' : '使用服务器默认'}</span></div>
      <p className="account-settings-note">可以手动填写 DeepSeek 或其他 OpenAI 兼容接口。账户 API Key 只保存在服务器端加密存储，不会回显到页面，也不会写入分析请求记录。</p>
      <div className="account-settings-grid">
        <label><span>API 地址</span><input value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} placeholder="https://api.deepseek.com" /></label>
        <label><span>模型名称</span><input value={model} onChange={(event) => setModel(event.target.value)} placeholder="deepseek-v4-flash" /></label>
        <label className="account-settings-key"><span>API Key</span><input type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder={aiConfig?.api_key_set ? '已保存；留空保持不变' : '粘贴你的 API Key'} autoComplete="new-password" /></label>
      </div>
      <label className="check-row account-settings-clear"><input type="checkbox" checked={clearApiKey} onChange={(event) => setClearApiKey(event.target.checked)} /><span>清除账户 API Key，恢复使用服务器默认配置</span></label>
      <div className="account-settings-actions"><button className="button button--primary" type="button" disabled={configBusy || configTesting || !baseUrl.trim() || !model.trim()} onClick={() => void saveAiConfig()}>{configBusy ? '正在保存…' : '保存配置'}</button><button className="button button--quiet" type="button" disabled={configBusy || configTesting || !baseUrl.trim() || !model.trim()} onClick={() => void testAiConfig()}>{configTesting ? '正在测试…' : '测试连接'}</button></div>
      {configMessage && <p className="account-settings-status account-settings-status--ok" role="status">{configMessage}</p>}
      {configError && <p className="account-settings-status account-settings-status--error" role="alert">{configError}</p>}
    </section>}
    <section className="history-list">{records.map((item) => <article className="history-row" key={item.id}><div><span className="eyebrow">#{item.id} · {item.visitor_record ? '访客记录' : `账户 ID ${item.user_id}`}</span><h3>{item.label}</h3><p>{item.account_email ?? '未登录访客'} · {new Date(item.created_at).toLocaleString()}</p></div><span className="muted-tag">{item.source}</span></article>)}{records.length === 0 && <div className="empty-state"><Clock3 size={22} /><p>当前身份下还没有可查看的排盘记录。</p></div>}</section>
  </main>
}

function LegacyKnowledgePage({ terms }: { terms: Term[] }) {
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('全部')
  const categories = ['全部', ...Array.from(new Set(terms.map((term) => term.category)))]
  const filtered = useMemo(() => terms.filter((term) => (category === '全部' || term.category === category) && `${term.name}${term.definition}${term.interpretation}${term.category}${term.aliases.join('')}`.includes(query)), [terms, category, query])
  return <main className="page-shell shell"><div className="page-intro page-intro--split"><div><SectionKicker icon={BookOpen}>KNOWLEDGE INDEX / 术语库</SectionKicker><h1>术语不是结论，<br /><span>是理解的入口。</span></h1><p>首批条目用于建立统一数据模型：名称、别名、所属体系、定义、解释边界与来源都分开保存。</p></div><div className="index-count"><strong>{terms.length}</strong><span>首批条目</span></div></div><div className="knowledge-toolbar"><label className="search-box"><Search size={17} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索术语、别名或定义" /></label><div className="filter-pills">{categories.map((item) => <button key={item} className={category === item ? 'filter-pill filter-pill--active' : 'filter-pill'} onClick={() => setCategory(item)}>{item}</button>)}</div></div><div className="term-grid">{filtered.map((term) => <article className="term-card" key={term.slug}><div className="term-card-top"><span className="eyebrow">{term.system === 'bazi' ? 'BAZI' : term.system === 'calendar' ? 'CALENDAR' : term.system.toUpperCase()}</span><span className="term-category">{term.category}</span></div><h3>{term.name}</h3><div className="aliases">{term.aliases.map((alias) => <span key={alias}>{alias}</span>)}</div><p>{term.definition}</p><div className="term-interpretation"><span>解释边界</span><p>{term.interpretation}</p></div><SourceBadge>{term.source_id === 'term-foundation' ? '平台整理' : '来源已登记'}</SourceBadge></article>)}</div>{filtered.length === 0 && <div className="empty-state"><Search size={22} /><p>没有找到匹配条目。试试“节气”或“十神”。</p></div>}</main>
}

function LegacyMethodPage({ overview }: { overview: Overview | null }) {
  const sources = overview?.sources ?? fallbackSources
  const tracks = overview?.tracks ?? fallbackTracks
  return <main className="page-shell shell"><div className="page-intro"><SectionKicker icon={GitBranch}>METHOD & SOURCES / 方法与来源</SectionKicker><h1>看得见的计算，<br /><span>可追溯的解释。</span></h1><p>平台把开源依赖、官方历法快照、古籍索引和项目整理条目放到同一张来源表里。每次更新都应保留下载时间与 SHA-256。</p></div><section className="method-intro-grid"><article className="method-callout"><div className="callout-icon"><Database size={21} /></div><span className="eyebrow">DATA LAYER</span><h2>当前数据库已经落地</h2><p>SQLite 保存来源、术语、流派档案、规则卡、二十四节气、香港天文台年度快照和虚构示例命盘。数据库可以完全从 `data/raw` 重建。</p><div className="method-stats"><div><strong>{overview?.counts.calendar_rows ?? 1096}</strong><span>历法行</span></div><div><strong>{overview?.counts.terms ?? fallbackTerms.length}</strong><span>术语</span></div><div><strong>{overview?.counts.solar_terms ?? 24}</strong><span>节气</span></div></div></article><article className="method-callout method-callout--dark"><div className="callout-icon"><Sparkles size={21} /></div><span className="eyebrow">AI BOUNDARY</span><h2>模型直接分析，不改排盘</h2><p>DeepSeek 只接收稳定的 `chart.json` 与用户问题，依据确定性字段自主形成分析；流派档案、规则卡和古籍检索结果不会自动注入。原文参考是页面上的独立服务。</p><div className="boundary-list"><div><Check size={15} /> 确定性字段与生成文本分开保存</div><div><Check size={15} /> 原文参考与 AI 分析分开触发</div><div><Check size={15} /> 健康、投资和灾祸结论不提供</div></div></article></section><section className="method-section"><div className="section-heading section-heading--compact"><div><SectionKicker icon={Library}>SOURCE REGISTER</SectionKicker><h2>已登记的来源</h2></div><span className="muted-tag">下载快照 · 哈希可核验</span></div><div className="source-table">{sources.map((source: Source) => <article className="source-row" key={source.id}><div className="source-kind"><span>{source.kind === 'official_calendar' ? '官方数据' : source.kind === 'dependency' ? '计算依赖' : source.kind === 'license' ? '许可证' : '研究参考'}</span></div><div className="source-main"><h3>{source.title}</h3><p>{source.provider} · {source.license}</p></div><div className="source-hash">{source.sha256 ? <><span>SHA-256</span><code>{source.sha256.slice(0, 12)}…</code></> : <span>项目整理条目</span>}</div>{source.url && <a href={source.url} target="_blank" rel="noreferrer" aria-label={`打开 ${source.title}`}><ExternalLink size={16} /></a>}</article>)}</div></section><section className="method-section"><div className="section-heading section-heading--compact"><div><SectionKicker icon={Layers3}>CONTENT ROADMAP</SectionKicker><h2>接下来按层推进</h2></div></div><div className="roadmap-list">{tracks.map((track, index) => <article className="roadmap-row" key={track.slug}><div className="roadmap-index">0{index + 1}</div><div><div className="roadmap-title"><h3>{track.title}</h3><span className={`status-pill ${track.status === 'active' ? 'status-pill--active' : 'status-pill--muted'}`}>{track.stage} · {track.status === 'active' ? '进行中' : '规划中'}</span></div><p>{track.description}</p><small>下一步：{track.next_action}</small></div><ChevronRight size={17} /></article>)}</div></section></main>
}

function Footer({ goTo }: { goTo: (page: Page) => void }) {
  return <footer className="footer"><div className="shell footer-grid"><div><div className="brand brand--footer"><span className="brand-mark">觀</span><span>观象<small>传统历法与民俗文化</small></span></div><p>为传统文化的阅读与参考留出一处安静的空间。</p></div><div><span className="footer-label">浏览</span><button onClick={() => goTo('chart')}>在线排盘</button><button onClick={() => goTo('knowledge')}>术语说明</button><button onClick={() => goTo('method')}>资料说明</button><button onClick={() => goTo('history')}>历史记录</button></div><div><span className="footer-label">使用说明</span><p className="footer-note">本平台用于传统历法与民俗文化的研究、学习和娱乐，不构成现实决策建议。</p></div></div><div className="shell footer-bottom"><span>© 2026 观象</span><span>排盘结果与 AI 分析仅供参考</span></div></footer>
}

function PreviousHome({ chart, overview, form, setForm, onGenerate, busy, goTo }: { chart: Chart; overview: Overview | null; form: ChartForm; setForm: (next: ChartForm) => void; onGenerate: (event: FormEvent<HTMLFormElement>) => void; busy: boolean; goTo: (page: Page) => void }) {
  const counts = overview?.counts ?? { source_documents: fallbackSources.length, terms: fallbackTerms.length, solar_terms: 24, calendar_rows: 0, content_tracks: 0 }
  return <><main><section className="hero shell"><div className="hero-copy"><div className="eyebrow-row"><span className="live-dot" /> 传统历法与民俗文化</div><h1>把出生资料，<span>整理成一张盘。</span></h1><p className="hero-lede">填写出生日期、时间与地点，即可查看排盘结果；需要时，可以请 AI 仅依据命盘数据作一份自主分析。</p><div className="hero-actions"><button className="button button--primary" onClick={() => goTo('chart')}>开始排盘 <ArrowUpRight size={17} /></button><button className="button button--quiet" onClick={() => goTo('method')}>查看资料说明 <ChevronRight size={16} /></button></div></div><div className="hero-art" aria-hidden="true"><div className="art-wash" /><div className="orbit orbit--outer" /><div className="orbit orbit--inner" /><div className="orbit-label orbit-label--top">节气</div><div className="orbit-label orbit-label--right">时间</div><div className="art-seal"><span>象</span><small>XIANG</small></div></div></section><section className="trust-strip shell"><div><CalendarDays size={18} /><span><strong>24</strong> 个节气</span></div><div><BookOpen size={18} /><span><strong>{counts.terms}</strong> 条术语说明</span></div><div><Library size={18} /><span><strong>{counts.source_documents}</strong> 份参考资料</span></div><div><Sparkles size={18} /><span>AI 辅助解读</span></div></section><section className="section shell" id="chart-entry"><div className="section-heading"><div><SectionKicker icon={CalendarDays}>开始排盘</SectionKicker><h2>先填写资料，<br /><span>再查看结果。</span></h2></div><p>出生日期和时间请按实际情况填写；出生地默认为北京，可根据实际地点修改。</p></div><div className="chart-entry-grid"><div className="paper-card form-card"><div className="card-topline"><span className="card-index">输入</span><span>出生资料</span><span className="card-rule" /></div><BirthForm form={form} setForm={setForm} onSubmit={onGenerate} busy={busy} /></div><div className="preview-card"><div className="preview-top"><div><span className="eyebrow">排盘预览</span><h3>四柱与五行</h3></div><span className="round-icon"><Layers3 size={18} /></span></div><PillarGrid chart={chart} compact /><div className="preview-divider" /><ElementBars chart={chart} /><button className="text-button text-button--wide" onClick={() => goTo('chart')}>打开完整结果 <ArrowUpRight size={15} /></button></div></div></section><section className="section section--tint"><div className="shell"><div className="section-heading section-heading--center"><div><SectionKicker icon={ShieldCheck}>阅读方式</SectionKicker><h2>先看盘面，<br /><span>再看 AI 的分析。</span></h2></div><p>传统文化中存在不同说法。页面会保留必要提示，AI 的分析仅供参考。</p></div><div className="principle-grid"><article><Compass size={23} /><h3>出生资料</h3><p>日期、时间、地点和时区决定排盘所用的资料。</p></article><article><ScrollText size={23} /><h3>排盘结果</h3><p>四柱、节气、五行和大运会直接列出，方便查看。</p></article><article><Sparkles size={23} /><h3>AI 分析</h3><p>AI 先观察命盘数据，再形成自己的分析。</p></article></div></div></section></main><Footer goTo={goTo} /></>
}

type AIPhase = 'idle' | 'submitted' | 'preparing' | 'analyzing' | 'saving' | 'done'

const aiPhaseLabels: Record<AIPhase, string> = {
  idle: '',
  submitted: '分析请求已提交，正在连接服务…',
  preparing: '正在整理排盘资料…',
  analyzing: '模型正在分析中…',
  saving: '正在保存分析结果…',
  done: '分析已完成',
}

function AIWorkbench({ historyId, analysis, busy, phase = 'idle', tier, maxTokens, onAnalyze }: { historyId: number | null; analysis: AIAnalysis | null; busy: boolean; phase?: AIPhase; tier: 'guest' | 'registered'; maxTokens: number; onAnalyze: AnalyzeHandler }) {
  const [question, setQuestion] = useState('请先观察这张盘的整体结构，并说明其中需要保留的不确定性。')
  const [consent, setConsent] = useState(false)
  const suggestedQuestions = (analysis?.questions_to_refine ?? []).filter((item) => item.trim()).slice(0, 3)

  useEffect(() => {
    if (analysis) setQuestion('')
  }, [analysis])

  const submitFollowUp = () => {
    const trimmed = question.trim()
    if (trimmed) onAnalyze(trimmed, analysis)
  }

  return (
    <section className="interpretation-preview ai-workbench">
      <div className="interpretation-title"><div className="ai-orbit"><Sparkles size={16} /></div><div><span className="eyebrow">AI 解读</span><h3>AI 分析工作台</h3></div><span className="status-pill status-pill--active">{tier === 'registered' ? '注册账户' : '访客'} · 上限 {maxTokens.toLocaleString()} 字</span></div>
      {busy && <div className="ai-progress" role="status" aria-live="polite"><span className="ai-progress-dot" /><strong>{aiPhaseLabels[phase] || '分析处理中…'}</strong><span>请求期间请不要关闭页面</span></div>}
      {!busy && analysis && phase === 'done' && <div className="ai-progress ai-progress--complete" role="status" aria-live="polite"><Check size={15} /><strong>分析已完成，结果已保存</strong></div>}
      {analysis ? (
        <>
          <div className="ai-analysis">
            <p className="ai-overview">{analysis.overview}</p>
            {analysis.research_position && <div className="research-position"><strong>本次分析的看法</strong><p>{analysis.research_position.independent_thesis}</p><small>{analysis.research_position.reference_use}</small></div>}
            {analysis.sections?.map((item) => <article className="ai-section" key={item.title}><h4>{item.title}</h4><p>{item.conclusion}</p><small>依据：{item.evidence.join('、')} · 需要留意：{item.uncertainty}</small></article>)}
            <p className="card-note">{analysis.disclaimer}</p>
          </div>
          <div className="ai-follow-up">
            <div className="ai-follow-up-head"><div><span className="eyebrow">继续提问</span><h4>围绕这张盘继续追问</h4></div><span className="status-pill status-pill--muted">沿用当前命盘</span></div>
            <p>下一次提问会带上当前命盘和上一轮分析作为对话上下文，方便继续追问细节。</p>
            {suggestedQuestions.length > 0 && <div className="ai-follow-up-suggestions"><span>可以继续问</span><div>{suggestedQuestions.map((item) => <button type="button" key={item} onClick={() => setQuestion(item)}>{item}</button>)}</div></div>}
            <label className="ai-question"><span>你的后续问题</span><textarea value={question} onChange={(event) => setQuestion(event.target.value)} maxLength={2000} placeholder="例如：请把刚才提到的结构，具体落实到未来三年的阅读重点。" /></label>
            <label className="check-row ai-follow-up-consent"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} /><span>我同意继续将本次排盘资料发送给 DeepSeek</span></label>
            <button className="button button--primary" type="button" disabled={!historyId || !consent || busy || !question.trim()} onClick={submitFollowUp}>{busy ? '正在生成追问…' : '提交后续问题'} <Sparkles size={15} /></button>
          </div>
        </>
      ) : (
        <>
          <p>AI 只读取这张已生成的命盘和你的问题，自主整理分析；它不会自动查询或引用古籍资料。需要查看原文时，请在下方“原文参考”区域单独查询。</p>
          <label className="ai-question"><span>想重点了解什么？</span><textarea value={question} onChange={(event) => setQuestion(event.target.value)} maxLength={2000} /></label>
          <label className="check-row"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} /><span>我同意将本次排盘资料发送给 DeepSeek 进行分析</span></label>
          <button className="button button--primary" type="button" disabled={!historyId || !consent || busy || !question.trim()} onClick={() => onAnalyze(question.trim())}>{busy ? '正在生成分析…' : historyId ? '开始分析' : '请先生成命盘'} <Sparkles size={15} /></button>
        </>
      )}
    </section>
  )
}

function ShenShaCard({ chart }: { chart: Chart }) {
  const items = chart.shen_sha?.items as { name?: string; basis?: string; target?: string; target_kind?: string; matched_pillars?: string[]; target_branch?: string; rule_version?: string }[] | undefined
  const basisLabels: Record<string, string> = { day_stem: '日干', day_branch: '日支', day_pillar: '日柱', month_branch: '月支', year_stem: '年干', year_branch: '年支' }
  return <div className="result-card"><div className="result-card-head"><div><span className="eyebrow">神煞</span><h3>常用神煞</h3></div><CircleHelp size={19} /></div>{items?.length ? <div className="shensha-list">{items.map((item, index) => <div className="shensha-row" key={`${item.name}-${index}`}><strong>{item.name}</strong><span>{item.matched_pillars?.join('、')} 命中 · {basisLabels[item.basis ?? ''] ?? item.basis ?? '未标注'}取法 · 目标 {item.target ?? item.target_branch ?? '未标注'}</span></div>)}</div> : <p className="card-note">当前规则口径下没有命中项目。</p>}<p className="card-note">{chart.shen_sha?.note} 规则版本：{chart.shen_sha?.rule_set ?? '未标注'}。</p></div>
}

type ReferenceItem = { title: string; source_url: string; license: string; snippet: string; score: number; embedding_model?: string; matched_fields?: string[] }

function ChartReferences({ chart }: { chart: Chart }) {
  const [items, setItems] = useState<ReferenceItem[]>([])
  const [terms, setTerms] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [fieldSearches, setFieldSearches] = useState<Record<string, number>>({})
  const [referenceSummary, setReferenceSummary] = useState<{ passage_count: number; source_count: number; direct_fields: string[] } | null>(null)
  const [system, setSystem] = useState<'bazi' | 'xingming' | 'calendar' | 'all'>('bazi')
  const findReferences = async () => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`${API_BASE}/references/chart`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ chart, system, limit: 8 }),
      })
      const result = await response.json() as { items?: ReferenceItem[]; query_terms?: string[]; field_searches?: Record<string, number>; reference_summary?: { passage_count: number; source_count: number; direct_fields: string[] }; detail?: string }
      if (!response.ok) throw new Error(result.detail ?? `请求失败（${response.status}）`)
      setItems(result.items ?? []); setTerms(result.query_terms ?? []); setFieldSearches(result.field_searches ?? {}); setReferenceSummary(result.reference_summary ?? null)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '原文参考查询失败')
    } finally { setBusy(false) }
  }
  const directFields = Object.entries(fieldSearches).filter(([, count]) => count > 0).map(([label]) => label)
  const uncoveredFields = Object.entries(fieldSearches).filter(([, count]) => count === 0).map(([label]) => label)
  return <section className="chart-references result-card"><div className="result-card-head"><div><span className="eyebrow">古籍参考</span><h3>与本盘字段相关的原文</h3></div><Library size={19} /></div><p className="card-note">只按这张盘已计算出的字段检索原文，不调用 AI，也不生成命理解读。结果优先分散到不同来源/版本，避免单本书占满。</p><div className="chart-reference-actions"><select value={system} onChange={(event) => setSystem(event.target.value as typeof system)} aria-label="原文资料范围"><option value="bazi">八字命理</option><option value="xingming">扩展星命</option><option value="calendar">历法术数</option><option value="all">全部资料</option></select><button className="button button--quiet" type="button" disabled={busy} onClick={() => void findReferences()}>{busy ? '正在查找…' : items.length ? '更新原文参考' : '查找原文参考'} <Search size={15} /></button></div>{referenceSummary && <p className="chart-reference-terms">本次返回 {referenceSummary.passage_count} 段原文，来自 {referenceSummary.source_count} 个独立来源/版本；已直接覆盖：{referenceSummary.direct_fields.join(' · ') || '暂无字段级命中'}</p>}{terms.length > 0 && <p className="chart-reference-terms">本次检索词：{terms.join(' · ')}</p>}{directFields.length > 0 && <p className="chart-reference-terms">本次找到可直接对照的原文：{directFields.join(' · ')}</p>}{uncoveredFields.length > 0 && <p className="chart-reference-terms">当前语料暂未找到可直接对照的原文：{uncoveredFields.join(' · ')}</p>}{error && <p className="reference-error">{error}</p>}{items.length > 0 && <div className="chart-reference-list">{items.map((item, index) => <article key={`${item.source_url}-${index}`}><div><strong>{item.title}</strong></div><p>{item.snippet}</p><small>相关字段：{(item.matched_fields ?? ['综合盘面字段']).join('、')} · {item.license} · <a href={item.source_url} target="_blank" rel="noreferrer">打开原文</a></small></article>)}</div>}</section>
}

function UnknownTimeResult({ chart }: { chart: Chart }) {
  const candidates = chart.time_candidates ?? []
  const stablePillars = candidates[0]?.pillars.slice(0, 3).join(' · ') ?? '前三柱待计算'
  return <section className="chart-result chart-result--full unknown-time-result">
    <div className="result-head"><div><SectionKicker icon={ScrollText}>时辰未知 · 候选结果</SectionKicker><h2>{chart.lunar.text} <em>· {chart.lunar.animal}年</em></h2><p>{chart.input.location || '地点未指定'} · 出生日期已确认 · {chart.input.timezone}</p></div></div>
    <div className="result-alert result-alert--stacked"><AlertTriangle size={16} /><div>{chart.warnings.map((item, index) => <p key={`${item}-${index}`}>{item}</p>)}</div></div>
    <section className="result-card unknown-time-summary"><div className="result-card-head"><div><span className="eyebrow">STABLE FOUNDATION</span><h3>当前可先确认的部分</h3></div><ShieldCheck size={19} /></div><strong className="unknown-stable-pillars">{stablePillars}</strong><p className="card-note">前三柱在候选中保持不变；时柱、依赖时柱的细节以及精细应期，等确认时辰后再判断。系统不会把代表用的 00:00 当成真实出生时间。</p></section>
    <section className="result-card unknown-candidates"><div className="result-card-head"><div><span className="eyebrow">TIME CANDIDATES</span><h3>12 个时辰候选</h3></div><span className="muted-tag">可用人生事件回验</span></div><p className="card-note unknown-candidate-intro">每张候选只改变时柱；如果只知道“上午、晚上”等大致范围，可以优先保留对应候选，再用搬家、升学、工作、感情等有年份的事件比较。</p><div className="time-candidate-list">{candidates.map((candidate) => <article className="time-candidate" key={candidate.branch}><div className="time-candidate-head"><strong>{candidate.label}</strong><span>代表 {candidate.representative_time}</span></div><div className="time-candidate-pillars">{candidate.pillars.map((pillar, index) => <div key={`${candidate.branch}-${pillar}`}><span>{['年', '月', '日', '时'][index]}柱</span><strong className={index === 3 ? 'time-candidate-change' : ''}>{pillar}</strong></div>)}</div><small>日主：{candidate.day_master.stem}{candidate.day_master.wuxing}{candidate.dayun_start ? ` · 起运参考 ${candidate.dayun_start}` : ''}</small></article>)}</div></section>
  </section>
}

function ChartResult({ chart, full = false, historyId = null, analysis = null, aiBusy = false, aiPhase = 'idle', tier = 'guest', maxTokens = 2000, aiEnabled = true, onAnalyze }: { chart: Chart; full?: boolean; advanced?: boolean; onToggleAdvanced?: () => void; historyId?: number | null; analysis?: AIAnalysis | null; aiBusy?: boolean; aiPhase?: AIPhase; tier?: 'guest' | 'registered'; maxTokens?: number; aiEnabled?: boolean; onAnalyze?: AnalyzeHandler }) {
  const warnings = chart.warnings.length ? chart.warnings : ['当前没有额外提醒。']
  const civilTime = (chart.input.civil_local_datetime ?? chart.input.local_datetime).replace('T', ' ')
  const calculatedTime = (chart.input.calculated_local_datetime ?? chart.solar.time).replace('T', ' ')
  return <section className={`chart-result ${full ? 'chart-result--full' : ''} chart-result--advanced`}>
    <div className="result-head"><div><SectionKicker icon={ScrollText}>排盘结果</SectionKicker><h2>{chart.lunar.text} <em>· {chart.lunar.animal}年</em></h2><p>{chart.input.location || '地点未指定'} · {civilTime} · {chart.input.timezone}</p></div></div>
    <div className="result-alert result-alert--stacked"><AlertTriangle size={16} /><div>{warnings.map((item, index) => <p key={`${item}-${index}`}>{item}</p>)}</div></div>
    {onAnalyze && aiEnabled && <AIWorkbench historyId={historyId} analysis={analysis} busy={aiBusy} phase={aiPhase} tier={tier} maxTokens={maxTokens} onAnalyze={onAnalyze} />}
    <div className="calculation-boundary">
      <div><span>输入历法</span><strong>{chart.input.calendar === 'lunar' ? '农历输入' : '公历输入'}</strong></div>
      <div><span>民用时间</span><strong>{civilTime}</strong></div>
      <div><span>计算时间</span><strong>{calculatedTime}</strong></div>
      <div><span>真太阳时校正</span><strong>{chart.input.true_solar_time_applied ? `已应用 ${chart.input.true_solar_correction_minutes ?? 0} 分钟` : '未启用'}</strong></div>
    </div>
    <PillarGrid chart={chart} />
    <Explain title="副星、星运、自坐、空亡和纳音">{[
      chart.field_explanations?.auxiliary_relations ?? '副星是按日主映射地支藏干的关系名称。',
      chart.field_explanations?.di_shi ?? '星运是传统十二长生阶段的标签。',
      chart.field_explanations?.self_seat ?? '自坐是每柱天干在自身地支的阶段。',
      chart.field_explanations?.kong_wang ?? '空亡是按旬序标出的地支区间。',
      chart.field_explanations?.na_yin ?? '纳音是干支组合的传统名称。',
    ].join(' ')}</Explain>
    <div className="result-columns">
      <div className="result-card result-card--element"><div className="result-card-head"><div><span className="eyebrow">五行</span><h3>五行分布</h3></div><span className="day-master">日主 {chart.day_master.stem} · {chart.day_master.yin_yang}{chart.day_master.wuxing}</span></div><ElementBars chart={chart} /></div>
      <div className="result-card"><div className="result-card-head"><div><span className="eyebrow">节气</span><h3>附近节气</h3></div><CalendarDays size={19} /></div><div className="term-list">{chart.nearby_solar_terms.slice(-4).map((term) => <div className="term-line" key={`${term.name}-${term.at}`}><span>{term.name}</span><time>{term.at}</time></div>)}</div></div>
    </div>
    <div className="advanced-fields">
      <div className="result-card"><div className="result-card-head"><div><span className="eyebrow">辅助资料</span><h3>胎元、胎息、命宫与身宫</h3></div><Layers3 size={19} /></div><div className="auxiliary-grid">{chart.extra_pillars?.map((item) => <article key={item.key}><span>{item.label}</span><strong>{item.value}</strong><small>{item.na_yin}</small><p>{item.explanation}</p></article>)}</div></div>
      <div className="advanced-stack"><div className="result-card"><div className="result-card-head"><div><span className="eyebrow">空亡</span><h3>四柱空亡</h3></div></div>{chart.kong_wang && <div className="kongwang-row"><span>年 {chart.kong_wang.year}</span><span>月 {chart.kong_wang.month}</span><span>日 {chart.kong_wang.day}</span><span>时 {chart.kong_wang.time}</span></div>}</div><ShenShaCard chart={chart} /></div>
    </div>
    <ChartReferences chart={chart} />
    {chart.dayun ? <div className="result-card dayun-card"><div className="result-card-head"><div><span className="eyebrow">大运</span><h3>时间序列</h3></div><span className="muted-tag">{chart.dayun.direction ? `${chart.dayun.direction} · ` : ''}{chart.dayun.start_solar.slice(0, 10)} 起运</span></div><div className="dayun-track">{chart.dayun.periods.map((period) => <article className="dayun-item" key={period.index}><span>{period.start_age}–{period.end_age} 岁</span><strong>{period.gan_zhi}</strong><small>{period.start_year}–{period.end_year}</small><details className="luck-years"><summary>查看流年</summary><div>{period.liunian?.map((item) => <span key={`${item.year}-${item.gan_zhi}`}>{item.year} · {item.gan_zhi} · {item.age} 岁</span>)}</div></details></article>)}</div></div> : <div className="result-card dayun-card dayun-empty"><h3>大运暂未生成</h3><p>选择性别后即可生成大运序列。</p></div>}
    {full && <div className="result-disclaimer"><ShieldCheck size={17} /><span>本结果用于传统历法与民俗文化的研究、学习和娱乐，不构成现实决策建议。</span></div>}
  </section>
}

function PreviousChartPage({ chart, form, setForm, onGenerate, busy, historyId, analysis, aiBusy, auth, onAnalyze }: { chart: Chart; form: ChartForm; setForm: (next: ChartForm) => void; onGenerate: (event: FormEvent<HTMLFormElement>) => void; busy: boolean; historyId: number | null; analysis: AIAnalysis | null; aiBusy: boolean; auth: AuthState; onAnalyze: AnalyzeHandler }) {
  return <main className="page-shell shell"><div className="page-intro"><SectionKicker icon={CalendarDays}>在线排盘</SectionKicker><h1>填写出生资料，<br /><span>查看排盘与 AI 解读。</span></h1><p>请按实际情况填写；靠近节气、子时或时区边界时，页面会提示需要留意的地方。</p></div><div className="chart-layout"><div className="paper-card form-card form-card--sticky"><div className="card-topline"><span className="card-index">输入</span><span>出生资料</span><span className="card-rule" /></div><BirthForm form={form} setForm={setForm} onSubmit={onGenerate} busy={busy} /><div className="privacy-mini"><ShieldCheck size={15} /><span>{auth.user ? '该记录会保存在当前账户历史中。' : '访客记录仅在本次访客身份下可查看。'}</span></div></div><ChartResult chart={chart} full historyId={historyId} analysis={analysis} aiBusy={aiBusy} tier={auth.tier} maxTokens={auth.max_tokens} onAnalyze={onAnalyze} /></div></main>
}

function KnowledgePage({ terms }: { terms: Term[] }) {
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('全部')
  const [referenceQuery, setReferenceQuery] = useState('')
  const [referenceMode, setReferenceMode] = useState<'hybrid' | 'lexical' | 'vector'>('hybrid')
  const [referenceSystem, setReferenceSystem] = useState<'bazi' | 'xingming' | 'calendar' | 'all'>('bazi')
  const [referenceItems, setReferenceItems] = useState<{ title: string; source_url: string; license: string; snippet: string; score: number; embedding_model?: string }[]>([])
  const [referenceStatus, setReferenceStatus] = useState<{ documents: number; chunks: number; systems: Record<string, { documents: number; chunks: number }>; indexed_embedding_models: string[]; query_embedding_model: string; semantic_search_ready: boolean } | null>(null)
  const [referenceBusy, setReferenceBusy] = useState(false)
  const [referenceError, setReferenceError] = useState('')
  const categories = ['全部', ...Array.from(new Set(terms.map((term) => term.category)))]
  const filtered = useMemo(() => terms.filter((term) => (category === '全部' || term.category === category) && `${term.name}${term.definition}${term.interpretation}${term.category}${term.aliases.join('')}`.includes(query)), [terms, category, query])
  const searchReferences = async () => {
    const value = referenceQuery.trim()
    if (!value) return
    setReferenceBusy(true); setReferenceError('')
    try {
      const result = await getJson<{ items: typeof referenceItems; warning?: string }>(`/references/search?q=${encodeURIComponent(value)}&mode=${referenceMode}&system=${referenceSystem}&limit=8`)
      setReferenceItems(result.items)
      if (result.warning) setReferenceError(result.warning)
    } catch (error) {
      setReferenceError(error instanceof Error ? error.message : '古籍检索失败')
    } finally { setReferenceBusy(false) }
  }
  useEffect(() => { getJson<typeof referenceStatus>('/references/status').then(setReferenceStatus).catch(() => undefined) }, [])
  return <main className="page-shell shell">
    <div className="page-intro page-intro--split"><div><SectionKicker icon={BookOpen}>术语说明</SectionKicker><h1>术语不是结论，<br /><span>是理解的入口。</span></h1><p>这里把常见名词、别名和不同用法集中说明，帮助阅读盘面与 AI 分析。</p></div><div className="index-count"><strong>{terms.length}</strong><span>条说明</span></div></div>
    <section className="reference-search"><div className="section-heading section-heading--compact"><div><SectionKicker icon={Library}>古籍参考</SectionKicker><h2>先找原文，<br /><span>再自己判断。</span></h2></div><p>检索只返回已登记来源的片段，不会替你把原文变成命盘结论。</p></div>
      {referenceStatus && <div className="reference-status"><span>{referenceStatus.documents} 篇原文 · {referenceStatus.chunks} 个片段</span><span>八字命理 {referenceStatus.systems.bazi?.documents ?? 0} 篇 · 扩展星命 {referenceStatus.systems.xingming?.documents ?? 0} 篇 · 历法术数 {referenceStatus.systems.calendar?.documents ?? 0} 篇</span><span>{referenceStatus.semantic_search_ready ? `语义向量已就绪：${referenceStatus.query_embedding_model}` : '当前为离线相似度基线，未启用语义向量模型'}</span></div>}
      <div className="reference-search-controls"><label className="search-box"><Search size={17} /><input value={referenceQuery} onChange={(event) => setReferenceQuery(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void searchReferences() }} placeholder="例如：五行、月令、润下" /></label><select value={referenceSystem} onChange={(event) => setReferenceSystem(event.target.value as typeof referenceSystem)} aria-label="古籍资料范围"><option value="bazi">八字命理</option><option value="xingming">扩展星命</option><option value="calendar">历法术数</option><option value="all">全部资料</option></select><select value={referenceMode} onChange={(event) => setReferenceMode(event.target.value as typeof referenceMode)} aria-label="古籍检索方式"><option value="hybrid">综合查找</option><option value="lexical">词语查找</option><option value="vector">相近语义</option></select><button className="button button--primary" type="button" disabled={!referenceQuery.trim() || referenceBusy} onClick={() => void searchReferences()}>{referenceBusy ? '正在查找…' : '查找原文'} <Search size={15} /></button></div>
      {referenceError && <p className="reference-error">{referenceError}</p>}
      {referenceItems.length > 0 && <div className="reference-results">{referenceItems.map((item, index) => <article className="reference-result" key={`${item.source_url}-${index}`}><div className="reference-result-head"><strong>{item.title}</strong></div><p>{item.snippet}</p><small>{item.license} · <a href={item.source_url} target="_blank" rel="noreferrer">打开原文</a></small></article>)}</div>}
    </section>
    <div className="knowledge-toolbar"><label className="search-box"><Search size={17} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索术语、别名或定义" /></label><div className="filter-pills">{categories.map((item) => <button key={item} className={category === item ? 'filter-pill filter-pill--active' : 'filter-pill'} onClick={() => setCategory(item)}>{item}</button>)}</div></div>
    <div className="term-grid">{filtered.map((term) => <article className="term-card" key={term.slug}><div className="term-card-top"><span className="eyebrow">{term.system === 'bazi' ? '八字' : term.system === 'calendar' ? '历法' : '资料'}</span><span className="term-category">{term.category}</span></div><h3>{term.name}</h3><div className="aliases">{term.aliases.map((alias) => <span key={alias}>{alias}</span>)}</div><p>{term.definition}</p><div className="term-interpretation"><span>阅读提示</span><p>{term.interpretation}</p></div><SourceBadge>{term.source_id === 'term-foundation' ? '平台整理' : '来源已登记'}</SourceBadge></article>)}</div>
    {filtered.length === 0 && <div className="empty-state"><Search size={22} /><p>没有找到匹配条目。</p></div>}
  </main>
}

function MethodPage({ overview }: { overview: Overview | null }) {
  const sources = overview?.sources ?? fallbackSources
  return <main className="page-shell shell">
    <div className="page-intro"><SectionKicker icon={BookOpen}>资料说明</SectionKicker><h1>资料用来参考，<br /><span>不是代替你的判断。</span></h1><p>这里记录排盘所依据的历法资料，以及 AI 阅读时可参考的传统文化资料。不同说法可以并存，AI 会结合盘面自行分析，不会照搬任一条说法。</p></div>
    <section className="method-intro-grid"><article className="method-callout"><div className="callout-icon"><CalendarDays size={21} /></div><h2>排盘资料</h2><p>出生日期、时间、地点与节气信息共同构成这张盘。接近交界时间时，请以页面提示为准并自行核对。</p></article><article className="method-callout method-callout--dark"><div className="callout-icon"><Sparkles size={21} /></div><h2>AI 解读</h2><p>AI 先观察这张盘，再将下列资料作为参考。它会写明可确认之处与不确定之处，不把资料中的观点当作唯一结论。</p></article></section>
    <section className="method-section timezone-method"><div className="section-heading section-heading--compact"><div><SectionKicker icon={Clock3}>本项目的时间校正</SectionKicker><h2>地址如何参与计算？</h2></div></div><article className="timezone-method-card"><p>页面不会把地址当成一个无限精确的地图查询。已登记地点会先匹配项目内置的地点档案，取得近似经度和 IANA 时区；也可以由接口直接提供纬度、经度。</p><div className="timezone-method-steps"><div><span>1</span><p>用出生地档案或经纬度取得地点经度；用所选时区计算该日期的民用 UTC 偏移。</p></div><div><span>2</span><p>把时区偏移换成中央经线（每小时 15°），再按“经度差 × 4 分钟”得到经度修正。</p></div><div><span>3</span><p>按出生日的年内日数加入均时差近似值，得到总修正分钟；勾选校正时才加到民用时间。</p></div><div><span>4</span><p>用校正后的本地时间重新计算节气和四柱，同时保留民用时间、计算时间、修正分钟和是否成功应用。</p></div></div><p className="timezone-method-note">当前是可复现的有限地点近似：地点未匹配或缺少经度时不会偷偷校正；历史时区、夏令时和更精细地理位置仍需人工复核。</p></article></section>
    <section className="method-section"><div className="section-heading section-heading--compact"><div><SectionKicker icon={Library}>参考资料</SectionKicker><h2>已整理的来源</h2></div></div><div className="source-table source-table--simple">{sources.map((source) => <article className="source-row" key={source.id}><div className="source-main"><h3>{source.title}</h3><p>{source.provider}{source.license ? ` · ${source.license}` : ''}</p></div>{source.url && <a href={source.url} target="_blank" rel="noreferrer" aria-label={`打开 ${source.title}`}><ExternalLink size={16} /></a>}</article>)}</div></section>
  </main>
}

function Home({ overview, form, setForm, onGenerate, busy, goTo }: { overview: Overview | null; form: ChartForm; setForm: (next: ChartForm) => void; onGenerate: (event: FormEvent<HTMLFormElement>) => void; busy: boolean; goTo: (page: Page) => void }) {
  const counts = overview?.counts ?? { source_documents: fallbackSources.length, terms: fallbackTerms.length }
  return <><main><section className="hero shell"><div className="hero-copy"><div className="eyebrow-row"><span className="live-dot" /> 传统历法与民俗文化</div><h1>把出生资料，<span>整理成一张盘。</span></h1><p className="hero-lede">填写出生日期、时间与地点，即可查看排盘结果；需要时，可以请 AI 仅依据命盘数据作一份自主分析。</p><div className="hero-actions"><button className="button button--primary" onClick={() => goTo('chart')}>开始排盘 <ArrowUpRight size={17} /></button><button className="button button--quiet" onClick={() => goTo('method')}>查看资料说明 <ChevronRight size={16} /></button></div></div><div className="hero-art" aria-hidden="true"><div className="art-wash" /><div className="orbit orbit--outer" /><div className="orbit orbit--inner" /><div className="art-seal"><span>象</span><small>XIANG</small></div></div></section><section className="trust-strip shell"><div><CalendarDays size={18} /><span><strong>24</strong> 个节气</span></div><div><BookOpen size={18} /><span><strong>{counts.terms}</strong> 条术语说明</span></div><div><Library size={18} /><span><strong>{counts.source_documents}</strong> 份参考资料</span></div><div><Sparkles size={18} /><span>AI 辅助解读</span></div></section><section className="section shell"><div className="section-heading"><div><SectionKicker icon={CalendarDays}>开始排盘</SectionKicker><h2>先填写资料，<br /><span>再查看结果。</span></h2></div><p>出生日期和时间请按实际情况填写；出生地默认为北京，可根据实际地点修改。</p></div><div className="paper-card form-card"><div className="card-topline"><span className="card-index">输入</span><span>出生资料</span><span className="card-rule" /></div><BirthForm form={form} setForm={setForm} onSubmit={onGenerate} busy={busy} /></div></section></main><Footer goTo={goTo} /></>
}

function ChartPage({ chart, form, setForm, onGenerate, busy, historyId, analysis, aiBusy, aiPhase, auth, onAnalyze }: { chart: Chart | null; form: ChartForm; setForm: (next: ChartForm) => void; onGenerate: (event: FormEvent<HTMLFormElement>) => void; busy: boolean; historyId: number | null; analysis: AIAnalysis | null; aiBusy: boolean; aiPhase: AIPhase; auth: AuthState; onAnalyze: AnalyzeHandler }) {
  const aiEnabled = !auth.user || auth.user.ai_analysis_enabled
  return <main className="page-shell shell"><div className="page-intro"><SectionKicker icon={CalendarDays}>在线排盘</SectionKicker><h1>填写出生资料，<br /><span>{aiEnabled ? '查看排盘与 AI 解读。' : '查看排盘结果。'}</span></h1><p>请按实际情况填写；靠近节气、子时或时区边界时，页面会提示需要留意的地方。</p></div><div className="chart-layout"><div className="paper-card form-card form-card--sticky"><div className="card-topline"><span className="card-index">输入</span><span>出生资料</span><span className="card-rule" /></div><BirthForm form={form} setForm={setForm} onSubmit={onGenerate} busy={busy} /><div className="privacy-mini"><ShieldCheck size={15} /><span>{auth.user ? '该记录会保存在当前账户历史中。' : '访客记录仅在本次访客身份下可查看。'}</span></div></div>{chart ? chart.input.time_unknown ? <UnknownTimeResult chart={chart} /> : <ChartResult chart={chart} full historyId={historyId} analysis={analysis} aiBusy={aiBusy} aiPhase={aiPhase} tier={auth.tier} maxTokens={auth.max_tokens} aiEnabled={aiEnabled} onAnalyze={onAnalyze} /> : <section className="chart-empty"><ScrollText size={28} /><h2>等待生成命盘</h2><p>请在左侧填写出生年月日、时间和性别，然后点击“生成结构化命盘”。</p></section>}</div></main>
}

export default function App() {
  const [page, setPage] = useState<Page>(pageFromLocation)
  const [menuOpen, setMenuOpen] = useState(false)
  const [form, setForm] = useState<ChartForm>(fallbackForm)
  const [chart, setChart] = useState<Chart | null>(null)
  const [overview, setOverview] = useState<Overview | null>(null)
  const [terms, setTerms] = useState<Term[]>(fallbackTerms)
  const [busy, setBusy] = useState(false)
  const [aiBusy, setAiBusy] = useState(false)
  const [aiPhase, setAiPhase] = useState<AIPhase>('idle')
  const [apiError, setApiError] = useState('')
  const [historyId, setHistoryId] = useState<number | null>(null)
  const [analysis, setAnalysis] = useState<AIAnalysis | null>(null)
  const [auth, setAuth] = useState<AuthState>({ user: null, tier: 'guest', max_tokens: 2000 })
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [adminHistory, setAdminHistory] = useState<HistoryItem[]>([])
  const [suspensionInfo, setSuspensionInfo] = useState<SuspensionInfo | null>(null)

  useEffect(() => {
    getJson<Overview>('/overview').then(setOverview).catch(() => setApiError('API 尚未连接，请稍后重试。'))
    getJson<{ items: Term[] }>('/terms?limit=200').then((data) => setTerms(data.items)).catch(() => setTerms([]))
    getJson<AuthState>('/auth/me').then((next) => {
      setAuth(next)
      if (next.user?.status === 'suspended') {
        const reasonCode = next.user.suspension_reason_code ?? 'necessary'
        const reasonLabels: Record<string, string> = { improper_use: '不正当使用账户', owner_request: '应账号所有者要求', necessary: '其他必要原因', custom: '管理员手动填写' }
        setSuspensionInfo({ code: 'account_suspended', message: '账户已停用', reason_code: reasonCode, reason_label: reasonLabels[reasonCode] ?? '账户已停用', reason: next.user.suspension_reason ?? '', suspended_at: next.user.suspended_at ?? null, contact: 'ayuegege26@gmail.com' })
        window.history.replaceState({}, '', `${window.location.pathname}?page=suspended`)
        setPage('suspended')
      }
    }).catch(() => undefined)
  }, [])

  useEffect(() => {
    const onPopState = () => setPage(pageFromLocation())
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  const goTo = (next: Page) => {
    const url = next === 'home' ? window.location.pathname : `${window.location.pathname}?page=${next}`
    window.history.pushState({}, '', url)
    setPage(next)
    setMenuOpen(false)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const onGenerate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setBusy(true)
    setApiError('')
    try {
      const response = await fetch(`${API_BASE}/chart`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...form, year: Number(form.year), month: Number(form.month), day: Number(form.day), hour: form.time_unknown ? null : Number(form.hour), minute: form.time_unknown ? null : Number(form.minute) }) })
      const payload = await response.json()
      if (!response.ok) throw new Error(formatApiError(payload, '排盘失败，请检查出生日期、时间和时区'))
      setChart(payload.chart as Chart)
      setHistoryId(payload.history_id ?? null)
      setAnalysis(null)
      setAiPhase('idle')
      window.history.pushState({}, '', `${window.location.pathname}?page=chart`)
      setPage('chart')
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (error) {
      setApiError(error instanceof Error ? error.message : '排盘服务暂时不可用')
    } finally { setBusy(false) }
  }

  const refreshHistory = async (adminOverride?: boolean) => {
    try {
      const response = await getJson<{ items: HistoryItem[] }>('/history')
      setHistory(response.items)
      if (adminOverride ?? (auth.user?.role === 'admin')) {
        const all = await getJson<{ items: HistoryItem[] }>('/admin/history?limit=200')
        setAdminHistory(all.items)
      }
    } catch (error) { setApiError(error instanceof Error ? error.message : '读取历史记录失败') }
  }

  const onAuth = async (mode: 'register' | 'login', identifier: string, username: string, password: string, rememberDevice: boolean) => {
    try {
      setApiError('')
      const authPayload = mode === 'register'
        ? { email: identifier.trim(), username: username.trim() || null, password, remember_device: rememberDevice }
        : { email: identifier.trim(), password, remember_device: rememberDevice }
      const response = await fetch(`${API_BASE}/auth/${mode}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(authPayload) })
      const payload = await response.json()
      if (!response.ok) {
        if (payload.detail?.code === 'account_suspended') {
          setAuth({ user: null, tier: 'guest', max_tokens: 2000 })
          setSuspensionInfo(payload.detail as SuspensionInfo)
          goTo('suspended')
          return
        }
        throw new Error(formatApiError(payload, '账户操作失败'))
      }
      const user = payload.user as User
      const next: AuthState = { user, tier: 'registered', max_tokens: 120000 }
      setAuth(next)
      setSuspensionInfo(null)
      await refreshHistory(user.role === 'admin')
    } catch (error) { setApiError(error instanceof Error ? error.message : '账户操作失败') }
  }

  const onLogout = async () => {
    await fetch(`${API_BASE}/auth/logout`, { method: 'POST' })
    setAuth({ user: null, tier: 'guest', max_tokens: 2000 })
    setAdminHistory([])
    setSuspensionInfo(null)
    await refreshHistory(false)
  }

  const onAnalyze = async (question: string, previousAnalysis: AIAnalysis | null = null) => {
    const trimmedQuestion = question.trim()
    if (!historyId || !trimmedQuestion) return
    setAiBusy(true); setAiPhase('submitted'); setApiError(''); setAnalysis(null)
    try {
      const response = await fetch(`${API_BASE}/ai/analyze/stream`, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' }, body: JSON.stringify({ history_id: historyId, question: trimmedQuestion, previous_analysis: previousAnalysis, external_processing_consent: true }) })
      if (!response.ok) {
        const payload = await response.json().catch(() => ({})) as unknown
        throw new Error(formatApiError(payload, 'AI 分析失败'))
      }
      const reader = response.body?.getReader()
      if (!reader) throw new Error('浏览器未提供流式响应读取能力')
      const decoder = new TextDecoder()
      let buffer = ''
      let finalAnalysis: AIAnalysis | null = null
      let streamError = ''
      const handleBlock = (block: string) => {
        const lines = block.split(/\r?\n/)
        const event = lines.find((line) => line.startsWith('event:'))?.slice(6).trim() ?? 'message'
        const dataText = lines.filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trim()).join('\n')
        if (!dataText) return
        const data = JSON.parse(dataText) as { phase?: string; analysis?: AIAnalysis; message?: string }
        if (event === 'status') {
          if (data.phase === 'preparing') setAiPhase('preparing')
          if (data.phase === 'saving') setAiPhase('saving')
        } else if (event === 'delta') {
          setAiPhase('analyzing')
        } else if (event === 'complete') {
          finalAnalysis = data.analysis ?? null
        } else if (event === 'error') {
          streamError = data.message ?? 'AI 分析失败'
        }
      }
      while (true) {
        const { value, done } = await reader.read()
        buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done })
        const blocks = buffer.split(/\r?\n\r?\n/)
        buffer = blocks.pop() ?? ''
        blocks.forEach(handleBlock)
        if (done) break
      }
      if (buffer.trim()) handleBlock(buffer)
      if (streamError) throw new Error(streamError)
      if (!finalAnalysis) throw new Error('AI 未返回完整分析结果')
      setAiPhase('saving')
      setAnalysis(finalAnalysis)
      await refreshHistory()
      setAiPhase('done')
    } catch (error) { setAiPhase('idle'); setApiError(error instanceof Error ? error.message : 'AI 分析失败') } finally { setAiBusy(false) }
  }

  return <div className="app-shell"><div className="paper-noise" /><header className="site-header"><div className="shell header-inner"><button className="brand" onClick={() => goTo('home')} aria-label="回到观象首页"><span className="brand-mark">觀</span><span>观象<small>TRADITIONAL CALENDAR LAB</small></span></button><nav className={menuOpen ? 'main-nav main-nav--open' : 'main-nav'}>{navItems.map((item) => <button key={item.id} className={page === item.id ? 'nav-link nav-link--active' : 'nav-link'} onClick={() => { goTo(item.id); if (item.id === 'history') void refreshHistory() }}>{item.label}</button>)}{auth.user?.role === 'admin' && <button className={page === 'admin' ? 'nav-link nav-link--active' : 'nav-link'} onClick={() => goTo('admin')}>管理员后台</button>}<button className="nav-account" onClick={() => { goTo('history'); void refreshHistory() }}>{auth.user ? '我的账户' : '注册 / 登录'}</button><button className="nav-cta" onClick={() => goTo('chart')}>开始排盘 <ArrowUpRight size={15} /></button></nav><button className="menu-toggle" onClick={() => setMenuOpen(!menuOpen)} aria-label={menuOpen ? '关闭菜单' : '打开菜单'}>{menuOpen ? <X size={21} /> : <Menu size={21} />}</button></div></header>{apiError && <div className="api-notice"><div className="shell"><AlertTriangle size={15} />{apiError}</div></div>}{page === 'home' && <Home overview={overview} form={form} setForm={setForm} onGenerate={onGenerate} busy={busy} goTo={goTo} />}{page === 'chart' && <ChartPage chart={chart} form={form} setForm={setForm} onGenerate={onGenerate} busy={busy} historyId={historyId} analysis={analysis} aiBusy={aiBusy} aiPhase={aiPhase} auth={auth} onAnalyze={onAnalyze} />}{page === 'knowledge' && <KnowledgePage terms={terms} />}{page === 'method' && <MethodPage overview={overview} />}{page === 'history' && <HistoryPage auth={auth} items={history} adminItems={adminHistory} onRefresh={() => void refreshHistory()} onAuth={onAuth} onLogout={() => void onLogout()} onAdmin={() => goTo('admin')} />}{page === 'admin' && auth.user?.role === 'admin' && <AdminPage onBack={() => goTo('history')} />}{page === 'suspended' && suspensionInfo && <SuspendedPage info={suspensionInfo} onBack={() => { setSuspensionInfo(null); goTo('history') }} />}</div>
}
