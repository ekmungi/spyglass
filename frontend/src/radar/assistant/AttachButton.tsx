// AttachButton: the paperclip in the composer. It opens the file chooser and uploads the chosen file
// to the conversation at once; the panel then shows the file as a pill and sends its id with the next
// message. A file the service refuses shows the sentence the service returned; an eleventh file is
// refused here, before it is uploaded.
import { useRef, useState } from 'react'
import { errorMessage } from '../api/errors'
import { MAX_AGENT_FILES, TOO_MANY_FILES } from '../api/limits'
import { IconAttach, IconButton } from '../ui'
import { uploadAgentFile, type AgentAttachment } from './agentApi'

/** The paperclip button; `onUploaded` receives the stored attachment, `onRefused` the reason it was not taken. */
export function AttachButton({
  threadId,
  fileCount,
  disabled,
  onUploaded,
  onRefused,
}: {
  threadId: number | null
  /** How many files are already attached to the message being written. */
  fileCount: number
  disabled?: boolean
  onUploaded: (attachment: AgentAttachment) => void
  onRefused: (reason: string) => void
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)

  const upload = async (file: File) => {
    if (threadId === null) return
    if (fileCount >= MAX_AGENT_FILES) {
      onRefused(TOO_MANY_FILES)
      return
    }
    setBusy(true)
    try {
      onUploaded(await uploadAgentFile(threadId, file))
    } catch (cause) {
      onRefused(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        className="r-sr-only"
        tabIndex={-1}
        aria-label="Choose a file to attach"
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (file) void upload(file)
        }}
      />
      <IconButton
        label="Attach a file"
        icon={<IconAttach size={16} />}
        size="sm"
        disabled={disabled || busy || threadId === null}
        onClick={() => inputRef.current?.click()}
        tooltipSide="top"
      />
    </>
  )
}
