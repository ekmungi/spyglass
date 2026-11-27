// Sample-mode answers for the older endpoints (/api/feeds, /api/settings) that the shared sample
// data does not cover, so Following and Settings can be clicked through with ?mock=1 and no backend.
// The feed addresses change the sources of the Following page's sample content.
import { addSampleFeed, removeSampleFeed, updateSampleFeed } from '../../mock/following'

type Json = Record<string, unknown>

let settings: Json = {
  vault_path: 'C:/Notes/Vault',
  radar_brief_time: '06:30',
  radar_timezone: '',
  radar_collect_hours: 2,
  assist_default_engine: '',
  assist_default_model: '',
  radar_llm_provider: 'openrouter',
  radar_llm_fallback: '',
  privacy_send_examples: true,
  privacy_proxy_images: true,
  jina_enabled: false,
  privacy_allow_bot_checks: true,
}

/** The sample settings as they stand now (the sample privacy overview reads its switches from here). */
export function sampleSettings(): Json {
  return settings
}

/** A response-like pair the caller turns into JSON or an error. */
export interface SampleReply {
  status: number
  body: unknown
}

/** Answer one request in sample mode; null when the path is not one of the older endpoints. */
export function legacyMock(method: string, path: string, body: Json): SampleReply | null {
  if (path === '/api/settings' && method === 'GET') return { status: 200, body: settings }
  if (path === '/api/settings' && method === 'PATCH') {
    settings = { ...settings, ...body }
    return { status: 200, body: settings }
  }
  if (path === '/api/feeds/discover' && method === 'POST') {
    const url = String(body.url ?? '')
    return {
      status: 200,
      body: { candidates: [{ feed_url: `${url.replace(/\/$/, '')}/feed`, name: 'Sample feed', kind: 'rss', already_subscribed: false, suggested_kind: 'news' }], reason: null },
    }
  }
  if (path === '/api/feeds' && method === 'POST') {
    const url = String(body.url ?? '')
    if (!/\/(feed|rss)/i.test(url)) {
      return { status: 422, body: { detail: { kind: 'not_a_feed', url, reason: 'That address is a web page, not a feed.' } } }
    }
    return { status: 200, body: addSampleFeed({ url, name: typeof body.name === 'string' ? body.name : undefined, areas: body.areas as string[] | undefined, general: body.general as boolean | undefined, kind: body.kind as string | undefined }) }
  }
  if (path === '/api/feeds/builtin' && method === 'POST') {
    const kind = String(body.kind ?? '')
    if (kind !== 'hacker_news' && kind !== 'community_papers') return { status: 422, body: { detail: 'That is not a source Spyglass offers.' } }
    return { status: 200, body: addSampleFeed({ url: '', builtin: kind }) }
  }
  const match = /^\/api\/feeds\/(\d+)$/.exec(path)
  if (match && method === 'PATCH') {
    const row = updateSampleFeed(Number(match[1]), body as { enabled?: boolean; name?: string })
    return row ? { status: 200, body: row } : { status: 404, body: { detail: 'feed not found' } }
  }
  if (match && method === 'DELETE') {
    removeSampleFeed(Number(match[1]))
    return { status: 200, body: { deleted: true, cards_removed: 0 } }
  }
  return null
}
