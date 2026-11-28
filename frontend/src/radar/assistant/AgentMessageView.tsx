// AgentMessageView: one turn in a page agent's conversation. The reader's turn is a bubble with the
// files attached to it as pills. The agent's turn is its steps, its words, then its proposal.
import { Button, IconAttach } from '../ui'
import { SOURCES_MESSAGE } from '../today/setupActions'
import type { AgentProposal, ApplyResult, ProposalChoice } from './agentApi'
import { AnswerMarkdown } from './answerMarkdown'
import { openPageAgentWith } from './pageAgentStore'
import { ProposalCard } from './ProposalCard'
import { StepList } from './StepList'
import type { UiAgentMessage } from './useAgentThread'

/** The file pill shown in a message and above the composer. */
export function FilePill({ name, onRemove }: { name: string; onRemove?: () => void }) {
  return (
    <span className="r-filepill">
      <IconAttach size={14} />
      <span className="r-filepill__name">{name}</span>
      {onRemove && (
        <button type="button" className="r-filepill__remove" aria-label={`Remove ${name}`} onClick={onRemove}>
          ×
        </button>
      )}
    </span>
  )
}

/** The action that adds an area; an applied proposal that ran it is followed by the search for sources. */
const ADD_AREA = 'profile_add_section'
export const FIND_SOURCES_FOR_AREAS = 'Find sources'

/**
 * The button under an applied proposal that added at least one area. It starts the search for sources
 * in a new conversation, because the assistant looks sites up only in the first reply of one.
 */
function AfterAreas({ proposal }: { proposal: AgentProposal }) {
  if (!proposal.applied || !proposal.applied_steps.some((step) => step.ok && step.action === ADD_AREA)) return null
  return (
    <Button size="sm" variant="secondary" className="r-prop__next" onClick={() => openPageAgentWith('sources', SOURCES_MESSAGE, { fresh: true })}>
      {FIND_SOURCES_FOR_AREAS}
    </Button>
  )
}

/** One message of the conversation. */
export function AgentMessageView({
  message,
  replaced = false,
  onApply,
  onChoice,
}: {
  message: UiAgentMessage
  /** True when a later message of the conversation carries a newer proposal. */
  replaced?: boolean
  onApply: (messageKey: string, proposalId: number, choice: ProposalChoice) => Promise<ApplyResult>
  /** Told how the message's proposal stands after each change the reader makes in it. */
  onChoice?: (proposalId: number, choice: ProposalChoice | null) => void
}) {
  if (message.role === 'user') {
    return (
      <div className="r-msg r-msg--user">
        <div className="r-msg__bubble">
          {message.attachments.length > 0 && (
            <div className="r-msg__files">
              {message.attachments.map((file) => (
                <FilePill key={file.id} name={file.filename} />
              ))}
            </div>
          )}
          {message.content && <p>{message.content}</p>}
        </div>
      </div>
    )
  }
  const streaming = message.status === 'streaming'
  const { proposal } = message
  return (
    <div className={`r-msg r-msg--answer${streaming ? ' is-streaming' : ''}`}>
      <StepList steps={message.steps} />
      {message.content ? (
        <div className="r-md">
          <AnswerMarkdown>{message.content}</AnswerMarkdown>
        </div>
      ) : (
        streaming && message.steps.length === 0 && <p className="r-msg__thinking">Thinking</p>
      )}
      {proposal && (
        <ProposalCard
          key={proposal.id}
          proposal={proposal}
          note={message.appliedNote}
          replaced={replaced}
          after={<AfterAreas proposal={proposal} />}
          onApply={(choice) => onApply(message.key, proposal.id, choice)}
          onChoice={onChoice}
        />
      )}
      {message.status === 'error' && (
        <p className="r-msg__error" role="alert">
          {message.error ?? 'The answer stopped unexpectedly.'}
        </p>
      )}
      {message.status === 'stopped' && <p className="r-msg__note">Stopped.</p>}
    </div>
  )
}
