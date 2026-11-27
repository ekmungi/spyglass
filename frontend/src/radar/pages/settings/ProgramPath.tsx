// ProgramPath: the box with the path to a subscription engine's program, and its one button. The box
// shows in grey the program Spyglass found by itself, or in ordinary text the path the reader gave.
// The button reads Browse and opens the window to choose the file; while the reader types, it reads
// Save and stores what was typed. An emptied box, saved, returns to the automatic search.
import { useId, useState, type FormEvent } from 'react'
import { Button } from '../../ui'
import { configureEngine, pickProgram, type EngineRow } from './api'
import type { SaveState } from './useSaveState'

export interface ProgramPathProps {
  engine: EngineRow
  /** The card's save state: its note shows the outcome of the last change. */
  save: SaveState
  /** The engine as the service now describes it. */
  onChange: (engine: EngineRow) => void
}

/** The path box and its Browse or Save button; nothing for an engine that takes no path. */
export function ProgramPath({ engine, save, onChange }: ProgramPathProps) {
  const boxId = useId()
  const program = engine.program ?? null
  // The path the reader gave is shown even when its file is gone, so they can see it and empty it.
  const stored = program?.stored ?? program?.path ?? ''
  const [text, setText] = useState(stored)
  if (!program) return null
  const typed = text.trim()
  const changed = typed !== stored
  const busy = save.status === 'saving'

  /** Store a path, show it as the service now has it, and say what happened. */
  const store = async (path: string, done: string) => {
    const updated = await configureEngine(engine.id, { program_path: path })
    onChange(updated)
    setText(updated.program?.stored ?? updated.program?.path ?? '')
    return done
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (changed) {
      void save.run(() => store(typed, typed ? 'Path saved.' : 'Spyglass looks for the program by itself again.'))
      return
    }
    void save.run(async () => {
      const { path } = await pickProgram(engine.id)
      // The reader closed the window: nothing changes.
      return path ? store(path, 'Path saved.') : 'Nothing was chosen.'
    })
  }

  return (
    <form className="rst-inline-field" onSubmit={submit} noValidate>
      <label htmlFor={boxId} className="r-sr-only">
        Path to {program.file}
      </label>
      <input
        id={boxId}
        className={!program.given && !changed ? 'r-input rst-path rst-path--auto' : 'r-input rst-path'}
        value={text}
        // A long path is cut at the end of the box; the tip shows all of it.
        title={text || undefined}
        placeholder={`Path to ${program.file}`}
        spellCheck={false}
        autoComplete="off"
        // While a change is on its way (the window to choose a file may be open) the box waits:
        // typing then would be overwritten by the answer, and would hide that a save is running.
        readOnly={busy}
        onChange={(event) => {
          if (busy) return
          setText(event.target.value)
          save.reset()
        }}
      />
      <Button type="submit" size="sm" disabled={busy} aria-label={changed ? `Save the path to ${program.file}` : `Browse for ${program.file}`}>
        {changed ? 'Save' : 'Browse'}
      </Button>
    </form>
  )
}
