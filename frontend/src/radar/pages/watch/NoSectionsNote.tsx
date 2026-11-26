// SectionChoiceNote: what a Watch form shows in place of the section choice when there is no choice
// to make: nothing while the profile loads, the load error when it could not be read, and the one
// sentence about the Profile page when it was read and holds no section.
import type { SectionsStatus } from '../../hooks/useProfileSections'
import { buildHash, navigate, type Route } from '../../router'

const PROFILE: Route = { name: 'profile' }

/** Says a section is added on the Profile page, with a link to it; `onLeave` closes a dialog first. */
export function NoSectionsNote({ onLeave }: { onLeave?: () => void }) {
  return (
    <p className="r-meta">
      A section is added on the Profile page. Add one there, then choose it here.{' '}
      <a
        href={buildHash(PROFILE)}
        onClick={(event) => {
          event.preventDefault()
          onLeave?.()
          navigate(PROFILE)
        }}
      >
        Open the Profile page
      </a>
    </p>
  )
}

/** The note for a profile that is loading (nothing), failed to load (the error) or has no section (the sentence). */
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
