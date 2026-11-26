// useProfileSections: the sections stored in the reader's profile, for every form that offers a
// section to choose. The interface keeps no built-in list; with no profile there are no sections.
import { getProfile } from '../api/client'
import { errorMessage } from '../api/errors'
import type { ProfileSection } from '../api/types'
import { useResource } from './useResource'

/** Whether the profile is still loading, could not be read, or has been read (its sections may be none). */
export type SectionsStatus = 'loading' | 'failed' | 'ready'

export interface ProfileSectionChoices {
  sections: ProfileSection[]
  status: SectionsStatus
  /** The sentence to show when `status` is "failed", otherwise null. */
  error: string | null
}

/** The stored sections with the state of the load, for a form that must tell "none stored" from "not read". */
export function useProfileSectionChoices(): ProfileSectionChoices {
  const profile = useResource('profile', getProfile)
  if (profile.data) return { sections: profile.data.profile.sections, status: 'ready', error: null }
  if (profile.error) return { sections: [], status: 'failed', error: errorMessage(profile.error) }
  return { sections: [], status: 'loading', error: null }
}

/** The stored sections (an empty list until the profile has loaded, or when it has none). */
export function useProfileSections(): ProfileSection[] {
  return useProfileSectionChoices().sections
}
