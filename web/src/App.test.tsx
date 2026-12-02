// @vitest-environment jsdom
import { act, type ReactElement } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { charts } from './charts'
import { CalendarHeatmap } from './components/CalendarHeatmap'
import { MultiLineChart, type LineSeries } from './components/MultiLineChart'
import { WeekHeatmap } from './components/WeekHeatmap'
import { parseDay } from './lib/format'
import EnergyByMonthPage from './pages/EnergyByMonthPage'
import EnergyByWeekPage from './pages/EnergyByWeekPage'

async function renderInto(node: ReactElement): Promise<{ container: HTMLDivElement; root: Root }> {
  ;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  const container = document.createElement('div')
  document.body.appendChild(container)
  const root = createRoot(container)
  await act(async () => {
    root.render(node)
  })
  return { container, root }
}

async function flush(): Promise<void> {
  await act(async () => {})
}

afterEach(() => {
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

describe('App', () => {
  it('home page links to every registered chart', async () => {
    const { container, root } = await renderInto(<App />)
    const hrefs = [...container.querySelectorAll('a.chart-link')].map((a) => a.getAttribute('href'))
    expect(hrefs).toEqual(charts.map((c) => c.path))
    await act(async () => {
      root.unmount()
    })
  })
})

describe('CalendarHeatmap', () => {
  it('draws one colored square per day', async () => {
    const data = [
      { date: parseDay('2026-01-01'), value: 3 },
      { date: parseDay('2026-01-02'), value: 8 },
      { date: parseDay('2026-01-03'), value: null },
    ]
    const { container, root } = await renderInto(<CalendarHeatmap data={data} label="Energy" />)
    const cells = [...container.querySelectorAll('rect.cell')]
    expect(cells.length).toBe(3)
    const fills = cells.map((c) => c.getAttribute('style') ?? '')
    // scale: different values get different colors, null gets the border color
    expect(fills[0]).toMatch(/fill:\s*#[0-9a-f]{6}/i)
    expect(fills[0]).not.toBe(fills[1])
    expect(fills[2]).toContain('var(--border)')
    await act(async () => {
      root.unmount()
    })
  })
})

describe('MultiLineChart', () => {
  it('draws one line per series', async () => {
    const series: LineSeries[] = [
      { label: 'a', points: [{ x: 1, y: 2 }, { x: 2, y: 3 }] },
      { label: 'b', points: [{ x: 1, y: 5 }, { x: 2, y: 4 }] },
    ]
    const { container, root } = await renderInto(<MultiLineChart series={series} yLabel="Energy" />)
    expect(container.querySelectorAll('path.series-line').length).toBe(2)
    expect(container.querySelectorAll('.legend-item').length).toBe(2)
    await act(async () => {
      root.unmount()
    })
  })
})

describe('WeekHeatmap', () => {
  it('draws one square per day, one row per week', async () => {
    const data = [
      { date: parseDay('2026-03-02'), value: 3 },
      { date: parseDay('2026-03-03'), value: null },
      { date: parseDay('2026-03-09'), value: 9 },
    ]
    const { container, root } = await renderInto(<WeekHeatmap data={data} label="Energy" />)
    const cells = [...container.querySelectorAll('rect.cell')]
    // 2026-03-02 and 2026-03-09 are Mondays, so the two weeks make 14 squares.
    expect(cells.length).toBe(14)
    const fills = cells.map((c) => c.getAttribute('style') ?? '')
    expect(fills[0]).toMatch(/fill:\s*#[0-9a-f]{6}/i) // Mon 02 tracked
    expect(fills[1]).toContain('var(--border)') // Tue 03 untracked
    expect(fills[7]).toMatch(/fill:\s*#[0-9a-f]{6}/i) // Mon 09 tracked
    expect(fills[0]).not.toBe(fills[7])
    await act(async () => {
      root.unmount()
    })
  })
})

describe('EnergyByMonthPage', () => {
  it('renders one line per month from /api/daily energy', async () => {
    const meta = {
      data_start: '2026-01-01',
      data_end: '2026-03-31',
      default_start: '2026-01-01',
      default_end: '2026-03-31',
      daily_variables: [],
      device_metrics: [],
      continuous_signals: [],
      hrv_bins: [],
      hrv_default_bin: '',
      hrv_available: false,
      generated_at: '',
    }
    const daily = {
      dates: ['2026-01-05', '2026-01-20', '2026-02-10', '2026-03-15'],
      series: { energy: [4, 7, 6, 9] },
      exertion: [0, 0, 0, 0],
    }
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: unknown) => {
        const body = String(url).includes('/api/meta') ? meta : daily
        return new Response(JSON.stringify(body), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      }),
    )
    const { container, root } = await renderInto(
      <MemoryRouter>
        <EnergyByMonthPage />
      </MemoryRouter>,
    )
    await flush()
    await flush()
    expect(container.querySelectorAll('path.series-line').length).toBe(3) // Jan, Feb, Mar
    await act(async () => {
      root.unmount()
    })
  })
})

describe('EnergyByWeekPage', () => {
  it('draws full-range weeks as squares from /api/daily energy', async () => {
    const meta = {
      data_start: '2026-03-01',
      data_end: '2026-03-15',
      default_start: '2026-03-01',
      default_end: '2026-03-15',
      daily_variables: [],
      device_metrics: [],
      continuous_signals: [],
      hrv_bins: [],
      hrv_default_bin: '',
      hrv_available: false,
      generated_at: '',
    }
    const daily = {
      dates: ['2026-03-02', '2026-03-09'],
      series: { energy: [4, 7] },
      exertion: [0, 0],
    }
    const urls: string[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: unknown) => {
        urls.push(String(url))
        const body = String(url).includes('/api/meta') ? meta : daily
        return new Response(JSON.stringify(body), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      }),
    )
    const { container, root } = await renderInto(
      <MemoryRouter>
        <EnergyByWeekPage />
      </MemoryRouter>,
    )
    await flush()
    await flush()
    // The page asks for the whole history, not the backend's default range.
    expect(urls.some((u) => u.includes('start=2026-03-01'))).toBe(true)
    expect(container.querySelectorAll('rect.cell').length).toBe(14) // two weeks
    await act(async () => {
      root.unmount()
    })
  })
})
