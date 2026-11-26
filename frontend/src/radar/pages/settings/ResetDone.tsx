// ResetDone: what the Danger zone shows after a reset: what was removed, what was kept, the backup's file
// name, anything that could not be removed, and a button to Today.
import { navigate } from '../../router'
import { Button } from '../../ui'
import type { ResetKind } from './dangerText'
import type { ResetResult } from './resetApi'

/** The result view of one finished reset. */
export function ResetDone({ kind, result }: { kind: ResetKind; result: ResetResult }) {
  return (
    <div className="rst-danger-done" role="status" aria-label={`${kind.heading} is done`}>
      <p className="rst-danger-done__title">{kind.heading} is done.</p>
      <p className="rst-danger-done__text">
        A backup of the database was made first: <code className="rst-danger-done__file">{result.backup}</code>. It is in the backups folder of
        your data folder, and Spyglass never deletes it.
      </p>
      <div className="rst-danger__columns">
        <div className="rst-danger__lines">
          <p className="rst-danger__label">Removed</p>
          <ul className="rst-danger__list">
            {result.removed.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
        <div className="rst-danger__lines">
          <p className="rst-danger__label">Kept</p>
          <ul className="rst-danger__list">
            {result.kept.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      </div>
      {result.problems.length > 0 && (
        <ul className="rst-danger__list rst-danger__problems">
          {result.problems.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      <p className="rst-actions">
        <Button variant="primary" onClick={() => navigate({ name: 'today' })}>
          Go to Today
        </Button>
      </p>
    </div>
  )
}
