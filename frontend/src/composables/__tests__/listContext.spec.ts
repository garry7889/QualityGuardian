import { afterEach, describe, expect, it } from 'vitest'
import { buildListBackLocation, rememberListQuery } from '@/composables/listContext'

describe('list context preservation', () => {
  afterEach(() => window.sessionStorage.clear())

  it('returns the saved batch and filters from a detail page', () => {
    rememberListQuery({
      batch: 'R1-Q1-001',
      scenario: 'multi_hop',
      status: 'answered',
      q: 'QG-1',
    })

    expect(buildListBackLocation('R1-Q1-001')).toEqual({
      path: '/',
      query: {
        batch: 'R1-Q1-001',
        scenario: 'multi_hop',
        status: 'answered',
        q: 'QG-1',
      },
    })
  })

  it('falls back to the detail batch when no matching list state exists', () => {
    rememberListQuery({ batch: 'R1-Q1-001', scenario: 'multi_hop' })

    expect(buildListBackLocation('R1-ZERO-001')).toEqual({
      path: '/',
      query: { batch: 'R1-ZERO-001' },
    })
  })
})
