// AiSettingsLink: the "Open AI engines" link shown beside a refusal that says no AI engine is
// set up. Shared by the Discover pane and the watch review panel.
import { buildHash, navigate, type Route } from '../../router'

/** Where the link goes: the AI engines tab of Settings. */
const AI_SETTINGS: Route = { name: 'settings', section: 'engines' }

/** The link; `onLeave` closes the dialog it sits in before Settings opens, so it does not stay over that page. */
export function AiSettingsLink({ onLeave }: { onLeave?: () => void }) {
  return (
    <a
      href={buildHash(AI_SETTINGS)}
      onClick={(event) => {
        event.preventDefault()
        onLeave?.()
        navigate(AI_SETTINGS)
      }}
    >
      Open AI engines
    </a>
  )
}
