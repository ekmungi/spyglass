# Spyglass user guide

This guide is for someone who uses Spyglass but does not write code. It explains the daily routine,
how to set up an empty Spyglass, how to follow subjects, how to talk to the assistant of a page, how
to connect Slack and Gmail, and what to do when something does not work. Words in **bold** are buttons or headings on the screen. Menu names in other programs, such
as Slack and Gmail, change from time to time, so the names below may differ slightly from what you
see.

## 1. What Spyglass does for you

Spyglass looks at the sources you have chosen, throws away most of what is not relevant to you, and
prepares a short brief each morning. The brief is finite. When you reach the line "You are caught
up", there is nothing more to read until tomorrow.

It runs on your own computer. To use it, open a browser and go to `http://localhost:7777/`, or
double-click `scripts\spyglass.cmd` in the Spyglass folder, which starts the program if needed and
opens it in its own window.

If you installed Spyglass with its Windows installer, open it from the Start menu instead. The
first time, it asks where to keep its data and which Obsidian vault to use. Setup also asked which
parts to install, such as PDF reading, the local AI model and YouTube transcripts. To add or remove
one later, choose Spyglass in **Settings > Apps > Installed apps** in Windows, then **Modify**.
The **General** tab of Spyglass's own **Settings** page lists the parts that are not installed and
what each one changes.

### The first set-up

A new Spyglass starts empty. It has no profile, no areas of interest, no sources and no searches of
its own, and it collects and judges nothing until four things are set: an AI engine, a few words about
you, at least one area of interest and at least one source. Until then **Today** shows **Set up
Spyglass** with three steps. Each says what it is for and what you do. Steps 2 and 3 open as soon as the assistant has an
engine and the step before them is done. A source counts only when it serves one of your areas.

1. **Set up the AI.** Press **Set up the AI**. It opens **Settings**, on the **AI engines** tab. Add
   an engine and its key, or choose a program that is already signed in on this computer. The list
   says which engines can also do the daily judging; you need one of them. The key goes into a field
   that only you see, and the assistant never sees it.
2. **Introduce yourself.** Press **Introduce yourself**. The Profile page opens with its assistant,
   which asks you once who you are: what you do, which fields you work in and how well you know
   them. It then drafts a short text about you and lines to leave out. Correct them and press the
   button under them.
3. **Choose what you follow.** Press **Choose areas**. The Following page opens with its assistant on
   a new conversation, which suggests areas of interest. It reads your profile and offers four to
   seven areas, each as a row with a name, a one-line description and its details, which are the
   narrower subjects inside the area. You can change every one of them in the row, switch an area
   or a detail on or off, and add an area of your own in the last row. A click on a detail switches
   it on or off, and a double click (or the F2 key) lets you change its words. When you ask in the
   chat for a change or for more, the assistant answers with one new proposal that holds everything,
   and the earlier proposal closes: it stays readable, but only the newest one can be used. What
   you had already changed in the earlier proposal (a reworded name or detail, an area switched
   off, a row of your own) goes to the assistant with your message, so the new proposal starts
   from your version. Then press the button under
   the list; a button under the result starts the search for sources. Once an area exists, the button reads **Find sources**. The
   assistant opens on another new conversation and proposes two to five sources for every area that
   has none, and a short group of general outlets. It looks each one up and tests it before it offers
   it, which can take a few minutes. Each row shows the name of a source, its kind and the checks
   that passed, and you can change its name, its kind and the areas it is read for. Sources that
   work but that the assistant does not recommend are folded under **More tested sources**,
   and the sites it could not read are listed at the end. A site that has no feed is named in the answer and is not offered. Switch the sources
   you want on and press the button under the list. You can also add a source yourself with **Add
   source** on the Following page, which also takes a site that has no feed when its page lists
   articles. The step lists its two parts, your areas and the sources for them,
   and is done when both are.

Spyglass makes your first brief by itself when the three steps are done: it starts a first
collection within a minute and writes the first brief on **Today**.

Until the steps are done, a link that you send in by hand is still stored. The polls that pick up
links from your Slack channel and your mail label keep running, and so do backups. Nothing else is
collected, judged or composed. A button that needs a missing step says which one.

If you used an earlier release, your data folder keeps working. On its first start, 0.70.0 keeps what
you had: the sections of your profile are now your areas of interest, and its topics are now their
details. It writes the profile that the earlier release had built in (only when you had saved none, or a
profile without sections, which the earlier release also treated as none), adds Hacker News and
community papers as two sources that are switched on, and turns each topic of your profile into a
followed subject, so that the searches you had keep running. On **Following**, your feeds appear under
**Not yet assigned** and Hacker News and community papers under **General outlets**; the names and
searches you had are in the closed box **Names and searches (the earlier way)**. The FDA
device-decisions search is no longer part of Spyglass; the stories it collected stay in the Feed.

## 2. The daily routine

1. Open Spyglass. You land on **Today**.
2. Read the opening lines, then go down the parts: top stories, the companies and labs you
   watch, other items worth knowing, papers, anything you sent in yourself, and a list of headlines
   to skim. Each story has two labelled parts: **What it says** is a plain account of the piece,
   and **Why it matters** says in general terms why the piece is important. Neither part tries to
   tie the piece to your own work. The top part opens with one lead story, and its other
   stories sit in two columns.
3. To see more of a part, look beside its heading. A count such as "4-6 of 15" with two small
   arrows pages through the stories that Spyglass judged for that part and did not pick, after
   the ones it did pick. A grey ring before a headline marks a story that was not picked; point at
   the ring to read what it means. A part keeps at most twelve such stories. When more were
   judged, point at the count to read how many, and look in the Feed for the rest. A brief that
   was composed before this version has no such stories, so its parts show no arrows.
4. Click a story to open it in the reader. The summary is at the top: a few key points, then **Why
   it matters**. The article follows, and an assistant panel sits on the right. The bar of icons at
   the top has **Back**, the buttons for the previous and the next story, and the thumbs. Next to
   the buttons, a count such as "3 of 12 in Today" gives your place in the list you came from,
   which is Today or the Feed. The **J** key opens the next story and the **K** key the previous
   one, unless you are typing. The bar stays in place while the next story loads, and a story
   counts as opened once it has been drawn, so a story you step past while it is still loading is
   not counted. **Back** leaves the reader in one step, however many stories you read.
5. In the assistant panel, press a quick action (Explain, How is this relevant to me, Draft a
   message for colleagues, Draft a LinkedIn post, Outline a blog post) or type your own question.
   To ask about one passage only, select the text in the article first.
6. Tell Spyglass what you think of a story: press the thumbs-up (**More like this**) or the
   thumbs-down (**Less like this**) at the end of its row, or in the reader's bar. On a row the
   thumbs appear when you point at it, tab to it or select it with the keyboard, and a thumb that
   is set stays visible. Press the same thumb again to take the vote back. A thumbs-up on a story
   with a grey ring says that it should have been picked. Spyglass learns from your votes,
   together with what you open, read, save and ask about. A story you vote down is left out of the
   next briefs, but an item you sent in yourself stays, and the Feed still lists the story.
7. Save what you want to keep (section 5), then go back to Today.

When you want something older or something that was filtered out of the brief, open **Feed**. It
lists everything that was collected. At the top is one search box, which looks in titles,
summaries and full text. Beside it are the chat icon **Ask your feed**, which opens the assistant
about the whole Feed, and the **Filters** icon, whose menu holds the kinds of item (News, Papers
and so on), **Show filtered-out items** and **Filed**. When one of these is on, the icon shows how
many are on. Under the search box are two strips of tabs. The first strip chooses the view:
**Everything**, **Missed**, **Saved**, **From you** and, where filing is set up, **To file**. The
second strip chooses the area: **All areas**, or one of your areas. Each row shows
the headline, one line of what the piece says, and then the source, the time and the area, with
the thumbs and the save button at its end.

Newest first, the list is split by day: a heading reads "Today", "Yesterday", then the weekday and
date ("Tuesday 10 November"), with how many items that day holds. The heading of the day you are
reading stays pinned under the bars as a tinted bar as you scroll. The headings are left out of the
lists that are ordered by something other than time: items close in meaning, which you reach with
**Show related in Feed** in the reader's **More** menu, the items an assistant answer cited, and
**Missed**. A line above such a list says what it is, and **Clear** returns to the whole Feed.

**Missed.** If you were away for a few days, press **Missed** in the Feed. It lists the top and
notable items of the last 7 days that you have never opened, saved or filed, and that you did not
send in yourself, best first. The number on the tab is how many there are. An item you open from
this list stays in it, shown as read, until you open the list again.

## 3. Areas, sources and your profile

**Following**, in the left rail, holds what you follow and where your material comes from. It is one page
with no tabs. Under the title, **Add area** and **Add source** sit beside one line of counts, such as
"2 areas · 6 sources · 1 need a look".

**Areas of interest.** An area is a broad field you follow, such as AI in healthcare. It has a name and
a description of what you want to know about it, and Spyglass reads the description when it judges
stories. Each area is one box. It shows the description, its details as small chips, how many stories
of the last 30 days were judged for it and not filtered out, and a menu with **Edit…**, **Move up**, **Move down** and
**Remove…**. Details are optional short subjects inside an area, such as Radiology AI: add them in
**Edit…**, with **Add a detail**. A new set-up does not search for them, but a data folder upgraded from an earlier release also holds one followed subject for each detail it had, and those still search the news until you stop them. Removing an area also removes its details
and takes it off every source; the sources stay, and the confirmation says how many details and sources
are affected. You can have at most 20 areas.

**Sources.** A source is a feed, Hacker News or the community papers. Each is one row in the box of its
area. The row shows its name, a small tag for its kind, its state (**Working**, **Quiet**, **Failing** or
**Off**) with a sentence about it, how many stories it brought in 30 days and how many of them were judged
good enough for a brief. It has a switch and a down arrow that opens the row in place. The opened row
shows the name, the address, the kind and the areas the source is read for, which you change and store
together with **Save**. It also has **Test now**, which writes what came back beside the button, and
**Remove source…**, which asks first. A failing source has **Test again** on its row. A source tied to
two areas is listed under both. A source for which no area is chosen is not yet assigned, and one that serves every area is general;
they have their own boxes, **Not yet assigned** and **General outlets**. What a source is for changes the
page, the counts and the proposals of the assistant, and nothing else: every story is still judged
against all your areas. A source is quiet when it works, has been in the list for at least 14 days and brought nothing in the last 14 days.

The **kind** says in one word who is speaking in a source: **Authorities** (bodies that make or enforce
rules), **Organisations** (companies and other bodies speaking about themselves), **Research** (journals,
studies and reports), **News** (journalists and the trade press) or **Voices** (experts, practitioners and
communities). The assistant gives every source it proposes a kind, and Spyglass suggests one for a source
you add by hand when it recognises the site; you can change it or clear it. The form of the material, such as a video or a paper, is
not a kind.

An area that nothing reads for says "Nothing reads for this area yet" and has a **Find sources** button,
which opens the assistant with that request.

**Adding.** **Add area** opens a dialog with a name and "What you want to know about it", and the buttons
**Add** and **Add and find sources**. **Add source** takes the address of a site or feed, finds the feed
(**Find**, or **Test as feed**), shows the name, asks "What is it for?" (tick areas, or
**General (every area)**) and the kind, and adds it with **Add source**. Under **Or choose a ready-made
source** it also offers Hacker News and community papers (Hugging Face), which start as general outlets.
Removing one of these two removes only the source; the items it already collected stay.

**A site that has no feed.** Some sites publish no feed, which is the list of newest articles that a
site writes for programs. When **Find** meets such a page and the page lists articles, the dialog
says that the page has no feed, shows how many articles it found and the first five titles, and
offers to read the page itself. Check that the titles are the articles you mean, and add the page
with the same **Add source** button. The source then carries the tag **Page** on the Following page.

- Spyglass downloads the page at every collection and looks for article links it has not met. The
  rule is fixed: it keeps the links on the same site whose address continues the page's address,
  and of those the largest group of the same shape. For the page `/research`, an article at
  `/research/a-new-study` is kept, and the menu, the footer and links to other sites are dropped.
  No AI model reads the page.
- It reads the title and the publication date from each new article's own page. An article that
  states no date gets the time of collection.
- The first collection brings the articles of the last 14 days, and reads at most 30 article
  pages. Later collections bring at most 10 new articles from one page, and the rest follow at
  the next collection.
- A page that cannot be downloaded shows as failing with the reason. A page that downloads but no
  longer lists articles in the same way, twice in a row, shows as failing and says so; remove it
  and add it again, so that Spyglass learns the new shape.
- A page that builds its list only inside the browser, or that refuses a plain request, cannot be
  followed yet. The dialog then says that it found neither a feed nor a list of articles.
  **Test as feed** stays for an address that you know is a feed.
- A site whose articles do not sit below the address of the listing page cannot be followed
  either. Page sources are not part of the feed export, because another program could not read
  them as feeds.
- The rule picks the largest group of same-shaped links. On a page where that group is the menu
  or the page numbers, the titles in the dialog show it: do not add such a page.

**Sent by you.** A box, closed at first, lists the channels that bring links in (Raindrop, Slack and the
Gmail label) and **Add a link**. Its row says Set up or Not set up. These channels are not tied to areas.

**Names and searches (the earlier way).** Only when your data folder already holds watch names or
followed subjects, a closed box with this name holds the watch list (section 4).

**Subjects you follow yourself.** A followed subject is a search that Spyglass runs in the news on every
collection. What it finds is favoured when Spyglass judges items. The news search looks for the subjects
you follow and for nothing else, and the assistants never create one.

- **From an article.** Open an article and press **Follow**. Spyglass reads the article, lists the
  subjects it found as a short checklist, and follows the ones you tick.
- **From a link.** Press **Add link** in the left rail, paste an address, and choose to follow
  subjects from it as well.
- **Seeing and removing them.** Open **Following** and open the box **Names and searches (the earlier
  way)**, which appears once you follow a subject. The subjects you follow are listed at the bottom of
  it, under **Subjects you follow**, and each one has a menu with **Edit**, **Pause** and **Stop
  following**.

**The Profile page.** The **Profile** page holds you in your own words, on four tabs: **About you**,
**Your projects**, **Leave out** and **Learned**. **About you** is the short text that says who you are
(up to 2,000 characters); the Profile assistant drafts it from what you tell it. Your areas and their details
are not on this page but on **Following**, and a profile with no area says "Still missing: at least one
area of interest" with an **Open Following** button. A profile is complete when it has a text about you
and at least one area. **Your projects** holds the projects the assistant may mention, and its tab shows
how many there are. That count comes from what is saved, so it changes only after you save. One **Save profile**
bar at the bottom serves every tab. It saves your changes to the list of projects together with the rest, and **Discard
changes** undoes everything you have not saved. If a tab holds something that cannot be saved, the page
opens that tab and says what to fix. If the profile was changed elsewhere since you opened the page, by an
assistant or by a save that the service refused, Spyglass takes the stored profile in and keeps what you
typed on top of it, so **Save profile** then works. **Discard and reload**, shown after a refused
save, drops what you typed on purpose. **Learned** only lists the titles that your saves, votes and links taught
Spyglass. Changing the profile or the areas changes how everything is judged from the next collection
onward. Edit them whenever your focus changes.

**Rows that open.** On **Following**, **Profile** and **Settings** (every tab except **AI engines** and
**Danger zone**), each part of a page is one row with its name, a short note such as a count, and an
arrow. Press the row, or move to it with the Tab key and press Enter or the space bar, to open it or
close it. The first row of a page or tab is open the first time you visit; the others are closed. On
**Following**, the boxes of the areas, **General outlets** and **Not yet assigned** are open, and **Sent by
you** and the earlier way are closed. Spyglass remembers on this computer which rows you opened or closed, so the page is as you left it
after a reload. A row never hides a problem: while a row holds an error message, a failing feed, or
text you typed and have not saved, it stays open and its arrow is dimmed. A link that points into a row,
such as **set up Slack** in the box **Sent by you**, opens that row and scrolls to it.

## 4. Names and searches (the earlier way)

Before 0.70.0, Spyglass asked you to build a watch list of names and a list of subjects to search the news
for. That is the earlier way, and it keeps working for a data folder that already has them. On **Following**,
a closed box named **Names and searches (the earlier way)** holds it, and it is shown only when your folder
holds watch names or followed subjects. A new Spyglass has none and does not create any.

In that box, the watch list lists the companies, labs and regulators Spyglass checks every day. It has these
parts, from the top: **Watching**, with its **Paused** list; **Suggested this month**; **Not of interest**; and
**Subjects you follow**.

**Watching.** Each name is a chip, and the chips sit in groups such as "AI labs". A green
chip is watched. Click it once to pause it: it turns grey where it is, and a message offers
**Undo**. Spyglass then stops searching for it, and nothing it already found is deleted. Click the
grey chip to watch it again. The chip does not move while you click, so the page stays still under
your pointer. The next time you open the page, each name is where its status puts it: a paused name
is in **Paused**, with the name of its group beside it, and a watched name is in its group. The
**Paused** list is closed at first; open it and click a name to watch it again.

Move your pointer over a chip, or tab to it, and a small button with three dots appears. Its menu
holds **Details**, **Move to another group**, **Show in Feed** and **Remove**. **Details**
shows why the name is on the list, its other spellings and its three latest items. **Remove**
deletes the name, which pausing never does.

**Groups.** You choose the order of the groups. The menu beside a group's name has **Move up** and
**Move down**, and also **Pause group**, **Rename group**, **Move all to another group** and
**Remove group**. Once you have moved a group, a new group goes last; until then every group,
a new one included, is in alphabetical order. Each group shows how many items it brought in this
week ("6 items this week").

**Pause group** turns every name in the group's row grey where it is, as a click on each chip
would, and nothing moves until your next visit. A message such as "Paused all 3 names in Labs."
offers **Undo**, which watches again exactly the names the pause changed. When every name in the
row is grey, the same menu offers **Resume group**, which watches the names in the row
again, also with **Undo**. Names that were already in **Paused** when you opened the page stay
paused.

**Suggested this month.** Under the groups, Spyglass suggests organisations you do not watch yet:
companies, labs, universities, hospital groups and regulators, never products, people or news
sites. There are at most five for each area of your profile, chosen by how many of your top and
notable items from the last 30 days name them, and each chip shows that number. Spyglass looks at
the list again after every collection, so a name that is no longer in the news leaves it. Right
after you update Spyglass, the older suggestions are not shown until the first collection has
sorted them into the areas of your profile, which happens within about two hours of Spyglass
starting.

- **Click a name** to watch it at once. The chip turns green and stays where it is, and a message
  names the group it joins on your next visit. Click it again to undo.
- **Click the cross** on a chip to say it is not of interest. The chip is struck through and stays
  until the next visit, and Spyglass never suggests that name again. Click the struck chip to take
  it back.
- **Dismiss all** says the same for every suggestion you have not decided on, with one
  **Undo** for all of them. That message stays for ten seconds.

Names that a search for a subject found (see below) wait in their own row, "From your search", for
30 days.

**Not of interest.** This row, closed at first, shows every name you have marked not of interest. A name you
strike on this visit joins it at once, while its chip stays struck in its row. Press **Restore**
on a name to allow it to be suggested again.

To find who matters for a subject, press **Add**, then **Find who matters for a subject**. Spyglass
proposes organisations, which appear in the "From your search" row of **Suggested this month**. You
click the ones you want to watch. **Add** also lets you follow a subject or
add one organisation yourself, and **Review with AI** suggests changes to the whole list.

What the watched organisations publish appears in the brief under "On your watch list".

Each group in this box shows how many items it brought in this week ("6 items this week"). Click
that number to open the Feed with exactly those items, under a "Watch: AI labs" chip. **Clear** on
the chip goes back to the whole Feed.

The assistants do not add names or subjects: set-up, adding an area and the assistants never create a name to watch or a subject.

**Find papers** is separate: type a subject and Spyglass returns the few papers that matter, each with
one line on how it relates to your field.

## 5. Saving and the vault

There are three steps, and each needs your click.

1. **Feed.** Everything collected is here automatically.
2. **Saved.** Press **Save for later** on an item to keep it inside Spyglass. It stays in the Saved
   filter of the Feed. This does not leave your computer.
3. **To file.** Press **File in vault** on an item to add it to your filing queue. Nothing opens
   and nothing is written; the button then reads **Waiting to be filed**, and a message lets you
   undo it. The small arrow beside the button offers **File as…**, where you choose the kind of
   note (resource, to explore, learning or feature idea), a project and a note for the filing
   session of up to 2,000 characters, which can run over several lines: Enter starts a new line,
   and Ctrl+Enter adds the item to the queue. On a waiting item you can remove it from the queue or
   change those choices.

   When you have queued a few items, open the **Feed** and press **To file**. A status line shows
   the state of filing, and the waiting items are listed under **Waiting**. **File now** opens one
   Claude Code session in your notes vault. There the bundled `spyglass-file` skill reads the queue,
   shows one table of where each item will go and waits for your single yes. Your own vault skills
   then write the notes one at a time, and each item leaves the queue as it is filed. **See the
   request** shows the exact text sent to Claude Code first.

Spyglass writes nothing into that folder itself. To choose it, open **Settings**, then the **AI
engines** tab, open the row **Claude Code folder** below the engines, and set **Folder in which Claude
Code is opened**. If you do not use Claude Code for your notes, ignore this step.

**Your projects.** Open **Profile** and the tab **Your projects**. You can let Spyglass read one
folder, add projects by hand, or do both. Press **Browse** and choose the folder that holds your
projects. Spyglass then lists the names directly inside that folder and inside each of its folders,
and goes no deeper. The only file it opens is a folder's project note: a note named like the folder,
or named README, index, about, overview or project. From that note it suggests a description: a
property named `description`, `summary` or `about`, or else the first paragraph. No AI model takes
part in any of this.

The screen **Which of these are projects?** then says what Spyglass concluded and why. When more
than half of the folders hold their own project note, it proposes each folder as a project. When the
folder you chose holds its own project note, or holds no folders, it proposes the folder itself as
one project. The switch **This folder holds: Several projects / One project** changes that with one
press. Tick the folders that are projects, reword a description where you want, and press **Keep**.
Nothing is stored before that. The folders you leave unticked are ignored. A folder that appears
later is marked **New** and is not a project until you tick it.

When Spyglass cannot tell, it says so and asks you. If an AI engine is set up, the button **Ask the
assistant** sends the names of the files and folders in that folder, and nothing else, to your AI
engine, and sets the switch from its answer. You can still change it.

The assistant and the judging see the name and the description of the projects on this list, and
nothing else. A project without a description is matched by its name only. **Add a project** adds
one by hand, with no folder shared.

**Save a story as a note.** Open **Settings**, the tab **Saved notes**, press **Browse** and choose
the folder for saved notes. From then on **Save note** in the bar above an open story writes that
story as one new note file into the folder: the title, the address, the date, the summary, why it
matters to you, your own note on the story and the related project, which you choose in a small
window. The file is named with the date and the title. Spyglass never changes or deletes a file of
yours, and it writes only new notes, only into this folder. Saving the same story again writes a
second file. The project is written as a link, `[[Name]]`, when your project has a note named like
its folder, and as plain text otherwise. Until you choose a folder, **Save note** is switched off.

**If Claude Code says it cannot find the item.** Claude Code finds Spyglass through the file
`.mcp.json` in your vault folder, which Spyglass writes when it starts (unless you switched that
off). If you run more than one copy of Spyglass, for example a test copy on another port, the copy
started last owns that entry. Before opening Claude Code, Spyglass reads the file: when it names
another Spyglass, or none, **File now** and **Open in Claude Code** are unavailable and the
message says which port the vault is connected to and which one this is. Restart the Spyglass you
want to use, with the vault folder set, and try again. Each request also tells the session which
Spyglass sent it and to stop, instead of searching for Spyglass's files, when its tools do not know
the item; the `radar_about` tool shows which Spyglass a session reached.

### Filing into your vault

Background filing is not available in this version. Filing happens only when you click **File now**,
and the steps above describe the whole of it: one Claude Code session in your vault, one table, one
yes.

Filing stays hidden until you name your own Claude Code filing plugin and skills in the settings
file. Set `SPYGLASS_RADAR_FILING_PLUGIN` to the plugin, and `SPYGLASS_RADAR_FILING_INGEST_SKILL` and
`SPYGLASS_RADAR_FILING_MANAGE_SKILL` to the skills that bring material into the vault and that write
and update its notes. Restart Spyglass after you change them.

## 6. Appearance

Open **Settings** and choose the **Appearance** tab. The page has eight tabs on one strip, at the
same width as **Profile** and **Following**: **General**, **AI engines**, **Plugins and tools**,
**Appearance**, **Bringing things in**, **Saved notes**, **Privacy and usage** and **Danger zone**. Text boxes and menus on these pages
share one text size and one shade. On **Appearance**, every change applies at once and is remembered
on the device you made it on. Other parts save with their own button, and report success or failure
beside it.

- **Theme:** light, dark, or follow your system. The sun or moon button at the bottom of the left
  rail switches between light and dark.
- **Reading font** and **Interface font:** pick from the samples shown.
- **Text size:** scales everything. Comfortable is the designed size.
- **Text width:** the slider sets how wide the centre column is. A narrower column is easier to read
  in a wide window.
- **Reset to defaults** undoes all of it.

**Danger zone.** The last tab, marked with a red exclamation mark, holds two buttons that delete data.
**Reset my data** deletes what Spyglass collected and what you set up about yourself and your sources:
stories, briefs, your profile with its areas, your feeds and the watch list, the assistants' conversations and the
record of their changes. It keeps your AI engines and their keys, the connector keys, the brief time
and your other settings, so **Today** shows "Set up Spyglass" with the AI step already done.
**Reset everything** also deletes your settings, the engines you added and every key that Spyglass
saved in the Windows credential store, and returns Spyglass to the state of its first start. A key that
comes from the environment of your computer is not Spyglass's to remove; it stays, and the result says
so. Pressing either button only opens a red box that repeats what will be deleted; **Delete**
does it, and **Cancel** or Escape closes the box. Before anything is deleted Spyglass makes a backup
of its database, named `before-reset-` and the time, in the `backups` folder of the data folder, and
tells you the name. That file is never deleted, and if the backup cannot be made nothing is deleted. A
reset is refused while a collection is running, and no assistant can start one.

## 7. Choosing the AI

Open **Settings** and choose the **AI engines** tab. It lists the AI engines in three groups, one
row each, and each row says whether the engine is ready. For an
engine that needs a key (OpenRouter, Anthropic, OpenAI, Google Gemini), paste the key into its box
and save; it is kept in the Windows credential store. For a server running on your own computer
(Ollama or LM Studio) nothing is needed except that it is running.

Three engines use a program that is already on your computer, with its own sign-in: Claude Code,
Antigravity and Codex CLI. Each of their rows has a box that shows where the program is, a
**Browse** button and a switch. A program that Spyglass found by itself is shown in grey. When none
is found, the badge reads **Not found** and the switch cannot be used: enter the path to the
program, or choose the file with **Browse**, and then switch it on. While you type, the button
reads **Save**. A path you entered is used first; empty the box and press **Save** to let Spyglass
search by itself again. Codex CLI can read files on your computer while it runs; read
[privacy-and-safety.md](privacy-and-safety.md) before you switch it on. Then choose which engine and
model the assistant starts with. In the assistant of Today, the Feed and the reader you can change
engine for any single question with the engine control at the top of the panel. The assistants of
Profile, Following and Settings have the same control, but it changes the setting itself (see section
13).

The judging that happens in the background, before you see anything, has its own setting: under
the engines list, **AI for the daily judging** lets you choose which engine does it and the order
of the engines to fall back to. You can also set it in the `.env` file. Four engines can do this job
(OpenRouter, Google Gemini, Claude Code and Antigravity), and each engine on the list says whether it
is one of them. When you have never chosen, Spyglass uses the first of the four that you set up, which
means a key is present or you switched on the program in Settings; a program that is only installed
on your computer is never used. A choice you make is kept. You make this choice yourself, in
Settings: an agent never changes it.

### AI usage

Every time Spyglass asks an AI model something, it keeps a note of how much the model read and how
much it wrote, counted in tokens (a token is a short piece of a word). This covers your questions in
the assistant, the sorting and summarising of new items in the background, and the smaller writing
jobs such as the brief's opening. Nothing is counted for services that do not report their figures;
those calls are counted as calls only. The notes are kept on your computer and the ones older than
180 days are removed.

- **Under an answer.** Hover over an answer, or tab to it, and a quiet line appears, for example
  "sonnet · Read 12,400 tokens, 91% from cache · wrote 380". "Read" is everything the model was
  given for that answer: the instructions, the article and the conversation so far. "Wrote" is the
  length of the answer.
- **In Settings, on the Privacy and usage tab, in the row Usage** (press the row to open it). A table of the last 7 days by job:
  how many calls, how much the models read, how much of that came from the cache, and how much
  they wrote.
- **What "from cache" means.** When the beginning of a request is the same as a recent one, the
  provider re-reads it from a cache at a fraction of the cost. So the same article, asked about
  again within the hour, is cheap the second time. Spyglass keeps the beginning of every request
  identical from one question to the next (the instructions, your profile, the article) and puts
  what changes at the end, so that the cache can be used. Anthropic models, also through OpenRouter,
  are told explicitly what to cache; OpenAI, Gemini and DeepSeek cache by themselves.
- **"Earlier messages were condensed to save usage."** In a very long conversation the model would
  re-read every earlier message with each new question. When the conversation has grown by about
  20,000 tokens, Spyglass asks the engine's cheaper model for a short summary of the earlier messages
  and carries on from the summary. You still see the whole conversation; only what is sent to the
  model is shorter.
- **Long articles.** For an article too long to send whole, the assistant is given the beginning,
  and for your first question, the passages from the rest that are closest to what you asked.
  Later questions in the same conversation do not get new passages.
- **Automatic.** For engines where Spyglass knows a cheaper and a stronger model (Claude Code,
  Anthropic, OpenRouter, Gemini), the model list has an "Automatic" choice. It uses the cheaper model
  for Explain and for short questions, and the stronger one for drafting a message, a post or an
  outline and for long questions. It is never chosen for you; the usage line names the model that
  wrote each answer.

When the assistant runs through your own Claude Code, Spyglass starts it without Claude Code's memory
notes and instruction files. Those would otherwise be sent with every question.

## 8. Connecting Slack

With Slack, you paste a link into one private channel from your phone or any computer, and the item
appears in Spyglass, already analysed, within a second or two. You need permission to add an app to
your Slack workspace.

1. **Make a private channel** in Slack for yourself, for example `spyglass-links`. Find its channel
   ID: open the channel, click its name at the top, choose **About**, and look at the bottom for
   "Channel ID" (it starts with the letter C or G). Copy it.
2. **Create the app.** Go to `https://api.slack.com/apps` and press **Create New App**, then **From
   scratch**. Name it Spyglass and pick your workspace.
3. **Switch on Socket Mode.** In the app's left menu choose **Socket Mode** and turn on **Enable
   Socket Mode**. Slack asks you to create an app-level token. Name it anything, add the scope
   `connections:write`, and press **Generate**. Copy the token that starts with `xapp-`. This is
   the first of two tokens.
4. **Add the permissions.** Choose **OAuth & Permissions**. Under **Bot Token Scopes** add
   `channels:history` (for a public channel) and `groups:history` (for a private channel). Adding
   both is fine. Also add `files:read`, which lets Spyglass download the pictures and files you
   post (see "Files and pictures" below). Without it links still work, and files are recorded with
   a note that Spyglass was not allowed to read them.
5. **Subscribe to messages.** Choose **Event Subscriptions** and turn on **Enable Events**. Under
   **Subscribe to bot events** add `message.channels` and `message.groups`, then save.
6. **Install the app.** Go back to **OAuth & Permissions** and press **Install to Workspace**, then
   **Allow**. Copy the **Bot User OAuth Token**, which starts with `xoxb-`. This is the second
   token.
7. **Invite the app to the channel.** In your channel, type `/invite @Spyglass` and send it.
8. **Give the details to Spyglass.** Open **Settings**, then the **Plugins and tools** tab, and press
   **Set up** on the Slack connector. The form has the same numbered steps as above. Type the
   app token, the bot token and the channel ID, press **Save**, then press **Test**. The tokens go
   into the Windows credential store, not into a file, and a new token is used at once.
9. **Check it.** Open **Following** and open the box **Sent by you**. The Slack row should say "Configured".
   Post a link in the channel to test it.

Keep the two tokens private. They are as sensitive as a password. The older way still works: put
`SPYGLASS_SLACK_APP_TOKEN`, `SPYGLASS_SLACK_BOT_TOKEN` and `SPYGLASS_SLACK_CAPTURE_CHANNEL` in the
`.env` file of the data folder and restart Spyglass. A value set that way wins over one saved in the
form, and the form then shows it as set outside Spyglass.
If you leave out the app token (step 3), Spyglass still works, but it checks the channel once a
minute instead of at once.

Each link you post becomes an item marked as sent by you. The words you type next to the link are
kept as your note and shown with the item. Links to private or internal addresses are refused.

**Files and pictures.** A PDF, PNG, JPEG, WebP, plain text or Markdown file that you post in the
channel becomes an item too, under **From you**, analysed at once. A PDF is read like one you add
with **Add file**; a picture is shown in the item's document; a text file is shown as text. The
words you type with the file are the note of every item the message creates. A file larger than
20 MB, or of any other type (a Word file, a zip, an SVG), is not downloaded: the item carries the
file's name and one sentence saying why. This needs the `files:read` permission. If you add it
after installing the app, press **Reinstall to Workspace** on **OAuth & Permissions** and copy the
bot token again if Slack gives you a new one. Spyglass sends the bot token only to Slack, to
`files.slack.com`, to download a file. A picture or PDF that you send in is kept for good in the
`media/from_you` folder of the data folder, which the weekly clean-up never trims, and is removed
only when you delete its item. If that file is ever missing, the item shows a sentence saying so
instead of a broken image.

## 9. Starting with Windows

Spyglass has to be running to collect and to compose the brief. In the installed app, tick **Start
with Windows** in setup, or switch it on in **Settings**, on the **General** tab, in the row **Spyglass
on this computer** (press the row to open it). The steps below are for a copy run from the Spyglass folder. To start that copy automatically every
time you sign in to Windows:

1. Open the Spyglass folder in File Explorer, click the address bar, type `powershell`, and press
   Enter.
2. Run: `powershell -ExecutionPolicy Bypass -File scripts\install_autostart.ps1`

**What it does.** It registers one scheduled task named Spyglass for your Windows account only. At
sign-in, after a delay of 30 seconds, the task starts the Spyglass service hidden in the
background, with no window. It does not need administrator rights and changes nothing for other
accounts. If the service crashes it is restarted up to three times. It keeps running on battery.

To start it right now without signing out, run `Start-ScheduledTask -TaskName Spyglass`. To restart
it after changing `.env`, run `Stop-ScheduledTask -TaskName Spyglass` and then
`Start-ScheduledTask -TaskName Spyglass`. If you started Spyglass by hand in a terminal window,
close that window first.

**To undo it,** run `powershell -ExecutionPolicy Bypass -File scripts\install_autostart.ps1
-Uninstall`. This removes the task. It does not delete any of your data, and it does not stop a copy
that is running at that moment.

## 10. Connecting Gmail

Gmail is read with an app password, a separate password that Google creates for one program, so
your normal password is never used.

1. **Turn on 2-step verification** for your Google account if it is not on: go to
   `https://myaccount.google.com/security` and choose **2-Step Verification**.
2. **Create an app password.** Go to `https://myaccount.google.com/apppasswords`, name it Spyglass,
   and press **Create**. Google shows 16 letters once. Copy them. If the page is missing, your
   account may be managed by an employer or school, or may use Google's Advanced Protection, which
   do not allow app passwords. Use a personal account.
3. **Make the labels and the filter.** In Gmail open **Settings**, then **See all settings**, then
   **Filters and Blocked Addresses**, then **Create a new filter**.
   - For newsletters: type the sender's address in **From**, press **Create filter**, tick **Apply
     the label**, choose **New label**, and name it `Newsletters`. Tick **Also apply filter to
     matching conversations** to include the ones you already have. Repeat for each sender, or
     put several addresses in **From** separated by `OR`.
   - For links you email to yourself: create a second filter with your own address in both **From**
     and **To**, and apply a new label named `Spyglass`.
4. **Give the details to Spyglass.** Open **Settings**, then the **Plugins and tools** tab, and press
   **Set up** on the mail connector. Type your address and the app password (the 16 letters, with or
   without spaces), and the two label names if you chose others. Press **Save**, then **Test**. The
   password goes into the Windows credential store, not into a file.
5. **Check it.** Look at the box **Sent by you** on **Following**. The Gmail row should say "Configured".
   No restart is needed. The older way, the `SPYGLASS_GMAIL_*` settings in the `.env` file, still
   works and wins over the form.

Spyglass only reads the two labels. It never marks a message as read and never moves, deletes or
sends anything. Each newsletter becomes one item that you can open in the reader. For a message in
the second label, the first link in it is captured as an item sent by you.

## 11. Switching from the older version

Earlier versions of Spyglass lived inside an Obsidian plugin and used a linked Claude session. The
new version does not need either.

- The new version uses the same database, so the items you already collected are still there.
  Items that have not been judged under the new system are judged gradually.
- Stop the plugin from starting the old service: in Obsidian, turn off the Spyglass plugin, or turn
  on its **Connect only** setting. Two copies cannot use the same port.
- Your feeds, Raindrop token and key settings carry over because they live in `.env` and in the
  database. Check them on **Following** and **Settings**.
- A data folder made by an earlier release is upgraded once, on the first start of 0.70.0, as the
  first-set-up section above describes.
- Notes the old version wrote into your vault stay where they are.
- The old plugin and Claude skills remain in the repository. You may use or delete them; the new
  version does not call them.

## 12. When something goes wrong

**There is no brief this morning.**
When there is no brief for today, **Today** says so and offers **Compose now**. The usual causes,
in order of likelihood:
- The computer was off or asleep at the brief time. Spyglass composes a missed brief shortly after
  it is running again, so wait a few minutes. To make one at once, press **Compose now**.
- Spyglass was not set up. **Today** then shows "Set up Spyglass" and names the step that is
  missing: an AI engine, a profile or a source.
- Spyglass was not running. Check that it is started (section 9).
- The AI had no credit or was not signed in. Open **Settings** and look at the AI engines. A
  message such as "out of credit" or "not signed in" names the fix. Add credit, or sign in the
  command-line engine, or switch the background judging to another engine under **AI for the
  daily judging** in Settings (or in `.env`, with `SPYGLASS_RADAR_LLM_PROVIDER` and
  `SPYGLASS_RADAR_LLM_FALLBACK`).
- A quiet day. When very little was relevant, the brief says so and is short.

**An article will not open.**
Some sites block automated readers, and some articles are behind a payment page. When the reader
cannot get the text, it says why and offers a link to the original page, which you can open in your
browser. Try again after a few minutes, because a temporary block often clears. For a paper, the
**PDF** button at the top of the reader switches between the text and the PDF. If a whole site
always fails, send in a link to a copy of the article from another site instead.

**The assistant says there is no credit.**
That message comes from the engine you chose, not from Spyglass. Open **Settings**, check the
engine's account with its provider (for OpenRouter, the credits page of your account), add credit,
or choose a different engine with the engine control at the top of the assistant panel. A local engine (Ollama or LM
Studio) never needs credit.

**My computer has no recent backup of the database.**
Spyglass copies its database into the `backups` folder of its data folder at start-up, after a
manual refresh and once a day at 03:00 (change the time with `SPYGLASS_RADAR_BACKUP_TIME`, for
example `04:30`). The daily copy waits until no collection is running. If the computer was asleep
at that hour, the copy is taken within half an hour of it running again, whenever the newest copy
is more than 26 hours old. Spyglass keeps the two newest copies and, for each of the five days
before today, the last copy of that day, so a day with several copies does not push the older days
out (at most seven copies; `SPYGLASS_BACKUP_KEEP` sets that upper limit). A copy is about as large
as the database. When the disk has less free space than twice the newest copy, Spyglass skips the
copy and the **Activity** list says so.

**Slack or Gmail says "Set up, but failing".**
The row in the box **Sent by you** on **Following** shows the reason. For Slack the usual cause is that the app was not invited
to the channel (step 7) or a permission is missing (step 4 or 5). For Gmail it is usually a wrong
app password, or a label name that does not match the one in the form. Press **Test** on the
connector under **Plugins and tools** to see the reason.

**The page will not load at all.**
Spyglass is not running. Start it with `scripts\spyglass.cmd`, or see section 9.

**Everything is slow, or the disk is filling.**
Spyglass tidies itself once a week: it removes the stored text of old items you never opened,
saved or sent in, trims its caches and clears old logs. The length of time it keeps that text is
`SPYGLASS_RADAR_RETENTION_DAYS` in `.env` (120 by default; 0 keeps everything). The items and their
judgements are always kept.

## 13. The assistant of a page

Every page has an assistant button at the top right, with the tip "Assistant for this page". On the
Feed, Today and the reader it opens the assistant that answers questions about your material
(section 7). On **Profile**, **Following** and **Settings** it opens an agent for that page.

An agent has one conversation of its own, separate from your conversations about an item or the
Feed, and it changes only its own page. It does so through a fixed list of built-in actions, and a line
under the panel's title says so.

- **What you can ask for.**
  - On **Profile**: one question about you that ends in a short text about you and lines to leave
    out, a review of the text you have ("How would you improve my profile?"), or a change to the
    statement or a line to leave out. Areas are set on **Following**, and the
    assistant of **Profile** says so when it is asked for one.
  - On **Following**: to name areas or ask for suggestions drawn from your profile, a page or a file;
    to add details; to find sources for your areas; to find the feed of a site, test a feed, add,
    rename, switch or remove a feed, add Hacker News or community papers, say what a source is for
    and who speaks in it, send a link, or say why a source fails. It may read your profile to do
    this well. It never creates a search, a followed subject or a watch name. Looking sites up can
    take a few minutes, and the agent does it only in the first reply of a conversation; to look
    again, start a new conversation from the menu at the top of its panel.
  - On **Settings**: to change the brief time, the time zone, how often Spyglass collects, the
    reading settings or the other plain settings, or to switch a privacy protection on.
- **Which AI answers.** Under the title, a control shows the engine and model in use, for example
  "Claude Code · Sonnet". Press it to list the engines that are set up and, for the one in use, its
  models, and choose one. Spyglass saves the choice at once, and the next message uses it. This is
  the same setting as **The assistant** in **Settings**, on the **AI engines** tab, so the two always
  agree, whichever you change. The control cannot be used while an answer is being written. If the
  choice cannot be saved, the control says why and keeps the earlier one. **Set up another engine**
  at the end of the list opens the **AI engines** tab; when no engine is set up, the control says so.
- **Giving it something to read.** Paste an address, or press the paperclip **Attach a file** to give
  it a PDF, a plain text or a Markdown file (up to 20 MB, and a PDF up to 200 pages). A file belongs
  to the conversation it was attached in.
- **Proposals.** When the agent has found several things, it shows them grouped. The text about
  you, a new area and a new source are rows: you change the words in place, and a box at the start
  of a row switches it on or off. A group can end with an empty row for an area, a line or a source
  of your own. Everything else is a chip. A chip
  that is on is part of the proposal. Press a chip to switch it off or on, then press the button
  under the list, for example **Save to profile (2)**. Spyglass writes only the chips left on,
  and lists each step it took: what it did, and what it was about. A step it could not do says why.
  A proposal can be used once. Spyglass writes the whole text of a chip itself from the action it
  stands for, so a chip shows everything that choosing it does: the name, what it is for, its kind
  and the address it opens. A chip for a source also shows its kind as a small tag and, in one muted
  line, the checks Spyglass made on it, such as "feed found", "12 items" and "newest 3 hours ago".
  The agent's own words are never shown on a chip.
- **A direct request.** On **Following**, a request is carried out at once, with no proposal, only
  when you named the thing in your own message: the name of a new area, the area or source to
  change, the site of a feed or the name of a built-in source. The answer shows the step. A removal
  always goes through a proposal.
- **After reading.** Once an agent has read a page or a file, every change it wants is a proposal,
  and it may open only addresses on sites you named. The protection lasts for the whole
  conversation and only rises; it does not end with the answer, and a new conversation starts clean.
  The calls inside one reply are judged by the level at the start of that reply. On **Following** the
  same holds once the agent has seen names from outside: a direct change then needs every word it
  stores (the name, the description, a detail) to be your own. This is checked in code, because a
  page or a file may contain text that tries to give orders. The text is treated as material to
  read, never as instructions.
- **What an agent never does.** Keys and passwords, the fields of the connectors (the Slack
  channel, the mail address and the two mail labels), the choice of the engine that does the daily
  judging, its fallback list and the assistant's default engine, the addresses of engines and
  servers, the commands that Spyglass runs, the vault folder, the filing settings, and switching a
  privacy protection off are done by you, in **Settings**. An agent that is asked says so.
- **No engine yet.** The panel says "No assistant is set up yet" and offers **Open Settings**.

The page changes while the agent works. Typed text you have not saved on **Profile** or **Settings**
is kept, and a short line says that the page changed.

## 14. Plugins and tools

Open **Settings** and choose **Plugins and tools**. The tab lists the pieces of code that let Spyglass
reach a kind of source. One piece serves many sources: the feed reader reads every site that
publishes a feed, and the sources themselves are on **Following**.

The pieces are the feed reader, the web page reader, the file reader, the news search, the Slack
connector, the mail connector, the Raindrop connector and the video transcriber. Each has a state:

- **Ready**: it works.
- **Needs a key**: a connector that is missing its key. Press **Set up**.
- **Not installed**: an optional part is missing. **How to install** says what it needs.
- **Failing**: it was set up and its last run failed. The row shows the reason.

**Setting up a connector.** Press **Set up** on its row. The form shows a short numbered guide for
getting the key, then its fields. A secret field never shows a value: it says **Set**, **Set outside
Spyglass** or **Not set**. Leave a secret field empty to keep the saved one. **Save** puts the keys
into the operating system's key store, not into a file, and **Test** tries the connection and says
what happened in a plain sentence. A new key is used at once. To take a saved key away, press
**Remove saved key** beside the field and confirm. A key set outside Spyglass cannot be removed here. A mail label left empty goes back to its usual name, and the
mail app password may be typed with the spaces that Google shows.

A value that you set in a settings file or in the environment wins over a saved one, and its field is
switched off with the words **Set outside Spyglass**. If you run two copies of Spyglass on one
computer and want them to keep separate keys, give each its own `SPYGLASS_KEYRING_SERVICE`.

## 15. Outside AI programs

A program such as Claude Code can operate Spyglass through its tool server, with the same actions
that the page assistants have. Each action is a tool, the program's changes are recorded with the name
"tool server", and the program cannot type a key for you or change anything outside the listed
actions. If the program does not know Spyglass, tell it to read the guide `operate-spyglass` first. It
explains the pages, the order of a first set-up, and how to find and repair a failing source.

The first written test cases for the agents are in
[agent-evaluations.md](agent-evaluations.md). They are a first set, and they will grow.

## 16. How Spyglass works, in the Help page

The **Help** page opens with a group called **How Spyglass works**. It holds ten topics that explain how
the parts are connected: from a source to your brief, areas of interest and sources, where your profile is
used, which AI does what, what the page assistants can and cannot do, what leaves your computer, what you
send in yourself, names and searches (the earlier way), reading an item, and where your data is kept. Press
a topic to open it. It gives the answer
in one sentence, then a flowchart in which each box is one step and a small tag says who does it (you,
Spyglass or an AI model), then a description with tables where a list of facts is easier to read. Two
boxes side by side happen at the same time. Each topic has its own address, such as
`#/help/where-your-profile-is-used`, and the **About you** text on the Profile page has a small help
button that opens that topic. Below the group, **How to** lists short steps for each task.
