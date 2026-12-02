import * as d3 from 'd3'

/** The subjective tracking scale: 0 (depleted) to 10. */
export const ENERGY_DOMAIN: [number, number] = [0, 10]

/** Neutral point of the energy scale; 6 is an ordinary day, not a good one. */
export const ENERGY_MIDPOINT = 6

const LOW = '#a50026' // 0, depleted
const LOW_SOFT = '#d6604d' // midpoint - 2, clearly low but not rock bottom
const MIDDLE = '#f7f1e3' // midpoint, cream: nothing to report
const HIGH_SOFT = '#7cb342' // midpoint + 2, clearly good
const HIGH = '#006d2c' // 10, good

/**
 * Diverging energy palette: deep red at `min`, cream at `mid` (6 by default),
 * deep green at `max`. The extra stops two points either side of the midpoint
 * keep the halves saturated; a plain red-cream-green interpolation washes out
 * into greys by the time it reaches the middle. Returns hex strings so callers
 * can drop the value straight into an SVG style attribute.
 */
export function energyColor(min: number, max: number, mid = ENERGY_MIDPOINT) {
  const stops: [number, string][] = [[min, LOW]]
  if (mid > min && mid < max) {
    if (mid - 2 > min) stops.push([mid - 2, LOW_SOFT])
    stops.push([mid, MIDDLE])
    if (mid + 2 < max) stops.push([mid + 2, HIGH_SOFT])
  }
  stops.push([max, HIGH])

  const scale = d3
    .scaleLinear<string>()
    .domain(stops.map(([value]) => value))
    .range(stops.map(([, color]) => color))
    .interpolate(d3.interpolateRgb)
    .clamp(true)
  return (value: number) => d3.color(scale(value))?.formatHex() ?? LOW
}
