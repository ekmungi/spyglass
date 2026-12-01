// Vitest global setup: registers jest-dom matchers for all test files and sets how long findBy and waitFor wait.
import '@testing-library/jest-dom/vitest'
import { configure } from '@testing-library/react'
import { afterEach } from 'vitest'
import { resetSectionState } from '../radar/ui/sectionStore'

// findBy and waitFor give up after 1 s unless a call says otherwise. When the whole suite runs on a busy
// machine, a page's first render from its data takes up to about 1.1 s (measured on the Feed pages), so a
// correct test failed by chance. A wait still returns as soon as its condition holds, and every test keeps
// its own 5 s limit, so a longer default slows no passing test.
configure({ asyncUtilTimeout: 3000 })

// Which section rows are open is remembered in local storage; no test may see another test's choices.
afterEach(() => resetSectionState())

// jsdom lacks ResizeObserver, which the list virtualizer (virtua) requires. A no-op
// stub lets virtua run in tests; with zero measured heights it estimates sizes and
// renders the (small) test datasets in full, so row assertions still hold.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = globalThis.ResizeObserver ?? (ResizeObserverStub as unknown as typeof ResizeObserver)
