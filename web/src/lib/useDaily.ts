import { useEffect, useState } from 'react'
import * as d3 from 'd3'
import { api, type DailyData, type Meta } from './api'
import { addDays, isoDay, parseDay } from './format'

export interface EnergyDay {
  date: Date
  value: number | null
}

export interface DailyState {
  loading: boolean
  error?: string
  meta?: Meta
  data?: DailyData
}

/**
 * Fetch /api/meta plus /api/daily. With `full` the daily table covers the
 * whole data range, otherwise the backend's default range is used.
 */
export function useDaily(options: { full?: boolean } = {}): DailyState {
  const full = options.full ?? false
  const [state, setState] = useState<DailyState>({ loading: true })

  useEffect(() => {
    const ac = new AbortController()
    api
      .meta(ac.signal)
      .then((meta) => {
        const range = full
          ? { start: meta.data_start, end: meta.data_end }
          : { start: meta.default_start, end: meta.default_end }
        return api.daily(range, ac.signal).then((data) => ({ meta, data }))
      })
      .then((result) => setState({ loading: false, error: undefined, ...result }))
      .catch((e: unknown) => {
        if (e instanceof Error && e.name === 'AbortError') return
        setState({ loading: false, error: e instanceof Error ? e.message : String(e) })
      })
    return () => ac.abort()
  }, [full])

  return state
}

/** Daily energy series from a /api/daily payload (null where not tracked). */
export function energyDays(data: DailyData): EnergyDay[] {
  const series = data.series['energy'] ?? []
  return data.dates.map((iso, i) => ({ date: parseDay(iso), value: series[i] ?? null }))
}

/**
 * One entry per calendar day from the first to the last date in the payload,
 * with null on days that have no row in daily.csv. Charts that place days by
 * date (the calendar, the week grid) need the gaps filled, not just the days
 * that happen to be tracked.
 */
export function filledEnergyDays(data: DailyData): EnergyDay[] {
  if (data.dates.length === 0) return []
  const byIso = new Map(energyDays(data).map((d) => [isoDay(d.date), d.value]))
  const dates = data.dates.map(parseDay)
  const start = d3.min(dates) as Date
  const end = d3.max(dates) as Date
  const out: EnergyDay[] = []
  for (let d = start; d <= end; d = addDays(d, 1)) {
    out.push({ date: new Date(d), value: byIso.get(isoDay(d)) ?? null })
  }
  return out
}
