# Spyglass

**Spyglass is a personal research radar that runs on your own computer.**

You tell Spyglass which areas of interest you follow, which sources to read for them, and who you are in a
short written profile. Spyglass collects new items from those sources every two hours by default, asks an AI model to
judge each one against your profile and areas, and shows you what passed in a daily brief you can finish in a
few minutes. Each item opens in a clean reader with a summary and an assistant that answers questions about
it.
Spyglass is for one person who follows a fast-moving field, such as AI, medical technology or a
group of companies, and who wants a short, finite reading list instead of an endless stream.

A new Spyglass starts empty. It has no profile, no areas of interest, no sources and no searches of its
own, and it collects and judges nothing until you have set up an AI engine, introduced yourself, named
at least one area of interest and added at least one source. An assistant on each page helps with all
four. See [Set up Spyglass in the app](#set-up-spyglass-in-the-app).

Spyglass is a background service with a web interface. It needs no account and has no server of
its own. Your data stays in a database on your computer, and Spyglass sends out only the requests
listed in [Privacy and safety](#privacy-and-safety).

## What you get

### The core loop

1. **You choose the sources.** RSS and Atom feeds, and Hacker News and the daily list of new papers on
   Hugging Face (both are entries of the feed list that you add yourself), each tied to the areas of
   interest it serves, and the links you send in, which are not tied to areas. Nothing is chosen for you.
   A new Spyglass runs no news search; a data folder upgraded from an earlier release keeps searching the
   news for the subjects it had.
2. **Spyglass collects on a schedule.** By default it collects every two hours while it runs.
3. **An AI model judges each item in two passes.** A low-cost first pass reads the title and the
   snippet. Items that score high enough get a second pass, which reads the full text and writes a
   headline, two short texts and key points. The first text says what the piece reports. The second
   says why it matters in general, and it makes no attempt to tie the piece to your own work.
4. **You read the result.** **Today** is a daily brief composed each morning: top stories, news
   about the organisations you watch, other items worth knowing, papers, everything you sent in,
   and a list of headlines to skim. It ends with "You are caught up". Each story has two labelled
   parts, "What it says" and "Why it matters". The top part opens with one lead story and sets
   the others in two columns. Under each part, a slider with small arrows beside its count pages
   through the stories that were judged for that part and not picked; a grey ring marks each of
   them. A thumbs-up and a thumbs-down on every row tell Spyglass what you want more or less of. A
   story you vote down is left out of the next briefs, while an item you sent in yourself stays. The
   **Feed** lists every collected item. It has one search box, two strips of tabs (the views and
   the areas), one **Filters** icon and a date heading for each day.
5. **You open an item in the reader.** The reader shows a clean copy of the page with its headings,
   images and tables, and the summary on top. A bar of icons at the top holds Back, the buttons for
   the previous and the next story with the position in the list you came from (for example "3 of
   12 in Today"), and the thumbs. The J and K keys do the same as the next and previous buttons.
6. **You ask the assistant.** The assistant beside the reader answers about the whole item or about
   a passage you select, with the AI engine you choose. Quick actions explain the item, say how it
   relates to you, or draft a message, a LinkedIn post or a blog outline.
7. **You keep what matters.** One click saves an item inside Spyglass. You can also send in your
   own links, pages and files, and Spyglass always reads them.

### Around the core

- **Following.** One page with a box for each area of interest, holding its description, its details and
  the sources that read for it. A source has a kind that says who speaks in it (Authorities,
  Organisations, Research, News or Voices), a state (working, quiet, failing or off) and counts of its
  stories. A source is tied to areas, general (it serves every area) or not yet assigned; this does not
  change how a story is judged, because every story is judged against all your areas. Hacker News and
  community papers are general outlets. A box, **Sent by you**, shows the Slack channel, the Raindrop
  bookmarks and the Gmail label.
- **Repairing a failing source.** Open a source's row to see its address and change it. **Test now** reads
  any source once, built-ins included, and the row then shows the newer of the last collection and the
  test, with one plain reason when it fails and when it last worked. While a source fails, **Try fixes**
  runs the fixes that fit the reason within a minute: it reads again with a longer wait, looks for the
  site's feed when the address moved or was refused, or offers to follow the page as a page source. A
  found address is used only when you press **Use this address**. A changed address is read before it is
  saved (**Test and save**) and must read as the same type of source. A built-in whose address you change
  becomes an ordinary feed or page source: a warning first says that its community votes stop and that
  its stories so far no longer count under it, and you can add the built-in back from **Add source**.
  **Ask the assistant** opens the Following assistant with the source's number and reason.
- **Names and searches, the earlier way.** A closed box on the Following page, shown only for a data
  folder that already has watch names or followed subjects, holds the watch list and the subjects
  you follow, as before. New data folders have none, and set-up and the assistants never create any; a
  folder upgraded from an earlier release also holds one followed subject for each detail it had.
- **Find papers.** You type a subject, and Spyglass returns the few papers that matter, each with one
  line on how it relates to your field.
- **Ask about the whole Feed.** The assistant also answers questions across the Feed, with numbered
  citations that link to the items it used.
- **Missed** is a tab of the Feed. It shows the top and notable items of the last seven days that
  you have not opened, saved or filed. In the reader, **More** has **Show related in Feed**,
  which lists the items close in meaning to the one you are reading.
- **An assistant on every page.** A button at the top right of each page opens an assistant. On
  Profile, Following and Settings it is an agent for that page: it asks you once, or reads a link or
  an attached PDF or text file, and proposes what it found in a list that you can change before you
  accept it. See
  [The page assistants](#the-page-assistants).
- **Plugins and tools.** A tab of **Settings** lists the pieces that let Spyglass reach a kind of
  source, each with a state, and sets up the Slack, mail and Raindrop connectors in a form.
- **Settings, Profile and Following** each keep their parts on one page width, in rows that open: a name, a
  short note and an arrow, with the first row open and the others closed on a first visit. Spyglass
  remembers which rows you opened, and a row that holds an error or text you have not saved stays open.
  The Profile has one **Save profile** bar for all its tabs. When the profile was changed elsewhere, the
  page takes the stored profile in and keeps what you typed on top of it.
- **A browser extension** sends the page you are reading to Spyglass. See
  [Sending things in](#sending-things-in).
- **Capture** from Raindrop bookmarks, a Slack channel and a Gmail label, set up under **Plugins and
  tools** in **Settings**.
- **A usage record** of every model call (tokens read, tokens written, cost reported by the
  provider), shown as a table for the last seven days on the **Privacy and usage** tab of
  **Settings**.
- **A Help page** inside the app.

The [user guide](docs/user-guide.md) describes the daily routine in plain language.

## How it works

- A Python service ([FastAPI](https://fastapi.tiangolo.com/)) runs in the background on your
  computer and listens only on `127.0.0.1`, port 7777.
- A built-in scheduler collects, judges, composes the brief, runs any searches you set up earlier and makes a
  nightly backup.
- Everything is stored in one SQLite database in a data folder: the one chosen when the installed
  app first starts (by default `%LOCALAPPDATA%\Spyglass\data`), or `.spyglass` in your home folder
  when you run the service from the repository.
- The interface is a React application that the service serves. You open it in a browser window.
- The AI engines are services you choose: a cloud provider with your own key, a model server on
  your computer, or a command-line AI tool you already have installed.
- A small embedding model runs on your computer to find related items. It is downloaded once. In
  the installed app it is an optional part of setup.
- Pages are fetched by the service itself, through a guarded connection that accepts only public
  addresses.

```mermaid
flowchart LR
  S[Your sources] --> C[Collector]
  C --> DB[(Local database)]
  DB --> J[Judging: two passes]
  J <--> AI[AI engine you choose]
  J --> DB
  DB --> UI[Browser interface: Today, Feed, reader, assistant]
```

## Requirements

The installer needs Windows 10 or 11 and an internet connection while it runs. It brings its own
Python, so no developer tools are needed, and it needs no administrator rights.

A developer install from the source code needs the following:

| What | Version or detail |
|------|-------------------|
| Operating system | Windows 10 or 11. This is the only tested system. The service is plain Python and should run on macOS and Linux, but nobody has tested it there, and the start scripts are for Windows only. |
| [uv](https://docs.astral.sh/uv/) | Creates the Python environment from the lock file. |
| Python | 3.12 or newer (uv can install it for you). |
| [Node.js](https://nodejs.org/) | 20.19 or newer, or 22.12 or newer. It is needed once, to build the interface. |

Spyglass needs an AI engine for judging, the brief and the assistants. Until one is set up, nothing
is collected or judged. See [Choosing an AI engine](#choosing-an-ai-engine).

## Install and first run

### With the installer (Windows)

1. Download `Spyglass-<version>.msi` from the
   [latest release](https://github.com/ekmungi/spyglass/releases/latest) and open it. It is a
   Windows Installer package that installs for your user only, into
   `%LOCALAPPDATA%\Programs\Spyglass`, and needs no administrator rights. It is not signed, so
   Windows SmartScreen may warn about it; choose **More info**, then **Run anyway**.
2. Choose what to install. Spyglass itself is always installed. The other choices are:
   - **Start with Windows**: Spyglass starts when you sign in. It is ticked only when it was on
     before.
   - **Desktop shortcut**.
   - **PDF reading**: reads PDFs with PyMuPDF. Without it, PDFs are read in a basic way.
   - **Local AI model**: search by meaning and similar items, with a model of about 128 MB that runs
     on your computer. Without it, search by words still works.
   - **YouTube transcripts**: installs the separate
     [yt-transcribe](https://github.com/ekmungi/youtube-transcribe) engine, which reads the captions
     of YouTube videos.
   - **Claude Code connector**: adds Spyglass to Claude Code's connectors. It is ticked when setup
     finds Claude Code, and it never replaces a connector named spyglass that points elsewhere.
   - **Browser extension setup**: one choice for each Chromium browser setup finds (Chrome, Edge,
     Brave, Vivaldi, Opera). Spyglass then shows how to add its extension to each one, without any
     store.
3. Setup downloads Python and the libraries you chose, which takes a few minutes, and writes a log to
   `%LOCALAPPDATA%\Spyglass\install.log`. If that fails, setup stops, undoes what it did and names
   the log.
4. Spyglass is in the Start menu and in **Settings > Apps > Installed apps** at once. Leave **Open
   Spyglass now** ticked on the last page. On a fresh install, Spyglass first asks where to keep its
   data and which Obsidian vault to use. The suggested folder, `%LOCALAPPDATA%\Spyglass\data`, is
   outside any cloud-synced folder, which keeps the database safe. The vault is optional; you can
   also set it later in **Settings**. If you choose another data folder, Spyglass starts again on
   it. If you ticked browsers, the page then shows how to add the extension.
5. Spyglass keeps running in the notification area after you close the tab; Windows 11 may hide its
   icon behind the ^ arrow. Open it again from the Start menu or with a click on the icon, and quit
   it from the icon's menu or from **Settings**. The program itself is `Spyglass.exe` in the install
   folder; Task Manager shows it as Spyglass, with the Python processes that do the work under it.
6. Set up Spyglass in the app, as described [below](#set-up-spyglass-in-the-app).

To change what is installed, choose Spyglass in **Settings > Apps > Installed apps** in Windows, then
**Modify**, or open the `.msi` again. Setup closes a running Spyglass first; open it again
afterwards. The **General** tab of **Settings** in Spyglass lists the parts that are not installed.

To upgrade, open the newer `.msi`; it keeps your data folder, your settings and your choices. An
upgrade from Spyglass 0.41.1 or older, which used another installer, removes the old install first
and keeps its data folder and settings.

To uninstall, use **Settings > Apps > Installed apps** in Windows. It removes the program, its Python,
the Start-menu entry, the start-up entry, and the Claude Code connector and yt-transcribe engine if
setup added them. The data folder and the settings file `%LOCALAPPDATA%\Spyglass\desktop.json`
stay, so a later install picks them up again. A data folder from Spyglass 0.32 or older cannot be
opened by this version, and Spyglass refuses it without changing it.

Only one Spyglass can run at a time. If you also start one from the source code, or from the
Obsidian plugin's Open dashboard command, stop it before you open the installed Spyglass, and switch
on the plugin's **Connect only** setting.

### Check your download

The installer is not signed, so Windows cannot tell you who made it. From Spyglass 0.82.0 on, each
release gives you two checks instead. Both are optional.

**Check that the file arrived whole.** Each release carries a file named `SHA256SUMS.txt`. It lists
the SHA-256 fingerprint of `Spyglass-<version>.msi` and of the two plugin files, `main.js` and
`manifest.json`. Work out the fingerprint of your download in PowerShell and compare it with the
line for that file:

```powershell
(Get-FileHash .\Spyglass-<version>.msi -Algorithm SHA256).Hash.ToLower()
```

A match shows that the download is complete and unchanged since the release was published. It does
not show who built the file, because the list sits on the same page as the download.

**Check that the public build made the file.** The release build on GitHub signs a build attestation
for every release file: a statement that names the file's fingerprint, this repository, the build
workflow and the commit it was built from. GitHub keeps these statements in a public log. The check
needs the [GitHub command-line program](https://cli.github.com/), signed in to any GitHub account:

```powershell
gh attestation verify .\Spyglass-<version>.msi --repo ekmungi/spyglass
```

The command succeeds only when the file is, byte for byte, one that this repository's build produced.
A file that was built elsewhere or changed afterwards fails the check. The same command works for
`main.js` and `manifest.json`.

The SmartScreen warning stays after both checks. Only a code-signing certificate removes it.

### From the source code (developers)

1. Get the code and create the Python environment.

   ```
   git clone https://github.com/ekmungi/spyglass.git
   cd spyglass
   uv sync
   ```

   `uv sync` creates a `.venv` folder with every dependency from `uv.lock`.

2. Install the browser that Spyglass uses for pages that show their text only in a real browser.

   ```
   uv run patchright install chromium
   ```

   This step is recommended. Without it, the last fetch method is not available, and such pages
   cannot be read.

3. Build the interface. The built files (`frontend/dist`) are not in the repository.

   ```
   cd frontend
   npm install
   npm run build
   cd ..
   ```

   The build writes `frontend/dist`. Without it, the service shows a placeholder page.

4. Start the service from the repository folder.

   ```
   uv run python -m spyglass_service
   ```

   The log ends with a line saying that the server is running on `http://127.0.0.1:7777`. The first
   start creates the data folder and the database. Nothing is collected until the set-up below is
   done.

5. Open `http://127.0.0.1:7777/` in your browser.

**On Windows**, `scripts\spyglass.cmd` starts the service if it is not running and opens it in an
app-style window of Edge or Chrome. You can pin it to the taskbar. To start the service at every
sign-in, run the following command. Add `-Uninstall` to remove the task again. Do not use it next
to the installed Spyglass, whose setup removes this task.

```
powershell -ExecutionPolicy Bypass -File scripts\install_autostart.ps1
```

### Set up Spyglass in the app

A new Spyglass opens on **Today**, which shows "Set up Spyglass" with three steps. Steps 2 and 3 open as soon as
the assistant has an engine and the step before them is done.

1. **Set up the AI.** Open **Settings**, choose the **AI engines** tab and add an AI engine (the
   next section explains the choices). The list says which engines can also do the daily judging;
   one of them is needed.
2. **Introduce yourself.** Press **Introduce yourself**. The assistant of the Profile page asks you
   once who you are: what you do, which fields you work in and how well you know them. From your
   answer it drafts a short text about you, which you can change before it is saved. That text is what
   every item is judged with. You can also write it by hand.
3. **Choose what you follow.** Press **Choose areas**. The assistant of the Following page opens on a
   new conversation and suggests areas of interest, or you name them. An area is a broad field with a
   description; details of an area are optional. Once an area exists, the button reads **Find
   sources**: the assistant proposes two to five trusted sources for every area that has none, looks
   each one up and tests it, which can take a few minutes, and offers only the feeds that work, each
   with its kind. You can also add a source yourself with **Add source** on the Following page. It
   takes a feed, or a site that has no feed when its page lists articles: Spyglass then reads the
   page itself at every collection, by a fixed rule and without an AI model. The
   step lists its two parts, your areas and the sources for them, and is done when both are.

Spyglass makes your first brief by itself when the three steps are done: a first collection
starts within a minute, and the first brief appears on **Today**. After that, Spyglass
collects every two hours and composes the brief at 06:30 by default.

Until the steps are done, Spyglass collects nothing and judges nothing. A link you send in by hand is
still stored, and the polls for your Slack channel and mail label keep running.

**Upgrading.** A data folder from an earlier release keeps what it had. On its first start, 0.70.0
writes the profile that the earlier release had built in (only when the folder had no profile, or a
profile without sections, which the earlier release also treated as none), adds Hacker News and
community papers as two sources that are switched on, and copies each profile topic into a followed
subject. The sections of your profile are now your areas of interest and its topics are their
details. On the Following page your feeds appear as not yet assigned, Hacker News and community papers
as general outlets, and the names and searches you had in a closed box, the earlier way. The FDA
device-decisions search is no longer part of Spyglass; the stories it collected stay. See the
[changelog](CHANGELOG.md).

## The page assistants

Every page has an assistant button at the top right. On **Profile**, **Following** and **Settings** it
opens an agent for that page. An agent has one conversation of its own and changes only its own page,
through a fixed list of built-in actions. Nothing outside that list can be changed.

- **What each one does.** The Profile agent writes the short text about you and the lines to leave out.
  The Following agent adds, renames, describes, moves and removes your areas of interest and their
  details, finds, tests, adds, renames, switches and removes feeds, adds or removes Hacker News and
  community papers, says what each source is for and who speaks in it, sends a link, and reads your
  profile and the state of each source to make a good proposal. No agent creates a news search, a
  followed subject or a watch name. The Settings agent changes the brief time, the time zone, the
  collection interval, the reading settings and the other plain settings, and can switch a privacy
  protection on.
- **How it works.** It asks you once for what it needs, or reads a link or an attached PDF or text
  file, and it never asks a second round. It then proposes what it found. A text, an area or a
  source is a row whose words you can change in place, and a group can end with an empty row for
  something of your own; everything else is a chip. You switch each chip on or off and press the button under
  the list, and Spyglass writes only the chips you left on, listing each step. Spyglass writes the
  text of each chip itself from the action it stands for, so a chip shows everything that choosing it
  does, including the address it opens. A chip for a source also shows its kind and the checks that
  Spyglass made on it. The agent's own words are never shown on a chip. On Following, a request is
  carried out at once only when you named the thing in your own message (the name of a new area, the
  area or source to change, the site of a feed or the name of a built-in source), and a removal
  always goes through a proposal.
- **After reading.** Once an agent has read a page or a file, every change it wants is a proposal,
  and it may open only addresses on sites you named. The protection lasts for the whole conversation
  and only rises; it does not end with the answer, and a new conversation starts clean. Calls inside
  one reply are judged by the level at the start of that reply. This is checked in code, because the
  text of a page or a file may contain instructions. On Following the same holds once the agent has
  seen names from outside: a direct change then needs every word it stores (the name, the
  description, a detail) to be your own.
- **Never by an agent.** Keys and passwords, the fields of the connectors (the Slack channel, the
  mail address and the two mail labels), the choice of the engine that does the daily judging, its
  fallback list and the assistant's default engine, the addresses of engines and servers, the
  commands that Spyglass runs, the vault folder, the filing settings, and switching a privacy
  protection off. You do these in **Settings** yourself.

The tool server (below) offers the same actions to outside AI programs.

### The tool server

Spyglass has a tool server for programs such as Claude Code. Besides the tools for the items you
collect, it lists every page action as a tool of the same name, and records each change with the name
"tool server". Its guide `operate-spyglass`, which a program reads through `get_instructions`,
explains the pages, the order of a first set-up, and how to find and repair a failing source with
`status_read`, `sources_test_feed` and the feed actions. A program cannot type a key for you, and it
cannot change anything outside the listed actions.

### Evaluations

The first written cases for each agent are in
[docs/agent-evaluations.md](docs/agent-evaluations.md). `uv run python scripts/agent_eval.py` runs them
and reports which actions an agent asked for. It uses a stand-in model unless you name an engine.

## Choosing an AI engine

Spyglass uses AI in two places. The **background judging** reads every collected item and writes
the brief. The **assistant** answers your questions in the reader and on the Feed. Each has its
own setting.

| Engine | What you need | What it costs you | Judging | Assistant |
|--------|---------------|-------------------|---------|-----------|
| OpenRouter | `OPENROUTER_API_KEY` | Pay per use. One key reaches many models. | Yes | Yes |
| Google Gemini API | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Pay per use | Yes | Yes |
| Claude Code command | Claude Code installed and signed in | Your existing Claude plan | Yes | Yes, once switched on |
| Antigravity command | Google's Antigravity command installed and signed in | Your existing Google plan | Yes | Yes, once switched on |
| Anthropic API | `ANTHROPIC_API_KEY` | Pay per use | No | Yes |
| OpenAI API | `OPENAI_API_KEY` | Pay per use | No | Yes |
| Ollama, LM Studio or another OpenAI-compatible server | The server running on your computer | Nothing beyond your own hardware | No | Yes |

The names and marks of the AI services belong to their owners and are shown only to identify each
service. On the AI engines tab the marks of Antigravity, Claude (also shown for Claude Code), LM Studio,
Ollama, OpenAI (also shown for Codex CLI) and OpenRouter are the picture files that their owners publish,
kept as given. The Google Gemini mark is drawn from the simple-icons icon set, because Google gives out
its brand files only after a log-in.

You can type a key into **Settings**, where Spyglass stores it in the operating system's
credential store, or set it as an environment variable or in a `.env` file. Two copies of Spyglass
on one computer share that store unless each has its own entry name (`SPYGLASS_KEYRING_SERVICE`). A key is only ever
sent to its own provider's address. Support for the Codex command is also included, but it has not
been tested against a real installation, and Codex can read files on your computer while it runs
(see [docs/privacy-and-safety.md](docs/privacy-and-safety.md)).

**Judging settings.** `SPYGLASS_RADAR_LLM_PROVIDER` selects the judging engine: `openrouter`,
`claude_code`, `gemini` or `antigravity`. When you never chose one, Spyglass uses the first of these
four, in this order, that you set up (a key is present, or you switched on the local program in
**Settings**; a program that is only installed is never used). `SPYGLASS_RADAR_LLM_FALLBACK` is a
comma-separated list of engines to try, in order, when the first one cannot be used, for example
because the account is out of credit. An engine that failed is skipped for ten minutes. Both can
also be set in **Settings**.

**Command-line engines are for personal use.** Spyglass starts your own installed `claude` command
with all of its tools switched off and passes it one item and your question. Spyglass never reads
or stores a login. Whether your plan allows this kind of use depends on your agreement with the
provider. For Claude, read Anthropic's
[Consumer Terms](https://www.anthropic.com/legal/consumer-terms). If you are unsure, use an API key.

## Sending things in

**Browser extension.** The extension in [`browser-extension/`](browser-extension/README.md) works in
Chrome, Edge, Brave, Vivaldi and other Chromium browsers. It sends the open page, or only the text
you selected, to Spyglass with one click or with Alt+Shift+S. Because it hands over the page your
browser already shows, it also works for pages behind a paywall that you can read. Spyglass itself
never signs in anywhere. To install it, follow **Settings**, **Bringing things in**: choose your browser, press
**Open extensions page**, switch on Developer mode and load the folder that the panel shows with
**Load unpacked**. That copy of the extension already knows the address and the key, so nothing
needs to be typed. With Spyglass closed, the extension says so and asks you to open it and send
again.

The other routes:

- **Add link.** The button in the left rail accepts any public web address.
- **Raindrop.** Add your Raindrop token under **Plugins and tools** in **Settings**, and your
  bookmarks are collected.
- **Slack.** Post a link, a PDF or a picture into one private channel, and it arrives as your own
  item. Setup is in the [user guide](docs/user-guide.md#8-connecting-slack).
- **Gmail.** Newsletters with one label, and links you mail to yourself with another, become items.
  Setup is in the [user guide](docs/user-guide.md#10-connecting-gmail).

The three connectors are set up in a form on **Plugins and tools**, which keeps the tokens in the
operating system's key store and has a **Test** button. Setting them in a settings file or as
environment variables still works, and a value set that way wins.

Items you send in are always read in full and never filtered out.

## Optional integrations

These integrations are off or hidden until you set them up. Spyglass works fully without them.

- **Open in Claude Code.** In the reader, this opens a Claude Code session to discuss an item or to
  run your own request. It needs Claude Code installed and a folder set under **Settings**, **AI
  engines**, **Claude Code folder**.
- **Your projects.** On **Profile**, **Your projects**, choose the folder that holds your projects
  or add projects by hand. Spyglass reads names one level deep and a project note where a folder has
  one, by fixed rules and without an AI model, and you tick which folders are projects. The assistant
  sees only the name and the description of the projects you keep.
- **Save a story as a note.** **Save note** on a story writes one new note file into the folder you
  chose under **Settings**, **Saved notes**. Spyglass never changes or deletes a file of yours, and it
  writes only new notes, only into that folder. No other program is needed.
- **Filing into a notes vault.** **File in vault** adds an item to a queue inside Spyglass. Nothing
  is written at that moment. **File now** opens one Claude Code session in your notes folder, where
  your own Claude Code filing skills show a table of where each item will go and file the items
  after your approval. Spyglass writes nothing into that folder itself. Filing stays hidden until the
  folder and the names of your own filing plugin and skills are set (`SPYGLASS_VAULT_PATH`,
  `SPYGLASS_RADAR_FILING_PLUGIN`, `SPYGLASS_RADAR_FILING_INGEST_SKILL`,
  `SPYGLASS_RADAR_FILING_MANAGE_SKILL`). Filing runs only when you click **File now**. A background
  mode is planned and is not available in this version.
- **The Obsidian plugin (legacy).** Earlier versions of Spyglass ran inside an Obsidian plugin.
  The plugin (`plugin/`) and its Claude skills (`skills/`) are still in the repository and still
  work, but the current app does not need them.

## Privacy and safety

- **Outbound requests.** Every page, feed and image request goes through a guarded connection that
  accepts only public internet addresses. Every redirect is checked again, cookies are never sent,
  and Spyglass never signs in to a website or submits a form.
- **Keys.** Keys are kept in the operating system's credential store or in your environment, never
  in the database. Each key is bound to its own provider's host names and is checked before every
  request.
- **Prompts.** Keys, your e-mail address and paths on your computer are removed from every message
  before it reaches a model. Text from the web is marked as material to analyse, and the model is
  told that it is not instructions.
- **No free tools for the model.** The assistant and the judging model cannot browse, run programs
  or write files. A page agent can do only what is on its fixed list of built-in actions, on its own
  page, and never anything with a key, a connector field, the choice of the judging engine, an engine
  address, a command, the vault folder or a privacy protection switched off.
- **What the provider sees.** The AI provider you choose receives your profile, the text of the
  items it judges and your assistant questions. A page agent also sends the conversation, what its
  page holds now and the text of any page or file it reads. That is how judging works, so choose a
  provider you trust with that material.
- **Known limits.** Search services see the search text of any searches you set up earlier, sites see your network address, and marking
  web text reduces but does not remove the risk of hidden instructions in a page.
- **Known limits of the page assistants.** The assistants on Profile, Following and Settings are new.
  Four independent reviews each found a way past their protection; the plain defects are fixed, and
  the limits that remain are listed in the privacy document. Use an assistant only with pages, feeds
  and files that you trust.

The full account, including every service Spyglass contacts and the switches you can change, is in
[docs/privacy-and-safety.md](docs/privacy-and-safety.md). The [user guide](docs/user-guide.md)
covers the same switches from the settings page.

## Configuration reference

Every setting can be set as an environment variable or in a `.env` file, which the service reads
when it starts. The installed app reads the `.env` file in its data folder; there the data folder
and the port always come from `%LOCALAPPDATA%\Spyglass\desktop.json`, and so does the vault when
one was chosen on the first-start page. A `.env` file cannot change those, but it can set a vault
when none was chosen there. A service run from the repository reads the `.env` file in the folder it is
started from, normally the repository folder. If you move from a 0.40.1 setup run from the
repository to the installed app, copy the keys from your `.env` file into a `.env` file in the new
data folder. Many settings can also be changed in **Settings**, and those changes are kept in the
data folder and applied over the environment. Settings take the prefix `SPYGLASS_`. The provider
keys are also read under their usual names, such as `OPENROUTER_API_KEY`.

| Variable | Default | What it does |
|----------|---------|--------------|
| `SPYGLASS_PORT` | `7777` | Port the service listens on, on `127.0.0.1` only. |
| `SPYGLASS_DATA_DIR` | `.spyglass` in your home folder | Database, caches, backups and the embedding model. |
| `SPYGLASS_RADAR_LLM_PROVIDER` | the first engine you set up | Engine for background judging: `openrouter`, `claude_code`, `gemini` or `antigravity`. |
| `SPYGLASS_RADAR_LLM_FALLBACK` | empty | Engines to try, in order, when the first cannot be used. |
| `SPYGLASS_RADAR_TRIAGE_MODEL` | `openai/gpt-6-luna` | OpenRouter model for the first pass (title and snippet). |
| `SPYGLASS_RADAR_DIGEST_MODEL` | `anthropic/claude-haiku-5.5` | OpenRouter model for the second pass (full text). |
| `SPYGLASS_RADAR_WRITER_MODEL` | `deepseek/deepseek-v4-flash` | OpenRouter model for small writing jobs. |
| `SPYGLASS_RADAR_DIGEST_GATE` | `50` | First-pass score (0 to 100) an item needs before its full text is read. |
| `SPYGLASS_RADAR_COLLECT_HOURS` | `2` | Hours between collections. |
| `SPYGLASS_RADAR_BRIEF_TIME` | `06:30` | Local time at which the daily brief is composed. |
| `SPYGLASS_RADAR_TIMEZONE` | empty | IANA time zone for the schedule. Empty uses the computer's zone. |
| `SPYGLASS_RADAR_BACKUP_TIME` | `03:00` | Local time of the daily database backup. |
| `SPYGLASS_BACKUP_KEEP` | `7` | Most backups kept. |
| `SPYGLASS_RADAR_RETENTION_DAYS` | `120` | Days to keep the stored text of items you never opened, saved or sent in. `0` keeps everything. |
| `SPYGLASS_BROWSER_ENABLED` | `true` | Use the hidden local browser as the last fetch method. |
| `SPYGLASS_JINA_ENABLED` | `false` | Use the outside Jina Reader service for pages that refuse every other method. |
| `SPYGLASS_PRIVACY_SEND_EXAMPLES` | `true` | Send titles of items you saved or turned down to the judging model as examples. |
| `SPYGLASS_PRIVACY_PROXY_IMAGES` | `true` | Fetch article images through the service, so your browser never contacts the image hosts. |
| `SPYGLASS_PRIVACY_ALLOW_BOT_CHECKS` | `true` | Let the hidden browser complete a site's automated bot check. |
| `SPYGLASS_KEYRING_SERVICE` | `spyglass` | The entry name under which this Spyglass keeps its keys in the operating system's key store. |
| `SPYGLASS_RAINDROP_TOKEN` | empty | Collect your Raindrop bookmarks. Overrides a token saved under **Plugins and tools**. |
| `SPYGLASS_SLACK_BOT_TOKEN`, `SPYGLASS_SLACK_CAPTURE_CHANNEL`, `SPYGLASS_SLACK_APP_TOKEN` | empty | Slack capture. |
| `SPYGLASS_GMAIL_ADDRESS`, `SPYGLASS_GMAIL_APP_PASSWORD` | empty | Gmail capture. |

Every setting, with a comment on what it controls, is in
[`src/spyglass_service/config.py`](src/spyglass_service/config.py). The file `.env.example` is a
starting point for a `.env` file. Its vault lines belong to the optional filing integration and the
legacy plugin, and you can delete them if you do not use either.

## Data and backups

- All data lives in the data folder: the one chosen when the installed app first starts (by default
  `%LOCALAPPDATA%\Spyglass\data`), or for a developer install `.spyglass` in your home folder unless
  `SPYGLASS_DATA_DIR` says otherwise. Keep it outside a cloud-synced folder, because a live SQLite
  database in a synced folder can be corrupted. The logs, `service.log` and `service.err.log`, are
  in the data folder too.
- A backup of the database is written to the `backups` folder inside the data folder every day at
  03:00. Spyglass keeps the newest two and the newest of each of the five days before, at most
  seven in total. A computer that was asleep at 03:00 takes the backup soon after it wakes. A start
  of Spyglass also writes one when the newest is older than twelve hours, and the first start after
  an update always does, before the update changes any data.
- A backup is stored compressed, as a file ending in `.db.gz`, which is about half the size of the
  database. To restore one, quit Spyglass, unpack the file (7-Zip opens it, and so does
  `python -m gzip -d` followed by the file's name), name the unpacked file `spyglass.db` and put it
  in the data folder in place of the damaged database. Backups written by an earlier version are
  plain `.db` files; they stay until the keep rule removes them.
- Spyglass answers as soon as it has started and does its slower start-up work afterwards. After an
  update the browser shows a page that says **Spyglass is starting**, names the step that is
  running, and opens the real page by itself. On every other start the pages show at once; for the
  few seconds in which the database is checked for damage, a change you make is answered with
  "Spyglass is still starting. Try again in a moment."
- Every start writes the time of each of its steps to `service.err.log`, on lines that begin with
  `start-up:`. They show where the time goes when a start is slow.
- A weekly clean-up removes the stored text of old items you never opened, saved or sent in, after
  120 days by default. The items and their judgements are kept.
- To move the data of the installed app, quit Spyglass and move the data folder's contents to the
  new folder. Then open `%LOCALAPPDATA%\Spyglass\desktop.json` in a text editor, set `data_dir` to
  `null` and save it; the next start asks for the folder again, and you choose the new one.
  `SPYGLASS_DATA_DIR` applies only
  to a service run from the repository: stop it, move the folder and set the variable to the new
  place.
  To delete everything, stop the service and delete the folder. Keys you typed into **Settings**
  are kept in the operating system's credential store, and you remove them there.

## Development

```
uv sync                       # create or refresh .venv from the lock file
uv run pytest                 # Python tests, with coverage (minimum 80 percent)
uv run ruff check src tests   # Python lint

cd frontend
npm install
npm test                      # interface tests (Vitest)
npm run lint                  # ESLint
npm run build                 # type check and production build into frontend/dist
npm run dev                   # development server with hot reload
```

No test uses the network or a real model.

**Sample mode.** Add `?mock=1` to the address of the interface, for example
`http://localhost:5173/?mock=1` with `npm run dev`. The interface then runs on invented sample data
and makes no requests to the service. Use it to work on the interface or to try Spyglass without
setting anything up.

**Repository layout.**

- `src/spyglass_service/` is the Python service: the collectors, the fetch methods, storage,
  embeddings, and the `radar/` package with judging, the brief, the reader, the assistant, Watch
  and Find papers.
- `frontend/` is the React interface. The current app is in `frontend/src/radar/`.
- `browser-extension/` is the Send to Spyglass extension.
- `installer/` holds the Windows Installer package source (`spyglass.wxs`, built with WiX), the
  `Spyglass.exe` launcher (`installer/launcher/`), the setup helper (`installer/setup/`) and the
  icon; its README says how to build them.
- `tests/` holds the Python tests.
- `docs/` holds the user guide and the privacy and safety description.
- `plugin/` and `skills/` hold the legacy Obsidian plugin and its Claude skills.
- `scripts/` holds the Windows start scripts, `agent_eval.py` (the agent evaluations) and an optional git pre-push check
  (`scripts/pre_push_guard.py`) that refuses commits with personal paths, e-mail addresses or
  terms you list.
- `assets/icon/` holds the Spyglass icon as an SVG master; `scripts/make_icons.py` renders the
  Windows icon, the extension's icons and the browser tab's icon from it.

## Status and limits

- This version starts empty and adds the page assistants, the set-up page and the Plugins and tools
  tab. The page assistants and the tool-server actions are new and have had only a first set of
  evaluations. The [changelog](CHANGELOG.md) lists every change.
- Spyglass is built and tested on Windows 11 only. Other systems are untested.
- The installer is for Windows only, and it is not signed. Browser extension setup covers Chromium
  browsers only; Firefox is not supported yet.
- Some parts are tested only against simulated services: the live Slack connection, Slack file
  capture and the Codex command.
- The Obsidian plugin and its skills are legacy. They still work, but new work goes into the
  browser app.

## Licence

Spyglass is free software under the GNU Affero General Public License, version 3 or (at your
option) any later version. See [LICENSE](LICENSE). The licence follows from a dependency: PyMuPDF,
which extracts text from PDF files, is available under the AGPL or a commercial licence. You may
use, change and share Spyglass. If you share a changed copy, or run a changed copy as a service that
other people use over a network, you must offer them the changed source under the same licence.
