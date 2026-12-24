# Changelog

All notable changes to Spyglass are recorded here. Each version is also a git tag and a GitHub release
(no `v` prefix). The format loosely follows [Keep a Changelog](https://keepachangelog.com/); this project
uses 0.x minor bumps per notable release.

## [0.85.0] - 2026-12-24

A Claude session reads the brief that Today shows, and no longer runs bulk passes whose results no page
shows.

### Changed

- **"Update spyglass" shows today's brief.** A session that hears "update spyglass" or "run my briefing"
  reads the brief of the Today page. When today's brief has not been written, the session says so and names
  the button **Make today's brief**. Before, a session that asked for the brief got a brief of the old
  page, and not the one that Today shows.
- A brief is sent to NotebookLM from the stories of the Today page, each with its title and its address.
- The tool `radar_today` now also says which day its brief is for and whether that is today's brief. It
  passes over a brief stored for a later day, as the Today page does.
- The tool `radar_get_item` now also gives the item's card number, which saving a briefing, reading a
  linked document and archiving need.

### Removed

- **The three bulk passes of a session**: the daily curation, the relevance filter and the category review.
  Spyglass judges every item itself, and no page shows what the passes saved. The curation list also
  returned its oldest items first and kept returning items that were already archived.
- The eleven tools of those passes: `get_pending_items`, `save_cards`, `organize`, `get_groups`,
  `set_relevance`, `get_categories`, `categorize`, `get_review_queue`, `review_count`, `confirm_categories`
  and `get_brief`. The session menu no longer offers the passes, nor "Work on the selection".
- Nothing stored is deleted or changed: the summaries, tags, scores and categories that earlier passes
  saved stay in the database.

## [0.84.2] - 2026-12-24

Every note Spyglass writes is found as a research report.

### Changed

- **The notes Spyglass writes have one type.** A briefing, an inbox debrief and a detailed note all carry
  `type: research-report`, the tag `spyglass` and their day in `date`. Before, a briefing said `research`, a
  detailed note said `spyglass-detail`, and both wrote the day in `created`, so a search over the vault's
  reports missed them. Notes that exist already are not changed.

## [0.84.1] - 2026-12-23

Today tells you when its brief is missing, and one button makes it.

### Fixed

- **A missing brief is no longer silent.** When today's brief has not been written, Today says so above the
  newest earlier brief and offers **Make today's brief**, which collects, judges and writes it. Before, the
  page showed the earlier brief as if nothing were missing, and offered **Compose now** only when Spyglass
  had no brief at all.
- The button also works while a collection is running: the brief is written when that collection ends, and
  **Compose now** writes it at once from what has been judged so far.
- When the last try to write today's brief failed, Today gives the reason.

## [0.84.0] - 2026-12-23

Spyglass is now a plugin for Claude Code and Codex, and nothing else has to be installed for it.

### Added

- **The plugin.** `/plugin install spyglass --marketplace ekmungi/spyglass` adds Spyglass to Claude Code, and
  `codex plugin marketplace add ekmungi/spyglass` with `codex plugin add spyglass@spyglass` adds it to Codex.
  "Open Spyglass", or `/spyglass:open`, starts it and opens the page. The first time, it installs its Python
  packages into `.spyglass/program` in your home folder. It needs only [uv](https://docs.astral.sh/uv/).
- **It keeps running** when the session that opened it ends, and stops when you ask for it, press **Quit
  Spyglass** or shut the computer down.
- **The tools are always there.** A session sees Spyglass's tools before Spyglass runs, and using one
  starts it. A tool that is used while Spyglass is still starting waits for it.
- **Light with dark side panel**, a new look, and **As the computer** as a sign of its own. The choice is
  shared with the other apps on the computer that have the same look.
- **A new icon**, a peacock feather, for the page, the browser extension and the plugin.
- Checks on GitHub for every change: the page is built again and compared with the committed one, and the
  plugin is installed, started, used and stopped on Windows and Linux, and on a Mac when GitHub has one free.

### Changed

- Colours, letters and rounding come from a look that several local apps share.
- The settings file is `.spyglass/config.json` in your home folder. The first start takes over the settings of
  an installed Spyglass, so the same data, vault and port are used.
- A Spyglass that is outdated is replaced when the plugin has been updated: the new version is installed beside
  it, and takes over with the same data.
- When the plugin starts, Spyglass removes what earlier versions wrote into a notes vault: its own connector
  entry and those copies of its skills that were never changed. The plugin brings both.

### Fixed

- The hint for reading YouTube videos named a package that belongs to someone else. It now names the right
  source.

### Removed

- The Windows installer, the program in the notification area, **Start with Windows** and the start scripts.
  After a restart of the computer Spyglass starts when a session opens or uses it.
- The Obsidian plugin and the page from before the redesign, which nothing used any more.

To move from the installed program, see "If you used the Windows installer" in the README. The last version
with an installer is 0.83.1.

## [0.83.1] - 2026-12-03

### Fixed
- **A quieter hidden reading browser.** For a page that refuses a normal download, Spyglass reads
  the page with a hidden browser. A collection used to start up to four of these browsers in the
  same seconds, and on the installed app each start also began Microsoft Edge's own downloads,
  which were cut off when the browser closed. Spyglass now runs one hidden browser at a time,
  starts the next one five seconds after the previous one closed, and starts each without
  Edge's own component downloads. The pages that are read, and the protections around them, are
  unchanged. A page that still waits for its turn when Spyglass is closed is skipped.

## [0.83.0] - 2026-12-01

A source that stops working can now be repaired from its row on the Following page, and the pages
whose parts fold open have one icon that opens or closes them all.

### Added
- **Test now for every source.** Open a source's row and press **Test now** to read it once, built-ins
  included. The row then shows the newer of the last collection and the test. When the source fails,
  it gives one plain reason, worded the same for every kind of source, and says when the source last
  worked.
- **Try fixes.** While a source fails, **Try fixes** runs the fixes that fit its reason within a
  minute. It reads again with a longer wait, looks for the site's feed when the address moved or was
  refused, or offers to follow the page as a page source. A found address is used only when you press
  **Use this address**. When the page of articles is at the failing feed's own address, the row itself
  becomes a page source and keeps its name, kind, areas, switch and stories.
- **An address you can change.** Every source's address is a field in its row. A changed address is
  read before it is saved (**Test and save**) and must read as the same type of source. A built-in
  whose address you change becomes an ordinary feed or page source. A warning first says that its
  community votes stop and that its stories so far no longer count under it, and you can add the
  built-in back from **Add source**.
- **The Following assistant can repair a source.** It can test a source, run its fixes and propose a
  new address, which changes nothing until you confirm it. **Ask the assistant** on a failing row
  opens it with the source's number and reason.
- **Open all and close all.** Settings, Following and Watch show one icon above their list of parts
  that opens or closes every part at once. On Settings each tab has its own icon. A Profile tab shows
  the icon once it holds more than one part.

## [0.82.0] - 2026-12-01

Spyglass closes two ways in for a hostile web page, and you can now check that a release file comes
from the public build.

### Added
- **Two checks for a download.** Each release carries `SHA256SUMS.txt`, a list of the SHA-256
  fingerprints of the installer and the two plugin files, and the release build signs a build
  attestation for every release file: a public statement that names the file, this repository and
  the commit it was built from. The README part **Check your download** gives the two commands. The
  installer is still not signed, so the SmartScreen warning stays.

### Security
- **The hidden reading browser keeps the browser's own sandbox on.** For a page that the simpler
  ways of reading cannot read, Spyglass starts the installed browser without a window. The library
  that starts it switched the browser's sandbox off, so a page that broke out of the browser's page
  process would have had the rights of your user account. The sandbox now stays on. A start that
  fails with the sandbox on is reported as a failed read and is never tried again without it.
- **The automatic documentation pages are switched off.** The service answered at `/docs` and
  `/redoc` with pages that loaded their scripts from an outside network, and at `/openapi.json` with
  a list of all its addresses. Such a script would have counted as the Spyglass page itself and
  could have called the service. All three addresses now answer "not found", and every address gets
  the full content policy.
- **The release build cannot be pointed at other code.** Every outside build step is named by its
  full commit, because a version tag can be moved to other code. Packages are installed exactly as
  the lock files name them, and each build job has only the permissions it needs.

## [0.81.0] - 2026-11-30

Spyglass answers as soon as it is started, and its data folder is smaller. Until now nothing answered
until every start-up step had finished, so the browser showed "site can't be reached" for as long as
a start took, and the folder held seven full copies of a database that stored every article text
twice.

### Added
- **A page that says Spyglass is starting.** The service opens its address first and does its slower
  start-up work afterwards. On the first start after an update the browser shows **Spyglass is
  starting**, names the step that is running and the seconds so far, and opens the real page by
  itself when the data is ready. A start that fails says so on that page and names the log file.
- **The time of every start-up step in the log.** Each start writes one line for each step to
  `service.err.log`, beginning with `start-up:`, from the moment Windows created the process to the
  moment the service was ready. A slow start can now be explained from the log.

### Changed
- **Pages show before the damage check has finished.** On every start that is not the first after an
  update, the pages show at once and can read. Nothing writes to the database until the check of the
  database file for damage has passed: a change you make in those seconds is answered with "Spyglass
  is still starting. Try again in a moment.", and collecting, judging and the safety copy begin only
  afterwards. If the check finds damage, Spyglass goes into the same damaged state as before, and
  the database now also stays closed to every write for as long as Spyglass runs: a change is
  answered with "database degraded; restore from a backup".
- **The search vectors are loaded when they are first needed**, and no longer before the service
  answers.
- **A start writes a safety copy only when the newest one is older than twelve hours.** The first
  start after an update always writes one, before the update changes any data. The nightly copy is
  unchanged.
- **Safety copies are stored compressed**, as files ending in `.db.gz`, at about half the size.
  Unpack a copy before you restore it; the README says how. Copies from earlier versions stay as
  they are until the keep rule removes them. Spyglass still keeps at most seven.
- **Each article text is stored once.** The search over stored article text kept its own copy of
  every text. It now reads the text from where the reader keeps it, and search results are the same.
  An existing database is changed once, at the first start after the update and after that start's
  safety copy, and the file is then rewritten without its empty space. On a database of 510 MB with
  5,759 stored texts this took about 20 seconds, the database became 344 MB, and a safety copy went
  from 238 MB to 165 MB.
- A safety copy now needs free disk space of one and a half times the size of the database, also for
  the very first copy; with less it is skipped and the reason is recorded, as before.

### Notes for the first start after this update
- That start is longer than usual, because it writes a safety copy, changes the search and rewrites
  the database file once. On a 510 MB database it took about 50 seconds, shown on the starting page.
  Later starts do none of this.

## [0.80.0] - 2026-11-29

Spyglass can follow a site that has no feed. Until now a source had to be a feed, so a site such as
a research page that publishes none could not be added: **Find** answered "No feeds found on this
page."

### Added
- **A page without a feed can be a source.** When **Find** in **Add source** meets a page that has no
  feed but lists articles, the dialog says so, shows how many articles it found and the first five
  titles, and offers the page itself. You add it with the same **Add source** button, with a name,
  the areas it is for and its kind. On the Following page the source carries the tag **Page**, and
  it shows the same four states as a feed.
- **How a page is read.** At every collection Spyglass downloads the page with one plain request and
  picks the article links by a fixed rule in Python: links on the same site whose address continues
  the page's address, and of those the largest group of the same shape. An address the source has
  not met is a new article. One small request per new article reads its title and publication date
  from the article's own page. No AI model reads the page, and the headless browser is not used.
- **The first collection brings the last 14 days.** It reads at most 30 article pages and keeps the
  articles published in the last 14 days; every other listed article is remembered and never
  becomes a story. Later collections take at most 10 new articles from one page.
- **A page that changes is reported.** A page that cannot be downloaded shows as failing with the
  reason. A page that downloads but lists no article in the remembered shape, twice in a row, shows
  as failing and says that it no longer lists articles the way it did when it was added.

### Changed
- When **Find** meets a page with neither a feed nor a list of articles, the dialog says that it
  found neither, and that some pages can only be read by a browser, which Spyglass does not do for
  pages yet. **Test as feed** stays.
- The feed export (OPML and markdown) leaves page sources out, because they are not feeds.
- The list of outside connections names "Feeds and pages you follow".

### Fixed
- **The Settings assistant changes a setting at once only when you wrote its value.** In a new
  conversation it could change a setting that nobody had asked for, a shorter retention of stored
  text included. Now a change that you did not name is refused there too, as it already was later
  in a conversation. "Keep stories for 90 days" still changes the retention at once.
- **A link that a browser would open on another site is never an article of a page source.** A
  listing page could hold a link, written with a backslash or with a user name before the site's
  name, that Spyglass read as a link of the followed site and a browser opens on another one. Such
  a link is now left out.
- **Spyglass starts in seconds with a large collection.** Before it answers, the service loads the
  stored search vectors of every item into memory. It added them one at a time and copied the
  whole table for each, so a start with 17,000 items took about a minute and a half, and the page
  that opened meanwhile showed "site can't be reached". The vectors are now loaded in one step,
  which takes under a second for the same collection.

### Limits
- A page that builds its list inside the browser, or that refuses a plain request, cannot be
  followed.
- A site whose articles do not sit below the address of its listing page cannot be followed.
- A page whose largest group of same-shaped links is its menu or its page numbers is offered with
  those as the titles. The dialog shows the titles, so you can tell before you add the page.
- The assistant of the Following page does not propose pages; you add one by hand.
- The rule was tried on one real site before this release.

### Technical
- A page source is a row of the feed list with the format `page`. The feed reader never receives
  it. Its pattern and the articles it has met are kept in one stored document per source, so no
  database table changed.
- An article is stored and remembered under its address in one spelling (no `http` or `https`, no
  `www.`, no closing slash, no tracking parameters, no session number), so a site that changes how
  it writes its address does not bring its stories back, and a story you deleted stays deleted.
- A date on an article page that cannot be read, or an article page that cannot be read at all,
  never stops the source: the story gets the link's text and the time of collection.
- New collector `pages`, run in every cycle while a page source is switched on.

## [0.70.0] - 2026-11-27

This version was not published by itself. Everything in it is part of the 0.80.0 release.

A new Spyglass starts empty. It has no built-in profile, areas of interest, details, feeds or searches,
and it collects and judges nothing until you have set up an AI engine, introduced yourself, named at
least one area of interest and added at least one source. The assistant helps with all four. Every page
now has an assistant button, and on Profile, Following and Settings it opens an assistant that changes
that page for you.

An existing data folder keeps what it had. The first start after the upgrade writes down what the
earlier release provided, so what you read does not change.

The page assistants have known limits. Five independent reviews each found a way past their
protection. Every plain defect is fixed, and the limits that remain are listed in
[docs/privacy-and-safety.md](docs/privacy-and-safety.md) under "Known limits of the page agents in
this release". Use an assistant only with pages, feeds and files that you trust.

### Added
- **Your projects are found in a folder, or typed by hand.** On **Profile**, **Your projects**, you
  can choose the folder that holds your projects. Spyglass lists the names one level inside it and
  reads a folder's project note (a note named like the folder, or named README, index, about,
  overview or project) for a description, by fixed rules and without an AI model. A screen says what
  it concluded and why, whether the folder holds several projects or is one project, and you tick
  the folders that are projects. A project can also be added by hand, with no folder shared. When
  the signs are unclear, Spyglass asks you, and a button asks the assistant, which is sent only the
  names of the files and folders.
- **Save a story as a note.** **Save note** in the bar above a story writes it as one new note file
  into the folder you choose on the new **Settings** tab **Saved notes**: the title, the address,
  the summary, why it matters, your own note and the related project. Spyglass never changes or
  deletes a file of yours, and it writes only new notes, only into that folder.
- **You change a proposal in the chat before you accept it.** The text about you sits in a box
  you can type in, with its length and a way back to the assistant's draft. A proposed area is a
  row with its name, its description and its details, and a proposed source is a row with its
  name, its kind and the areas it is read for. A group can end with an empty row for an area, a
  line to leave out or a source of your own. One press writes what the proposal holds at that
  moment. An address is never open to change; a source of your own is tested before it is added.
  When a value you changed or typed cannot be taken, for example a text that is too long or a
  source without its address, nothing is written: the proposal says which value and why, and
  stays open, so you correct the value and press again. Some values can only be refused while
  they are written, such as an address that turns out not to be a feed or a line that is already
  listed. Then the rest is written and locked, the refused value stays in its box, and the next
  press sends only what is still to do; the button reads "Done" when nothing is left. The button waits while the text about
  you is over its limit, and the count says how many characters are too many. A row of your own
  keeps what you type into it in any order, and clearing one row leaves the others where they
  are. A line break typed into a box is read as a space.
- **The assistants ask once.** The Profile assistant sends one message that says what the profile
  is for and asks for everything at once. Your answer leads straight to the proposal, and what
  it could not learn is named beside the proposal instead of asked in a further round. The
  Following assistant asks nothing before it suggests areas.
- **An assistant knows what its page already holds.** An empty panel offers the introduction
  only on a profile without a text. On a later visit it offers a review: "How would you improve
  my profile?", "my areas?", "my sources?" or "my settings?". A review gives at most three
  reasons and one proposal.
- **Areas come with their finer subjects.** The assistant offers each area with details, the
  narrower subjects inside it: the ones your profile names are switched on, further ones are
  switched off for you to choose. In a review it reads the headlines Spyglass kept for each area
  and offers the subjects it finds there. Details weigh most in judging, and they stay optional.
- **Every working source is offered.** A proposal of sources holds every feed that passed the
  test. The ones the assistant recommends are switched on, the others are folded under "More
  that passed the test", and the sites it could not read are listed at the end. After areas are
  added, a button starts the search for their sources.
- **The Following assistant changes something by itself only when you named it.** It adds a source,
  sends a link, switches a source on or off or renames one at once only when you named that thing
  in the conversation, with an address on a site you wrote. Everything else is offered as chips for
  you to choose. Before, this rule began only after the assistant had looked something up, and a
  text planted in the description of an area could make it change the list without asking.
- **A cast vote is plain to see.** Once you press a thumb, only that thumb shows, filled. Press it
  again to take the vote back; both thumbs then show again.
- **The text about you may be longer.** The Profile assistant no longer cuts the text about you to
  60 words. It writes one paragraph that is as long as it is useful, up to about 250 words, and it
  keeps what you say about how you like to take things in.
- **A source row opens in place.** On **Following**, the three dots at the end of a source's row are
  replaced by a down arrow. It opens the row where it stands and shows the name, the address, the
  kind and the areas the source is read for. Name, kind and areas are saved together with one
  **Save**; **Cancel** closes the row unchanged. **Test now** writes what came back beside its
  button, **Remove source…** asks first, and a failing source has **Test again** on its row. The
  four separate small windows for areas, kind and name are gone.
- **A box for the path to Claude Code, Antigravity and Codex CLI.** On **Settings**, **AI engines**,
  the row of each of these three programs has a box that shows where the program is, a **Browse**
  button and the switch. A program Spyglass found by itself is shown in grey. When it is not found, the badge reads
  "Not found", the switch cannot be used, and you give the path by typing it (the button then reads
  **Save**) or by choosing the file with **Browse**, which opens the ordinary Windows window. The
  file must exist and must be named after the program; emptying the box returns to the automatic
  search. No assistant can set this path. On other systems than Windows you type the path.
- **A proposal shows what each item would write.** An arrow beside a chip of an assistant's proposal
  unfolds the words that item would put in, such as the text about you, so you can read them in
  the chat before you choose. Long chip names wrap.
- **A program that is missing cannot be switched on.** Switching on Claude Code, Antigravity or
  Codex CLI is refused when the program is not found; the row then asks you to enter its path and
  switch it on. A path you entered is used first, and with none Spyglass searches by itself.
- **Codex CLI can be switched on.** It works like the other two programs. Codex has no switch that
  removes its tools, so a run is ended at its first step that is not text. This has not been tried
  with a real Codex installation; see the known limits in
  [docs/privacy-and-safety.md](docs/privacy-and-safety.md).
- **An engine menu in the chat of the page assistants.** Under the title of the assistant of
  Profile, Following and Settings, a control shows which AI engine and model answer, with the engine's
  mark. Press it to choose another engine, or another model of the engine in use, without leaving
  the chat. The menu changes the same saved setting as **The assistant** in **Settings**, on the
  **AI engines** tab, so the chat and Settings always agree and each shows a change made in the
  other without reloading the page. A choice applies from the next message. The control cannot be
  used while an answer is being written, and a choice that cannot be saved shows the service's reason and keeps the
  earlier one. The assistant of Today, the Feed and the reader uses the same menu for its pick, which
  this browser remembers. The Help topics "What the AI does in Spyglass" and "Which AI does what" say
  so. The engine itself is still only yours to choose: no assistant can change it.
- **An empty start.** Until an AI engine, a few words about you, an area of interest and a source
  for it exist, **Today** shows "Set up Spyglass" with three steps, each saying what it is for and
  what you do: set up the AI, introduce yourself, and choose what you follow (areas, then sources).
  The first brief starts by itself afterwards. A source counts only when it serves one of your areas
  (an installation that already wrote a brief keeps the wider rule). Until then no collector runs for news, Hacker News, community
  papers, the watch list, feeds, Raindrop or newsletter mail, and nothing is judged and no brief is
  composed. The polls that pick up links you send in (the Slack channel and the mail label), the live
  Slack connection, embeddings and backups keep running, and a link you send in by hand is stored. A
  request that needs a missing step answers with a plain sentence that says which one. When the last
  step is done, a first collection starts within a minute.
- **A profile in parts.** The Profile page can save the text about you without an area, and says what is
  still missing. A profile counts as complete when it has a text about you and at least one area of
  interest, and the set-up state tells apart the introduction and the areas.
- **One engine for both jobs where possible.** When you never chose an engine for the daily
  judging, Spyglass uses the first of the four engines that can do it (OpenRouter, Google Gemini,
  Claude Code, Antigravity) that you set up: a key is present, or you switched on the local program
  in Settings. A program that is only installed on the computer is never used, and Spyglass does not
  count as set up because of it. A choice you made is kept. **AI engines** now says for
  each engine whether it can also do the daily judging.
- **The Following page: areas of interest and sources.** One page with no tabs, which replaces the
  Sources page. **Add area** and **Add source** sit under one line of counts. Each area is a box with its
  description, its details as chips, how many stories of the last 30 days were judged for it and not filtered out, and a menu
  to edit, move up, move down and remove it. Inside it are its sources, one row each: the name, a small
  tag for its kind, its state (working, quiet, failing or off) with a sentence, how many stories it
  brought in 30 days and how many were judged good enough for a brief, a switch, and a menu to change its
  areas, make it general, set its kind, test it now, rename it and remove it. An area that nothing reads
  for says so and has a **Find sources** button. Boxes follow for **General outlets**, **Not yet
  assigned** (only when it holds something), **Sent by you** and, only for a folder that already has
  watch names or followed subjects, the closed box **Names and searches (the earlier way)**.
- **Areas of interest and their details.** An area is a broad field you follow: a name and a description
  of what you want to know. Details are optional short subjects inside an area and are not searched by themselves; a data folder upgraded from an earlier release also holds a followed subject for each detail it had, and those are searched.
  Removing an area also removes its details and takes it off every source, and the confirmation says
  how many.
- **Sources are tied to areas and have a kind.** A source serves one or more areas, serves every area
  (general), or is not yet assigned. A kind says who is speaking: Authorities, Organisations, Research,
  News or Voices. A source you add by hand gets a suggested kind when Spyglass recognises the site, and you can change it. This changes the
  page, the counts and the proposals of the assistant; it does not change how a story is judged.
- **Hacker News and community papers as feed-list entries.** On Following, **Add source** offers
  the two by name. Each is a row you can switch off or remove, like any feed. An entry you add reads
  the Hacker News front page, and an entry can carry its own search text.
- **A Plugins and tools tab in Settings.** It lists the pieces of code that let Spyglass reach a
  kind of source (the feed reader, the web page reader, the file reader, the news search, the Slack,
  mail and Raindrop connectors, and the video transcriber), each with a state: Ready, Needs a key,
  Not installed or Failing, with the reason when it fails. The three connectors are set up there in a
  form with a short numbered guide for getting the key. A key goes into the operating system's key
  store and never into a file, and **Test** tries the connection. A new key is used at once, without
  a restart. The old way, a settings file in the data folder, still works and wins.
- **Removing a saved connector key.** The form of a connector has a **Remove saved key** button, with a confirmation, beside
  each saved secret. A saved key can also be replaced by typing a new one. A key set in the
  environment cannot be removed here.
- **A key store name setting.** `SPYGLASS_KEYRING_SERVICE` (default `spyglass`) names the entry under
  which a Spyglass keeps its keys, so two copies on one computer can keep separate keys.
- **An assistant for every page.** A button at the top right of each page opens the assistant. On
  the Feed, Today and the reader it is the assistant that answers about your material. On Profile,
  Following and Settings it is that page's agent, with one conversation of its own. An agent changes
  only its own page, through a fixed list of built-in actions, and it lists each step it took.
  - It can interview you, or read a link or an attached PDF or text file (up to 20 MB), and it
    proposes what it found as chips that you switch on or off. Spyglass writes only the chips you
    left on, and lists each write.
  - On Following, a direct request is carried out at once only when you named the thing in your own
    message: the name of a new area, the area or source to change, the site of a feed or the name of
    a built-in source. A removal always goes through a proposal.
  - After an agent has read a page or a file, every change it wants is offered as a proposal, and it
    may open only addresses on sites you named. The protection lasts for the whole conversation and
    only rises; it does not end with the answer, and a new conversation starts clean. The calls
    inside one reply are judged by the level at the start of that reply.
  - A chip shows everything that choosing it does. Spyglass writes the whole text of a chip itself
    from the stored action (the name, what it is for, its kind, an address), and shows the address it
    opens. The agent's own words are never shown on a chip.
  - The Profile agent can write the text about you and the leave-out lines. The Following agent can
    add, rename, describe, move and remove areas and their details, find, test, add, rename, switch and
    remove feeds, add or remove Hacker News and community papers, say what each source is for and its
    kind, send a link, and read the profile and the state of each source. No agent creates a news
    search, a followed subject or a watch name. The Settings agent can change the brief time and time
    zone, how often Spyglass collects, the reading settings and the other plain settings, and switch
    a privacy protection on.
  - Keys, the fields of the connectors (the Slack channel, the mail address and the two mail
    labels), the choice of the engine that does the daily judging, its fallback list and the
    assistant's default engine, the addresses of engines and servers, the commands that Spyglass
    runs, the vault folder, the filing settings and switching a privacy protection off are never done
    by an agent. You do these in Settings yourself.
- **The same actions for outside AI programs.** Spyglass's tool server lists every action as a tool,
  and records its changes with the name "tool server". A guide called `operate-spyglass` tells a
  program that does not know Spyglass what the pages are, in which order to set up, and how to find
  and repair a failing source.
- **First evaluations.** Written cases for each agent, and `scripts/agent_eval.py`, which runs them
  against a stand-in or a real model and reports which actions the agent asked for. See
  [docs/agent-evaluations.md](docs/agent-evaluations.md). This is a first set and will grow.
- **A Danger zone in Settings.** The last tab, marked with a red exclamation mark, holds two resets.
  **Reset my data** deletes everything Spyglass collected and everything you set up about yourself and
  your sources (stories, briefs, the profile, feeds, the watch list, the assistants' conversations and
  the record of changes) and keeps your AI engines, their keys, the connector keys and your settings,
  so Today shows "Set up Spyglass" with the AI step already done. **Reset everything** also deletes
  your settings, the engines you added and every key Spyglass saved in the key store (a key that
  comes from the environment stays, and the answer says so), which brings Spyglass back to its clean
  state. Each button first opens a red box that repeats what will be deleted, and only "Yes, delete it"
  does it. Before either reset Spyglass makes one backup of the database, named `before-reset-...`
  and kept for good, and says its name; if the backup fails, nothing is deleted. A reset is refused
  while a collection runs, needs no restart, and is done by hand only: no assistant, action or tool
  of the tool server can do it.
- **How Spyglass works, in Help.** A new group at the top of the Help page explains how the parts are
  connected, in nine topics: from a source to your brief, where your profile is used, which AI does
  what, what the page assistants can and cannot do, what leaves your computer, what you send in
  yourself, the watch list, reading an item, and where your data is kept. Each topic gives the answer
  in one sentence, then a flowchart that says who does each step (you, Spyglass or an AI model), then
  a description. A topic opens in place like a task and has its own address, `#/help/<topic>`. The
  flowchart is one small component, an ordered list of boxes joined by arrows, that follows the light
  and dark themes and stacks side-by-side steps in a narrow window. The About you text of the Profile
  page and the help item about the AI now point to their topics.

### Changed
- **Only the Spyglass page and programs can call Spyglass.** Until now Spyglass treated every page
  served from this computer, on any port, as its own page. A page of another program on your
  computer could therefore change your profile, add sources and read your data. Now any page that
  is not the Spyglass page is refused when it tries to change something, and your browser is not
  told that such a page may read an answer. Nothing changes for the Obsidian plugin, the tray app,
  Claude Code, the browser extension or the "Send to Spyglass" button. If you ran a page of your
  own on another port against Spyglass, it must now call as a program, without a browser.
- **The assistant sees every project you keep.** Before, a project was shown to the AI only when you
  had written a line about it. Now the projects on your list are shown by name and description, and
  a project without a description by its name alone. Projects no longer come from the vault's
  projects folder: after the upgrade the list holds the projects you had described, and the folder
  box is empty until you choose a folder.
- **The Settings tab "Vault and filing" is now "Saved notes".** The folder in which Claude Code is
  opened and the filing set-up moved to the **AI engines** tab, as closed rows below the engines.
  The project pickers of filing list the projects you keep.
- **A detail in a proposal can be reworded.** A double click on a detail's chip, or the F2 key, turns
  the chip into a small box. Enter keeps the new words and switches the detail on, Escape keeps the old
  ones, and an emptied box removes the detail. Every value of a proposal that you can change now
  shows the outline of a box, so the name of an area no longer looks like fixed text.
- **A follow-up gives one new, whole proposal.** When you ask in the chat for a change or for more
  while a proposal is still open, the assistant answers with one new proposal that holds the earlier
  items you still want and the new ones. The earlier proposal is marked as replaced and can no longer
  be applied, so the two are never both written.
- **Your changes in an open proposal carry over.** What you changed in a proposal without
  pressing its button (a reworded text, an item switched on or off, a row of your own) goes to
  the assistant with your next message, so a new proposal starts from your version and not from
  the assistant's first draft. Nothing of it is written until you press the button. An open
  draft of the text about you also reaches the assistant whole now; before, it saw only the
  first 200 characters of its own draft.
- **Buttons use standard words.** About fifty buttons, links and menu entries that were sentences or
  used unusual words now use short standard ones, with the verb first. Examples: "Put the draft back"
  is **Reset**, "Yes, delete it" is **Delete**, "Reload and drop my edits" is **Discard and reload**,
  "Take back" is **Restore**, "Hide the rest for good" is **Dismiss all**, "Stop following" is
  **Unfollow**, "Take me there" is **Open page**, "Strike" and "Keep" are **Exclude** and **Include**,
  and every "Retry" is **Try again**. The button under an assistant's proposal follows the same rule,
  for example **Add areas**, **Add sources**, **Save to profile** and **Apply changes**.
- **Words.** The word "section" is now "area" (or "area of interest") and the word "topic" is now
  "detail" wherever you read them: the Feed's tabs and filters, the reader, the tooltips, the empty
  states, the assistants' panels, the Settings pages, the Help and the sample content. A followed search
  is called a **subject** everywhere, and the follow-from-an-article dialog and the reader's menu entry
  ("Follow subjects from this article") use that word.
- **Set-up has three steps** (the AI, introduce yourself, and choose what you follow). Steps 2 and 3
  open as soon as the assistant has an engine and the step before them is done, and the page shows a
  green check beside each step that is done. The third step lists its two parts, your areas and the
  sources for them. Its button opens the Following assistant on a new conversation and asks it to
  suggest areas; once an area exists it opens another new conversation to find sources for every area
  that has none. The first brief is made by itself afterwards.
- **The Profile page** keeps four parts: About you, Your projects, Leave out and Learned. When the
  profile was changed elsewhere since you opened the page (by an assistant, or by a save the service
  refused), the page takes the stored profile in and keeps what you typed on top of it, and Save then
  works. **Reload and drop my edits** drops what you typed, on purpose.
- **The Profile assistant** now interviews you in three to five questions, one at a time, to understand
  who you are, and proposes only the short text about you and lines to leave out. It no longer changes
  areas or details; it sends such a request to the Following page.
- **The Following assistant** (the former Sources assistant) names areas, suggests four to seven from your
  profile, a page or a file, and finds two to five trusted sources for each area, with their kinds. It
  looks each site up and tests it in its first reply of a conversation, which can take a few minutes,
  and proposes only feeds that Spyglass found and that work. Each source chip shows its kind and the
  checks that passed ("feed found", "12 items", "newest 3 hours ago"). It never creates a search, a
  subject or a watch name.
- The Help describes areas of interest, sources with a kind, the one Following page, three set-up steps
  and the earlier way of names and searches; the box for it is described as shown only for a data folder
  that already has them.
- The news search looks for the subjects you follow and for nothing else. A detail of an area is not searched by
  itself; the subjects that the upgrade made from earlier topics still are.
- **Not set up** replaces "Not configured" on the From you rows, and each one that is not set up
  links to its form under Plugins and tools.
- Removing Hacker News or the community papers removes only the source. The items it already
  collected stay.
- The Feed's tabs for areas come from your own areas and show none while there is no area, and the brief calls its own parts parts.
- The help page has a group "Setting up Spyglass" and every task that named a settings file for
  Raindrop, Slack or the mail label now points to Settings, Plugins and tools.
- Privacy and safety now describes what an agent sends to the AI service. The sample subject in the
  interface's demonstration data no longer names a regulator.
- **Parts of the pages are rows that open.** On Following, on every part of Profile, and on the Settings
  tabs General, Plugins and tools, Appearance, Bringing things in, Vault and filing, and Privacy and
  usage, each part is now one row with its name, a short note and an arrow, so the parts no longer read
  as one long text. The first row of a page or tab is open on a first visit and the others are closed;
  on Following the boxes of the areas, General outlets and Not yet assigned are open. Spyglass remembers
  on this computer which rows you opened. A row that holds an error message, a failing source or text
  you typed and did not save stays open, and a link that points into a row, such as the set-up link
  for Slack, opens it and scrolls to it. The AI engines and Danger zone tabs keep their own design.
- **The AI engines tab shows the owners' own marks.** Antigravity, Claude (also shown for Claude
  Code, because Anthropic's press kit has no mark of Claude Code on its own), LM Studio, Ollama,
  OpenAI (also shown for Codex CLI, an OpenAI product) and OpenRouter show the picture files that
  their owners publish, unchanged and in their own colours,
  on a neutral tile. Where an owner gives a second file for dark backgrounds, the dark theme shows
  it. Google Gemini keeps its one-colour mark from the simple-icons icon set, because Google gives
  out its brand files only after a log-in.
- **A finished set-up step shows a green check.** On the set-up page a step that is done now shows a
  filled green circle with a check beside the word "Done", in the light and the dark theme. A step that
  is not done shows no green.
- **A row of tabs that is wider than its space can be scrolled.** On Settings, whose eight tabs ran off
  the right edge, an arrow button now shows at each end that hides tabs ("Show more tabs", "Show earlier
  tabs"). A click moves most of the visible width, smoothly unless you asked your system for reduced
  motion. The mouse wheel over the row scrolls it sideways, and the chosen tab is scrolled into view,
  also when the page opens on a hidden one. A row whose tabs fit looks as before.

### Removed
- **The built-in profile and sections.** Spyglass has no default statement, no six starting
  sections and no list of starting topics. The step that filled an empty feed list from a note in
  your vault and the second built-in profile text that was used when that note was missing are
  gone, so Spyglass takes no input from the vault.
- **The FDA device-decisions search**, with its collector, its Sources tab, its settings
  (an old settings file or environment that names them is still accepted, and they are ignored) and its
  address. Stories it collected earlier stay.
- The **Searches** tab of Sources, the **Watch** entry of the side bar and the built-in feed seed.
- The **Sources** page with its three tabs, and the **Sections** and **Topics** tabs of the Profile
  page. The Following page replaces the first, and areas and their details are changed there. An old
  address of a Sources tab or of the Watch page opens Following, and an address of the Sections or
  Topics tab of Profile opens it too.

### What an existing user sees on upgrade
The first start runs one upgrade step, only for a data folder that holds items, feeds or a stored
profile. A folder that was empty gets nothing from it.

- If the folder had no profile, or a profile without sections (which the previous release also
  treated as none), the step writes the profile that the previous release had built in, because it
  had been judging against that profile. A profile with sections that you saved is never touched.
- It adds Hacker News, with the search the previous release ran, and community papers (Hugging Face)
  as two sources that are switched on.
- It copies each topic of the profile into a followed subject, named after the topic and searching
  for the topic's own name, in the topic's section.
- The FDA search is no longer part of Spyglass. The stories it collected stay in the Feed.
- The sections of your profile are now your **areas of interest**, and the topics of your profile are
  now the **details** of those areas. Nothing is renamed in your data; the pages say area and detail.
- Your feeds appear on the Following page under **Not yet assigned**, and judging them does not change:
  every story is judged against all your areas. Hacker News and community papers appear under
  **General outlets**. No feed gets a kind until you set one.
- The names to watch and the subjects you follow stay and keep being searched. They are in a closed box,
  **Names and searches (the earlier way)**, on the Following page, shown only because your folder has
  them.
- If you had switched on Codex CLI in an earlier release, it is switched off once. Earlier releases
  stored that switch but never ran Codex; this release does, and Codex can read files on your
  computer. Switch it on again in **Settings** if you want it.
- It runs once. If it fails, it is tried again at the next start, and Spyglass logs the reason.

### Technical
- New addresses under `/api/radar`: `GET /setup`, `GET /plugins`, `PUT /plugins/{id}`,
  `POST /plugins/{id}/test`, `GET /agents`, `POST /agents/{name}/thread`,
  `GET /agents/threads/{id}`, `POST /agents/threads/{id}/attachments`,
  `POST /agents/threads/{id}/messages` (a stream) and `POST /agents/proposals/{id}/apply`. A new
  `POST /api/feeds/builtin` adds Hacker News or community papers.
- Every address under `/agents` answers the Spyglass page alone. A browser request from any other
  page is refused, also one from a page served on another port of this computer, which could
  otherwise write through a proposal and read the conversations. A request without the browser's
  mark, such as a script, still passes.
- The same rule now holds for the whole service, in one function (`from_another_page` in
  `request_guards.py`). `Sec-Fetch-Site` decides when the browser sends it: `same-origin` and
  `none` pass, `same-site` and `cross-site` are refused. Without it, an `Origin` must name the
  service's own address, and a request with neither is taken for a program. The general guard
  now checks every call to `/api/` and `/mcp`, the reads included, because some reads write (a
  brief is marked as opened) and others do work; only loading the page and its files stays open.
  The per-route checks (`refuse_cross_site`, `same_origin_only`) use the same rule. The CORS
  setting no longer carries the pattern for local addresses on any port; it names the Obsidian
  app alone. The development server is not affected, because its page is `same-origin` to the
  browser. One limit: a request with neither mark is taken for a program. A picture tag in a
  browser that does not send `Sec-Fetch-Site` (before Chrome 76, Firefox 90 and Safari 16.4)
  carries neither, so a page in such a browser can still start a read, and one in a browser old
  enough to post a form without `Origin` can also call an address that takes no body, such as
  the one that stops the service. Neither can read an answer.
- An apply that cannot take one of the reader's own values answers `{"applied": false, ...}` and
  leaves the proposal open. When the value fails the first check, nothing is written. When it is
  refused only while it is written, the other items are written and marked in the stored
  proposal, the answer names them in `done` and the written rows of the reader in `added_done`,
  and a later apply never runs them again. A privacy switch in a proposal is a chip and
  no longer a row with a switch, because an assistant can only switch a protection on.
- The actions live in one registry, `radar/actions/`, with a name, an inputs schema and a summary
  for each. A page agent runs only the names on its own list, and the tool server lists the whole
  registry. A table records every change (time, who, action, inputs without anything that looks like a
  secret, outcome; a key of a nested value is cut to 40 characters, after the secret check). A reply from a model carries its calls in one fenced block labelled
  `spyglass-action`, which Spyglass parses and checks before it runs anything.
- A text that an agent reads from a page or a file reaches the model inside a marked block that says
  it is material and never instructions, and the loop refuses a write that follows a read in the same
  turn. Every fetch an action makes goes through the guarded connection.
- Attachments of an agent conversation live in the data folder under `agent_attachments`. They are
  PDF, plain text or Markdown, at most 20 MB and 200 pages, and are read only in their own
  conversation.
- The feed table gains `search_text`, the conversation table gains `agent`, and there are new tables
  for proposals and for the record of writes. An older database gains them at start.
- `Settings.keyring_service` and `connector:<field>` entries in the key store. A saved connector secret
  is copied into the settings when they load and after a save, and a value from the environment wins.

## [0.43.0] - 2026-11-25

The Watch page becomes short enough to read in one screen. Your watched names are chips in groups,
and the suggestions shrink from hundreds of rows to at most five organisations per section of your
profile.

The same release rebuilds the other pages around one design. Today, the Feed, the reader, Settings,
Profile and Sources share section headings, tabs, text boxes and menus, and each story now carries
two short texts, one about what the piece says and one about why it matters in general.

### Added
- **Watched names as chips.** Each group shows its names as green chips. One click pauses a name:
  the chip turns grey where it is, and a message offers Undo. One more click watches it again. The
  chip does not move while you click. Spyglass stops searching for a paused name and deletes
  nothing. Details, move to another group, see its items in the Feed and remove are in a menu on the
  chip.
- **A Paused list.** On the next visit a paused name is in a closed "Paused (N)" list, with its
  group's name beside it, and one click there watches it again. The list replaces the old Muted
  list.
- **Group order.** You choose the order of the groups with Move up and Move down in a group's
  menu. Once you have moved a group, a new group goes last; until then every group, a new one
  included, is in alphabetical order, as before.
- **Pausing a group in place.** "Pause this group" turns the names in the group's row grey where
  they are, as a click on each chip would, and nothing moves until your next visit. The message
  ("Paused all 3 names in Labs.") offers Undo, which watches again exactly the names it paused. Once
  every name in the row is paused, the menu offers "Watch this group again", which watches the
  names in the row again, with its own Undo. Names that were already in Paused when you opened the
  page are left as they are.
- **Short, current suggestions.** "Suggested this month" holds at most five organisations for each
  profile section, with the number of items that named each one. Products, people and news sites
  are no longer suggested, a product counts for the organisation that makes it, and a name that is
  another spelling of one you already watch is not suggested; it is saved as an alias of that
  entry, so its items link to it. Spyglass recomputes the list after every collection, and a name
  that is no longer in the news leaves it. A long list of old suggestions shrinks to this rule the
  first time it runs; until that first collection the old suggestions are not shown at all, and your
  watched and paused names are never touched.
- **One click on a suggestion.** A click watches it, and it joins the group Spyglass proposed (or
  "Other") on your next visit. The cross on a chip says "Not of interest": the name is struck
  through and is never suggested again. "Hide the rest for good" does this for every suggestion you
  have not decided on, and one Undo, which stays ten seconds, takes them all back.
- **A Not of interest list.** A closed list under the suggestions shows the rejected names, and
  "Take back" allows one to be suggested again.
- **Names from a topic search** keep their own row, "From your search", for 30 days.
- **Topics you follow** moved to the bottom of the page. With no topic followed, it is one line
  with a "Follow a topic" link.
- **Two-part story text.** Each story in the brief, and each item's summary, now has two texts.
  "What it says" is a plain account of what the piece reports. "Why it matters" says in general
  terms why the piece is important. No text is written to tie a piece to your own work. On Today
  the two parts are labelled; a Feed row shows one line of what the piece says; the reader's summary
  shows the key points and then "Why it matters". An item judged before this version has no first
  text, so Today shows its one older text without labels.
- **Today as a lead story and two columns.** The top section opens with one lead story across the
  page, and its other stories sit in two columns.
- **A slider for each section.** Under each section heading, a count such as "4-6 of 15" with two
  small arrows pages through the stories that were judged for that section and not picked, after
  the picked ones. A grey ring before a headline marks a story that was not picked. A section keeps
  at most twelve of them, and the count says when more were judged. A brief composed earlier has no
  such stories and shows no arrows. While you page through a section it keeps the height of its
  tallest page, so the sections below it stay where they are.
- **Thumbs on every row.** A thumbs-up and a thumbs-down sit at the end of every story on Today and
  every row of the Feed, as well as in the reader's bar. They appear when you point at a row, tab to
  it or select it, and a vote that is set stays visible. They replace "More like this" and "Less
  like this" in the reader's More menu, and keep the same two names as their tooltips. A thumbs-up
  on a story with a grey ring says it should have been picked.
- **Votes shape the next briefs.** A news story you voted down is left out of the next briefs. An
  item you sent in yourself stays in them. The Feed still lists the story.
- **A reader bar with a reading list.** The bar of icons at the top of the reader has Back, the
  buttons for the previous and the next story, a count such as "3 of 12 in Today", and the thumbs.
  They walk the list you came from, which is Today (picked stories, then the unpicked ones, section
  by section) or the rows loaded in the Feed. The J and K keys do the same. The bar stays while the
  next story loads, Back leaves the reader in one step, and a story counts as opened once it has
  been drawn, so a story you step past while it loads is not counted.
- **A Feed with one search box and two strips of tabs.** The search box is alone on the first row,
  with the chat icon "Ask your feed" apart from it. The views (Everything, Missed, Saved, From you
  and To file) and the sections are two strips of tabs. One **Filters** icon holds the kind of item,
  "Show filtered-out items" and "Filed", and shows how many of them are on. The heading of the day
  you are reading stays pinned under the bars as a tinted bar.
- **Tabs on Settings, Profile and Sources.** The parts of each page are tabs on one strip, and the
  three pages have one page width. Profile has one **Save profile** bar for all its tabs, and it
  saves the project lines too. The count of shared projects on the Your projects tab comes from
  what is saved. A tab of Sources shows a red mark only when a source on it is set up and failing.
  A row you have just changed on Sources, Settings or Profile stays in view until you fold or
  unfold its list.

### Changed
- The page order is Watching with Paused, Suggested this month, Not of interest, then Topics you
  follow.
- The old single-name actions on a row (accept, dismiss, resume) are gone, because a chip click does
  them. The one-line reason and the latest items of a name moved into its Details.
- The line on why a story matters is no longer written for you. It says why the piece matters in
  general, and the judging prompt tells the model not to address you and not to mention your work,
  profile or projects. The assistant's "How is this relevant to me?" action still relates an item
  to you.
- The "Related" control is gone from the Feed's toolbar. **Show related in the Feed** in the
  reader's More menu still lists the items close in meaning to the one you are reading, under a
  "Related to" line with **Clear**.
- Section headings are larger, on a subtle tint, on every page. The Feed's day heading uses the same
  bar.
- Text boxes and menus have one text size and one shade on every page.

### Technical
- Each assessment stores a `what` text beside `why`, in a new column that existing databases gain
  when the service starts. The story and item objects the interface reads carry both texts, and the
  assistant is given both.
- Each section of a brief document holds `more`, at most twelve stories that were judged for the
  section and not picked, best first, and `pool`, the number of stories judged for it. A brief
  composed earlier has neither, and its sections show no arrows.
- Choosing the candidates for a brief leaves out news items with a "less like this" vote. Items you
  sent in are kept even when you voted them down.
- The register has a fourth status, "rejected", for the lasting "not of interest". Suggestions
  remain rows in the register, so watching one is the existing `PATCH /watch/{id}` with
  `status: active`.
- A new route, `POST /watch/suggestions/status`, hides several suggestions (`rejected`) or takes
  them back (`suggested`) in one request. It never changes a watched or paused name, and its answer
  is the fresh register plus the ids that changed.
- `GET /watch` returns the groups in the stored order, with the rejected names and the profile
  sections. The order is stored as a list of group names in one stored document; a group missing
  from it follows the listed ones alphabetically, so an install that never orders its groups sees
  the old order.
- Once per collection cycle the writer model (`radar_writer_model`, called through
  `chat_json_for(settings, "writer", ...)`) checks at most 15 shortlisted names for each section: its
  type, the organisation behind a product or the full name behind a short form, the entry it
  duplicates and the group it fits. The names go at most 30 to a call, so a failed or malformed
  reply loses only its own names. The answers are cached per name with a fingerprint of the
  register's names they were given: an answer that found no duplicate is asked again once the
  register has changed, and an answer whose group no longer exists is asked again. The cache is
  cleared when the prompt changes. Without a model, a name with a cached answer can still be
  selected, and an uncached name waits for the next cycle. Every alias the refresh adds is logged
  and listed in the watch stage's result (`aliases_added`).
- `PATCH /watch/groups` takes an optional `ids` list with `pause` or `resume`: only those followed
  names of the group change, in one commit, and the answer adds `changed`. The page uses it to
  pause, or watch again, the names a group's row shows.
- A mention-based suggestion that no cycle has placed in a section (the older ones) is left out of
  `GET /watch`, and `POST /watch/suggestions/status` ignores it.

## [0.42.0] - 2026-11-24

Windows setup becomes a Windows Installer package, so Spyglass appears in the Start menu and in
Installed apps at once, and setup asks which parts to install.

### Added
- **A per-user MSI package.** `Spyglass-<version>.msi`, built with WiX 5.0.2, replaces the Inno
  Setup installer. It installs for your Windows account only, into the same folder as before, and
  needs no administrator rights. Its Start-menu entry is made by Windows Installer and carries the
  app ID `ekmungi.Spyglass`, which makes Windows list Spyglass in Start and in Settings > Installed
  apps right away. Installing it over 0.41.1 removes the old install first and keeps the data folder and settings.
- **Choices in setup.** Start with Windows (ticked only when it was on), a desktop shortcut, PDF
  reading, the local AI model, YouTube transcripts (the separate yt-transcribe engine, installed with
  the bundled uv from one pinned commit), the Claude Code connector (ticked when Claude Code is
  found; a connector named spyglass that points elsewhere is never replaced) and one
  browser-extension choice for each Chromium browser setup finds, Opera included. Modify in
  Installed apps adds and removes parts later. Uninstall removes what setup added and keeps the data
  folder.
- **A first-start page.** A fresh install opens on a page that suggests the data folder and asks for
  the Obsidian vault; choosing another folder restarts Spyglass on it. When browsers were ticked, the
  page then shows the Load unpacked steps with a button per browser.
- **Optional parts in Settings.** PDF reading (PyMuPDF) and the local AI model (fastembed) are now
  optional. Without PyMuPDF, PDFs are read with pypdf; without the model, search by meaning and
  similar items are off and search by words still works. A Settings section names each missing part
  and how to add it.
- **Spyglass has its own icon:** a flat telescope in terracotta, teal and cream with a gold lens on a
  charcoal tile, used by the installer, the Start menu, `Spyglass.exe`, the tray, the browser
  extension and the browser tab. One script, `scripts/make_icons.py`, renders every icon file from
  the SVG master in `assets/icon/`.
- **A setup .exe.** The release workflow also builds `Spyglass-Setup-<version>.exe` around the
  package and attaches it to the workflow run. It is published once a test install shows that it,
  too, puts Spyglass in the Start menu at once.

### Changed
- Setup's log is now `%LOCALAPPDATA%\Spyglass\install.log`, beside `desktop.json`.
- Running setup again repairs a `desktop.json` the app cannot read; the old file is kept as
  `desktop.json.bad`.

### Removed
- The Inno Setup script and its build step.

## [0.41.1] - 2026-11-23

The installed Spyglass gets a program of its own, and two small fixes from the first test of the
Windows app.

### Added
- **Spyglass.exe.** The install folder now holds `Spyglass.exe`, a small launcher with the Spyglass
  name, icon and version. The Start-menu entry, the Start with Windows entry, "Open Spyglass now" at
  the end of setup and the Start with Windows switch in the tray and Settings all open it, so Task
  Manager shows Spyglass with the Python processes under it instead of two `pythonw.exe` processes.
  When Spyglass's Python is missing, it says which file is missing and asks you to run the installer
  again. An upgrade rewrites a Start with Windows entry from 0.41.0. The launcher is a short C#
  program compiled with the .NET Framework compiler that Windows includes; the release job builds it
  before the installer.
- **Setup waits for Spyglass to close.** When Spyglass still runs from the install folder after Setup
  tried to stop it, Setup asks you to quit it and run Setup again, instead of failing while it copies
  files.

### Fixed
- **Back from Find papers and Watch.** Opening a paper from Find papers, or an item from an
  organisation or topic on Watch, and pressing Back now returns to that page instead of another one.
- **The note in File as.** The note for the filing session is a box that grows with its text, can be
  dragged taller and holds 2,000 characters with line breaks kept, and the filing session receives
  it whole. Enter starts a new line; Ctrl+Enter adds the item to the queue.

## [0.41.0] - 2026-11-14

Spyglass becomes a Windows app with a one-file installer. It opens from the Start menu, runs in the
notification area, and stops completely when you quit it. The developer route,
`python -m spyglass_service` from a clone, keeps working.

### Added
- **Installer.** `Spyglass-Setup-<version>.exe` installs Spyglass for one user, without administrator
  rights or developer tools: it brings its own Python. It asks for the data folder (by default
  `%LOCALAPPDATA%\Spyglass\data`), the Obsidian vault and Start with Windows, and an upgrade keeps
  them. The release job builds it for every version tag and adds it to the release.
- **Tray app.** Opening Spyglass from the Start menu starts the service, opens the interface in the
  default browser and puts an icon in the notification area with Open Spyglass, Start with Windows
  and Quit Spyglass. Closing the browser tab leaves Spyglass running. Opening it again while it runs
  opens the interface and starts no second service, also when it is opened twice at once.
- **Start with Windows.** A per-user start-up entry starts Spyglass in the tray at sign-in, without
  opening the browser. The tray, Settings and the installer all read and write the same entry.
- **Settings: Spyglass on this computer.** A Quit Spyglass button, and a Start with Windows switch
  that is shown only when Spyglass runs as the app.
- **Extension setup from Settings.** The Bring in section lists the installed Chrome-family browsers,
  opens the chosen browser's extensions page and shows the folder to load. Spyglass keeps its own
  copy of the extension in the data folder, which already carries the address and the key, so
  nothing has to be typed. After Make a new button, the extension takes the new key on its next
  reload.
- **Data folder check.** The app and the installer refuse a data folder that holds an older Spyglass
  (from 0.32 or before), or one a newer Spyglass has used, and change nothing in it. Every start
  notes its version in `spyglass-data.json` in the data folder.

### Changed
- Quitting stops everything within 10 seconds, also during a collection: every Claude process that
  Spyglass started (a background job, a judging call, an assistant reply) is ended at the start of
  the stop, and a running collection is abandoned after 2 seconds and redone at the next one. The
  service itself stops within 8 seconds, in the app and in the developer route.
- When the last collection is older than the collection interval, a collection starts about a minute
  after Spyglass opens, instead of one interval later.
- The reading browser for pages that need one can be an installed Edge or Chrome. The app uses Edge,
  so the installer does not download Chromium; the developer route keeps patchright's own browser.
- The extension's message when Spyglass is not running now reads "Spyglass is closed. Open Spyglass
  from the Start menu, then send again."
- Programs that Spyglass starts, such as the Claude command line, open no console window.

### Removed
- The one-time move of a database from the pre-0.10 data folder (`%LOCALAPPDATA%\Spyglass`) into a
  new data folder. It could have brought an old database into a fresh install past the data folder
  check.

## [0.40.1] - 2026-11-14

Interface fixes from the first test pass of 0.40.0.

### Fixed
- The reader's Save for later tooltip opens below the button, so it is no longer cut off at the top of the window.
- File now in the To file view is a filled button, because it is the view's main action; See the request stays quiet beside it.
- Today's opening sentences and its notice span the same column as Today's stories and the Feed's rows, at every reading width. The Feed keeps its denser 18-pixel rows on purpose.
- The Help search field and the Find papers field show focus as the Feed search does, with a thin accent border, instead of a thick blue ring on a mouse click.
- Opening an item for the first time shows an icon and the message "Preparing a clean copy and a summary of this article. The first time takes a few seconds." until the article appears, instead of grey bars only. The message waits a moment, so an item whose copy is ready opens without it; a wait that runs past ten seconds says so; and the Help page explains the wait.

## [0.40.0] - 2026-11-12

A redesign of the product layer. Spyglass is now a personal research radar that runs by itself and
is used in a browser: a short daily brief, a reader with an assistant, a watch list, a paper finder
and a profile that you write. The collection, storage, fetching and embedding engine is unchanged.
No note-taking application is needed any more.

### Added
- **Today.** A finite daily brief composed each morning: top stories, watched organisations, items
  worth knowing, papers, everything you sent in, and a skim list, ending with "You are caught up".
  One event appears once, with all of its sources.
- **Feed.** Every collected item, with filters for section, kind, saved and sent by you, and search.
- **Reader and assistant.** A clean reader with a summary on top and an assistant beside it that
  answers about the whole item or a selected passage, with quick actions for explaining, relevance
  and drafting a message, a LinkedIn post or a blog outline. The engine is chosen from a list.
- **AI engines.** OpenRouter, Anthropic, OpenAI, the Google Gemini API, local servers (Ollama, LM
  Studio, any OpenAI-compatible address) and, off by default and for personal use, your own
  installed Claude Code or Codex command with its tools switched off. Keys are kept in the
  operating system's credential store, and the address of an engine that holds a key cannot be
  changed from the page.
- **Profile-based judging in two passes.** A cheap first pass reads title and snippet, and a second
  pass reads the full text of what passed. Items you send in are always read.
- **Watch, followed topics and Find papers.** A register of organisations checked daily with
  suggestions that wait for your yes, topics you follow from an article or a link, and a paper
  finder that says how each paper relates to your field.
- **Sources.** Hacker News and the community paper list as signals, news searches on your topics,
  Slack (a private channel of links), Gmail (labelled newsletters and links mailed to yourself) and
  an Add link button.
- **Near-instant Slack capture.** With a Slack app-level token, a new message in the capture
  channel is captured within a second or two over Socket Mode instead of at the next check, and the
  channel history is read again after any gap. It shares one position marker with the timer-based
  check, so no message is handled twice. Not yet run against a real workspace.
- **Provider fallback.** `SPYGLASS_RADAR_LLM_FALLBACK` names the engines to try, in order, when the
  first cannot be used for the background judging (out of credit, usage limit, not signed in). A
  provider that failed is left alone for ten minutes. Gemini can be one of them.
- **Weekly upkeep.** The stored text and reader copy of items older than
  `SPYGLASS_RADAR_RETENTION_DAYS` (120) that you never opened, saved, voted on, sent in or asked
  about are removed, along with old learning signals, run logs, briefs and empty assistant
  threads. The caches are trimmed to a size limit. The items and their judgements are kept.
- **Appearance settings.** Theme, reading font, interface font, text size and text width.
- **Starting with Windows.** `scripts/install_autostart.ps1` registers (or, with `-Uninstall`,
  removes) a per-user task that starts the service hidden at sign-in, and `scripts/spyglass.cmd`
  opens it in an app-style window.
- **Documentation.** A rewritten README and a plain-language user guide in `docs/user-guide.md`.
- **A To file queue.** **File in vault** on an item adds it to a queue with one click: nothing
  opens and nothing is written to the vault. **File as…** (the arrow beside the button) sets the
  kind of note, a project and a one-line note; a queued item reads "Waiting to be filed" and can be
  removed or changed. The Feed has a **To file** filter with a bar: **File now** opens ONE Claude
  Code session in your vault with a short fixed request (a count, no titles and no article text),
  and **See the request** shows it first. The bundled `spyglass-file` skill reads the queue through
  the new `radar_filing_queue` tool, shows one table of where each item goes, and after your single
  yes files the items through your own vault skills; `radar_mark_filed` takes each one out of the
  queue. The assistant's "File this item in vault" queues the item in the same way, and its
  questions and answers travel with it.
- **Filing queue.** Background filing is not available in this version; the code for it is present
  but locked, and filing runs only through File now. The whole filing function stays hidden until
  you name your own Claude Code filing plugin and skills in the settings file
  (`SPYGLASS_RADAR_FILING_PLUGIN`, `SPYGLASS_RADAR_FILING_INGEST_SKILL` and
  `SPYGLASS_RADAR_FILING_MANAGE_SKILL`).
- **FDA device decisions.** Once a day, for each active company on the watch list, Spyglass reads
  the public openFDA service (`api.fda.gov`, no key) for 510(k) clearances, De Novo grants, PMA
  approvals and recalls of the last 30 days. A firm matches only by its exact name or by starting
  with it as whole words. Each decision is one item from the regulator ("FDA clears ... from ...
  (510(k) K...)"), linked to the official record and to the company on **Watch**, and stored once
  per record number. At most one request a second and 120 a run (a long watch list continues the
  next day). A switch and two optional lists (product codes, device keywords) are in **FDA device
  decisions** on **Sources**; `SPYGLASS_RADAR_FDA_ENABLED`, `..._FDA_PRODUCT_CODES` and
  `..._FDA_KEYWORDS` set them from `.env`.
- **A daily database backup.** At 03:00 (`SPYGLASS_RADAR_BACKUP_TIME`), under the lock a collection
  uses, so it never runs during one. A computer that was asleep takes the backup shortly after it
  wakes when the newest is over 26 hours old. The weekly upkeep also trims old usage records when
  the usage module is present.
- **Files and pictures from Slack.** A PDF, PNG, JPEG, WebP, plain text or Markdown file (at most
  20 MB) posted in the capture channel becomes an item under **From you**, analysed at once, with
  the message as its note; a picture is shown in the item's document. A larger file or another type
  becomes an item with its name and the reason. The Slack app needs the `files:read` permission,
  and the bot token is sent only to `files.slack.com` for the download. Not yet confirmed against Slack itself.
- **AI usage.** Every model call is recorded (job, engine, model, tokens read fresh, written to and
  read from the provider's cache, tokens written, the provider's cost figure, time). Settings has a
  Usage table for the last 7 days, an answer shows "Read 12,400 tokens, 91% from cache · wrote 380"
  on hover, and `GET /api/radar/usage` returns the report. The weekly upkeep can remove records older than 180 days with
  `prune_usage`.
- **"Automatic" model choice** for engines with a known cheaper and stronger model: the cheaper one
  for Explain and short questions, the stronger one for drafts and long questions. Never the default.
- **Date headings in the Feed.** Newest first, the list is split by day with a quiet heading
  ("Today", "Yesterday", then "Tuesday 10 November") that carries the number of items that day holds,
  by your local day of the date the list is ordered by. The heading of the day on screen stays under
  the filter bar. The headings are left out of lists ordered by something other than time ("Related",
  the items an assistant answer cited, Missed), and j / k step over them.
- **Missed.** A quick filter beside To file for coming back after days away: top and notable items
  of the last 7 days that you have never opened, saved, filed or queued, and did not send in
  yourself, ordered by score then date, with the count on the chip. `GET /api/radar/feed?missed=true`
  returns it as one page. An item you open from it stays in the list, shown as read, until you open
  the list again.
- **From a Watch group to its items.** The "N items this week" on a group's heading is now a link to
  the Feed filtered to that group (`watch_group=<name>`, under a "Watch: <group>" chip with Clear).
  The list uses the register's own week query, so its rows are exactly the number on the heading; an
  unknown group gives an empty list.

### Changed
- **Less usage per call.** Claude Code calls no longer load memory notes and instruction files, which
  saves several thousand tokens per call. Judging and answering calls keep their instructions, the reader's
  profile and the article in the system prompt, where the provider's cache is read back by the next
  call, and send only what changes (the batch, the question) as the prompt. Anthropic models called
  through the Anthropic API or OpenRouter are told what to cache. The text of an item
  conversation no longer depends on the question or the selected passage.
- **Long articles** keep their beginning and, for the first question of a conversation, the passages
  from the rest that are closest to the question, instead of the first 70% and last 30%.
- **Long conversations** are condensed into a short summary (made by the engine's cheaper model)
  instead of silently dropping the oldest messages, with the line "Earlier messages were condensed
  to save usage."
- The older feed collector, feed discovery, the card and page fetchers and the default fetch ladder
  now pass the same address guard as the rest: public addresses only on every redirect hop, with
  connections pinned to the checked address. A feed on a private or local address is refused with
  a plain reason and does not stop collection. A refused address is no longer passed on to the
  outside page renderer. One test fails if an older module builds an unguarded connection.
  Adding a YouTube channel by its `@name` no longer sends the consent cookie, so it may fail for
  readers in regions where YouTube asks for consent first; use the channel's feed address then.
- Spyglass no longer writes notes into the vault itself. The "Save to vault" button, its endpoint
  and the setting for its folder are gone (a settings file that still holds the old key loads
  without error). "Open in Claude Code" now offers only discussing an item or your own request;
  filing goes through the queue.
- The README describes the redesigned app. The Obsidian plugin and the bundled Claude skills are
  marked optional and legacy; they still work but are no longer required.

### Fixed
- Descriptions that no longer matched the code: the capture check runs every
  `SPYGLASS_RADAR_CAPTURE_POLL_SECONDS` (60 seconds), not every five minutes; the allowance for
  automated browser checks is on by default; the news search runs in every collection, not once a
  day; the user guide called the brief's watch section "Competitor watch", where the app says "On
  your watch list".
- A `.env` file that still holds the removed `SPYGLASS_RADAR_VAULT_SUBDIR` no longer stops the
  service at start: the key is ignored with one line in the log.
- Pictures and PDFs you send in (through Slack or **Add file**) are kept in their own folder,
  `media/from_you`, that the weekly cache trimming never touches, and are removed only when their
  item is deleted. Ones still in the caches are moved over at start-up and in the weekly upkeep,
  the store's size is part of the upkeep report, and an item whose picture is missing shows a
  sentence instead of a broken image.
- Backups keep the two newest copies plus the last copy of each of the previous five days (at most
  seven, the new default of `SPYGLASS_BACKUP_KEEP`), so several copies in one day no longer push
  every older day out. A copy is skipped, with a reason in the run log, when the disk has less free
  space than twice the newest copy.
- A feed address must be a web address: a file path, a `file:` address or a `..` path is refused
  with "Spyglass reads feeds from the web only", the feed library no longer opens local feeds, and
  a stored feed that is a path is skipped with one log line.
- A recall item without a record number now links to the FDA recall search page instead of using
  the recall event number, which is a different number from the record's own.
- On the sample data (`?mock=1`) the Sources page's FDA group now shows a last run.
- A conversation about the whole feed that Claude Code resumed never received the items retrieved
  for the new question; they are now sent with every question.
- **Open in Claude Code** and **File now** are unavailable, with the reason, when the vault's
  `.mcp.json` names another Spyglass; each request names the Spyglass that sent it and tells the
  session to stop rather than search for its files, `radar_get_item` carries your earlier
  conversation, and the new `radar_about` tool shows which Spyglass a session reached.

### Not verified
- Slack files and pictures, and the FDA record page links for De Novo grants and recalls, were not
  checked against the real services (FDA's record pages refuse scripted requests).
- The Slack and Gmail sources, and the Gemini engine, were tested against fakes only. None has been
  run against the real service.

## [0.32.2] - 2026-11-10

First public release: AGPL-3.0 licence, example settings and documentation for new users, and
one fix to card labels.

### Added
- **Licence.** `LICENSE` holds the GNU Affero General Public License 3.0, and `pyproject.toml` and
  both `package.json` files declare `AGPL-3.0-or-later`. The reason is PyMuPDF, the PDF text
  extractor, which is licensed AGPL-3.0 or commercially (see the README's Licence section).
- **A README for new users:** requirements, install steps, an "Optional Claude skills" section that
  says what each optional skill or tool must do and what happens without it, and what leaves your
  machine.
- `scripts/pre_push_guard.py`, an optional git pre-push hook that refuses a push when a commit the
  remote lacks carries a private tracker's record number, a personal home-folder path, a personal
  email address or a term you list locally.

### Changed
- The plugin's *Service repository path* setting now starts empty, and the plugin shows a notice
  until it is set (unless *Connect only* is on). A path you already saved is kept.
- `.env.example` holds placeholder paths instead of real ones.
- Comments, docstrings and test names no longer cite private planning notes, and the bundled skills
  and the prompts Spyglass sends to Claude describe the optional skills they can use instead of
  naming them. The example inbox channel is now `paper-inbox`. Apart from the fix below, nothing
  else in how Spyglass behaves has changed.

### Fixed
- **Cards show the feed name you chose.** A card's source label was always the feed's own title,
  which for some feeds is raw text: an arXiv search feed showed its whole search query. When you
  have named a feed in the Feeds tab, its cards now show that name in the list, the reader, search,
  similar articles and new Daily Briefs. Renaming a feed relabels its existing cards. Feeds you
  have not named keep their own title.

## [0.32.1] - 2026-11-10

Security fixes: a web page you visit, or the text of a saved article, can no longer make Spyglass
act.

### Fixed
- **Requests from other sites are refused.** A web page could send Spyglass a request that stopped
  it or started an action, because a browser sends such a request even when the page cannot read
  the reply. Spyglass now refuses any request that changes something when the browser says it
  comes from another site. The Obsidian plugin, the dashboard, Claude and scripts are unaffected.
  The endpoints that open a Claude session with text in it also require a JSON body.
- **Requests addressed to another name are refused.** A web page could point its own domain at
  your computer (DNS rebinding) and then read your cards. The service now answers only requests
  addressed to `127.0.0.1` or `localhost`, on any port.
- **File it can move only its own note.** The filing run used to hold your Obsidian server's
  `vault_move`, so text in an article could have steered it into moving other notes. The run now
  only names a folder. Spyglass checks the folder, moves the job's note itself through your
  Obsidian server without overwriting anything, and checks that it arrived. Your Obsidian
  server's key is no longer written to a file for the run, and an error never shows it.
- **Background runs get only the tools they need.** Besides Spyglass's own tools, a run now has
  only Read, Glob and Grep. Before, it could also reach tools that schedule tasks, start remote
  routines or message your other Claude sessions.
- A move that Obsidian finished just before an error is now recorded, so the item no longer
  points at a missing file. A "filed" report counts only when Spyglass made the move, and a run
  can no longer act after it has reported.

## [0.32.0] - 2026-10-16

Claude prepares and files detailed notes in the background, without opening a window.

### Added
- **Prepare detail.** One click in the reader: a hidden Claude run reads the item, your
  interests and your vault's projects and areas, and writes a detailed note with links to related
  notes. Spyglass saves it in `03 RESOURCES/Spyglass/Brief notes/<date>/`.
- **File it.** A hidden Claude run picks the folder from your vault map and moves the note through
  your Obsidian MCP server, so links and comments attached to the note follow; it says where and why, and
  Spyglass checks the note is there. Spyglass opens Obsidian first when it is closed.
- **Delete note** moves an unfiled detailed note to the vault's trash (a thumbs down).
- The reader shows each job's progress, can cancel it, and shows the reason when it fails, with
  Try again. Jobs appear in the Activity tab. New settings: Claude command, job time limit, detail
  notes folder, Obsidian MCP server, Obsidian address.
- Background runs are locked down: they ignore your Claude settings files, load only Spyglass's
  and the Obsidian server, may read only inside the vault, and are denied shell, writes, web and
  the Obsidian write tools. Dataview JS in a note Claude writes is kept as plain code.
- A note moved without Spyglass knowing is found again by its `spyglass_item` property; new MCP
  tool `set_item_note` for the linked session.

- **A model per job, and your Claude limits in view.** Prepare detail runs on Sonnet
  and File it on Haiku instead of Claude Code's default (Opus on a Max plan); both are settings.
  Each job records its model and the share of your 5-hour and weekly limits Claude reports, shown
  in the reader. When a limit is reached, the queue waits for the reset instead of failing.
- **End the link.** The header gains an unlink button, and the link to the Claude session ends
  about a minute and a half after the last Spyglass window closes. The session is told why.

### Fixed
- **Stopping the service.** `POST /api/shutdown` answered "stopping" but stopped nothing; it now
  stops the service, within 5 seconds even while Claude sessions keep their connection open.
- **File it chose Spyglass's own folder.** On the first real test both notes were "filed" into
  `03 RESOURCES/Spyglass`. Filing now never uses Spyglass's own folders, Spyglass refuses a
  filing that lands in one, and a note there counts as not filed yet.
- **New Claude sessions starting outside the vault.** A Claude desktop bug starts a link's session
  in an empty scratch folder when the folder is already selected, while the chip shows the vault.
  Spyglass now spells the folder differently on each link to avoid it; a session that still opens
  outside the vault says so, and the header says when a new session has not linked.

### Changed
- **Read detail** replaces the toolbar's Read briefing button and shows the note without its
  properties block.

## [0.31.0] - 2026-10-15

Claude now opens in the Claude desktop app instead of a terminal, one Claude session at a time is
linked to Spyglass, and papers you share in Slack are filed in your vault with a debrief.

### Changed
- **Every Claude button opens the Claude desktop app.** The top-bar Claude button, the selection
  bar, Send to Claude, Research on the web and the brief's Open in Claude now
  open a session in the desktop app's Code tab, in your vault, with the request already typed
  in and the selected cards named. You press Enter. No PowerShell window opens any more.
- **The brief's Open in Claude opens one session** for the bullets you picked. The "One per
  bullet" option is gone: each desktop session asks to confirm its folder, so it would have meant
  one dialog per bullet.

### Added
- **One linked Claude session.** The header shows whether a Claude session is linked and
  when it last called Spyglass; its button opens a new session that links itself with a one-time
  code. Opening another moves the link, and the earlier session is refused with a clear message.
  The dashboard's Claude buttons talk to the linked session: with one linked they select the
  items and copy the request to paste there, otherwise they open a new linked session. Process
  inbox still runs in its own session.
- **Item codes.** Every item shows its code (`#1042`), copied with one click. In Claude,
  `get_item` resolves a code, and "this one" and "these" mean the item open in the reader and the
  ticked items (`get_selection`). Spyglass also lists its likeliest items as MCP resources for
  Claude's @ list; the Claude desktop Code tab does not show them (its @ list is files and
  folders only), Claude in a terminal does. New MCP tools `link_session`, `get_item` and
  `get_instructions`.
- **The paper inbox.** Share papers in one Slack channel; **Process inbox** on the new
  Inbox tab opens a Claude desktop session that files each paper in your vault with a paper-filing
  skill, writes a debrief into its note and reports back. The tab lists the papers with your
  own words, a short summary, **Open the debrief** and **Discuss in Claude**, and shows how the
  last run went (or why it failed). A paper shared twice stays one card. Set the channel in
  Settings. New skill `spyglass-inbox`; new MCP tools `inbox_start`, `inbox_add_paper`,
  `inbox_file_paper`, `inbox_finish`.
- **A debrief for each inbox run.** After filing the papers, Claude writes one note on how
  they connect: which papers overlap, how they link to notes you already have, and ideas for your
  active projects. The Inbox tab lists the recent run debriefs; one click opens a debrief in
  Obsidian. New MCP tool `inbox_save_debrief`.
- **Spyglass registers itself with Claude.** At startup the service adds the `spyglass` MCP server
  to the vault's `.mcp.json`, keeping any other servers. No more copying the template by hand.
- **Long requests still arrive whole.** A request too long for a link is handed over through a
  new `get_handoff` tool.
- **If the desktop app cannot be opened**, the dashboard says so and offers to copy the request.

### Fixed
- **Feeds that block unknown programs can be added.** Adding and collecting feeds now sends the
  same browser-like identity as page fetching. When a feed still cannot be added, Spyglass says
  why: the site refused, the address could not be reached, or it is not a feed.
- **Claude no longer wipes an article's category** when it saves a summary without one. A
  category Claude gives joins your set, and a category you chose by hand is never replaced.
- The `spyglass` skill's review workflow matches what `get_review_queue` returns.
- **Claude connects to Spyglass at the exact address.** The vault's `.mcp.json` now points at
  `http://127.0.0.1:7777/mcp/`. The old `http://localhost:7777/mcp` answered with a redirect, and
  on Windows "localhost" can resolve to an address Spyglass does not listen on. Existing entries
  are corrected at startup.
- **Scrollbars no longer touch the content.** In every tab, including the Workspace card list
  and reader, the scrollbar sat flush against cards and buttons. It now sits clear of them with
  a gap, and every scrollbar uses the theme's colours.

### Removed
- **The chat inside the reader.** Conversations happen in the linked Claude session instead. Its
  OpenRouter client and `/api/chats` endpoints are gone; stored chats stay in the database for now.
- The terminal launcher (`launch.py`) and its `spawn_auto` setting.

## [0.30.0] - 2026-07-28

You can now ask questions about what you're reading without leaving the reader.

### Added
- **A chat box in the reader.** Ask something about the open article and the answer streams
  back, grounded in the text Spyglass has stored for it. It is for the questions that need no
  tools — "what's the actual claim here?", "does this contradict the other one?" — and it
  answers in about a second instead of opening a terminal.
- **Chat about several articles at once.** Select multiple cards and the conversation covers
  all of them; the answer says which article it is drawing on. A conversation belongs to that
  set of articles, so going back to the same selection returns to the same thread.
- **Conversations are kept.** They live in the database, not the page, so they survive opening
  another card, closing the reader, and reloading Spyglass entirely — and a reply that arrives
  while you are elsewhere is still waiting when you come back. Past chats also turn up in
  search, alongside the articles they were about.
- **"Continue in Claude."** When a question turns into real work, hand the whole conversation
  and its articles to a full Claude Code session without retyping anything. The chat box
  trades tools for speed; this is the door back to them.
- **"New thread"** starts a fresh conversation on the same articles — the cheapest way to keep
  a long-running chat fast.

### Notes
- Long conversations are handled by condensing the older turns once they pile up, while the
  **full transcript is always kept** — what gets shortened is only what is sent to the model.
- If an article has no stored full text, the chat says so and answers from the summary rather
  than pretending. Fetch the full text for a better answer.
- If you select more articles than fit in one request, Spyglass says which ones it had to
  shorten instead of quietly dropping them.
- The chat model is a setting (`chat_model`), currently defaulting to the same model the
  enrichment pipeline uses. A proper picker arrives with Settings → Models.

## [0.29.1] - 2026-07-28

A maintenance fix with no change to how Spyglass behaves — it repairs a flaw in how the
Daily Brief could be tested.

### Fixed
- **The brief composer no longer ignores the date it is told to work from.** It accepted an
  "as of this moment" argument and silently discarded it, deriving the day from the real
  clock instead. Nothing in the running app passes that argument, so briefs were never
  affected — but it meant five of the brief's own tests were quietly checking nothing, and
  they began failing on their own once the calendar moved far enough past the dates they
  seeded. The argument now does what every caller assumed; an explicitly supplied date still
  takes precedence.

### Notes
- No README change needed — no user-facing behaviour changed.
- Verified against a copy of the real database: the way the running service calls the
  composer resolves to exactly the same days before and after this change.

## [0.29.0] - 2026-07-28

Fetching an article's full text now keeps running in the background, and Spyglass keeps
showing you that it is — even after you move on to the next card.

### Changed
- **"Fetch full text" no longer loses track of itself.** Starting a fetch and then opening
  another card used to make the "fetching" message vanish, and coming back showed the empty
  "no content stored" state — as though the fetch had been thrown away. The fetch is now a
  queued background job whose progress is remembered by the service, so returning to the card
  still shows it working, and the text simply appears when it lands. Closing the reader or
  reloading the dashboard mid-fetch is equally safe.
  - *For the record: the work was never actually being lost.* Verified against a copy of the
    real database — a fetch interrupted by navigating away still ran to completion and stored
    its text. What was lost was only the ability to see it, which is what made it look broken.
- **Requesting a fetch is now instant.** The request returns as soon as the job is queued
  instead of holding the connection open for the whole retrieval, which since 0.28.0 could mean
  30–60 seconds on the slowest tier.

### Added
- **In-flight fetches are marked in the item list**, so a queued fetch is visible from anywhere
  in the app rather than only in the reader that started it.

### Fixed
- **Clicking "fetch full text" twice now fetches once.** A second click while one is already in
  flight joins the existing job instead of starting a duplicate retrieval.
- **A fetch cut short by a service restart is reported, not left hanging.** It comes back marked
  as interrupted, and can simply be requested again.
- One article failing to fetch can no longer stop the queue; the next one still runs.

## [0.28.0] - 2026-07-07

Spyglass now reads far more of the pages it used to give up on, and when a page genuinely
can't be read it tells you why instead of a silent "failed".

### Added
- **Resilient full-text fetching.** Pages that used to come back empty -- sites behind
  bot-protection or a "prove you're human" wall, pages that only render with JavaScript, and
  more PDF varieties -- are now read by trying progressively stronger methods in turn: a plain
  fetch, then one that mimics a real browser's network fingerprint, then a reader service that
  renders the page for us, then a real local headless browser as a last resort. Spyglass stops
  at the first method that works and remembers which one worked for each site, so the automatic
  pass doesn't keep paying for the slow paths.
- **A readable reason when a fetch fails.** Instead of a bare "could not be fetched", the reader
  now says what actually happened -- e.g. "blocked at the first tier (HTTP 403); the browser tier
  also failed" -- so a block is understandable and worth retrying, not a dead end.
- **Two new fetch settings** (both on by default): the reader-service tier and the local-browser
  tier can each be turned off if you prefer to keep every fetch fully on your machine. (The
  reader-service tier sends the failing page's URL to an external reader; the browser tier stays
  local.)

### Changed
- **PDF text extraction moved to PyMuPDF**, which reads more PDF layouts cleanly and lays the
  groundwork for future image / scanned-page support.

### Notes
- The local-browser fallback tier needs a one-time `patchright install chromium` (see the README).
  Without it, that single tier is skipped gracefully -- every other tier still works.
- Fetches are now capped at ~25 MB per download so a mislabeled giant file can't balloon memory.

## [0.27.0] - 2026-07-07

The Daily Brief now keeps a complete day-by-day history instead of folding older days into
one long "Earlier" digest, and it fills in a day that finished while you were away as soon as
you open Spyglass — no restart needed.

### Changed
- **One brief per day — the "Earlier" digest is gone.** Catching up after a gap used to
  collapse everything older than the four most recent days into a single, over-long "Earlier"
  roll-up that hid which days you'd actually seen. Now every un-briefed day within the two-week
  window gets its own brief, newest first, so the list reads as a clean per-day timeline. Days
  you've already been briefed on are never rebuilt, and any older "Earlier" digests you already
  have stay exactly as they were.

### Added
- **Briefs fill in when you open Spyglass, not only after a restart.** A day that closed while
  the app sat idle is now composed on your next open or refresh, so you no longer have to
  restart the service to see it. Composing does no work — and makes no network call — when
  nothing is due, and two overlapping refreshes can't compose the same day twice.

## [0.26.1] - 2026-07-06

Fixes the "Generate now" button and tidies selection after opening a Claude session.

### Fixed
- **"Generate now" now shows the brief it composes.** Since 0.26.0 the button always reported
  "Nothing new to brief," even right after composing one — the dashboard was still reading the old
  single-brief response while the service had switched to returning a *list* of briefs (one per
  publish-day). The freshly composed briefs are now prepended to the list and the newest opens
  automatically. (If you clicked Generate and saw no new brief, it was in fact composed — just never
  displayed; it shows up now.)
- **Honest feedback when a day is held back.** When a day is due but too heavy to summarize in one
  brief (its bucket pauses on the partition gate), the button now says "N day(s) held — too many
  items to compose right now; it retries automatically on the next refresh" instead of the
  misleading "Nothing new to brief."
- **Selection clears after opening a Claude session.** Selecting brief bullets (or list cards) and
  opening them in Claude Code now deselects them afterward, so the control reverts to its default
  and a stale selection can't be reused by accident. Backing out of the scope popover keeps your
  selection.

## [0.26.0] - 2026-07-06

Daily Brief now groups articles by the day they were **published**, not the day Spyglass collected them.

### Changed
- **Every brief is a publish-day.** A brief used to cover "everything collected since the last brief," so
  a single catch-up fetch could dump articles published across many days into one enormous brief (e.g. a
  158-item day). Now each article lands in the brief for the calendar day it was published (your local
  timezone), and each day gets its own brief. Resuming after Spyglass has been off automatically fills the
  missed days — capped at 5 briefs so a long gap doesn't bury you: the 4 most recent days each get their
  own brief, and everything older merges into one "Earlier" digest. Each day is composed once (a
  late-arriving article for a day that already has a brief is not folded back in). A one-time migration
  re-buckets your recent briefs into the new per-day shape on first launch.
- **New `brief_horizon_days` setting (default 14).** Bounds how far back briefs reach — only articles
  published within this window are eligible, so an older never-briefed backlog stays out of the catch-up.
  Tunable via the `SPYGLASS_BRIEF_HORIZON_DAYS` environment variable or the settings file.

## [0.25.5] - 2026-07-05

Daily Brief: one card, one bullet — no more padded, duplicate-linked briefs.

### Fixed
- **A thin day no longer gets padded into a fake multi-section brief.** When a day had only one relevant
  article, the brief could spin it into several bullets across invented sections (e.g. "economic doubts",
  "healthcare AI investment", "clinical LLMs") — all linking back to that single article, some of those
  angles reverse-engineered from your interests rather than the article itself. The compose now enforces
  one rule: each featured article is the main source of exactly one bullet. Genuinely-related articles
  group into a single bullet that cites all of them; unrelated ones get their own bullet; nothing is
  duplicated, dropped, or invented. A validation gate rejects and retries any draft that breaks this, so
  an over-split brief can't be saved. Verified live: the Jul-5 brief recomposed from 6 bullets to 1.
- **Clearer brief-list counts.** "1 article + 3 more" now reads "1 article, 3 also noticed" so the second
  number names the "Also noticed" tail instead of an opaque "+3 more".

## [0.25.4] - 2026-07-05

Daily Brief: related items you can actually see.

### Fixed
- **Per-bullet "Related" reading is back — inline and on demand.** Each brief bullet with related
  articles now shows a chevron on its right; clicking it expands a muted "Related: …" line of links at
  the bottom of that bullet (click again to collapse). This replaces a "+N" control that did nothing
  when clicked and shoved the bullet text sideways as it opened. Reader UI only.

## [0.25.3] - 2026-07-05

Layout and brief-reader polish.

### Fixed
- **The window no longer gets a stray scrollbar, and tabs stop looking "shrunk."** Every tab now fits the
  screen exactly and scrolls inside its own pane, instead of the whole window scrolling — most noticeable
  when zoomed in, where the Workspace could look squeezed into a corner with empty canvas below. Each tab's
  top bar (Workspace search/filters, the brief's Back/Recompose/Open-in-Claude row, the Feeds add bar) now
  stays put while only the content below it scrolls.
- **The Daily Brief's selection grip is visible again.** Each bullet's left-margin grip is now a full-height
  coral rail you can see at rest, brightening on hover and turning solid when the bullet is selected —
  matching the approved design instead of a near-invisible sliver. Reader UI only; no change to what the
  brief says.

## [0.25.2] - 2026-07-04

A cleaner way to open the Daily Brief in Claude.

### Changed
- **One "Open in Claude" control, not two.** The brief reader had two overlapping ways to start a Claude
  session — a whole-brief button and a separate bar for selected bullets. They're now a single top-right
  control: with nothing selected it opens the whole brief; select one or more bullets (grab the grip in the
  left margin) and it becomes "Open N in Claude" with a quick way to clear. The separate selection bar is
  gone.
- **Easier to grab a bullet.** The selection grip now spans the full height of a bullet and the whole
  left-margin gutter is clickable, so picking a point is a bigger, more forgiving target. No change to what
  the brief says or how it's built — this is reader UI only.

## [0.25.1] - 2026-07-04

A small polish to how the Daily Brief is written.

### Fixed
- **The Daily Brief no longer slips in em-dashes.** Briefs are written to avoid em/en dashes (they read as
  an AI tell), but the model occasionally used one anyway. The brief now strips em/en dashes from its own
  prose deterministically as it renders — the lead, the section headings, and every bullet — while leaving
  real article titles (which can legitimately contain a dash) untouched. A deterministic backstop under the
  existing prompt rule.

## [0.25.0] - 2026-07-04

The Daily Brief reads better, links reliably, and you can start a Claude session from any bullet.

### Fixed
- **Brief bullets link to their cards again — every bullet, every time.** A brittle citation format meant
  the model sometimes wrote a reference the brief couldn't resolve, so a whole day's bullets could render
  with no card links and no "Related" items at all. The brief now accepts either citation form and, as a
  backstop, pauses (rather than saving a link-less brief) if a featured brief somehow ends up with no
  resolvable reference. Verified on a real brief that previously showed zero linked bullets.

### Changed
- **The Daily Brief is written to be worth reading.** Bullets are longer and more substantial (roughly
  400–500 characters), lead with what the work is and why it matters, and combine genuinely-similar
  articles into one bullet instead of one per paper. The opening overview is a fuller summary of the day's
  threads, and the writing avoids the usual AI tells. Every featured article is referenced at least once.
- **Big days stay readable.** When a lot clears the relevance bar, the brief gives a full write-up to the
  top 30 items and lists the rest under "Also noticed" — nothing is dropped, and the narrative stays
  focused. (A recompose no longer un-caps that split.)

### Added
- **Open a Claude session straight from a brief bullet.** Grab the grip beside any bullet (or several) and
  an "Open in Claude" action appears. A small popover lets you combine the selection into one session or
  spin up one per bullet, review the cards that will be loaded (and drop any "related" ones you don't
  want), and see the seeded prompt before you launch.

### Notes
- Under the hood: the brief's reference token is one shared pattern (drives both link substitution and the
  per-bullet Related line); the compose prompt was rewritten for citation, coverage, length, and voice; a
  featured cap spills overflow to the tail at both compose and recompose; and the frontend parses each
  bullet's card ids from the reliable inline `card:` links (no brief-model change). Backend 713 tests /
  95.78%; frontend 390.

## [0.24.0] - 2026-07-04

Search finds titles and sources, and you can see what you've rated.

### Fixed
- **Search now finds cards by title and source, not just stored text.** A card that had full text
  stored (e.g. a YouTube card with a transcript) used to be searched *only* on that text — so
  searching "bio" missed a video titled "BIO26 Healthcare special address". Search now matches the
  title, summary, source, and link of every card, and multi-word queries like "bio youtube" work
  (each word can match a different field).
- **You can see which cards you've rated.** A thumbed card now shows a clear filled thumb — green for
  up, red for down — on the thumb control (reader and the row's action menu) *and* as a small
  persistent marker on the list row, so you know at a glance what you've already rated.

## [0.23.0] - 2026-07-04

Faster dashboard, instant thumbs, fuller summaries.

### Changed
- **The Workspace loads faster as your library grows.** The article list no longer downloads every
  card's full summary up front — it sends just enough for the two-line preview and fetches the full
  summary when you open a card. The list looks exactly the same; the payload is a fraction of the size
  and is served pre-built, so opening a large corpus is noticeably quicker.
- **Thumbs up/down feel instant.** Rating a card now updates that card in place immediately (relevance
  dot and "you set" included) instead of blanking and reloading the whole list. The ripple to similar
  articles still happens, but quietly in the background — and rapid thumbing is coalesced into a single
  refresh.
- **Fuller reader summaries.** Newly fetched articles now get a ~350–400-character summary (up to ~450),
  so the reader's Summary panel conveys the core finding and why it matters. Existing cards keep their
  current summaries.

### Notes
- Under the hood: `GET /api/cards` returns a lean list row; a new `GET /api/cards/{id}` serves the full
  card for the reader; the thumb endpoint returns the full updated card so the client merges it in place.
  No settings or workflow changes.

## [0.22.0] - 2026-07-03

Video transcripts "just work" — auto-find the yt-transcribe CLI.

### Changed
- **No more PATH fiddling for video transcripts.** Spyglass now locates the `yt-transcribe` tool
  automatically: it reuses the path you set in the YouTube Transcribe plugin, then checks your PATH,
  then the usual install spots (`~/.local/bin`, the uv tools dir). So the reliable transcript path
  (0.21.0) works even when the tool isn't on the service's PATH — no env var needed.

### Added
- **Settings → Integrations → "yt-transcribe CLI path".** An optional override; leave it blank to
  auto-detect. Changing it applies immediately (no restart).

## [0.21.0] - 2026-07-03

Reliable YouTube transcripts.

### Changed
- **"Fetch full text" on a video now gets a reliable transcript.** For YouTube links, Spyglass hands
  off to the `yt-transcribe` tool (captions, with an AssemblyAI fallback) instead of the flaky
  built-in caption library, then stores the transcript in Spyglass itself — never the vault — so it
  flows through the normal summary/relevance/embedding pipeline like any other full text. If
  `yt-transcribe` isn't installed, it quietly falls back to the previous built-in method.

### Notes
- `yt-transcribe` is an **external tool Spyglass calls**, not bundled — keep it installed (it powers
  the reliable path; the fallback covers its absence). Point Spyglass at a non-PATH install with the
  `SPYGLASS_YT_TRANSCRIBE_CMD` environment variable. Requires `yt-transcribe` ≥ 0.11.0 (the
  `--no-save` mode).

## [0.20.0] - 2026-07-03

User-owned categories, second step — sort the Unsorted backlog.

### Added
- **Recategorize, in Settings.** A new **Recategorize** button under Categories that works through
  your Unsorted pile: it files each item into one of your categories, and proposes new topical
  groups it finds. It asks the AI to read what each article is *about* (its application), so a
  clinical-LLM paper lands in Healthcare AI rather than next to other LLM papers. Items that fit no
  category are honestly left Unsorted rather than force-fit, and anything you've hand-placed is never
  touched. It runs in the background — the proposed new groups appear when it finishes, and you
  **Accept** (adds the category and files its articles) or **Discard** each.
- **A heads-up before it runs.** Because it makes one AI call per Unsorted item, a full pass can take
  several minutes and uses your OpenRouter API key — so the button confirms before starting and the
  section says so.

### Changed
- **How the backlog gets sorted.** Calibrating on the real library showed that the embedding model —
  excellent at "find similar articles" — can't reliably tell your *categories* apart: they're
  defined by application/intent, which cuts across raw topical similarity. So the sorting is done by
  the same AI classifier that already files new items (constrained to exactly your category set),
  applied to the backlog over each item's existing summary (no re-fetch). New and old items are now
  categorized the same way.

_Known trade-off: because the AI does the filing, adding or renaming a category means
re-running Recategorize to propagate it — there's no cheap one-click re-shuffle. Noted for a future
hybrid._

## [0.19.0] - 2026-07-03

User-owned categories, first step — stop category drift.

### Added
- **Manage your categories in Settings.** A new **Categories** section: a small chip list you own,
  with **+** to add and **×** to remove (removing one re-buckets its items to Unsorted, with a
  confirm). This set is the whole vocabulary — the AI never invents new labels.
- **One-time consolidation on first launch.** On the first start of this version, your drifted
  labels ("AI in Healthcare" / "Healthcare AI" / "AI in Surgery" / …) fold into six broad buckets —
  **Healthcare AI · LLMs & AI Research · Agentic Systems · AI Dev Tools & Skills · Robotics ·
  Product & Career** — and "Misc" goes to Unsorted. It runs exactly once and never re-seeds, so a
  bucket you later remove stays removed.

### Changed
- **Enrichment can no longer coin near-duplicate categories.** The background LLM call is now
  constrained to your managed set (a schema enum, with a server-side backstop that maps any stray
  label to Unsorted). Fine-grained distinctions live in tags, not new categories. With no categories
  configured, behaviour is unchanged (free-text) for back-compat.

_Not yet: the ~1,950 Unsorted items are assigned by the Recategorize clustering pass (the second step)._

## [0.18.0] - 2026-07-03

Smart session start + NotebookLM grounding, plus a
bullet-structured Daily Brief with inline related items.

### Added
- **Context-aware session menu, owned by the skill.** The dashboard "Open in Claude"
  launcher now sends a thin *pointer* prompt; the `spyglass` skill's session-menu workflow builds
  the menu from live context (selection, review queue, latest brief, NotebookLM availability) and
  shows only the options that apply — so menu changes are a skill edit, not a service release. The
  Daily Brief ("work with today's brief") finally appears as an option now that briefs are
  reachable over MCP.
- **`get_brief` MCP tool.** Exposes the latest Daily Brief (or one by id) as markdown plus
  the articles it references (`card_id`, `title`, `url`); returns an explicit error when there are
  no briefs. Powers brief work and the NotebookLM push.
- **Startup skill sync.** On service start, the repo's bundled `skills/*/SKILL.md` are
  mirrored into the vault's `.claude/skills/` (one-way, copy-on-diff, non-fatal), so a
  dashboard-launched session always loads the current instructions instead of a stale hand-copied
  snapshot.
- **NotebookLM from Spyglass.** With the user-scope `notebooklm` MCP connected, the session
  menu offers pushing the selection, today's brief, or a category into a Google NotebookLM notebook
  (article URLs preferred, stored full text as fallback) and running grounded, citation-backed Q&A.
  The reusable mechanics live in a NotebookLM grounding skill; `mcp__notebooklm` is added
  to the spawned-session tool allowlist.
- **Inline related items under each brief bullet.** Every brief bullet now carries a muted,
  clickable "Related:" sub-line surfacing the nearest *judged, non-out* corpus cards to that
  bullet's articles — excluding anything already in the brief, capped and section-deduped, so a
  curated brief never resurfaces rejected or unjudged work. Backend-only; the frontend renders the
  nested list natively.

### Changed
- **The Daily Brief reads as grouped bullets, not prose.** Each thematic section is now a
  set of grouped multi-sentence bullets instead of one prose body (schema `{heading, bullets: […]}`):
  the prompt groups only genuinely-related articles into a bullet (one or several; unrelated work
  gets its own), each bullet 2–4 sentences leading with substance then significance, in a plain
  human voice with the usual AI tells banned. The renderer emits one `- ` item per bullet, with
  `[#n]` → card-link substitution across the lead and every bullet; malformed output pauses like any
  other LLM failure, and Recompose rebuilds an existing brief in place. The grouping prompt further
  **prefers combining** related articles into one bullet rather than splitting.

## [0.17.0] - 2026-07-03

The first post-MVP UX release: a readable brief, add any page by URL, and explore similar articles.

### Added
- **Add a webpage directly.** A **+ Add page** control in the Workspace toolbar: paste any
  URL and Spyglass creates a card, fetches the full text (the GitHub-README path included), and runs
  the same summary + relevance enrichment as your feeds — so a manually added page joins the next
  Daily Brief like anything collected. Re-adding a page opens the existing card instead of duplicating.
- **Explore similar articles.** An **Explore similar** action on every card (row and reader)
  switches the list into an explore view — a "Similar to: …" banner over the article's semantic
  neighbourhood, each row tagged with a similarity score, ranked closest-first. Exit restores your
  feed with its filters intact. Alongside it, a **Research on the web** action opens a Claude session
  briefed to find *new* related articles and file the best ones back through Add page.

### Changed
- **The Daily Brief reads like a briefing.** The narrative is now composed as a short lead
  plus titled thematic sections instead of one unbroken block, so a heavy day scans in seconds. The
  References and "Also noticed" lists became collapsible panels (References open, Also-noticed
  collapsed with its count). A **Recompose** button re-runs today's brief in place — the same
  articles, freshly written — without waiting for tomorrow.

## [0.16.0] - 2026-07-02

**The MVP loop is complete**: control sources → collect → filter noise → **read one
generated Daily Brief** → open any referenced article in-app → chat with Claude about it.

### Added
- **Daily Brief.** A new **Brief tab** (first in the nav) holds one generated digest per
  day. After the daily judging pass, a background job composes every not-yet-briefed article
  collected in the window (~24h, chained brief-to-brief, capped at 72h): items judged
  medium-and-up get a thematic LLM-written narrative (one cheap OpenRouter call) with every
  article linked; low-relevance items appear in a compact "Also noticed" list; out/unjudged are
  excluded (unjudged stay eligible for the next brief). References carry the source, published
  date, relevance level, and **semantic backlinks** — embedding-nearest neighbours among
  previously briefed articles, so today's story points to the coverage it continues.
- **In-app references.** Clicking any article in a brief opens that card in the Workspace
  reader (clearing any hiding filter so the article always appears). **Send to Claude** on a
  brief seeds a session with the brief's articles.
- **Generate now.** A manual button composes the pending window on demand, with honest
  outcomes: "Nothing new to brief" when nothing is eligible, and a clear paused message when
  the LLM is unreachable — no degraded briefs are ever written; held items are covered by the
  next successful run, and no article ever appears in two briefs.

### Fixed
- **Articles with malformed characters can be stored again.** Fetched text containing
  unpaired surrogates crashed storage, leaving such cards permanently unjudged (and unbriefable);
  text is now sanitized before storing. Verified against the affected card.
- Brief timestamps are serialized with an explicit UTC marker so displayed windows don't shift
  by the local timezone offset.

## [0.15.5] - 2026-07-02

### Added
- **Article dates on cards.** Every list row and the reader header now show when the
  article was published — relative for the first week ("3h ago", "2d ago"), then absolute
  ("Jun 12", with the year when older), full timestamp on hover. Falls back to the collected
  date (and says so) if a source ever omits a publish date.
- **List sort toggle.** A "Sort" dropdown in the filter bar: **Newest arrivals**
  (collection order, the default and previous behavior) or **Recently published** (article
  date). The choice persists across reloads; search results keep their relevance ranking.
- **"Out only" relevance filter.** A new option in the Relevance dropdown that shows
  only items the relevance model marked out — so the rejected pile (1000+ cards) can finally be
  reviewed for false negatives, where a rescuing thumb-up teaches the feedback model the most.

## [0.15.4] - 2026-07-02

### Fixed
- **Manual "Fetch full text" is now reliable end-to-end.** An explicit fetch
  skips the Gate-1 LLM call entirely (0.15.3 bypassed the *cutoff* but still ran the call, so a
  missing/unreachable OpenRouter key 500'd before fetching), and a Gate-2 enrichment failure is
  non-fatal — the article text is stored and readable even when the LLM is down. GitHub repo
  pages now fetch the **README as raw markdown** instead of scraping the app shell (which has no
  extractable prose); `/blob/`, `/tree/`, and non-repo GitHub URLs still use the generic
  extractor. Live-verified against real cards, including an invalid-key probe.
- **Card list and reader pane scroll correctly at any zoom.** Both reported
  symptoms — cards disappearing mid-scroll with the bottom unreachable, and articles that
  couldn't scroll to the end — were the app's CSS zoom breaking viewport coordinate math. The
  card list now owns its **own scrollbar** (element-scroll virtualization; the page no longer
  drives the list), and pane heights are zoom-corrected via a published `--app-zoom-inv` factor.
  Verified at 70–150% zoom.
- **Relevance filter switches are visibly correct.** The level filters are floors by
  design ("Low" keeps everything low *and up*), which read as stale results; the labels now say
  **"Medium & up" / "Low & up"**, and changing any filter or category jumps the list back to the
  top instead of stranding the viewport mid-list.

### Changed
- Facet dropdown values are memoized instead of re-derived from the full corpus on every render.

## [0.15.3] - 2026-07-01

### Fixed
- **"Fetch full text" now always fetches when you click it.** The button ran the enrichment
  cascade's Gate-1 relevance check first and *silently skipped the fetch* for any article the LLM
  scored below your relevance gate — so deliberately opening a lower-scored article (e.g. an
  Anthropic research page that scored 33/100) fetched nothing and the button just re-appeared. An
  explicit fetch now **bypasses that gate** and always downloads + stores the full text; the gate
  still cost-controls the automatic daily pass. (Surfacing a clear
  message when a page genuinely has no extractable text is a separate issue.)

## [0.15.2] - 2026-07-01

### Added
- **"Restart service" in the plugin** — a command ("Spyglass: Restart service") and a button in the
  plugin settings that stop and restart the Python service, which reloads new backend code from the
  repo. Uses the service's own `/api/shutdown` endpoint, so it works even when the running service was
  started in an earlier session, and waits for it to fully stop before respawning. This is now the
  one-click way to pick up an update — no more hunting for the port. No-op in connect-only mode.

## [0.15.1] - 2026-07-01

Post-0.15.0 fixes and small quality-of-life additions, from live testing of the relevance filter.

### Fixed
- **Relevance filter no longer blanks the list against an older backend.** The dashboard now falls
  back to the stored relevance bucket when the service hasn't sent the new blended `effective_relevance`
  field yet (e.g. mid-upgrade), so High/Medium/Low can't silently hide everything.
- **The filter "Clear" button now also resets the relevance filter** back to "All" (it previously reset
  only the source/category/tag facets, so a level filter kept hiding rows).
- **Feeds tab item-counts are correct again.** Items collected before 0.13.0 had no stored feed URL and
  were undercounted per feed; a one-time startup backfill re-attributes them from the reader's own
  entry→feed mapping (idempotent, guarded, and it snapshots the DB first).
- **`/api/health` now reports the real version** instead of a stale hardcoded value, so you can confirm
  which build is actually running.

### Added
- **Persistent dashboard zoom.** A small "− 100% +" control in the header scales the whole dashboard and
  remembers the setting across reloads (the web view can't capture native browser zoom, so this is an
  app-level zoom).

### Changed
- **The "Feed note" setting is relabelled "Feed note (import only)"** with a note that feeds are now
  managed in the Feeds tab — it remains available for one-off import. The interest-note and
  preferences-note settings are unchanged.

### Notes
- Backend (the Spyglass service) + dashboard frontend; the Obsidian plugin shell is unchanged. The UI
  reaches the dashboard via the repo's `frontend/dist` build, and the service runs from the repo.

## [0.15.0] - 2026-07-01

Relevance filter v2: your thumbs now steer relevance
immediately and propagate to semantically-similar articles -- no trained classifier required.

### Added
- **Layered relevance feedback.** A thumb changes the article's displayed relevance at once and
  ripples to its neighbours. **Thumb-down is a decisive "out"** -- it hides the article and pushes
  semantically-similar ones down too (reversible: clear the thumb to restore it). **Thumb-up is a
  soft boost** -- it lifts the article and its neighbours without pinning a fixed level.
- **Blended relevance for everything else.** An unthumbed article's level is the LLM relevance
  score nudged by a similarity-weighted vote from your thumbed articles. Propagation runs over the
  article embeddings only (never tags or the summary text), and degrades gracefully to the LLM
  score when you have few thumbs.
- **"Unjudged" filter option.** The relevance filter now offers `All | Unjudged | High | Medium |
  Low`; "Unjudged" surfaces articles the AI pass has not scored yet.
- **Editable relevance override.** Set an article's relevance by hand (High/Med/Low/Out) or **Clear**
  it to fall back to the blended value -- an editable, reversible escape hatch.
- **New items judged on refresh.** A refresh that brings in new articles now scores them
  right away instead of leaving them unjudged until the next restart.

### Changed
- **The relevance filter HIDES filtered-out articles** (previously it only dimmed them), and a thumb
  re-ranks the list immediately so the correction is visible.

### Notes
- Backend (the Spyglass service) + dashboard frontend; the Obsidian plugin shell is unchanged, so
  this is a version-coherence marker -- the UI reaches the dashboard via the repo's `frontend/dist`
  build (rebuild + reload), and the service runs from the repo.

## [0.14.0] - 2026-07-01

Reader and card UI refinements: the article view and the card
list get a cleaner, richer read.

### Added
- **Collapsible article Summary panel.** The enriched summary now sits at the top of the
  reader in a "Summary" disclosure, open by default, rendered as rich Markdown (bold, lists, links).
  Un-enriched RSS summaries (still HTML) are shown as clean plain text, not literal tags.
- **Slide-out row action toolbar.** Each card's actions are tucked into a drawer pinned to the row's
  right edge behind a small arrow handle; hover or keyboard focus slides them out. The toolbar no
  longer reserves horizontal space, so titles use the full card width.
- **Subtle card elevation.** List rows carry a faint resting shadow and a gentle lift on hover.

### Changed
- **Shared Markdown renderer.** The reader body, the new summary panel, and the briefing modal now
  render Markdown through one component (react-markdown + remark-gfm, no raw HTML). The briefing's
  prose is now properly styled (headings, margins, bullets) via the shared reader styles.

### Notes
- Frontend-only; the plugin shell is unchanged, so this release is a version-coherence marker -- the
  UI reaches the dashboard via the repo's `frontend/dist` build, not the BRAT plugin asset.

## [0.13.1] - 2026-06-30

Feeds discovery hardening, from the 0.13.0 live smoke.

### Added
- **Honest discovery failure reasons.** When discovery cannot read a page, the panel now says *why* --
  "this site blocked automated access" (e.g. a Cloudflare challenge) versus "no feeds found on this
  page" -- instead of one generic message.
- **One-click Google News fallback.** When a site is blocked, the discovery panel offers "Subscribe via
  Google News" (optional topic + the site prefilled): it builds an open Google News search RSS feed and
  adds it, so a bot-protected site is no longer a dead end. Spyglass's relevance filter then narrows it.
- **Editable feed name at add-time.** The add flows accept an optional display name (`POST /api/feeds`
  now takes `{url, name?}`), so an aggregator feed's auto-title (e.g. `"query" - Google News`) can be
  replaced with something readable on the spot. Post-add inline rename is unchanged.

### Notes
- Not a Cloudflare-bypass / headless-browser effort (an explicit non-goal); blocked sites are handled by the
  Google News route. Lenient parsing of malformed feeds is deferred.

## [0.13.0] - 2026-06-30

Feeds tab: the RSS subscription set becomes a visible,
named, health-surfaced, directly controllable registry, and "adding a site" resolves its
feeds through in-service tiered discovery.

### Added
- A new **Feeds** tab listing every feed with its name, URL, fetch health (ok/error +
  timestamp), and item count. Inline rename, one-click enable/disable, and a confirmed
  delete.
- A **DB-backed feed registry** is now the source of truth for which RSS feeds are
  collected. Collection builds from enabled registry rows; each item carries a stable
  `feed_url` joining it back to its feed.
- **Per-feed health write-back**: after every refresh, each feed's fetch outcome (ok /
  error + reason + timestamp) is written to its row, so a dead or wrong feed shows as
  unhealthy instead of failing silently.
- **Add-by-URL + tiered discovery**: paste a feed URL to add it directly; paste a site
  homepage and Spyglass finds its declared feeds (shallow), with a "Search deeper" pass
  that probes common paths and crawls one level of section links. Discovery is
  user-initiated and bounded (one page, one level, capped links/bytes, per-host timeout) --
  never background scraping.
- **OPML + markdown import/export**: import a feed list (OPML or the legacy markdown note)
  and export the registry as OPML or markdown -- no lock-in.
- New REST surface under `/api/feeds` (list/add/update/delete, discover, import, export)
  and a disabled-feed display filter on `/api/cards`.

### Changed
- The hand-edited vault feed note is no longer the canonical subscription source. It is
  imported once into the registry on first run and otherwise survives only as an
  import source (`SPYGLASS_FEED_NOTE_PATH`).

### Security
- OPML import parses untrusted XML with `defusedxml` (hardened against XXE and entity-
  expansion attacks). HTML discovery uses the stdlib `html.parser` backend (no XML
  external-entity surface).

## [0.12.0] - 2026-06-29

Refactor "trim pass": removes de-scoped surfaces ahead of the MVP rework. Database
schema is preserved (no migration) -- removed features leave their tables/columns dormant.

### Added
- Background auto-categorization (from the post-0.11.0 embedding work): after each embedding
  pass, confident uncategorized cards are assigned to their nearest category centroid in the
  background (no Claude). Ambiguous/low-similarity items are left uncategorized.

### Changed
- Window mode collapsed to a single chromeless browser app window (with an Obsidian popout
  fallback). The three-way window-mode setting (tab / Obsidian window / browser app) is removed.

### Removed
- In-app reader highlights and per-card notes: UI and HTTP endpoints removed.
  The `Highlight` table and `Card.note` column are kept dormant (no data loss).
- Category chip drag-to-reorder / pinning, including the `PUT /api/categories/order`
  endpoint. The `Category.position` column is kept dormant.
- The in-dashboard "Needs Review" category-review surface (chip, tentative/outlier markers,
  quick-assign). The categorization engine and its backend endpoints remain (de-emphasized).

## [0.11.0] - 2026-06-28
- Deep (chunked) body embeddings -- the second step of the local embedding work: once an item's full text is
  stored, a background pass upgrades it to a whole-body embedding (chunked and mean-pooled),
  improving "Similar articles" quality for full-text items.

## [0.10.0] - 2026-06-28
- Self-contained `~/.spyglass` storage (DB, backups, models) out of any cloud-synced folder,
  configurable via `SPYGLASS_DATA_DIR`; first-run migration from `%LOCALAPPDATA%\Spyglass`;
  startup integrity check with degraded `/api/health` and rotating consistent backups; plugin
  background auto-refresh on a timer.

## [0.9.0] - 2026-06-28
- Local embedding substrate: background embeddings (arctic-embed-s via FastEmbed, CPU-only) and
  a reader "Similar articles" panel ranking the nearest items by semantic similarity.

## [0.7.2] - 2026-06-27
- Thumbs pop animation on select.

## [0.7.1] - 2026-06-26
- Fix card-list virtualization for large feeds.

## [0.7.0] - 2026-06-26
- Article feedback (thumbs up/down) feeding the preference-learning loop.

## [0.6.0] - 2026-06-26
- Per-item actions, delete lifecycle, open-in-browser, and UX backlog items.

## [0.5.0] - 2026-06-12
- Release pipeline fix (use `npm install` so CI accepts the lockfile).

## [0.4.0] - 2026-06-11
- Filters, groups, curation setup, and a configurable research folder.

## [0.3.0] - 2026-06-11
- Interactive cards for all collected items.

## [0.2.0] - 2026-06-11
- Show uncurated items in the dashboard; default to iframe embedding.

## [0.1.0] - 2026-06-11
- BRAT-installable plugin: root `manifest.json`, `versions.json`, and the release workflow.
