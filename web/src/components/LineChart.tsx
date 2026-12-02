import { useEffect, useRef } from 'react'
import * as d3 from 'd3'

export interface LineChartPoint {
  /** Epoch milliseconds. */
  t: number
  /** Value. */
  v: number
}

export interface LineChartProps {
  data: LineChartPoint[]
  width?: number
  height?: number
  label?: string
  unit?: string
}

const MARGIN = { top: 20, right: 16, bottom: 28, left: 44 }

/**
 * Reusable time-series line chart. React owns the <svg> element, D3 draws
 * axes and the line into it, and everything redraws when `data` changes.
 */
export function LineChart({ data, width = 720, height = 260, label, unit }: LineChartProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)

  useEffect(() => {
    const svg = d3.select(svgRef.current)
    svg.selectAll('*').remove()
    if (data.length === 0) return

    const innerWidth = width - MARGIN.left - MARGIN.right
    const innerHeight = height - MARGIN.top - MARGIN.bottom

    svg.attr('viewBox', `0 0 ${width} ${height}`).attr('width', '100%').style('height', 'auto')

    const g = svg.append('g').attr('transform', `translate(${MARGIN.left},${MARGIN.top})`)

    const x = d3
      .scaleTime()
      .domain(d3.extent(data, (d) => new Date(d.t)) as [Date, Date])
      .range([0, innerWidth])

    const y = d3
      .scaleLinear()
      .domain(d3.extent(data, (d) => d.v) as [number, number])
      .nice()
      .range([innerHeight, 0])

    g.append('g')
      .attr('transform', `translate(0,${innerHeight})`)
      .call(d3.axisBottom(x).ticks(6).tickSizeOuter(0))

    g.append('g').call(d3.axisLeft(y).ticks(5).tickSizeOuter(0))

    const line = d3
      .line<LineChartPoint>()
      .x((d) => x(new Date(d.t)))
      .y((d) => y(d.v))

    g.append('path')
      .datum(data)
      .attr('fill', 'none')
      .style('stroke', 'var(--accent)')
      .attr('stroke-width', 2)
      .attr('d', line)

    if (label) {
      g.append('text')
        .attr('x', 0)
        .attr('y', -6)
        .style('fill', 'var(--text-h)')
        .attr('font-size', 12)
        .text(unit ? `${label} (${unit})` : label)
    }
  }, [data, width, height, label, unit])

  return <svg ref={svgRef} role="img" aria-label={label ?? 'line chart'} />
}
