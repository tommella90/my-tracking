import { describe, expect, it } from 'vitest'
import { ENERGY_MIDPOINT, energyColor } from './color'

/** Channel values of a "#rrggbb" string. */
function rgb(hex: string): [number, number, number] {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number]
}

describe('energyColor', () => {
  it('runs red -> cream at 6 -> green over 0-10', () => {
    const color = energyColor(0, 10)
    const [lowR, lowG] = rgb(color(0))
    const [midR, midG, midB] = rgb(color(ENERGY_MIDPOINT))
    const [highR, highG] = rgb(color(10))

    expect(lowR).toBeGreaterThan(lowG) // red at the depleted end
    expect(highG).toBeGreaterThan(highR) // green at the good end
    // Cream: warm and bright, every channel high but not pure white.
    expect(Math.min(midR, midG, midB)).toBeGreaterThan(220)
    expect(midR).toBeGreaterThan(midB)
  })

  it('returns hex so the renderers can use it in a style attribute', () => {
    const color = energyColor(0, 10)
    for (const value of [0, 2.5, 6, 8.5, 10]) {
      expect(color(value)).toMatch(/^#[0-9a-f]{6}$/)
    }
  })

  it('pins the ramp at the midpoint and the two soft anchors', () => {
    const color = energyColor(0, 10)
    expect(color(4)).toBe('#d6604d')
    expect(color(6)).toBe('#f7f1e3')
    expect(color(8)).toBe('#7cb342')
  })

  it('clamps values outside the domain', () => {
    const color = energyColor(0, 10)
    expect(color(-3)).toBe(color(0))
    expect(color(15)).toBe(color(10))
  })
})
