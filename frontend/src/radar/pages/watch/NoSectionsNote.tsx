// NoSectionsNote: the one sentence a Watch form shows when the profile stores no section to choose from.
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
