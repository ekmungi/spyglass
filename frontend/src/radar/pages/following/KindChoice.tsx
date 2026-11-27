// KindChoice: the choice of a source's kind (one of five, or none) with the meaning of every kind written
// out beside it, so the explanation is there for a reader who cannot hover and for a screen reader. The
// kind says who is speaking in the source.
import { Select } from '../../ui'
import { KIND_LABELS, KIND_MEANING, SOURCE_KINDS, type SourceKind } from './types'

export interface KindChoiceProps {
  /** The chosen kind, or an empty string for "Not set". */
  value: string
  onChange: (value: string) => void
}

/** The Select of the five kinds and "Not set", and the list that says what each kind means. */
export function KindChoice({ value, onChange }: KindChoiceProps) {
  return (
    <div className="rf-kindchoice">
      <Select label="Kind" value={value} onChange={onChange} options={[{ value: '', label: 'Not set' }, ...SOURCE_KINDS.map((kind) => ({ value: kind, label: KIND_LABELS[kind] }))]} />
      <ul className="rf-kinds" aria-label="What the kinds mean">
        {SOURCE_KINDS.map((kind: SourceKind) => (
          <li key={kind} className={kind === value ? 'rf-kinds__chosen' : undefined}>
            <span className="rf-kinds__name">{KIND_LABELS[kind]}</span> <span className="r-meta">{KIND_MEANING[kind]}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
