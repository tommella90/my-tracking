import { useEffect, useRef } from 'react'
import * as d3 from 'd3'
import { formatValue } from '../lib/format'

export interface LinePoint {
  x: number
  y: number
}

export interface LineSeries {
  label: string
  color?: string
  points: LinePoint[]
}

export interface MultiLineChartProps {
  series: LineSeries[]
  width?: number
  height?: number
  xLabel?: string
  yLabel?: string
  xTicks?: number[]
  xTickFormat?: (x: number) => string
  yDomain?: [number, number]
}

const MARGIN = { top: 16, right: 16, bottom: 30, left: 44 }
const PALETTE = d3.schemeCategory10

/**
 * Line chart with one path per series over a numeric x axis. React owns the
 * <svg>, D3 draws axes and lines; the legend is plain HTML below the chart.
 */
export function MultiLineChart({
  series,
  width = 720,
  height = 300,
  xLabel,
  yLabel,
  xTicks,
  xTickFormat,
  yDomain,
}: MultiLineChartProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)

  useEffect(() => {
    const svg = d3.select(svgRef.current)
    svg.selectAll('*').remove()
    const all = series.flatMap((s) => s.points)
    if (all.length === 0) return

    const innerWidth = width - MARGIN.left - MARGIN.right
    const innerHeight = height - MARGIN.top - MARGIN.bottom

    svg.attr('viewBox', `0 0 ${width} ${height}`).attr('width', '100%').style('height', 'auto')
    const g = svg.append('g').attr('transform', `translate(${MARGIN.left},${MARGIN.top})`)

    const x = d3
      .scaleLinear()
      .domain(d3.extent(all, (p) => p.x) as [number, number])
      .nice()
      .range([0, innerWidth])
    const y = d3
      .scaleLinear()
      .domain(yDomain ?? (d3.extent(all, (p) => p.y) as [number, number]))
      .nice()
      .range([innerHeight, 0])

    g.append('g')
      .attr('transform', `translate(0,${innerHeight})`)
      .call(
        d3
          .axisBottom(x)
          .ticks(xTicks ?? 8)
          .tickFormat((v) => (xTickFormat ? xTickFormat(Number(v)) : String(v)))
          .tickSizeOuter(0),
      )
    g.append('g')
      .call(d3.axisLeft(y).ticks(5).tickFormat((v) => formatValue(Number(v))).tickSizeOuter(0))

    if (xLabel) {
      g.append('text')
        .attr('x', innerWidth / 2)
        .attr('y', innerHeight + MARGIN.bottom - 6)
        .attr('text-anchor', 'middle')
        .attr('font-size', 11)
        .style('fill', 'var(--text)')
        .text(xLabel)
    }
    if (yLabel) {
      g.append('text')
        .attr('transform', 'rotate(-90)')
        .attr('x', -innerHeight / 2)
        .attr('y', -MARGIN.left + 12)
        .attr('text-anchor', 'middle')
        .attr('font-size', 11)
        .style('fill', 'var(--text)')
        .text(yLabel)
    }

    const line = d3
      .line<LinePoint>()
      .x((p) => x(p.x))
      .y((p) => y(p.y))

    series.forEach((s, i) => {
      g.append('path')
        .datum(s.points)
        .attr('class', 'series-line')
        .attr('fill', 'none')
        .style('stroke', s.color ?? PALETTE[i % PALETTE.length])
        .attr('stroke-width', 1.8)
        .attr('d', line)
    })
  }, [series, width, height, xLabel, yLabel, xTicks, xTickFormat, yDomain])

  return (
    <div className="multi-line">
      <svg ref={svgRef} role="img" aria-label={yLabel ?? 'line chart'} />
      <div className="legend">
        {series.map((s, i) => (
          <span key={s.label} className="legend-item">
            <span
              className="legend-swatch"
              style={{ background: s.color ?? PALETTE[i % PALETTE.length] }}
            />
            {s.label}
          </span>
        ))}
      </div>
    </div>
  )
}
