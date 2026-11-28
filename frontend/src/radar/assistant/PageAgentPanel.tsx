// PageAgentPanel: the assistant of one page (Profile, Sources or Settings), beside the page. It is
// built from the parts of the assistant panel of Today, the Feed and the reader. It says what it is
// for and that it changes this page only, shows the one conversation of the page's agent with its
// steps and proposals, and takes a message with an attached file. A page without an agent gets one
// sentence instead.
import { useCallback, useEffect, useRef, useState } from 'react'
import { Button, EmptyState, IconButton, IconClosePanel, IconMore, Menu, Skeleton } from '../ui'
import { MAX_AGENT_CHARS, MESSAGE_TOO_LONG } from '../api/limits'
import { useResource } from '../hooks/useResource'
import { getSetup } from '../today/setupApi'
import type { AgentAttachment, OpenChoice, ProposalChoice } from './agentApi'
import { AgentMessageView, FilePill } from './AgentMessageView'
import { ResizeHandle } from './AssistantPanel'
import { useAssistState } from './assistStore'
import { AttachButton } from './AttachButton'
import { Composer } from './Composer'
import { EngineMenu } from './EngineMenu'
import { agentOf, openAiEngines, PAGE_NAMES, peekQueuedMessage, setPageAgentOpen, takeQueuedMessage, usePageAgentState, type PanelPage } from './pageAgentStore'
import { panelOpening } from './panelOpening'
import { useAgentThread } from './useAgentThread'
import { useAssistantEngine } from './useAssistantEngine'
import './assistant.css'
import './pageAgent.css'

/** The message the panel shows on a page that has no agent. */
export const NO_AGENT_TEXT = 'This page has no assistant yet.'

/** What the Following assistant's panel says while it works: it looks sites up one after another. */
export const LOOKUP_SLOW_TEXT = 'Looking the sources up can take a few minutes.'

/** How long an answer of the Following assistant takes before the panel says so; a quick change never shows it. */
export const LOOKUP_SLOW_AFTER_MS = 4000

/** The slow-lookup sentence, shown only once an answer has been running for LOOKUP_SLOW_AFTER_MS. */
function SlowLookupNote() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), LOOKUP_SLOW_AFTER_MS)
    return () => clearTimeout(timer)
  }, [])
  return slow ? <p className="r-assist__slow">{LOOKUP_SLOW_TEXT}</p> : null
}

const PLACEHOLDERS: Record<string, string> = {
  profile: 'Answer, or say what to change',
  sources: 'Name an area, paste an address, or attach a file',
  settings: 'Say what you want to change',
}

/** What the engine menu says under its list: the choice is the setting Settings shows, not a choice of this conversation. */
const SAME_SETTING = 'This is the same setting as The assistant in Settings.'

/**
 * The control in the header that shows which AI engine and model answer, and changes the saved setting.
 * It shows nothing while the engines load or when they cannot be read, and it is locked while an answer
 * is being written (the answer in progress keeps the engine it started with; a change applies from the
 * next message).
 */
function EngineControl({ page, locked }: { page: PanelPage; locked: boolean }) {
  const assistant = useAssistantEngine()
  if (assistant.error) return null
  if (assistant.loading) return <Skeleton width={160} height={24} />
  return (
    <>
      <EngineMenu
        engines={assistant.engines}
        choice={assistant.choice}
        onChoose={(pick) => void assistant.choose(pick)}
        onSetUp={() => openAiEngines(page)}
        onOpen={assistant.refresh}
        disabled={locked}
        busy={assistant.saving}
        footnote={SAME_SETTING}
      />
      {assistant.saveError && (
        <p className="r-error-text r-engine-menu__error" role="alert">
          {assistant.saveError}
        </p>
      )}
    </>
  )
}

/** The line under the header: what the assistant may do here. Sources may also read the profile. */
function ScopeLine({ page }: { page: PanelPage }) {
  const name = PAGE_NAMES[page]
  return (
    <p className="r-assist__scope">
      <strong>Changes this page only.</strong> It uses the actions of {name} and nothing else.{page === 'sources' ? ' It may read your profile.' : ''}
    </p>
  )
}

/** The panel beside `page`; its conversation belongs to that page's agent. */
export function PageAgentPanel({ page }: { page: PanelPage }) {
  const agent = agentOf(page)
  const ui = usePageAgentState()
  const { width } = useAssistState()
  const conversation = useAgentThread(agent)
  // What the page already holds decides how an empty panel opens. It is read again each time the
  // conversation becomes empty, so the opening follows a change the reader made a moment ago.
  const setup = useResource(agent ? 'setup' : null, getSetup, { revalidateOnFocus: true })
  const empty = conversation.messages.length === 0
  const reloadSetup = setup.reload
  useEffect(() => {
    if (empty) reloadSetup()
  }, [empty, reloadSetup])
  const opening = agent ? panelOpening(agent, setup.data ?? null) : null
  const threadRef = useRef<HTMLDivElement>(null)
  const [files, setFiles] = useState<AgentAttachment[]>([])
  const [refusal, setRefusal] = useState<string | null>(null)
  const last = conversation.messages[conversation.messages.length - 1]
  // Files belong to the conversation they were attached in: a new thread starts without them.
  const threadId = conversation.thread?.id ?? null
  const [filesThread, setFilesThread] = useState(threadId)
  if (filesThread !== threadId) {
    setFilesThread(threadId)
    setFiles([])
    setRefusal(null)
  }

  // Keep the newest text in view while an answer streams.
  useEffect(() => {
    const element = threadRef.current
    if (element) element.scrollTop = element.scrollHeight
  }, [conversation.messages.length, last?.content, last?.steps.length])

  // How the reader left a proposal they have not applied (switches, changed values, own rows). It is
  // kept outside the state, because it matters only at the moment a message is sent.
  const standing = useRef<OpenChoice | null>(null)
  const noteChoice = useCallback((proposalId: number, choice: ProposalChoice | null) => {
    if (choice) standing.current = { id: proposalId, ...choice }
    else if (standing.current?.id === proposalId) standing.current = null
  }, [])

  /** Begin a new conversation: stop the running answer and forget the files of the old one. */
  const startNew = () => {
    standing.current = null
    setFiles([])
    setRefusal(null)
    conversation.startNew()
  }

  /**
   * Send the message with the files attached so far, then forget them. A message over the service's
   * limit is not sent: the reason is shown and false is returned, so the composer keeps the text.
   */
  const send = (content: string): boolean => {
    if (content.length > MAX_AGENT_CHARS) {
      setRefusal(MESSAGE_TOO_LONG)
      return false
    }
    // The reader's changes in the newest proposal go with the message, so the assistant builds on them.
    const open = conversation.messages.findLast((message) => message.proposal)?.proposal
    const stands = open && !open.applied && standing.current?.id === open.id ? standing.current : undefined
    conversation.send(content, files, stands)
    setFiles([])
    setRefusal(null)
    return true
  }

  // A first message handed over from another place (the set-up page, "Find sources" on an area) goes out once
  // the conversation is ready. When it asks for a new conversation and the present one has messages, the
  // new one is started first and the message waits for it: `started` remembers which queued message that
  // was done for, so the effect does not start a second one when the new thread arrives.
  const started = useRef<number | null>(null)
  const ready = agent !== null && conversation.thread !== null && !conversation.streaming && !conversation.noEngine
  useEffect(() => {
    if (!ready || !agent) return
    const waiting = peekQueuedMessage(agent)
    if (waiting?.fresh && conversation.messages.length > 0 && started.current !== ui.queued?.at) {
      started.current = ui.queued?.at ?? null
      startNew()
      return
    }
    const queued = takeQueuedMessage(agent)
    if (queued) conversation.send(queued, [])
    // `conversation.send` is recreated with the thread; the queue itself is the trigger.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, ui.queued, conversation.thread?.id])

  // A first message that could not be sent because the conversation did not load is dropped, so that
  // it is never sent later by surprise (for example after "Try again").
  useEffect(() => {
    if (agent && conversation.loadError) takeQueuedMessage(agent)
  }, [agent, conversation.loadError])

  const live = conversation.streaming ? 'The assistant is working.' : last?.status === 'error' ? 'The answer stopped with an error.' : last?.role === 'assistant' ? 'Answer ready.' : ''

  let body
  if (agent === null) {
    body = (
      <div className="r-assist__intro">
        <p className="r-assist__intro-text">{NO_AGENT_TEXT}</p>
      </div>
    )
  } else if (conversation.loadError) {
    body = (
      <div className="r-assist__empty">
        <p className="r-error-text">{conversation.loadError}</p>
        <Button size="sm" onClick={conversation.reload}>
          Try again
        </Button>
      </div>
    )
  } else if (conversation.loading) {
    body = (
      <div className="r-assist__empty">
        <Skeleton lines={3} />
      </div>
    )
  } else if (conversation.messages.length === 0) {
    body = (
      <div className="r-assist__intro">
        <p className="r-assist__intro-text">{opening?.text}</p>
        <ul className="r-assist__starters">
          {(opening?.starters ?? []).map((text) => (
            <li key={text}>
              <button type="button" onClick={() => send(text)}>
                {text}
              </button>
            </li>
          ))}
        </ul>
      </div>
    )
  } else {
    // Only the newest proposal can be applied; an earlier one that was not applied is shown as replaced.
    const newest = conversation.messages.findLast((message) => message.proposal)?.proposal?.id
    body = conversation.messages.map((message) => (
      <AgentMessageView key={message.key} message={message} replaced={Boolean(message.proposal) && message.proposal?.id !== newest} onApply={conversation.apply} onChoice={noteChoice} />
    ))
  }

  return (
    <aside className="r-assist r-assist--page" style={{ width }} aria-label="Assistant">
      <ResizeHandle width={width} />
      <header className="r-assist__head">
        <div className="r-assist__title">
          <h2>Assistant</h2>
          <p>For the {PAGE_NAMES[page]} page</p>
        </div>
        {agent && (
          <Menu
            label="Assistant options"
            items={[{ id: 'new', label: 'New conversation', onSelect: startNew, disabled: !conversation.messages.length }]}
            trigger={<IconButton label="Assistant options" icon={<IconMore size={18} />} tooltipSide="bottom" />}
          />
        )}
        <IconButton label="Close assistant" icon={<IconClosePanel size={18} />} onClick={() => setPageAgentOpen(page, false)} tooltipSide="bottom" />
        {agent && (
          <div className="r-assist__head-engine">
            <EngineControl page={page} locked={conversation.streaming} />
          </div>
        )}
      </header>
      {agent && <ScopeLine page={page} />}
      {agent === 'sources' && conversation.streaming && <SlowLookupNote />}
      <div className="r-assist__thread" ref={threadRef}>
        {agent && conversation.noEngine && (
          <div className="r-assist__empty">
            <EmptyState
              title="No assistant is set up yet"
              body="Choose an AI engine and add its key in Settings. Keys are kept in your system's keychain."
              action={
                // Already on Settings: show its AI engines tab; elsewhere: go to Settings.
                page === 'settings' ? (
                  <Button onClick={() => openAiEngines('settings')}>Open AI engines</Button>
                ) : (
                  <Button onClick={() => openAiEngines(page)}>Open Settings</Button>
                )
              }
            />
          </div>
        )}
        {body}
      </div>
      <p className="r-sr-only" aria-live="polite">
        {live}
      </p>
      {agent && (
        <footer className="r-assist__foot">
          <Composer
            placeholder={PLACEHOLDERS[agent]}
            quote={null}
            onClearQuote={() => undefined}
            streaming={conversation.streaming}
            disabled={conversation.thread === null}
            focusToken={ui.focusToken}
            focusScope="page"
            onSend={send}
            onStop={conversation.stop}
            leading={
              <AttachButton
                threadId={conversation.thread?.id ?? null}
                fileCount={files.length}
                disabled={conversation.streaming}
                onUploaded={(file) => {
                  setRefusal(null)
                  setFiles((current) => [...current, file])
                }}
                onRefused={setRefusal}
              />
            }
            top={
              <>
                {files.length > 0 && (
                  <div className="r-composer__files">
                    {files.map((file) => (
                      <FilePill key={file.id} name={file.filename} onRemove={() => setFiles((current) => current.filter((entry) => entry.id !== file.id))} />
                    ))}
                  </div>
                )}
                {refusal && (
                  <p className="r-error-text r-composer__refusal" role="alert">
                    {refusal}
                  </p>
                )}
              </>
            }
          />
        </footer>
      )}
    </aside>
  )
}
