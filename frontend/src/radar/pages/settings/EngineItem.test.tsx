// Tests for the line on each AI engine that says whether it can also do the daily judging.
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { EngineRow } from './api'
import { EngineItem } from './EngineItem'

const base: EngineRow = {
  id: 'claude',
  label: 'Claude (subscription)',
  kind: 'cli',
  available: true,
  reason: null,
  models: [],
  default_model: null,
  enabled: true,
  needs_key: false,
}

afterEach(cleanup)

const show = (engine: EngineRow) => render(<ul><EngineItem engine={engine} onChange={() => {}} onRemoved={() => {}} /></ul>)

describe('EngineItem judging line', () => {
  it('says the engine can also do the daily judging', () => {
    show({ ...base, can_judge: true })
    expect(screen.getByText('Can also do the daily judging.')).toBeInTheDocument()
  })

  it('says the engine cannot, and that it serves the assistant only', () => {
    show({ ...base, can_judge: false })
    expect(screen.getByText('Cannot do the daily judging. It serves the assistant only.')).toBeInTheDocument()
  })

  it('reads a missing value as false', () => {
    show(base)
    expect(screen.getByText('Cannot do the daily judging. It serves the assistant only.')).toBeInTheDocument()
  })
})
