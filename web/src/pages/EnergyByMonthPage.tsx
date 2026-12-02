import { useMemo } from 'react'
import * as d3 from 'd3'
import ChartPage from '../components/ChartPage'
import { MultiLineChart, type LineSeries } from '../components/MultiLineChart'
import { energyDays, useDaily, type EnergyDay } from '../lib/useDaily'

const MONTH_KEY = d3.timeFormat('%Y-%m')
const MONTH_LABEL = d3.timeFormat('%b %Y')
const X_TICKS = [1, 5, 10, 15, 20, 25, 31]
const Y_DOMAIN: [number, number] = [0, 10]

export default function EnergyByMonthPage() {
  const { data, loading, error } = useDaily()
  const series = useMemo<LineSeries[]>(() => {
    if (!data) return []
    const days = energyDays(data).filter((d): d is EnergyDay & { value: number } => d.value !== null)
    const byMonth = d3.group(days, (d) => MONTH_KEY(d.date))
    return [...byMonth.entries()]
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([, pts]) => ({
        label: MONTH_LABEL(pts[0].date),
        points: pts.map((p) => ({ x: p.date.getDate(), y: p.value })),
      }))
  }, [data])

  return (
    <ChartPage
      title="Energy by month"
      description="One line per month: energy over the day of the month (default date range)."
    >
      {loading && <p>Loading...</p>}
      {error && <p className="error">{error}</p>}
      {data && (
        <MultiLineChart
          series={series}
          xLabel="Day of month"
          yLabel="Energy"
          xTicks={X_TICKS}
          yDomain={Y_DOMAIN}
        />
      )}
    </ChartPage>
  )
}
