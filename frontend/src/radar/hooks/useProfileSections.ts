// useProfileSections: the sections stored in the reader's profile, for every form that offers a
// section to choose. The interface keeps no built-in list; with no profile there are no sections.
import { getProfile } from '../api/client'
import type { ProfileSection } from '../api/types'
import { useResource } from './useResource'

/** The stored sections (an empty list until the profile has loaded, or when it has none). */
export function useProfileSections(): ProfileSection[] {
  const profile = useResource('profile', getProfile)
  return profile.data?.profile.sections ?? []
}
