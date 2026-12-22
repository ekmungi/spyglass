// Tests for the look that the apps on this computer share: a choice goes to the service, a choice made
// elsewhere arrives when the window comes to the front, and neither a slow nor a failed answer undoes a click.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import { getAppearance, initAppearance, setAppearance } from './appearanceStore'
import { chooseTheme, followSharedTheme, readSharedTheme } from './sharedTheme'

const answer = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/** What the service holds, and what was sent to it. */
let shared: string | null
let sent: unknown[]
let refuses: boolean

beforeEach(() => {
  window.localStorage.clear()
  initAppearance()
  shared = null
  sent = []
  refuses = false
  setFetchForTesting(async (_url, init) => {
    if (init?.method !== 'PUT') return answer({ mode: shared })
    sent.push(JSON.parse(String(init.body)))
    if (refuses) return answer({ detail: 'locked' }, 500)
    shared = (JSON.parse(String(init.body)) as { mode: string }).mode
    return answer({ mode: shared })
  })
})

afterEach(async () => {
  // A saved choice ends the "counts here alone" state, so no test starts in it.
  refuses = false
  await chooseTheme('auto')
  setFetchForTesting(null)
})

describe('the shared look', () => {
  it('shows a choice at once and sends it to the other apps', async () => {
    const saving = chooseTheme('split')
    expect(getAppearance().theme).toBe('split')
    await saving
    expect(sent).toEqual([{ mode: 'split' }])
  })

  it('takes over what another app chose, and keeps its own when nobody chose', async () => {
    setAppearance({ theme: 'dark' })
    await readSharedTheme()
    expect(getAppearance().theme).toBe('dark')
    shared = 'split'
    await readSharedTheme()
    expect(getAppearance().theme).toBe('split')
  })

  it('ignores a word it does not know and a service that does not answer', async () => {
    setAppearance({ theme: 'dark' })
    shared = 'purple'
    await readSharedTheme()
    setFetchForTesting(() => Promise.reject(new Error('offline')))
    await readSharedTheme()
    expect(getAppearance().theme).toBe('dark')
  })

  it('drops an answer that was asked for before the last click', async () => {
    let release = () => {}
    setFetchForTesting((_url, init) => init?.method === 'PUT'
      ? Promise.resolve(answer({ mode: 'dark' }))
      : new Promise((resolve) => { release = () => resolve(answer({ mode: 'light' })) }))
    const reading = readSharedTheme()
    await chooseTheme('dark')
    release()
    await reading
    expect(getAppearance().theme).toBe('dark')
  })

  it('keeps a choice that could not be shared until a later one is', async () => {
    shared = 'light'
    refuses = true
    await chooseTheme('dark')
    await readSharedTheme()
    expect(getAppearance().theme).toBe('dark')
    refuses = false
    await chooseTheme('split')
    shared = 'light'
    await readSharedTheme()
    expect(getAppearance().theme).toBe('light')
  })

  it('asks at the start and whenever the window comes to the front, until it is stopped', async () => {
    shared = 'dark'
    const stop = followSharedTheme()
    await vi.waitFor(() => expect(getAppearance().theme).toBe('dark'))
    shared = 'split'
    window.dispatchEvent(new Event('focus'))
    await vi.waitFor(() => expect(getAppearance().theme).toBe('split'))
    stop()
    shared = 'light'
    window.dispatchEvent(new Event('focus'))
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(getAppearance().theme).toBe('split')
  })
})
