import { useEffect, useRef } from 'react'
import * as d3 from 'd3'
import { ENERGY_DOMAIN, ENERGY_MIDPOINT, energyColor } from '../lib/color'

export interface WeekHeatmapProps {
  /** One entry per calendar day; every day gets its own square. */
  data: { date: Date; value: number | null }[]
  label?: string
  /** Color-scale domain; defaults to [0, 10], the subjective tracking scale. */
  domain?: [number, number]
}

const CELL = 14
const GAP = 3
const STEP = CELL + GAP
const LEFT = 46
const TOP = 22
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const isoFormat = d3.timeFormat('%Y-%m-%d')
const dayFormat = d3.timeFormat('%a %b %d, %Y')
const monthFormat = d3.timeFormat('%b')

interface Cell {
  date: Date
  value: number | null
  x: number
  y: number
}

/**
 * Week grid: one row of seven squares per ISO week, each week stacked under
 * the previous one, diverging energy color over `domain` (red -> cream at 6 ->
 * green), days without a value in the border color. Columns are Mon-Sun, so a
 * weekday reads as a vertical strip.
 */
export function WeekHeatmap({ data, label, domain = ENERGY_DOMAIN }: WeekHeatmapProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)
  const [domainMin, domainMax] = domain
  const legendColor = energyColor(domainMin, domainMax)
  const gradientStops = Array.from({ length: 9 }, (_, i) =>
    legendColor(domainMin + (i / 8) * (domainMax - domainMin)),
  ).join(', ')
  const midPercent = ((ENERGY_MIDPOINT - domainMin) / (domainMax - domainMin)) * 100

  useEffect(() => {
    const svg = d3.select(svgRef.current)
    svg.selectAll('*').remove()
    if (data.length === 0) return

    const color = energyColor(domainMin, domainMax)
    const valueByDay = new Map(data.map((d) => [isoFormat(d.date), d.value]))
    const weekStarts = [...new Set(data.map((d) => +d3.timeMonday.floor(d.date)))].sort(
      (a, b) => a - b,
    )
    const firstWeek = weekStarts[0]
    const weekCount = Math.round((weekStarts[weekStarts.length - 1] - firstWeek) / 604800000) + 1

    const width = LEFT + DAYS.length * STEP + 6
    const height = TOP + weekCount * STEP
    svg.attr('viewBox', `0 0 ${width} ${height}`).attr('width', width).attr('height', height)

    DAYS.forEach((dayName, i) => {
      svg
        .append('text')
        .attr('x', LEFT + i * STEP + CELL / 2)
        .attr('y', TOP - 8)
        .attr('text-anchor', 'middle')
        .attr('font-size', 10)
        .style('fill', 'var(--text)')
        .text(dayName)
    })

    const cells: Cell[] = []
    let previousMonth = -1
    for (let week = 0; week < weekCount; week++) {
      const monday = new Date(firstWeek)
      monday.setDate(monday.getDate() + week * 7)
      const y = TOP + week * STEP
      // Month marker in the gutter on the first week of each month.
      if (monday.getMonth() !== previousMonth) {
        previousMonth = monday.getMonth()
        svg
          .append('text')
          .attr('x', 0)
          .attr('y', y + CELL - 2)
          .attr('font-size', 10)
          .style('fill', 'var(--text)')
          .text(monthFormat(monday))
      }
      for (let i = 0; i < DAYS.length; i++) {
        const date = new Date(monday)
        date.setDate(date.getDate() + i)
        cells.push({ date, value: valueByDay.get(isoFormat(date)) ?? null, x: LEFT + i * STEP, y })
      }
    }

    svg
      .selectAll('rect.cell')
      .data(cells)
      .join('rect')
      .attr('class', 'cell')
      .attr('x', (d) => d.x)
      .attr('y', (d) => d.y)
      .attr('width', CELL)
      .attr('height', CELL)
      .attr('rx', 2)
      .style('fill', (d) => (d.value === null ? 'var(--border)' : color(d.value)))
      .append('title')
      .text((d) => `${dayFormat(d.date)}: ${d.value ?? '—'}`)
  }, [data, domainMin, domainMax])

  return (
    <div className="week-chart">
      <div className="week-chart-head">
        {label && <span className="week-chart-label">{label}</span>}
        <span className="week-chart-scale">
          <span>{domainMin}</span>
          <span className="week-chart-scale-bar-wrap">
            <span
              className="week-chart-scale-bar"
              style={{ background: `linear-gradient(90deg, ${gradientStops})` }}
            />
            {ENERGY_MIDPOINT > domainMin && ENERGY_MIDPOINT < domainMax && (
              <span className="week-chart-scale-mid" style={{ left: `${midPercent}%` }}>
                {ENERGY_MIDPOINT}
              </span>
            )}
          </span>
          <span>{domainMax}</span>
        </span>
      </div>
      <svg ref={svgRef} role="img" aria-label={label ? `${label} week grid` : 'week heatmap'} />
    </div>
  )
}
