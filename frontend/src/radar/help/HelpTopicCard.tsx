// HelpTopicCard: one "How Spyglass works" topic as a compact row that opens in place. Open, it gives the answer
// first, then the flowchart, then the description (paragraphs and small tables), then buttons to the screens
// and links to the neighbouring topics.
import { navigate } from '../router'
import { Button, IconExpand } from '../ui'
import { HelpFlow } from './HelpFlow'
import { findTopic } from './topics'
import type { DescriptionBlock, HelpTopic } from './types'

/** One block of the description: a paragraph, or a small table with a caption. */
function Block({ block }: { block: DescriptionBlock }) {
  if (block.kind === 'text') return <p>{block.text}</p>
  return (
    <div className="rht__table-wrap">
      <table className="rht__table">
        <caption>{block.caption}</caption>
        <thead>
          <tr>
            {block.head.map((cell) => (
              <th key={cell} scope="col">
                {cell}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {block.rows.map((row) => (
            <tr key={row[0]}>
              {row.map((cell, index) =>
                index === 0 ? (
                  <th key={cell} scope="row">
                    {cell}
                  </th>
                ) : (
                  <td key={cell}>{cell}</td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** A line of links to the topics named by `ids` (unknown ids are left out), led by `lead`; nothing when none remain. */
export function TopicLinks({ ids, lead }: { ids: string[]; lead: string }) {
  const topics = ids.map((id) => findTopic(id)).filter((entry): entry is HelpTopic => entry !== undefined)
  if (topics.length === 0) return null
  return (
    <p className="rht__related">
      <strong>{lead}</strong>
      {topics.map((entry, index) => (
        <span key={entry.id}>
          {index > 0 && ', '}
          <a
            href={`#/help/${entry.id}`}
            onClick={(event) => {
              event.preventDefault()
              navigate({ name: 'help', task: entry.id })
            }}
          >
            {entry.title}
          </a>
        </span>
      ))}
    </p>
  )
}

/** The card; `open` and `onToggle` are owned by the page so a deep link can open one. */
export function HelpTopicCard({ topic, open, onToggle }: { topic: HelpTopic; open: boolean; onToggle: () => void }) {
  return (
    <li className="rh-task rht" id={`help-${topic.id}`} data-open={open ? 'true' : 'false'}>
      <button type="button" className="rh-task__head" aria-expanded={open} aria-controls={`help-body-${topic.id}`} onClick={onToggle}>
        <span className="rh-task__title">{topic.title}</span>
        <IconExpand size={16} className="rh-task__chev" />
      </button>
      {open && (
        <div className="rh-task__body rht__body" id={`help-body-${topic.id}`}>
          <p className="rht__answer">{topic.answer}</p>
          <HelpFlow label={topic.flowLabel} steps={topic.flow} />
          {topic.description.map((block, index) => (
            <Block key={index} block={block} />
          ))}
          {(topic.links ?? []).length > 0 && (
            <div className="rht__links">
              {(topic.links ?? []).map((link) => (
                <Button key={link.label} variant="secondary" size="sm" onClick={() => navigate(link.target)}>
                  {link.label}
                </Button>
              ))}
            </div>
          )}
          <TopicLinks ids={topic.related ?? []} lead="Read next. " />
        </div>
      )}
    </li>
  )
}
