<p align="center">
  <img src="docs/images/hero.svg" alt="{{NAME}}" width="720">
</p>

<h1 align="center">{{NAME}}</h1>

<p align="center"><b>{{DESCRIPTION}}</b></p>

<p align="center">
  <a href="https://github.com/{{OWNER}}/{{NAME}}/actions/workflows/state-files-gate.yml"><img alt="State files check" src="https://github.com/{{OWNER}}/{{NAME}}/actions/workflows/state-files-gate.yml/badge.svg"></a>
  <a href="https://github.com/{{OWNER}}/{{NAME}}/actions/workflows/state-fresh.yml"><img alt="State fresh check" src="https://github.com/{{OWNER}}/{{NAME}}/actions/workflows/state-fresh.yml/badge.svg"></a>
  <a href="https://github.com/{{OWNER}}/{{NAME}}/actions/workflows/secret-scan.yml"><img alt="Secret scan" src="https://github.com/{{OWNER}}/{{NAME}}/actions/workflows/secret-scan.yml/badge.svg"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#features">Features</a> ·
  <a href="#how-to-use-it">How to use it</a> ·
  <a href="#whats-inside">What's inside</a> ·
  <a href="#tests">Tests</a> ·
  <a href="#learn-more">Learn more</a>
</p>

---

## Picture

<!-- Swap the banner for a real screenshot, photo or render once there is one:
     save it in docs/images/ and change the file name in the <img> tag at the top. -->
_A screenshot or picture of {{NAME}} goes here once there is something to show._

## Quick start

| Step | Do this |
|---|---|
| 1 | Get a copy: `git clone https://github.com/{{OWNER}}/{{NAME}}.git` |
| 2 | Open the folder: `cd {{NAME}}` |
| 3 | _First command to run, once there is one._ |

## Features

<!-- Agents keep this table current from the owner's requests and note where each came from; the owner never edits this page by hand (D-2026-12-19-agents-own-repo-files). -->

| Feature | What it does for you | Status |
|---|---|---|
| _First feature_ | _One plain sentence._ | 🟡 planned |

Status key: 🟢 works · 🟡 planned or in progress · 🔴 broken

## How to use it

_Write the everyday steps here, in plain words, one short step per line._

## What's inside

| Path | What it is |
|---|---|
| `README.md` | This page: the front door. |
| `SPEC.md` | What "done" means: goals, done criteria, limits. |
| `DECISIONS.md` | Why things are the way they are. |
| `GLOSSARY.md` | The words this project uses, in plain language. |
| `docs/` | Longer guides and pictures. |
| `.github/`, `scripts/` | The automatic checks that run on every pull request. |
| `AGENTS.md`, `.claude/`, `.cursor/` | Instructions for AI helpers. |
| `STATE.md`, `BACKLOG.md`, `archives/` | Where work stands, what is next, and past work. |
| `repo-profile.json` | Settings for this repo's AI helpers. |

## Tests

| Check | How to run it | Runs on its own? |
|---|---|---|
| State files | `bash .github/state-files-gate.sh HEAD` | Yes, on every pull request |
| State fresh | `bash .github/state-fresh.sh origin/{{DEFAULT_BRANCH}} HEAD` | Yes, on every pull request |
| Secret scan | `sh scripts/fetch-gitleaks.sh`, then `sh scripts/run-gitleaks.sh` (staged changes) | Yes, on every pull request |
| No CLAUDE.md | `python3 scripts/check_no_claude_md.py` | Yes, on every pull request |
| _Project tests_ | _Add the command once there are tests._ | _Not yet_ |

## Learn more

| Page | Read it when |
|---|---|
| [SPEC](SPEC.md) | You want to know what this project must do. |
| [DECISIONS](DECISIONS.md) | You wonder why something was done a certain way. |
| [GLOSSARY](GLOSSARY.md) | A word is unclear. |
| [docs/](docs/) | You want the longer guides. |

---

<sub>Started {{DATE}} from the workstation-core new-repo template.</sub>
