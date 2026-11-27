// AreaChoice: "What is it for?" as chips the reader ticks: one chip per area, and a chip for "General",
// which serves every area. Ticking General clears the areas and ticking an area clears General. With
// nothing ticked the source is not yet assigned.
import { useId } from 'react'
import { Chip } from '../../ui'
import type { AreaChoiceValue } from './choiceValue'

export interface AreaChoiceProps {
  areas: ReadonlyArray<{ key: string; label: string }>
  value: AreaChoiceValue
  onChange: (value: AreaChoiceValue) => void
}

/** The chips of the areas and of General, in a labelled group. */
export function AreaChoice({ areas, value, onChange }: AreaChoiceProps) {
  const labelId = useId()
  const toggle = (key: string) =>
    onChange({ general: false, areas: value.areas.includes(key) ? value.areas.filter((entry) => entry !== key) : [...value.areas, key] })
  return (
    <div className="r-field">
      <span id={labelId} className="rf-label">
        What is it for?
      </span>
      <div className="rf-chips" role="group" aria-labelledby={labelId}>
        {areas.map((area) => (
          <Chip key={area.key} selected={value.areas.includes(area.key)} onClick={() => toggle(area.key)}>
            {area.label}
          </Chip>
        ))}
        <Chip selected={value.general} onClick={() => onChange({ areas: [], general: !value.general })}>
          General (every area)
        </Chip>
      </div>
      <span className="r-meta">
        {areas.length === 0 ? 'There is no area yet, so it can only be general for now.' : 'Tick the areas it serves. With none ticked, it stays not yet assigned.'}
      </span>
    </div>
  )
}
