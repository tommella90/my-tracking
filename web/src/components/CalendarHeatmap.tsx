import { useEffect, useRef } from 'react'
import * as d3 from 'd3'
import { ENERGY_DOMAIN, ENERGY_MIDPOINT, energyColor } from '../lib/color'

export interface CalendarDay {
  date: Date
  value: number | null
}

export interface CalendarHeatmapProps {
  data: CalendarDay[]
  label?: string
  /** Color-scale domain; defaults to [0, 10], the subjective tracking scale. */
  domain?: [number, number]
}

const CELL = 12
const GAP = 3
const STEP = CELL + GAP
const LEFT = 34
const TOP = 44
const YEAR_GAP = 26
const WEEKS = 54

/**
 * GitHub-style calendar heatmap: one square per day, rows = day of week,
 * columns = weeks, one block per year. Color follows the diverging energy
 * scale over `domain` (red -> cream at 6 -> green); days without a value get
 * the border color.
 */
export function CalendarHeatmap({ data, label, domain = ENERGY_DOMAIN }: CalendarHeatmapProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)
  const [domainMin, domainMax] = domain

  useEffect(() => {
    const svg = d3.select(svgRef.current)
    svg.selectAll('*').remove()
    if (data.length === 0) return

    const color = energyColor(domainMin, domainMax)
    const years = [...d3.group(data, (d) => d.date.getFullYear()).entries()].sort(
      (a, b) => a[0] - b[0],
    )
    const width = LEFT + WEEKS * STEP + 8
    const height = TOP + years.length * 7 * STEP + (years.length - 1) * YEAR_GAP

    svg.attr('viewBox', `0 0 ${width} ${height}`).attr('width', '100%').style('height', 'auto')

    // Legend: the diverging gradient with the domain min, midpoint and max.
    const legendW = 130
    const legendX = width - 8 - legendW
    if (label) {
      svg.append('text').attr('x', 0).attr('y', 13).attr('font-size', 12).style('fill', 'var(--text-h)').text(label)
    }
    const grad = svg.append('defs').append('linearGradient').attr('id', 'energy-legend')
    const stops = 16
    for (let i = 0; i <= stops; i++) {
      const t = i / stops
      grad
        .append('stop')
        .attr('offset', `${t * 100}%`)
        .style('stop-color', color(domainMin + t * (domainMax - domainMin)))
    }
    svg
      .append('rect')
      .attr('class', 'legend-bar')
      .attr('x', legendX)
      .attr('y', 4)
      .attr('width', legendW)
      .attr('height', 10)
      .attr('rx', 2)
      .style('fill', 'url(#energy-legend)')
    svg.append('text').attr('x', legendX - 6).attr('y', 13).attr('text-anchor', 'end').attr('font-size', 10).style('fill', 'var(--text)').text(String(domainMin))
    svg.append('text').attr('x', legendX + legendW + 6).attr('y', 13).attr('font-size', 10).style('fill', 'var(--text)').text(String(domainMax))
    // Mark the neutral midpoint so the diverging scale reads correctly.
    if (ENERGY_MIDPOINT > domainMin && ENERGY_MIDPOINT < domainMax) {
      svg
        .append('text')
        .attr('x', legendX + (legendW * (ENERGY_MIDPOINT - domainMin)) / (domainMax - domainMin))
        .attr('y', 13)
        .attr('text-anchor', 'middle')
        .attr('font-size', 10)
        .style('fill', 'var(--text)')
        .text(String(ENERGY_MIDPOINT))
    }

    const monthFormat = d3.timeFormat('%b')
    const dayFormat = d3.timeFormat('%Y-%m-%d')
    // 2023-01-01 was a Sunday, so this gives the weekday names per row.
    const sunday = new Date(2023, 0, 1)

    years.forEach(([year, days], yi) => {
      const blockY = TOP + yi * (7 * STEP + YEAR_GAP)
      const week0 = d3.timeSunday.floor(new Date(year, 0, 1))
      const g = svg.append('g').attr('transform', `translate(0,${blockY})`)

      g.append('text').attr('x', LEFT).attr('y', -20).attr('font-size', 12).style('fill', 'var(--text-h)').text(String(year))

      let lastMonthX = -Infinity
      for (let m = 0; m < 12; m++) {
        const first = new Date(year, m, 1)
        const x = LEFT + d3.timeSunday.count(week0, first) * STEP
        if (x - lastMonthX < 30) continue
        lastMonthX = x
        g.append('text').attr('x', x).attr('y', -6).attr('font-size', 10).style('fill', 'var(--text)').text(monthFormat(first))
      }

      for (const row of [1, 3, 5]) {
        g.append('text')
          .attr('x', 0)
          .attr('y', row * STEP + CELL - 2)
          .attr('font-size', 9)
          .style('fill', 'var(--text)')
          .text(d3.timeFormat('%a')(new Date(sunday.getFullYear(), 0, 1 + row)))
      }

      const cells = g
        .selectAll('rect.cell')
        .data(days)
        .join('rect')
        .attr('class', 'cell')
        .attr('x', (d) => LEFT + d3.timeSunday.count(week0, d.date) * STEP)
        .attr('y', (d) => d.date.getDay() * STEP)
        .attr('width', CELL)
        .attr('height', CELL)
        .attr('rx', 2)
        .style('fill', (d) => (d.value === null ? 'var(--border)' : color(d.value)))
      cells.append('title').text((d) => `${dayFormat(d.date)}: ${d.value ?? '—'}`)
    })
  }, [data, label, domainMin, domainMax])

  return <svg ref={svgRef} role="img" aria-label={label ? `${label} calendar` : 'calendar heatmap'} />
}
