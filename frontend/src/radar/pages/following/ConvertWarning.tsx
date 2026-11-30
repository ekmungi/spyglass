// ConvertWarning: the sentence under a built-in's address once the reader changed it, before anything is saved.
// It names the source and how many stories it has brought over all time, counted once when it is shown.
import { useEffect, useState } from 'react'
import { storiesTotal } from './api'
import type { FollowingSource } from './types'
import { convertSentence } from './words'

/** The warning of a built-in whose address the reader changed. */
export function ConvertWarning({ source }: { source: FollowingSource }) {
  const [count, setCount] = useState<number | null>(null)
  useEffect(() => {
    let live = true
    // Without the count (an older service, a failed read) the sentence still says what is lost.
    storiesTotal(source.id).then(
      (total) => live && setCount(total),
      () => live && setCount(null),
    )
    return () => {
      live = false
    }
  }, [source.id])
  return (
    <p className="rs-problem rf-editor__warning" role="note">
      {convertSentence(source.name, count)}
    </p>
  )
}
