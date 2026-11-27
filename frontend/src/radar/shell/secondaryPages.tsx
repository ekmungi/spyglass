// Secondary pages (Find papers, Following, Profile, Settings) are built in their own files,
// each a default-export component with no props. They are collected with an eager glob so a page
// that does not exist yet shows a placeholder instead of breaking the build.
import type { ComponentType } from 'react'
import { EmptyState } from '../ui'
import { PageTitle } from '../assistant/PageAssistantButton'

type PageModule = { default: ComponentType }

const modules = import.meta.glob<PageModule>(
  ['../pages/PapersPage.tsx', '../pages/FollowingPage.tsx', '../pages/ProfilePage.tsx', '../pages/SettingsPage.tsx'],
  { eager: true },
)

export type SecondaryName = 'papers' | 'following' | 'profile' | 'settings'

const FILES: Record<SecondaryName, { file: string; title: string }> = {
  papers: { file: '../pages/PapersPage.tsx', title: 'Find papers' },
  following: { file: '../pages/FollowingPage.tsx', title: 'Following' },
  profile: { file: '../pages/ProfilePage.tsx', title: 'Profile' },
  settings: { file: '../pages/SettingsPage.tsx', title: 'Settings' },
}

/** Render the secondary page for a route name, or a "being built" placeholder if its file is missing. */
export function SecondaryPage({ name }: { name: SecondaryName }) {
  const entry = FILES[name]
  const Page = modules[entry.file]?.default
  if (Page) return <Page />
  return (
    <div className="r-page">
      <PageTitle page={name === 'following' ? 'sources' : name}>{entry.title}</PageTitle>
      <EmptyState title="This page is being built" body="It will appear here in the next version of Spyglass." />
    </div>
  )
}
