// useAgentThread: the one conversation of a page agent. Opens (or finds) the thread, sends a message
// and streams the answer with its steps and its proposal, applies a proposal, and starts a new
// conversation. After a step that writes, or an applied proposal, it announces that the page changed.
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, errorMessage } from '../api/errors'
import {
  applyAgentProposal,
  openAgentThread,
  type AgentAttachment,
  type AgentMessage,
  type AgentName,
  type AgentThread,
  type ApplyResult,
  type OpenChoice,
  type ProposalChoice,
} from './agentApi'
import { streamAgentMessage, type AgentStreamEvent } from './agentStream'
import { cleanApplyResult, cleanMessage } from './agentShapes'
import { getSetup } from '../today/setupApi'
import { notifyPageChanged } from './pageSignal'

/** How often the panel asks again whether an AI engine is there while it shows that none is. */
export const ENGINE_RECHECK_MS = 5000

export type AgentMessageStatus = 'done' | 'streaming' | 'error' | 'stopped'

/** A message as the panel shows it: the stored fields plus where it stands and what applying said. */
export interface UiAgentMessage extends AgentMessage {
  key: string
  status: AgentMessageStatus
  /** The sentence the service returned when the proposal was applied in this session. */
  appliedNote?: string
}

let localKey = 0
const nextKey = () => `a${++localKey}`

/** Convert a stored message into the panel's message shape. */
export function fromStored(message: AgentMessage): UiAgentMessage | null {
  const clean = cleanMessage(message)
  return clean ? { ...clean, key: `s${clean.id}`, status: clean.error ? 'error' : 'done' } : null
}

/** The message after one stream event; a pure step of the answer being built. */
export function applyEvent(message: UiAgentMessage, event: AgentStreamEvent): UiAgentMessage {
  switch (event.type) {
    case 'delta':
      return { ...message, content: message.content + event.text }
    case 'step':
      return { ...message, steps: [...message.steps, event.step] }
    case 'proposal':
      return { ...message, proposal: event.proposal }
    case 'error':
      return { ...message, status: 'error', error: event.message }
    case 'done':
      return { ...message, status: 'done', id: event.message_id || message.id }
  }
}

export interface AgentConversation {
  thread: AgentThread | null
  messages: UiAgentMessage[]
  loading: boolean
  loadError: string | null
  /** True once the service said no AI engine is set up (a 409 on sending). */
  noEngine: boolean
  streaming: boolean
  /** Send a message; `open` is how the newest proposal stands when the reader changed it without applying it. */
  send: (content: string, attachments: AgentAttachment[], open?: OpenChoice) => void
  stop: () => void
  startNew: () => void
  reload: () => void
  /** Write the reader's choice of a proposal; throws the service's sentence when it fails. */
  apply: (messageKey: string, proposalId: number, choice: ProposalChoice) => Promise<ApplyResult>
}

/** The conversation of `agent`, or an empty one when the page has no agent (agent is null). */
export function useAgentThread(agent: AgentName | null): AgentConversation {
  const [thread, setThread] = useState<AgentThread | null>(null)
  const [messages, setMessages] = useState<UiAgentMessage[]>([])
  const [loading, setLoading] = useState(agent !== null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [noEngine, setNoEngine] = useState(false)
  const [streaming, setStreaming] = useState(false)
  const [round, setRound] = useState(0)
  const abortRef = useRef<AbortController | null>(null)
  const busyRef = useRef(false)
  // Counts the answers started; an answer that was stopped by a new conversation must not release a newer one.
  const generation = useRef(0)

  // Open the agent's conversation; a change of agent or a reload opens it again.
  useEffect(() => {
    if (agent === null) return
    const controller = new AbortController()
    openAgentThread(agent, false, controller.signal).then(
      (opened) => {
        if (controller.signal.aborted) return
        setThread(opened)
        setMessages((opened.messages ?? []).flatMap((message) => fromStored(message) ?? []))
        setLoadError(null)
        setLoading(false)
      },
      (cause) => {
        if (controller.signal.aborted) return
        setLoadError(errorMessage(cause))
        setLoading(false)
      },
    )
    return () => {
      controller.abort()
      abortRef.current?.abort()
    }
  }, [agent, round])

  // While the panel says no AI engine is set up, ask again whenever the window is focused or shown
  // again and every few seconds, so the block goes away by itself once an engine is added.
  useEffect(() => {
    if (!noEngine) return
    let stopped = false
    const recheck = () => {
      getSetup().then(
        (state) => {
          if (!stopped && state?.assistant_engine) setNoEngine(false)
        },
        () => undefined, // not knowing is not a reason to change what the panel says
      )
    }
    const onVisible = () => {
      if (document.visibilityState === 'visible') recheck()
    }
    window.addEventListener('focus', recheck)
    document.addEventListener('visibilitychange', onVisible)
    const timer = window.setInterval(recheck, ENGINE_RECHECK_MS)
    return () => {
      stopped = true
      window.removeEventListener('focus', recheck)
      document.removeEventListener('visibilitychange', onVisible)
      window.clearInterval(timer)
    }
  }, [noEngine])

  const send = useCallback(
    (content: string, attachments: AgentAttachment[], open?: OpenChoice) => {
      if (!thread || !agent || busyRef.current) return
      busyRef.current = true
      const mine = ++generation.current
      const answerKey = nextKey()
      const base = { steps: [], proposal: null, error: null, created_at: '' }
      const question: UiAgentMessage = { ...base, key: nextKey(), id: -1, role: 'user', content, attachments, status: 'done' }
      const answer: UiAgentMessage = { ...base, key: answerKey, id: -1, role: 'assistant', content: '', attachments: [], status: 'streaming' }
      setMessages((current) => [...current, question, answer])
      setStreaming(true)
      const controller = new AbortController()
      abortRef.current = controller
      const patch = (update: (message: UiAgentMessage) => UiAgentMessage) =>
        setMessages((current) => current.map((message) => (message.key === answerKey ? update(message) : message)))
      let wrote = false
      streamAgentMessage(
        thread.id,
        { content, attachment_ids: attachments.map((file) => file.id), ...(open ? { open_proposal: open } : {}) },
        (event) => {
          // Any event means the answer was accepted, so an earlier "no engine" no longer holds.
          setNoEngine(false)
          patch((message) => applyEvent(message, event))
          if (event.type === 'step' && event.step.writes) {
            wrote = true
            notifyPageChanged(agent)
          }
        },
        controller.signal,
      )
        .then((outcome) => {
          if (outcome === 'aborted') patch((message) => ({ ...message, status: 'stopped' }))
          // One more announcement when the answer ends, so the page shows the final state.
          if (wrote) notifyPageChanged(agent)
        })
        .catch((cause) => {
          if (cause instanceof ApiError && cause.status === 409) {
            // No AI engine is set up: the question never reached an agent, so it is taken back.
            setNoEngine(true)
            setMessages((current) => current.filter((message) => message.key !== answerKey && message.key !== question.key))
            return
          }
          patch((message) => ({ ...message, status: 'error', error: errorMessage(cause) }))
        })
        .finally(() => {
          if (generation.current !== mine) return
          busyRef.current = false
          setStreaming(false)
        })
    },
    [thread, agent],
  )

  const stop = useCallback(() => abortRef.current?.abort(), [])

  const startNew = useCallback(() => {
    if (!agent) return
    // Stop the running answer and free the composer at once; the old thread takes no more messages.
    abortRef.current?.abort()
    generation.current += 1
    busyRef.current = false
    setStreaming(false)
    setThread(null)
    setMessages([])
    openAgentThread(agent, true).then(
      (fresh) => {
        setThread(fresh)
        setMessages([])
      },
      (cause) => setLoadError(errorMessage(cause)),
    )
  }, [agent])

  const reload = useCallback(() => {
    setLoading(true)
    setLoadError(null)
    setRound((value) => value + 1)
  }, [])

  const apply = useCallback(
    async (messageKey: string, proposalId: number, choice: ProposalChoice) => {
      const result = cleanApplyResult(await applyAgentProposal(proposalId, choice))
      // The press left the proposal open, because the service could not take one of the reader's
      // values. What it did write is on the page already, so the page is told to load again.
      if (!result.applied) {
        if (agent && result.steps.some((step) => step.ok && step.writes)) notifyPageChanged(agent)
        return result
      }
      setMessages((current) =>
        current.map((message) =>
          message.key === messageKey && message.proposal
            ? { ...message, proposal: { ...message.proposal, applied: true, applied_steps: result.steps }, appliedNote: result.message }
            : message,
        ),
      )
      if (agent) notifyPageChanged(agent)
      return result
    },
    [agent],
  )

  return { thread, messages, loading, loadError, noEngine, streaming, send, stop, startNew, reload, apply }
}
