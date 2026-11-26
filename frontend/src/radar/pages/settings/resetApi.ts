// The Danger zone's door to the service: POST /api/radar/reset. The confirm word is the scope itself and is
// added here, so only code that has been through the second click ever builds a request.
import { request } from '../../api/client'
import { ApiError, errorMessage } from '../../api/errors'
import type { ResetScope } from './dangerText'

/** What the service answers after a reset. */
export interface ResetResult {
  done: true
  scope: ResetScope
  /** The file name of the backup made first, in the backups folder of the data folder. */
  backup: string
  kept: string[]
  removed: string[]
  /** Sentences about things that could not be removed (a file another program holds open). */
  problems: string[]
}

/** Reset: "data" keeps the AI part and the settings, "everything" keeps nothing. Call it only after the reader's second click. */
export const resetSpyglass = (scope: ResetScope): Promise<ResetResult> => request<ResetResult>('POST', '/reset', { scope, confirm: scope })

/** The statuses whose `detail` is a sentence the service wrote about the reset (refused, or failed with nothing deleted). */
const OWN_SENTENCE = new Set([409, 422, 500])

/** The sentence to show for a reset that did not happen: the service's own where it wrote one, else the usual message. */
export function refusalSentence(error: unknown): string {
  if (error instanceof ApiError && error.detail && OWN_SENTENCE.has(error.status)) return error.detail
  return errorMessage(error)
}
