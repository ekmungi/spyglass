// Test helper for the pages whose sections are rows that open: set rows open before a page is drawn, so a
// test about what is inside a row that starts closed need not click it first.
import { writeSectionOpen } from '../radar/ui/sectionStore'

/** Open the section rows with these ids for the current test (the setup file forgets them afterwards). */
export function openSections(...ids: string[]): void {
  ids.forEach((id) => writeSectionOpen(id, true))
}
