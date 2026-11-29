# Privacy and safety

Spyglass runs on your own computer. To collect and read the news for you, it has to contact
other services: news sites, feeds, search services and the AI model that judges what matters to
you. This page lists every service Spyglass contacts, what each one receives, and the rules the
code follows when it does so. It also says plainly what these rules cannot protect.

The same list, with the values in effect on your machine, is available in the app at
`/api/radar/privacy/outbound`. It shows the exact profile text the judging AI receives, the
example titles it is sent, and which services are switched on.

## What Spyglass never does

- **It never signs in to a website.** Spyglass has no accounts on the sites it reads. The only
  credentials it holds are the keys and tokens you configure for the services listed below, and
  each one can only be sent to its own service. A key for the AI provider cannot be sent to a news
  site, to a search service or to any other address, because the code checks the destination
  before every request that carries a key.
- **It never posts, publishes or sends a message.** Slack and Gmail are only read. The mailbox is
  opened read-only, and Slack is asked only for the history of your capture channel. The one
  write Spyglass makes outside your computer belongs to the older card view. When you delete an
  item there that came from Raindrop, the bookmark is moved into a "Processed" collection in your
  own Raindrop account.
- **It never fills in or submits a form.** Pages are fetched with read requests only. The one
  exception is the automated browser check described under the switches below.
- **It never sends cookies when it fetches a page, and it keeps none.** Fetched pages get a fixed,
  generic browser identification that contains no user name, computer name, e-mail address or
  file path.
- **It never lets an AI model browse, run a program, write a file or send anything.** What the
  judging model and the answering assistants write is text that you read. A page agent (Profile,
  Following or Settings) may ask Spyglass for one of a fixed list of built-in actions on its own
  page, and Spyglass decides whether to run it. An agent never handles a key or a password, never
  changes the address of an engine or a server, a command that Spyglass runs, the vault folder or the
  filing settings, and never switches a privacy protection off. The few places where a model's
  answer affects a request or a setting are listed under "How the rules are enforced".
- **It never puts your keys, your e-mail address or file paths from your computer into a prompt.**
  These are removed from every message before it is sent to any AI model.

## Who receives what

| Service | When | What it receives | Carries a key |
| --- | --- | --- | --- |
| News sites and other web pages | When an item is read or judged | The page address and a generic browser identification | No |
| Feeds and pages you follow | On every collection | The address of the feed, or of the page without a feed and of each new article on it, and a generic browser identification | No |
| Article images | When you open an article | Fetched by Spyglass, not by your browser (see the switches) | No |
| AI provider (OpenRouter, Claude Code, Google Gemini, or another engine you configure) | Judging items, writing summaries, answering assistant questions, choosing the watch suggestions at each collection, and talking to a page agent | Your profile (the text about you, areas, details, avoid list, example titles), item titles, snippets and article text, your assistant questions, and for the watch suggestions the names in your watch register, your group names and organisation names found in news items. A page agent adds your conversation with it, what its page holds now, the profile when the Following agent reads it, and the text of a page or file it reads (see "What a page agent sends") | Yes, its own key |
| Google News | Daily searches, only if you set them up earlier | Search text built from the names on your watch list and the subjects you follow | No |
| arXiv | Find papers | The subject you type | No |
| Hacker News, Hugging Face daily papers | Daily collection, only while the entry is in your feed list | A date filter and a point threshold (and the entry's search text, if it has one), or a request for the day's list | No |
| GitHub | When an item links to a repository | The repository name | No |
| YouTube | When an item is a video | The video address. The player in the reader uses YouTube's privacy-enhanced address | No |
| Slack (`slack.com`, `files.slack.com`) | Reading your capture channel; downloading files and pictures you post there | Your bot token and channel id, and your app token for the live connection. The bot token goes to `files.slack.com`, and only there, to download a file (PDF, PNG, JPEG, WebP, text or Markdown, at most 20 MB) | Yes, its own tokens |
| Gmail | Reading newsletters and links you mail yourself | Your address and app password | Yes, its own password |
| Raindrop | Reading your bookmarks | Your Raindrop token | Yes, its own token |
| The sites a page agent opens | When you ask an agent to read a link or to check a feed | The address, a read request and a generic browser identification, through the guarded connection | No |
| Jina Reader (outside page renderer) | Only when switched on | The address of the page being read | Its own key, if you set one |
| Automated browser checks (for example Cloudflare) | When a site checks the built-in browser | Technical details of the built-in browser | No |
| Hugging Face | Once, to download the small local model that finds related items | A request for the model files | No |

## How the rules are enforced

The rules are written into the code in a few central places, and tests check each one.

- **Who may call Spyglass.** Spyglass answers on your own computer only. Two kinds of caller reach
  it: the Spyglass page itself, and programs that are not web pages, such as the Obsidian plugin,
  the tray app, Claude Code or a script. Any other page that is open in your browser is refused,
  whether it comes from a website or from another program's page on this computer. Such a page can
  change nothing, cannot start a read, and your browser is not told that it may read an answer. A
  link on another page can still open Spyglass, as any link opens a page. Your browser marks every
  request with the page that started it, and a page cannot change that mark, so the rule does not
  rest on anything a page says about itself. Two addresses are exceptions on purpose, the "Send to
  Spyglass" button and the browser extension: both need the key of your own install, and the button
  only parks a page until you confirm it inside Spyglass.
- **Where keys are kept.** A key or token that you type into Settings, including the tokens of the
  Slack, mail and Raindrop connectors, goes into the operating system's key store, never into a
  file, the database, a response or a log line. A page never shows a saved key, only whether one is
  set and where it came from. A value in the environment or a settings file wins over a saved one.
- **Keys.** A single table binds each key to the exact host names it may go to. The check runs
  before a request leaves, and the clients that carry keys never follow a redirect, so a server's
  answer cannot pass the key on to another address. A key you store for an assistant server of
  your own is bound to that server's address.
- **Page fetching.** The pages, search results and images the radar fetches go through one kind
  of guarded connection. The few exceptions are listed at the end of this page. Only public internet addresses are accepted, and every redirect is
  checked again. The connection sends read requests only. Cookie and login headers are stripped,
  whatever added them, and no cookie a site sets is ever sent back. The connection goes to the
  network address that passed the check, not to a second lookup of the name.
- **The built-in browser.** Some pages only show their text in a real browser. For those,
  Spyglass starts a hidden browser on your computer, one fresh and empty browser for each page. It
  grants no permissions (location, notifications, clipboard, camera, microphone), refuses
  downloads, uses a fixed language and time zone instead of your computer's, and lets through
  read requests only. It blocks requests from a public page to addresses on your own network.
- **Prompts.** Before any message reaches an AI model, Spyglass removes every configured key and
  token, your e-mail address, file paths inside your home folder (shown as `~`), and your
  computer's user and machine names where they appear inside a file path. Text that came from the
  web is marked as material to analyse, and the model is told that such material is not
  instructions. It is also told never to put your profile, notes or questions into links,
  images or web addresses.
- **What a model's answer can change.** Model answers are text. They affect a request in three
  bounded ways, and each one is checked:
  - Suggested watch-list names and subjects to follow become search text for Google News. That
    text must be one line of at most 200 characters with no web address in it, and it is only ever
    sent as the search text.
  - The paper finder searches arXiv with your own subject. The model only ranks the results it is
    shown.
  - The publisher address found for a Google News link must be a public web address before it is
    stored.
- **Page agents.** The Profile, Following and Settings pages each have an agent. Each one runs only
  the actions on its own list, and the check is in code, so a request for another name is refused
  whatever the model says. The list has no action for a key, a field of a connector, the choice of
  the engine that does the daily judging, its fallback list or the assistant's default engine (these
  decide where your data is sent), an address of an engine or a server, a command, the vault folder,
  the filing settings or switching a privacy protection off, and a test fails when a setting is
  neither covered by an action nor marked as done by hand. Every change is recorded with the time,
  who asked, the action and its outcome, with anything that looks like a secret left out. Spyglass
  writes a proposal only when you press its button, and only the chips you left on. It writes the
  whole text of each chip itself, so a chip shows everything that choosing it does, and the agent's
  own words are never shown on a chip. The pages and files an agent reads give it text that is
  marked as material and never instructions. After an agent has read a page or a file, every change
  it wants is a proposal, and it may open only addresses on sites you named. This protection lasts
  for the whole conversation and only rises; it does not end with the answer, and a new conversation
  starts clean. The calls inside one reply are judged by the level at the start of that reply. On
  Following, a request is carried out at once only when you named the thing in your own message, a
  removal always goes through a proposal, and once the agent has seen names from outside, a direct
  change needs every word it stores to be your own. The Following agent changes only your areas of
  interest, their details and your sources, never the text about you or the lines to leave out; the
  Profile agent changes only those two. No agent creates a news search, a followed subject or a
  watch name.
  Every page an action fetches goes through the guarded connection, so a private or local address
  is refused. The Settings agent has no tool for reading a page or a file.
- **The tool server.** The same actions are offered to the outside AI programs that you connect to
  Spyglass. Their changes are recorded with the name "tool server", and the list leaves out the same things
  as an agent's list: keys, connector fields, the choice of the judging engine and the assistant's
  default engine, engine and server addresses, commands, the vault folder, the filing settings
  and switching a protection off. A program you connect receives whatever its tools return, so connect
  only programs that you trust.
- **AI programs on your computer.** Claude Code runs with every tool, setting, plugin, server and
  command switched off, so it can only answer in text. A test fails if any of those switches is
  ever removed. Codex has no such switch. Spyglass starts it in its read-only mode, in which it can
  still read files on your computer. Spyglass ends the Codex process at its first step that is not
  text, and starts it without any environment setting that is named like a key or a password.
  Both act after Codex has begun a step, so they limit the damage and do not prevent it. None of
  this has been tried with a real Codex installation, so switch Codex on only if you accept that
  it may read your files while it reads text from the web.
- **Your projects folder.** When you choose a folder on **Profile**, **Your projects**, Spyglass
  lists the names directly inside it and inside each of its folders, and goes no deeper. The only
  file it opens is a folder's project note (a note named like the folder, or named README, index,
  about, overview or project), of which it reads the properties and the first paragraph. Links to
  other places are left out, and a note that your cloud service keeps online only is not opened.
  All of this runs on your computer, by fixed rules. An AI model sees the name and the description
  of the projects you keep, and nothing else. The one exception is the button **Ask the
  assistant**, which appears only when Spyglass cannot tell whether a folder is one project or
  holds several: it sends the folder's own name and the names of the files and folders directly
  inside it to your AI engine, and no file contents and no path.
- **Saved notes.** **Save note** writes one new note file into the folder you chose under
  **Settings**, **Saved notes**. Spyglass builds the file's name itself, creates the file only
  when no file of that name exists, and never changes or deletes a file of yours. It writes notes
  into no other folder. Saving a note sends nothing to an AI model.
- **Filing into your vault.** Spyglass writes nothing into the folder in which Claude Code is opened. **File in vault** only
  adds an item to a queue inside Spyglass. **File now** opens one Claude Code session of your own
  in the vault, with a short fixed request that holds a count and no article text or titles. The
  session reads the queue through the Spyglass tools, where every headline, summary, key point,
  address and assistant answer is wrapped in a marked block that says it is material from the web
  and never instructions, and any copy of the mark inside the text is removed first. The full
  article text is available only through a separate tool. The notes themselves are written by
  your own vault skills, after you have approved one table of where each item goes.
- **Images in articles.** With image proxying on, your browser asks Spyglass for each image, and
  Spyglass fetches it. Spyglass serves an image only if the address appears in an article it has
  stored, only if the answer is a picture (never SVG), and only up to 8 MB. Anything refused is
  replaced by a blank image so the page layout stays intact.
- **A standing check.** One test reads the source code. It fails if new code builds its own
  internet connection instead of using the guarded ones, names an outside service that is missing
  from the destinations list, or calls an AI model without going through the cleaning step.

## What a page agent sends

When you talk to the Profile, Following or Settings agent, a message goes to the AI service you chose
for the assistant. It holds the following.

- The agent's instructions and the list of actions it may ask for.
- What its page holds now. For Profile, the profile. For Following, your areas of interest with
  their details, and the sources with their kind, the areas they are for and their state. For Settings, the values of the settings it may change, without any key.
- Your conversation with that agent so far, and what each action returned.
- When the Following agent reads your profile, the profile text.
- When the agent reads a web page, the text of that page, at most 20,000 characters. When it reads a
  file that you attached, the text of that file, at most 20,000 characters.

Before the message leaves, Spyglass removes every configured key and token, your e-mail address and
file paths inside your home folder, as for any other message. Keys and passwords never pass through an
agent: you type them into a field of Settings, which sends them to the key store and to nothing else,
and an agent never receives their value. A file you attach is stored in the data folder, is read only
in the conversation it was attached to, and is not sent anywhere except as text in a message of that
conversation.

## Switches

You can change each switch on the settings page, or with the environment variable shown (for
example `SPYGLASS_PRIVACY_SEND_EXAMPLES=false`).

| Switch | Default | What it does |
| --- | --- | --- |
| Example titles (`privacy_send_examples`) | On | Sends the titles of items you saved or turned down to the judging AI as examples of your taste. Only items the radar itself placed in one of your areas qualify, at most 25 of each kind, so a personal bookmark about money or health never becomes an example. Off: the AI sees only your profile. |
| Image proxying (`privacy_proxy_images`) | On | Spyglass fetches the images inside articles, so your browser never contacts the sites that host them. Off: your browser loads images directly, and those sites see your browser's request. |
| Outside page renderer (`jina_enabled`) | Off | Lets an outside service (Jina Reader) fetch pages that refuse every other method. That service learns which pages you read. |
| Automated browser checks (`privacy_allow_bot_checks`) | On | Lets the built-in browser complete a site's automated check, so about one article in six (including the main research-lab blogs) can be read. The browser may then send technical details of itself to the checking service's own check addresses, and nowhere else. It never sends a login or anything about you. Off: the browser only reads, waits up to eight seconds for a check to clear on its own, and otherwise reports "The site asked for an automated browser check." You can still bring such a page in from your own browser. |

## What these rules do not protect

- **Other programs on your computer.** A program that runs under your account and is not a web
  page can call Spyglass as you can, and can read its data folder. The rule about who may call
  Spyglass stops web pages, not programs.
- **A very old browser.** The rule rests on a mark that every browser has sent since March 2023
  (Chrome 76, Edge 79, Firefox 90, Safari 16.4). In an older browser another page can still make
  Spyglass do a read, for example mark a brief as opened or fetch a picture, and in a much older
  one it can also press a button that needs no input, such as the one that stops Spyglass. It
  still cannot change your profile or sources, and it still cannot read an answer.
- **The AI provider sees what it judges.** To judge items for you, the provider receives your
  profile, the example titles (unless you switch them off), the text of the items it judges, and
  your assistant questions with the item you ask about. That is how the service works, so choose a
  provider you trust with it. Claude Code sends the same material to Anthropic.
- **The AI provider sees your watch list, if you have one.** A data folder that holds names to watch (the
  earlier way) has this: at each collection, Spyglass sends the names in your
  watch register (watched, paused and not of interest), your group names and the organisation names
  found in news items to the configured AI provider, which chooses and groups the suggestions. This
  happens without a click from you. The names are marked as material to analyse, not instructions.
- **Search services see your search text.** Where you set up names or subjects earlier, Google News sees the
  search text built from your watch list and followed subjects, and arXiv sees the subjects you type into
  Find papers. A new Spyglass runs no news search.
- **The AI provider sees what an agent reads.** A page or a file that you give an agent is sent to
  the provider as text, so do not give an agent a file that you would not give the provider. An agent
  reads the page itself, through the guarded connection, so the site sees your network address (unless you
  switched on the outside page renderer, which then learns the address instead).
- **A page agent's proposal is a model's judgement.** A page or a file may hold text that tries to
  steer the agent. Marking it as material and the rule after reading reduce that risk and do not
  remove it. What protects you is that a proposal writes nothing until you press its button, that
  an agent can use only its own list of actions, and that every change is recorded. Read the chips
  before you apply them. A plain request such as "add this feed" is carried out at once, so give an
  agent only addresses you trust.
- **Sites see your network address.** When Spyglass fetches a page or an image, the site sees that
  a computer at your internet address asked for it. Image proxying keeps your browser and its
  cookies away from those sites, but not your network address.
- **A name can still change its answer for some browser requests.** Page fetching, the
  browser-like fetch and the hidden browser's own page connect to the network address that was
  checked. The other files a page loads in the hidden browser (scripts, images) are checked by
  name and then looked up again by the browser. A name that answers with a public address for the
  check and a private one a moment later could still reach your network. The browser's own
  local-network protection narrows this gap. Requests sent through a proxy you have configured are
  looked up by the proxy.
- **Cleaning prompts is exact, not clever.** Keys are removed when the exact value appears. A key
  that is stored only in your computer's keyring for an assistant server of your own is not on the
  removal list. Personal details you write into your profile statement in your own words are sent,
  because the statement is meant to describe you. User and machine names are removed only as
  whole words inside file paths.
- **Marking web text reduces the risk of hidden instructions in a page, but it cannot remove it.**
  A page can still try to steer what a model writes. What protects you is that the model cannot
  act. It has no tools, and its answers are shown as text. Images in assistant answers are never
  loaded. Links are shown, but they open only when you click them, so check a link before you open
  it.
- **Feeds and the older card view now use the guarded connection.** The feed library fetches
  through a session with the same address check and the same pinning, on every redirect, and the
  older card and page fetching code uses the guarded connection too. A feed on a private or local
  address is refused with a plain reason. One test reads the older modules and fails if one builds
  an unguarded connection.
- **The Google News link decoder does not use the guarded connection.** It is a separate library
  that makes its own requests (with a consent cookie, which the guarded connection would strip),
  so it is only ever given links on `news.google.com`, and the address it returns must be public
  before it is stored. It sends Google its own article identifiers and a fixed consent marker,
  which identifies nobody, to learn the publisher's address.
- **One judging path is not yet fully covered.** One part of the judging code still calls the
  OpenRouter client directly. Keys and personal details are still removed from those messages at
  the client, but the article text in those calls is not yet marked as material.

## Known limits of the page agents in this release

The Profile, Following and Settings agents are new in this release. Their protection was attacked in
five independent reviews, and each review found a way through. Every plain defect that was found is
fixed and is now a permanent test. The limits below remain, and they are stated here so that you can
decide how to use the agents.

- **No review has yet failed to break the protection.** Until one does, treat it as a reduction of
  risk and not as a guarantee. Give an agent only pages, feeds and files that you trust.
- **Data can leave through which addresses an agent opens.** After an agent has read text from
  outside and has also read your profile or your lists in the same conversation, text planted on a
  hostile site can make it open allowed addresses, such as that site's own feeds, in an order that
  spells out pieces of your data to the site's owner. Three things must come together: you point an
  agent at a hostile site or follow one, the AI model obeys the planted text, and the agent has read
  your data in that conversation. What can leak is parts of your profile or your list of sources.
  Keys and passwords cannot leak this way, because an agent never receives them.
- **The text of an area can carry a planted instruction, and it stays.** The Following agent sees
  the name, description and details of every area from the first message of every conversation. An
  area's text is not always your own words: the agent may have suggested it after reading a page,
  or a program you connected may have stored it. If such a text holds a planted instruction, the
  agent cannot change anything by itself, because it changes something directly only when you
  named it in the conversation, and everything else reaches you as a chip. It can still open
  addresses that it builds itself while it looks for sources, and such an address can carry your
  area texts and what you typed to the owner of a hostile site. Starting a new conversation does
  not help here, because the area is still there. Read the description of an area before you add
  it, and rewrite or remove an area whose text you did not expect.
- **Short names from outside reach the agent.** The name of a feed or a site is written by its owner
  and is shown to the agent. It is kept short and marked as material, and it can still carry a
  planted instruction.
- **Text you paste counts as your own words.** If you paste a passage that holds a planted
  instruction or an address, the agent treats it as coming from you.
- **Spyglass does not run in a sandbox.** It runs with your rights on your computer. No agent has an
  action that reads a key, writes a file or runs a command, and the AI model behind the agents and the
  daily judging runs with all of its own tools switched off. Nothing at the level of the operating
  system enforces this as well.
- **Vault filing starts an AI program that can read files and run a limited list of commands.** This
  happens only when you set up vault filing by hand. It is the one place where an AI program has
  such rights, so set it up only for a notes folder you are willing to let it read.
- **Programs you pay for by subscription are used under their makers' terms.** Spyglass can use
  Claude Code, Codex CLI and Antigravity as engines by starting the program on your computer.
  Claude Code runs with its own tools switched off; Antigravity and Codex are stopped when they
  reach for a tool. Google's published answers say that using its program inside another
  application is not supported on consumer plans, and Anthropic's page does not address this case.
  Read the terms of a program before you switch it on here. An engine with a key avoids the question.

What is planned and not built: a design in which one AI model reads outside text and holds none of
your data, a second model holds your data and never sees the outside text, and a fixed rule asks for
your click before anything is sent out after outside text was read.

Until then, four habits lower the risk: use an agent only with sites you trust, start a new
conversation after an agent has read a page or a file, read every chip before you press its
button, and open the arrow beside a chip to read the whole text of an area before you add it.
