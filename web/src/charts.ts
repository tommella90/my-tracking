import type { ComponentType } from 'react'
import EnergyByMonthPage from './pages/EnergyByMonthPage'
import EnergyByWeekPage from './pages/EnergyByWeekPage'
import EnergyCalendarPage from './pages/EnergyCalendarPage'

export interface ChartInfo {
  path: string
  title: string
  description: string
  component: ComponentType
}

/** Registry of the dashboard charts; the home page links to each of these. */
export const charts: ChartInfo[] = [
  {
    path: '/energy/calendar',
    title: 'Energy calendar',
    description: 'One square per day, red-to-green by energy (0-10), cream at 6.',
    component: EnergyCalendarPage,
  },
  {
    path: '/energy/by-month',
    title: 'Energy by month',
    description: 'One line per month over the day of the month.',
    component: EnergyByMonthPage,
  },
  {
    path: '/energy/by-week',
    title: 'Energy by week',
    description: 'One square per day, one row per ISO week stacked in order.',
    component: EnergyByWeekPage,
  },
]
