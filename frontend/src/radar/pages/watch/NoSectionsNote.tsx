// SectionChoiceNote: what a Watch form shows in place of the area choice when there is no choice
// to make: nothing while the profile loads, the load error when it could not be read, and the one
// sentence about the Following page when it was read and holds no area.
import type { SectionsStatus } from '../../hooks/useProfileSections'
import { buildHash, navigate, type Route } from '../../router'

const FOLLOWING: Route = { name: 'following' }

/** Says an area is added on the Following page, with a link to it; `onLeave` closes a dialog first. */
export function NoSectionsNote({ onLeave }: { onLeave?: () => void }) {
  return (
    <p className="r-meta">
      An area is added on the Following page. Add one there, then choose it here.{' '}
      <a
        href={buildHash(FOLLOWING)}
        onClick={(event) => {
          event.preventDefault()
          onLeave?.()
          navigate(FOLLOWING)
        }}
      >
        Open the Following page
      </a>
    </p>
  )
}

/** The note for a profile that is loading (nothing), failed to load (the error) or has no area (the sentence). */
export function SectionChoiceNote({ status, error, onLeave }: { status: SectionsStatus; error: string | null; onLeave?: () => void }) {
  if (status === 'loading') return null
  if (status === 'failed') {
    return (
      <p className="r-error-text" role="alert">
        {error}
      </p>
    )
  }
  return <NoSectionsNote onLeave={onLeave} />
}
