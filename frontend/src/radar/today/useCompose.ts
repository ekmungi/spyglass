// useCompose: the "Compose now" action shared by the empty brief and the collecting notice: ask the
// service to write a brief now, track that it is running, and keep the reason when it is refused.
import { useState } from 'react'
import { generateBrief } from '../api/client'
import { errorMessage } from '../api/errors'
import type { BriefDoc } from '../api/types'

/** What the hook gives back: whether a brief is being composed, the last refusal, and the action. */
export interface ComposeAction {
  composing: boolean
  error: string | null
  compose: () => Promise<void>
}

/** Compose a brief now; `onComposed` gets it. A refusal (for example a 409 from the service) becomes `error`. */
export function useCompose(onComposed: (brief: BriefDoc) => void): ComposeAction {
  const [composing, setComposing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const compose = async () => {
    setComposing(true)
    setError(null)
    try {
      const brief = await generateBrief(null)
      if (!brief) throw new Error('Nothing new has been collected yet, so there is nothing to compose.')
      onComposed(brief)
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setComposing(false)
    }
  }
  return { composing, error, compose }
}
