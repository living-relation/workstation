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

Every row carries a `link` that opens the place to act on it. `waiting` is `yes` only when this pass checked
that the user's action is still needed.

## Hand-kept input

`curated.json` holds what no code host can tell: `asof` (clock time of this pass), `repos` (a list of
`{"repo": "owner/name", "short": "XX"}`), `open_items` and `artifacts`. The decisions list is not hand-kept: the helper reads the newest 6 entries
of each repo's decision log on every run, so it cannot fall behind. Rewrite it at the start of each pass from live checks.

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
surface in use; the script only builds them.
