# Status board data

Read this when building or refreshing the project's status board.

Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled, use the plugin's install folder: two levels above this skill's folder.

## Data files

The board page loads these, each a JSON object `{"rows": [...], "meta": [...]}`. `meta` says where the rows
came from and when they were read.

| File | One row per | Fields |
|---|---|---|
| `summary` | the project (one row) | `open_questions`, `waiting_on_you`, `owner_todos`, `prs_open`, `blockers`, `threads_working`, `artifacts_need_action`, `left_to_finish`, `stale_score`, `stale_items` |
| `open_items` | question, to-do or piece of work in progress | `id`, `kind`, `item`, `since`, `where`, `status`, `waiting` (`yes`, `optional`, `no`), `link`, `link_label` |
| `finish` | backlog line still open | `repo`, `date`, `item`, `age_days`, `link`, `link_label` |
| `drift` | thing that adds to the stale meter | `area`, `item`, `age_days`, `points`, `link`, `link_label` |
| `artifacts` | artifact or shared file group | `name`, `kind`, `made`, `status`, `action`, `why`, `link`, `link_label` |
| `decisions` | recent decision | `date`, `repo`, `decision`, `link` |
| `prs` | recent pull request | `repo`, `pr`, `state`, `merged`, `title`, `url` |
| `phases` (optional) | app and phase, so an app can have several rows | `app`, `phase` (starts with its number: `3 Connected`), `done`, `left` (text or a list of short lines), `threads` (a list of `title`, `url`, optional `note`; may be empty), optional `idle` (shown when there are no threads) |

Optional fields, shown only when present: an `open_items` question row may carry `context` (one line) and
`choices` (a list of lettered choices), shown under the question; a `finish` row may carry `phase` and `when`
(`now`, `next`, `later`), and the finish line is then grouped by phase. The apps-by-phase table shows only when
the `phases` file has rows; its `meta` holds `updatedAt`, shown above the table and turned amber after 3 hours.

Every row carries a `link` that opens the place to act on it. `waiting` is `yes` only when this pass checked
that the user's action is still needed.

## The page template

`${CLAUDE_PLUGIN_ROOT}/skills/artifact-keeper/assets/board-page.html` is the board page, ready to use: the
count tiles (each jumps to its section, filtered), the waiting and open-items table, the finish line, the stale
meter, the artifact list, decisions and pull requests. It loads the data files above when opened.

- Make the project's page with `python "${CLAUDE_PLUGIN_ROOT}/hooks/status-board.py" render --project "<name>"
  --repos "<short names>" --out <working folder>/index.html`. It fills in the names and stamps the template's
  version. Publish it as the page of a data-board artifact (on claude.ai: the Data artifact
  type, one dataset per data file, same names). Never edit the copy inside the plugin.
- `--title "<title>"` sets the page's title and heading; the default is "<name> status board". Give `record` the same
  `--title`, so the next remake keeps it.
- `--phases top` puts the apps-by-phase table at the very top; the default is below the count tiles.
- A plain page's link (a page that is not a data board): add `--plain` and one of two ways to give it data.
  `--live <folder inside the project's shared files>` (for example `status-board/data`): the page reads the data
  files each time it opens, as the person looking at it, shows when they were last updated and has a "Read again"
  button. Declare the `files` capability with this project's id on the artifact, then publish. A refresh is only
  new data files, and a page shared by mistake shows no project data. Use this wherever the project has shared
  files. `--data <folder with the data files>`: the data is built into the page, so render and publish it again
  at each refresh; use it only where there are no shared project files. Either way it is published over that
  link as a new version and recorded with `record --url <link> --plain`.
- Times are shown in Eastern Time everywhere on the board; the data files keep UTC stamps (`...Z`).
- Phone layout: under 700 px wide each table row stacks, with the column name beside each value. The plain page uses one set of light and dark colors.
- Thread links: a row's `link` to a claude.ai project thread is shown as it is, one link. Opened from the
  board in the desktop app it lands on the thread there. Do not turn it into a `claude://` address: the owner
  tested that on Windows and the app said it "can't be opened here".
- After publishing, `status-board.py record --url <link>` writes the project's board record (the shared files'
  `status-board/ws-board-record.json`, a name only the hook uses). Nothing about the board is ever written into a repo: the board lives only in the project's artifacts library. The status-board hook reads it at each session
  start: no board, or one made from an older template, and the session is told to make or remake it. `check`
  prints the state.
- Whenever `board-page.html` changes, add its new version as the last line of `assets/board-page-history.txt`
  (a test fails until you do). The hook uses the list to tell an older board from a newer one.
- A change the user asks for on a project's board goes back into this template in the same pass, in the
  plugin's own project; elsewhere, report it as a plugin problem.

## Hand-kept input

`curated.json` holds what no code host can tell: `asof` (clock time of this pass), `repos`, `active_branches`,
`open_items` and `artifacts`, and optionally `phases` (the apps-by-phase rows) and `finish` (hand-kept finish
rows, for example by phase, added to the backlog lines). Rewrite it at the start of each pass from live checks.

- `repos`: a list of `{"repo": "owner/name", "short": "XX"}`. Optional per repo: `"decisions"` and `"backlog"`,
  the file's path when it is not `DECISIONS.md` / `BACKLOG.md` at the root. With no `decisions` path the helper
  takes the one the repo's `AGENTS.md` names.
- `active_branches`: branch names a thread is still working on (or `owner/name:branch`). They are not scored as
  stale.

The decisions list is not hand-kept: the helper reads the newest 6 entries of each repo's decision log on every
run, so it cannot fall behind.

## What the helper reads

| File | Layouts read |
|---|---|
| Backlog, open lines | `- [BKLG] ...` · `- <date> [BKLG] ...` · `- <date> (who): ...` with no tag · numbered table rows under a header with a `Status` column, unless the status starts with done, closed, parked, built, dropped, fixed or merged, or the section heading says Parked |
| Backlog, closed lines | `- [closed <date>] <item>` (also `[DONE ...]`): the open line whose words best match the start of `<item>` is the one it closes; when `<item>` starts with a date, only open lines of that date are tried. A sure match (three quarters of the words or more) takes the line off the list. A weak match (half or more) keeps the line, marked `maybe_closed` and shown as "Maybe closed: ...", because hiding a line that is still open is the worse mistake. A closing line that fits no open line closes nothing |
| Backlog, date | the date at the line start, else the first date in the line, else the date in its `-- name, <date>` signature |
| Decisions | `## D-<date>-slug: title` · `- <date>: title (...)` · `- <date> ADR-<date>-slug (...). ... Decision: ...` · `- **Title (who, <date>)**` · `## ADR-n: title (<date>, who)` |

`summary.maybe_closed` counts the weak matches; check those lines by eye. `summary.read_problems` lists every file that plainly has entries the helper could not read, or a decision log it
could not find. It also names a decision log whose newest entries are in a layout that
was not read (dated headings or bullets later than every decision shown), and a backlog of dated bullets none
of which was read. Show them on the board and fix the cause (name the path, or report the layout); a zero beside a
read problem is not a real zero.

## Stale meter

A single number that grows with age and amount of clutter. Points per item:

| Item | Points |
|---|---|
| A merged branch still on the host, or a branch with no open pull request | 1 + days since its last commit / 7 |
| The repo's state file verified behind the main branch | commits behind x 0.25 |
| Backlog lines older than 14 days | each line's age in days / 30, summed per repo |
| An artifact or file group whose status is not Current | 1 + days since it was made / 7 |

Levels: under 5 Tidy, under 15 Drifting, otherwise Needs a clean run. A branch with an open pull request
adds nothing. Show each item as a row that opens the place to fix it.

## Helper script (projects on GitHub)

```bash
python "${CLAUDE_PLUGIN_ROOT}/skills/artifact-keeper/board_data.py" <folder with curated.json>
```

It needs the `gh` command signed in. It reads `curated.json`, the repos' pull requests, branches, `STATE.md`
and `BACKLOG.md`, and writes the data files into `<folder>/data/`. Without GitHub, write the same files by
hand from whatever the project uses. Publishing the files to the page is done with the artifact tools of the
surface in use; the script only builds them. Keep the folder in the working folder or the
project's shared files, not the temp folder: the artifact tools refuse to publish files from a temp folder.
