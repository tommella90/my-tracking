/** Types and fetchers for the health dashboard API (api/main.py). */

export interface VariableRef {
  key: string;
  label: string;
}

export interface DailyVariable extends VariableRef {
  kind: 'line' | 'bar';
}

export interface ContinuousSignalRef extends VariableRef {
  unit: string;
  available: boolean;
}

export interface Meta {
  data_start: string;
  data_end: string;
  default_start: string;
  default_end: string;
  daily_variables: DailyVariable[];
  device_metrics: VariableRef[];
  continuous_signals: ContinuousSignalRef[];
  hrv_bins: string[];
  hrv_default_bin: string;
  hrv_available: boolean;
  generated_at: string;
}

export interface DailyData {
  /** ISO calendar dates, one per index. */
  dates: string[];
  /** Variable key -> value per date (null where not tracked). */
  series: Record<string, (number | null)[]>;
  /** 1 on days marked exertion = 1. */
  exertion: number[];
}

export interface ContinuousPoint {
  /** Epoch milliseconds. */
  t: number;
  /** Bucket mean. */
  v: number;
  /** Bucket min/max, present when the series was downsampled. */
  lo?: number;
  hi?: number;
}

export interface ContinuousSignal {
  key: string;
  label: string;
  unit: string;
  samples: number;
  points: ContinuousPoint[];
}

export interface ContinuousData {
  signals: ContinuousSignal[];
}

export interface HrvPoint {
  t: number;
  v: number;
  asleep: boolean;
}

export interface HrvData {
  bin: string;
  bins: string[];
  points: HrvPoint[];
  moving_average: { awake: TimeValue[]; asleep: TimeValue[] };
  sleep_windows: { start: number; end: number }[];
}

export interface TimeValue {
  t: number;
  v: number;
}

export interface CorrelationPair {
  a: string;
  b: string;
  r: number;
}

export interface CorrelationData {
  labels: string[];
  matrix: (number | null)[][];
  top_pairs: CorrelationPair[];
  days?: number;
}

export interface DateRange {
  start: string;
  end: string;
}

type QueryValue = string | number | boolean | undefined;

async function fetchJson<T>(
  path: string,
  params: Record<string, QueryValue> = {},
  signal?: AbortSignal,
): Promise<T> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(key, String(value));
  }
  const url = query.size > 0 ? `${path}?${query}` : path;
  const response = await fetch(url, { signal });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`${path} failed (${response.status}): ${detail.slice(0, 200)}`);
  }
  return (await response.json()) as T;
}

function rangeParams(range: DateRange): Record<string, QueryValue> {
  return { start: range.start, end: range.end };
}

export const api = {
  meta: (signal?: AbortSignal) => fetchJson<Meta>('/api/meta', {}, signal),
  daily: (range: DateRange, signal?: AbortSignal) =>
    fetchJson<DailyData>('/api/daily', rangeParams(range), signal),
  continuous: (range: DateRange, signals: string[], maxPoints: number, signal?: AbortSignal) =>
    fetchJson<ContinuousData>('/api/continuous', {
      ...rangeParams(range),
      signals: signals.join(','),
      max_points: maxPoints,
    }, signal),
  hrv: (range: DateRange, bin: string, signal?: AbortSignal) =>
    fetchJson<HrvData>('/api/hrv', { ...rangeParams(range), bin }, signal),
  correlations: (range: DateRange, signal?: AbortSignal) =>
    fetchJson<CorrelationData>('/api/correlations', rangeParams(range), signal),
};
