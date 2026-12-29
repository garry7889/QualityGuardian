import type { LocationQuery, LocationQueryValue } from 'vue-router'

const STORAGE_KEY = 'qg.r1.lastListQuery'

function queryValue(value: LocationQueryValue | LocationQueryValue[] | undefined): string {
  if (Array.isArray(value)) return value[0] ?? ''
  return value ?? ''
}

function storage(): Storage | null {
  try {
    return window.sessionStorage
  } catch {
    return null
  }
}

export function rememberListQuery(query: LocationQuery): void {
  const clean: Record<string, string> = {}
  for (const [key, value] of Object.entries(query)) {
    const text = queryValue(value)
    if (text) clean[key] = text
  }
  storage()?.setItem(STORAGE_KEY, JSON.stringify(clean))
}

export function readListQuery(): LocationQuery | null {
  try {
    const raw = storage()?.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null
    const result: LocationQuery = {}
    for (const [key, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (typeof value === 'string') result[key] = value
    }
    return Object.keys(result).length ? result : null
  } catch {
    return null
  }
}

export function buildListBackLocation(batchId: string): { path: string; query: LocationQuery } {
  const saved = readListQuery()
  if (saved?.batch && saved.batch === batchId) return { path: '/', query: saved }
  return { path: '/', query: { batch: batchId } }
}

export const LIST_STATE_STORAGE_KEY = STORAGE_KEY
