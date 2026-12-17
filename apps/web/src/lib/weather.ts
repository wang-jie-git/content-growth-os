/**
 * Weather for shoot planning.
 *
 * The advice is a rule over numbers the provider returned, written down here so it can be
 * argued with. Nothing infers "nice day" from a vibe, and an unavailable forecast stays
 * unavailable — it is never rendered as a week of blanks that reads like good weather.
 */

import { useQuery } from '@tanstack/react-query'
import { request } from './api-client'

export type ForecastDay = {
  date: string
  temp_max_c: number | null
  temp_min_c: number | null
  precip_probability_max: number | null
  weather_code: number | null
}

export type ForecastResult = {
  ok: boolean
  error_kind: string | null
  message: string
  data: { days?: ForecastDay[]; timezone?: string | null } | null
  source_url: string | null
}

/** Codes Open-Meteo uses for rain heavy enough to ruin an outdoor shoot. */
const HEAVY_CODES = new Set([65, 67, 82, 95, 96, 99])

export type ShootAdvice = {
  tone: 'good' | 'caution' | 'bad' | 'unknown'
  label: string
  reason: string
}

export function shootAdvice(day: ForecastDay): ShootAdvice {
  const rain = day.precip_probability_max
  const code = day.weather_code
  if (rain === null && code === null) {
    return { tone: 'unknown', label: '无数据', reason: '这门课没有给出降水概率或天气码' }
  }
  if (code !== null && HEAVY_CODES.has(code)) {
    return { tone: 'bad', label: '不宜外景', reason: `天气码 ${code} 属于大雨/雷暴` }
  }
  if (rain !== null && rain >= 50) {
    return { tone: 'bad', label: '不宜外景', reason: `降水概率 ${rain}%，超过 50% 阈值` }
  }
  if (rain !== null && rain >= 30) {
    return { tone: 'caution', label: '谨慎', reason: `降水概率 ${rain}%，介于 30–50%` }
  }
  return {
    tone: 'good',
    label: '可拍外景',
    reason: rain === null ? '无降水概率数据，但天气码显示无暴雨' : `降水概率 ${rain}%，低于 30%`,
  }
}

export function useWeatherForecast(ws: string, days = 7, enabled = true) {
  return useQuery({
    queryKey: ['weather-forecast', ws, days],
    enabled,
    // A forecast that is minutes old is still a forecast; avoid hammering the provider.
    staleTime: 30 * 60 * 1000,
    retry: false,
    queryFn: () => request<ForecastResult>(`/api/v1/workspaces/${ws}/connectors/weather/forecast?days=${days}`),
  })
}
