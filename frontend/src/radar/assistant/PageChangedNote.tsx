// PageChangedNote: the quiet line a page shows when its assistant changed it while the reader had
// unsaved edits. The edits are kept; the line says so.

/** The line, or nothing when the page did not change under the reader's edits. */
export function PageChangedNote({ show, text = 'The assistant changed this page. Your unsaved edits are kept.' }: { show: boolean; text?: string }) {
  if (!show) return null
  return (
    <p className="r-meta r-pagechanged" role="status">
      {text}
    </p>
  )
}
