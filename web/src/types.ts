// Shapes from docs/api.md. Change both together.
export type Tag = 'measured' | 'published' | 'calculated' | 'entered'
export type Tagged = { value: number; unit?: string; tag: Tag }
export type Fleet = 'ours' | 'lightning_list'

export type Status = {
  machines_connected: number; published_chips: number; price_list_read: string | null
  period_minutes: number; hold_minutes: number; desk_locked: boolean
  open_view?: boolean; open_rent?: boolean; recommend_ready?: boolean; join_code_needed?: boolean; reads_with_model?: boolean
}
export type Workload = {
  kind: string; model_id: string; bits: number; users_at_peak: number
  input_tokens: number; output_tokens: number; context_tokens: number
  ms_per_token: number; first_token_s: number; budget_per_month: number | null
  start: string; periods: number
}
export type Gpu = { chip: string; chip_id?: string; count: number; shape?: number; site?: string | null; fill_pct?: number }
export type Option = {
  label: string; available: boolean | null; gpus: Gpu[]; model_id: string
  per_hour: number | null; per_month: number | null; for_term: number | null
  ms_per_token: Tagged | null; rests_on: string; reason: string
  free_from: string | null; working?: string[]
  /** What the speed behind this option comes from. Absent on a server that does not send it yet. */
  evidence?: { kind: 'published' | 'scaled' | 'calculated' | 'measured'; note: string; source_url?: string }
  /** GPUs, low to high, when the answer is scaled or calculated. */
  range?: { low: number; high: number }
}
export type MatchResult = {
  form: Workload; assumptions: string[]; questions: string[]
  memory: { model_gb: number; users_gb: number; total_gb: number; tag: Tag }
  options: Option[]
  by_habit: { gpus: Gpu[]; per_month: number; note: string } | null
  working: string[]
  traffic?: { people: number; seconds_between_requests: number; spare_percent: number; requests_per_hour: number }
}
export type MatchRequest = {
  fleet: Fleet; text?: string | null; form?: Workload | null; profile_id?: number | null
  parsed?: unknown; start: string; periods: number; answers?: string[]
}
export type Deal = {
  id: number; end_customer: string; chip: string; chip_name: string; count: number; shape: number
  site: string | null; start: string; periods: number
  status: 'requested' | 'approved' | 'declined' | 'expired' | 'signed' | 'released'
  conflict: boolean; created_at: string; hold_expires_at: string | null
  model_id?: string | null
  job?: { id: number; status: string; tokens_per_s: number | null; note: string | null; stopping: boolean } | null
  brought_by?: string; partner?: string | null; seller_name?: string | null; conflicts_with?: number[]
}
export type DealRequest = {
  end_customer: string; chip: string; count: number; shape: number
  start: string | null; periods: number; seller_name: string | null; model_id?: string | null
  partner_id?: number | null
}
export type DeskAction = 'approve' | 'decline' | 'release' | 'extend' | 'sign'
export type CheckResult = {
  ok: boolean; site: string | null; earliest: string | null
  alternative: { chip: string; name: string; count: number; site: string | null } | null
}
export type DealCreated = {
  deal_id: number; status: string; hold: { expires_at: string; site: string }; message: string
}
export type CapacityCell = {
  period: string; owned: number; sold: number; held: number; task?: number; down: number
  buffer: number; free: number; fragmented: number
}
export type Capacity = {
  last_updated: string; period_minutes: number
  rows: { machine_id?: number; site: string; chip: string; up?: boolean; via?: 'agent' | 'browser'; serves?: boolean; running?: string | null; periods: CapacityCell[] }[]
}
export type PlanPeriod = { period: string; expected_free: number; low: number; high: number; arrivals: number }
export type PlanChip = { chip: string; periods: PlanPeriod[]; sell_out_week: string | null }
export type Plan = {
  last_updated: string; chips: PlanChip[]
  push: { chip: string; why: string }[]
  stop_promising: { chip: string; why: string }[]
  by_partner: { partner: string; open_gpus: number; expected_gpus: number }[]
}
export type Partner = {
  id: number; name: string; kind: string; token: string; link: string
  allocations: { chip: string; max_gpus: number; used: number }[]
}
export type SentJob = {
  id: number; kind: 'answer' | 'train'; status: string; machine: string | null; via: string | null
  model_id: string | null; prompt: string | null; seconds: number | null; target_ms: number | null
  reason: string | null; note: string | null; reply: string | null; tokens_per_s: number | null
  steps_per_s: number | null; created_at: string
}
/** A published GPU in our own table. A null is a number nobody has looked up yet. */
export type Chip = {
  id: string; name: string; memory_gb: number | null; mem_bandwidth_gbps: number | null; compute_tflops: number | null
  price_per_hour: number | null; source_url: string | null; date_read: string | null
  added_by_user?: number; price_note?: string | null; price_source_url?: string | null
}
/** Read from public pages with String. gpu is a chip id. The price is US dollars for one GPU for one hour. */
export type PriceRow = { gpu: string; provider: string; price_per_hour: number; source_url: string; read_at: string; note?: string | null }
export type SpecRow = { gpu: string; field: 'memory_gb' | 'mem_bandwidth_gbps' | 'compute_tflops'; value: number; source_url: string; read_at: string; note?: string | null }
export type Prices = { prices: PriceRow[]; specs: SpecRow[]; last_read: string | null; refreshing?: boolean; problems?: string[] }
export type LaptopSpeed = 'any' | 'relaxed' | 'normal' | 'fast'
export type LaptopRequest =
  | { kind: 'answer'; model_id: string | null; feel: LaptopSpeed; sample: 'short' | 'long' }
  | { kind: 'train'; seconds: number }
export type LaptopTerms = {
  machine_id: number; price_per_hour: number; minutes: number; revision: string
  kind: 'answer' | 'train'; seconds: number | null; model_id: string | null; feel: LaptopSpeed
  sample: 'short' | 'long' | null
}
export type LaptopPreview = {
  best: null | { name: string; chip: string | null; model_id: string | null; tokens_per_s: number | null; quote: LaptopTerms
    test: 'short' | 'long' | 'single' | null }
  alternatives: { name: string; model_id: string | null; price_per_hour: number }[]
  counts: Partial<Record<'busy' | 'loaded' | 'unpriced' | 'slow' | 'untested' | 'available', number>>
  models: string[]; minutes: number; idle_seconds: number; limits_ms: Record<LaptopSpeed, number | null>
}
export type Rental = {
  quote?: LaptopTerms | null; ended_at?: string | null
  token: string; reason: string; note: string | null; started_at: string; ends_at: string; ended: boolean
  machine: Pick<Machine, 'name' | 'chip' | 'os' | 'memory_gb' | 'via' | 'up' | 'running'> & { specs: NonNullable<Machine['specs']>; live: Live }
  jobs: (MachineJob & { prompt: string | null; reply: string | null })[]
}
export type MachineJob = {
  id: number; kind: string; status: string; model_id: string | null; seconds: number | null
  steps_per_s: number | null; tokens_per_s: number | null; note: string | null; stopping?: boolean
}
export type Live = {
  processor_pct?: number; memory_pct?: number; gpu_pct?: number; gpu_memory_pct?: number; gpu_temp_c?: number
  steps_per_s?: number; seconds_done?: number; seconds_total?: number; error?: number; model?: string; runs_on?: 'gpu' | 'processor'
}
export type Recommended = {
  id: number; name: string; verdict: 'best' | 'could' | 'busy' | 'no'; reason: string; model_id: string | null; tokens_per_s: number | null
  needs_gb: number | null; free_gb: number | null; memory_gb: number | null; chip: string | null; via: string
  specs: NonNullable<Machine['specs']>; live: Live
}
export type Machine = {
  specs?: { processor?: string; cores?: number; graphics?: string; memory_about_gb?: number }; live?: Live; tested?: Record<string, number>
  jobs?: MachineJob[]; last_training?: MachineJob | null
  via?: 'agent' | 'browser' | 'import'
  id: number; chip_id: string; name: string; chip: string | null; os: string | null; memory_gb: number | null
  has_nvidia: boolean; models_available: string[]; up: boolean; last_seen: string | null
  running: string | null; tokens_per_s: number | null; measurements: number; operator_price_per_hour: number | null
}
export type PriceToWin = {
  chips: { chip: string; current_price: number; price_to_win: number; difference: number; wins_today: boolean }[]
}
