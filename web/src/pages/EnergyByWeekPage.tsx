import { useMemo } from 'react'
import ChartPage from '../components/ChartPage'
import { WeekHeatmap } from '../components/WeekHeatmap'
import { filledEnergyDays, useDaily } from '../lib/useDaily'

export default function EnergyByWeekPage() {
  const { data, loading, error } = useDaily({ full: true })
  // One cell per calendar day, so every week has all seven squares.
  const days = useMemo(() => (data ? filledEnergyDays(data) : []), [data])

  return (
    <ChartPage
      title="Energy by week"
      description="One square per day, color by energy (0-10): red low, cream at 6, green high. Each ISO week is stacked under the previous one, so a weekday reads down the chart."
    >
      {loading && <p>Loading...</p>}
      {error && <p className="error">{error}</p>}
      {data && <WeekHeatmap data={days} label="Energy (0-10)" />}
    </ChartPage>
  )
}
