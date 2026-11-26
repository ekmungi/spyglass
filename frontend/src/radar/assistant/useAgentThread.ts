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
} from './agentApi'
import { streamAgentMessage, type AgentStreamEvent } from './agentStream'
import { notifyPageChanged } from './pageSignal'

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
export function fromStored(message: AgentMessage): UiAgentMessage {
  return { ...message, key: `s${message.id}`, status: message.error ? 'error' : 'done' }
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
  send: (content: string, attachments: AgentAttachment[]) => void
  stop: () => void
  startNew: () => void
  reload: () => void
  /** Write the chosen items of a proposal; throws the service's sentence when it fails. */
  apply: (messageKey: string, proposalId: number, selected: number[]) => Promise<ApplyResult>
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

  // Open the agent's conversation; a change of agent or a reload opens it again.
  useEffect(() => {
    if (agent === null) return
    const controller = new AbortController()
    openAgentThread(agent, false, controller.signal).then(
      (opened) => {
        if (controller.signal.aborted) return
        setThread(opened)
        setMessages(opened.messages.map(fromStored))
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

  const send = useCallback(
    (content: string, attachments: AgentAttachment[]) => {
      if (!thread || !agent || busyRef.current) return
      busyRef.current = true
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
        { content, attachment_ids: attachments.map((file) => file.id) },
        (event) => {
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
          busyRef.current = false
          setStreaming(false)
        })
    },
    [thread, agent],
  )

  const stop = useCallback(() => abortRef.current?.abort(), [])

  const startNew = useCallback(() => {
    if (!agent) return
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
    async (messageKey: string, proposalId: number, selected: number[]) => {
      const result = await applyAgentProposal(proposalId, selected)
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
