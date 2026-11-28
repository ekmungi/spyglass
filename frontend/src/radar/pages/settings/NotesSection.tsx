// NotesSection: the one folder Spyglass writes saved notes into. "Save note" on a story writes one new
// note file there; Spyglass never changes or deletes a file of the reader's. The one button reads Browse
// and opens the window to choose a folder; after typing it reads Save, and with the box emptied it reads
// "Forget folder".
import { useId, useState, type FormEvent } from 'react'
import { pickFolder, putNotesFolder } from '../../api/client'
import { errorMessage } from '../../api/errors'
import { setNotesFolder, useNotesFolder } from '../../state/notesFolder'
import { Button, SectionRow } from '../../ui'

/** An invented note, to show what a saved note looks like. */
const EXAMPLE = `---
title: "Soil sensors cut garden water use by a third"
source: "https://example.org/soil-sensors"
saved: 2026-11-28
project: "[[Garden redesign]]"
---

# Soil sensors cut garden water use by a third

Related project: [[Garden redesign]].

## Summary

A two-year trial in 40 home gardens found that watering by a soil
sensor used 34% less water than watering by a timer.

## Your note

Compare with the timer in the plan for the vegetable beds.

[Read the story](https://example.org/soil-sensors)`

/** The "Saved notes" part of the Settings page; it saves on its own. */
export function NotesSection() {
  const boxId = useId()
  const state = useNotesFolder()
  const stored = state?.folder ?? ''
  const [text, setText] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<{ ok: boolean; message: string } | null>(null)
  const shown = text ?? stored
  const typed = shown.trim()
  const changed = typed !== stored

  /** Store a folder and say what happened; a failure keeps what was typed. */
  const store = async (folder: string) => {
    setBusy(true)
    setNote(null)
    try {
      setNotesFolder(await putNotesFolder(folder))
      setText(null)
      setNote({ ok: true, message: folder ? 'Folder saved.' : 'Folder forgotten. Save note is switched off.' })
    } catch (cause) {
      setNote({ ok: false, message: errorMessage(cause) })
    } finally {
      setBusy(false)
    }
  }

  const browse = async () => {
    setBusy(true)
    setNote(null)
    try {
      const { path } = await pickFolder('notes')
      // The reader closed the window: nothing changes.
      if (path) await store(path)
    } catch (cause) {
      setNote({ ok: false, message: errorMessage(cause) })
    } finally {
      setBusy(false)
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (busy) return
    void (changed ? store(typed) : browse())
  }

  const label = changed ? (typed ? 'Save' : 'Forget folder') : 'Browse'

  return (
    <SectionRow id="settings-notes" title="Saved notes" note="The only folder Spyglass writes into" defaultOpen keepOpen={changed}>
      <p className="r-meta">
        When you save a story or a paper, Spyglass writes one new note file into this folder. It never changes or deletes a file of yours, and it writes
        only new notes, only into this folder.
      </p>
      <form className="r-field" onSubmit={submit} noValidate>
        <label htmlFor={boxId}>Folder for saved notes</label>
        <div className="rst-inline-field">
          <input
            id={boxId}
            className="r-input rst-path"
            value={shown}
            title={shown || undefined}
            placeholder="No folder chosen"
            spellCheck={false}
            autoComplete="off"
            readOnly={busy}
            onChange={(event) => {
              if (busy) return
              setText(event.target.value)
              setNote(null)
            }}
          />
          <Button type="submit" size="sm" disabled={busy}>
            {busy ? 'Working…' : label}
          </Button>
        </div>
        <span className="rst-note" role="status" aria-live="polite">
          {note && <span className={note.ok ? 'rst-ok' : 'r-error-text'}>{note.message}</span>}
        </span>
      </form>
      {state !== null && !stored && <p className="r-meta">Until you choose a folder, the button "Save note" on a story is switched off.</p>}
      {stored && state !== null && !state.found && <p className="r-error-text">Spyglass cannot find this folder now. Choose it again, or the button "Save note" stays switched off.</p>}
      {stored && (
        <details className="rst-example">
          <summary>See what a saved note looks like</summary>
          <p className="r-meta">An invented story, to show the file. The project is a link when your project has a note named like its folder, and plain text otherwise.</p>
          <pre>{EXAMPLE}</pre>
        </details>
      )}
    </SectionRow>
  )
}
