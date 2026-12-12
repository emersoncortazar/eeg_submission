// Shapes from docs/api.md. Change both together.
export type Tag = 'calculated' | 'measured' | 'published' | 'sample'
export type Tagged = { value: number; unit?: string; tag: Tag }

export type Workload = {
  kind: string; model_id: string; bits: number; users_at_peak: number
  input_tokens: number; output_tokens: number; context_tokens: number
  ms_per_token: number; first_token_s: number; budget_per_month: number | null
  start: string; weeks: number
}
export type Gpu = { chip: string; count: number; site?: string | null; fill_pct?: number }
export type Option = {
  label: string; available: boolean; gpus: Gpu[]
  per_hour: number; per_month: number; for_term: number
  ms_per_token: Tagged; rests_on: string; reason: string
  free_from: string | null; working?: string[]
}
export type MatchResult = {
  form: Workload; assumptions: string[]; questions: string[]
  memory: { model_gb: number; users_gb: number; total_gb: number; tag: Tag }
  options: Option[]
  by_habit: { gpus: Gpu[]; per_month: number; note: string } | null
  working: string[]
}
export type MatchRequest = {
  text?: string | null; form?: Workload | null; profile_id?: number | null
  parsed?: unknown; start: string; weeks: number
}
export type Deal = {
  id: number; brought_by: string; partner?: string | null; end_customer: string
  chip: string; count: number; shape: number; site: string | null
  start: string; weeks: number; status: 'requested' | 'approved' | 'declined' | 'expired' | 'signed'
  conflict: boolean; created_at: string; hold_expires_at: string | null
}
export type DealRequest = {
  end_customer: string; chip: string; count: number; shape: number
  start: string; weeks: number; seller_name: string | null
}
export type DealCreated = {
  deal_id: number; status: string; hold: { expires_at: string; site: string }; message: string
}
export type CapacityWeek = {
  week: string; owned: number; sold: number; held: number; down: number
  buffer: number; free: number; fragmented: number
}
export type Capacity = {
  last_updated: string; is_sample: boolean
  rows: { site: string; chip: string; weeks: CapacityWeek[] }[]
}
export type PlanWeek = { week: string; expected_free: number; low: number; high: number; arrivals: number }
export type PlanChip = { chip: string; weeks: PlanWeek[]; sell_out_week: string | null }
export type Plan = {
  last_updated: string; is_sample: boolean; chips: PlanChip[]
  push: { chip: string; why: string }[]
  stop_promising: { chip: string; why: string }[]
  by_partner: { partner: string; open_gpus: number; expected_gpus: number }[]
}
export type Partner = {
  id: number; name: string; kind: string; token: string
  allocations: { chip: string; max_gpus: number; used: number }[]
}
export type PriceToWin = {
  is_placeholder?: boolean
  chips: { chip: string; current_price: number; price_to_win: number; difference: number; wins_today: boolean }[]
}
