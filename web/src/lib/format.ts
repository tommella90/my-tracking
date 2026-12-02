/** Date and value formatting shared by the charts. */

import * as d3 from 'd3';

const tickFormat = d3.timeFormat('%b %d');
const tooltipFormat = d3.timeFormat('%a %b %d, %H:%M');
const dayTooltipFormat = d3.timeFormat('%a %b %d, %Y');

/**
 * Parse an ISO calendar date ("2026-08-22") as local midnight.
 * `new Date("2026-08-22")` would parse as UTC and shift the day in most
 * timezones, which would mislabel every daily point.
 */
export function parseDay(iso: string): Date {
  const [year, month, day] = iso.split('-').map(Number);
  return new Date(year, month - 1, day);
}

/** ISO calendar date for an <input type="date">, in local time. */
export function isoDay(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

export function addDays(date: Date, days: number): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
}

export function formatTick(date: Date): string {
  return tickFormat(date);
}

export function formatTimestamp(ms: number, withTime = true): string {
  return withTime ? tooltipFormat(new Date(ms)) : dayTooltipFormat(new Date(ms));
}

/** Compact number for axis labels and tooltips. */
export function formatValue(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  const abs = Math.abs(value);
  if (abs >= 1000) return d3.format(',.0f')(value);
  if (abs >= 100) return d3.format('.0f')(value);
  if (Number.isInteger(value)) return String(value);
  return d3.format(`.${digits}f`)(value);
}
