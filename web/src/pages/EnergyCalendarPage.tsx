import { useMemo } from 'react'
import { CalendarHeatmap } from '../components/CalendarHeatmap'
import ChartPage from '../components/ChartPage'
import { filledEnergyDays, useDaily } from '../lib/useDaily'

export default function EnergyCalendarPage() {
  const { data, loading, error } = useDaily({ full: true })
  // One cell per calendar day in the range; days missing from the CSV get null.
  const days = useMemo(() => (data ? filledEnergyDays(data) : []), [data])

  return (
    <ChartPage
      title="Energy calendar"
      description="One square per day, color by energy (0-10): red low, cream at 6, green high. Full history."
    >
      {loading && <p>Loading...</p>}
      {error && <p className="error">{error}</p>}
      {data && <CalendarHeatmap data={days} label="Energy (0-10)" />}
    </ChartPage>
  )
}
