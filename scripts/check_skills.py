#!/usr/bin/env python3
"""Check every skills/*/SKILL.md against the Agent Skills spec and this repo's skill rules.

Spec: https://agentskills.io/specification (checked with the official skills-ref library, pinned
to 0.1.1 in CI: pip install skills-ref==0.1.1).

For each skill folder it fails on:
- frontmatter skills-ref rejects (bad YAML, name, description, compatibility, unknown fields).
  Claude Code's own extra fields are allowed: CLAUDE_CODE_FIELDS below. Any other field fails.
- `allowed-tools` that is not a space-separated string (no commas).
- a body over 500 lines or about 5000 tokens. Tokens are estimated as characters / 4.
- a markdown link [text](path) to a file that does not exist (relative to the file that links it).
- a description that does not start with "Use".
- a plugin path written the old way (`<plugin>`, `<workstation>`, `<workstation-core>`) or a bare
  plugin top-level path such as `scripts/doctor.py` that exists in this plugin but not in the skill
  folder. Write `${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py` instead. A path that means the user's repo
  is fine when the words just before it say so ("the repo's `scripts/...`"). A skill that uses
  ${CLAUDE_PLUGIN_ROOT} carries the one-line fallback PLUGIN_ROOT_NOTE (for copies that do not fill it in).
- evals/trigger_queries.json and evals/evals.json that do not have the expected shape.
- a commands/<name>.md wrapper whose description differs from the skill's.

Exit 0 when every skill passes, 1 on any error, 2 when skills-ref is not installed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Claude Code skill frontmatter fields (code.claude.com/docs/en/skills) that the spec does not list.
CLAUDE_CODE_FIELDS = frozenset({
    "when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable",
    "disallowed-tools", "model", "effort", "context", "agent", "background", "hooks", "paths",
    "shell",
})
MAX_LINES = 500
MAX_TOKENS = 5000
# Top-level plugin folders. A bare path into one of them is a plugin file, not a skill file.
PLUGIN_TOP = ("scripts", "templates", "hooks", "memory", "instructions", "context", "workstation",
              "rules", "commands", "skills", "docs")
OLD_PLACEHOLDERS = re.compile(r"<(?:plugin|workstation|workstation-core)>")
BARE_PATH = re.compile(r"(?<![\w/.$}>\\-])((?:%s)/[\w./<>*-]*)" % "|".join(PLUGIN_TOP))
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
PLUGIN_ROOT_NOTE = ("Paths: `${CLAUDE_PLUGIN_ROOT}` is this plugin's folder. If it shows unfilled (for example in "
                    "the Cursor copy), use the plugin's install folder: two levels above this skill's folder.")
REPO_WORDS = re.compile(r"(?:repo's|repo’s|repository's|target repo|in the repo)\W*$", re.I)


def frontmatter_and_body(text: str):
    from skills_ref.parser import parse_frontmatter
    meta, body = parse_frontmatter(text)
    return meta, body


def check_frontmatter(skill: Path, meta: dict) -> list[str]:
    from skills_ref.validator import ALLOWED_FIELDS, validate_metadata
    errors = []
    unknown = sorted(set(meta) - set(ALLOWED_FIELDS) - CLAUDE_CODE_FIELDS)
    if unknown:
        errors.append(f"unknown frontmatter field(s): {', '.join(unknown)} "
                      f"(spec fields: {', '.join(sorted(ALLOWED_FIELDS))}; Claude Code fields allowed)")
    spec_only = {k: v for k, v in meta.items() if k not in CLAUDE_CODE_FIELDS and k not in unknown}
    errors.extend(validate_metadata(spec_only, skill))
    tools = meta.get("allowed-tools")
    if tools is not None:
        if not isinstance(tools, str):
            errors.append("allowed-tools must be one space-separated string")
        elif "," in tools:
            errors.append("allowed-tools must be space-separated, not comma-separated")
    desc = meta.get("description")
    if isinstance(desc, str) and not desc.strip().startswith("Use"):
        errors.append('description must start with "Use" (user-intent form: "Use when ...")')
    return errors


def check_size(text: str, body: str) -> list[str]:
    errors = []
    lines = text.count("\n") + 1
    tokens = len(body) // 4
    if lines > MAX_LINES:
        errors.append(f"SKILL.md has {lines} lines (max {MAX_LINES}); move detail to a side file")
    if tokens > MAX_TOKENS:
        errors.append(f"body is about {tokens} tokens (chars/4; max {MAX_TOKENS}); move detail to a side file")
    return errors


def _strip_code_spans(line: str) -> str:
    return re.sub(r"`[^`]*`", "", line)


def check_links(skill: Path, md: Path, text: str) -> list[str]:
    errors = []
    in_fence = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for target in LINK.findall(_strip_code_spans(line)):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith(("#", "/", "<", "$")):
                continue
            path = target.split("#", 1)[0]
            if not path:
                continue
            if not (md.parent / path).exists():
                errors.append(f"{md.relative_to(skill).as_posix()}:{n}: link to missing file {target}")
    return errors


def check_paths(skill: Path, md: Path, body: str, root: Path) -> list[str]:
    errors = []
    rel = md.relative_to(skill).as_posix()
    for n, line in enumerate(body.splitlines(), 1):
        if OLD_PLACEHOLDERS.search(line):
            errors.append(f"{rel}: old plugin placeholder ({_short(line)}); "
                          "write ${CLAUDE_PLUGIN_ROOT}/...")
        for m in BARE_PATH.finditer(line):
            path = m.group(1).rstrip(".,;:)")
            if REPO_WORDS.search(line[:m.start()].rstrip("`'\" ")):
                continue
            plain = re.split(r"[<*]", path, maxsplit=1)[0].rstrip("/")
            if "/" not in plain:
                continue  # only a top folder name, e.g. "scripts/<x>"; too vague to judge
            if (md.parent / plain).exists() or (skill / plain).exists():
                continue  # a file of the skill itself
            if (root / plain).exists():
                errors.append(f"{rel}: bare plugin path {path} ({_short(line)}); "
                              f"write ${{CLAUDE_PLUGIN_ROOT}}/{path}, or \"the repo's {path}\" "
                              "when it means the user's repo")
    return errors


def _short(line: str) -> str:
    line = line.strip()
    return line if len(line) <= 80 else line[:77] + "..."


def check_evals(skill: Path) -> list[str]:
    errors = []
    folder = skill / "evals"
    trig = folder / "trigger_queries.json"
    if trig.is_file():
        try:
            data = json.loads(trig.read_text(encoding="utf-8"))
        except ValueError as e:
            return [f"evals/trigger_queries.json: not valid JSON ({e})"]
        if not isinstance(data, list) or not data:
            errors.append("evals/trigger_queries.json: must be a non-empty list")
        else:
            for i, item in enumerate(data):
                if not isinstance(item, dict) or set(item) != {"query", "should_trigger"}:
                    errors.append(f"evals/trigger_queries.json[{i}]: needs exactly query and should_trigger")
                    continue
                if not isinstance(item["query"], str) or not item["query"].strip():
                    errors.append(f"evals/trigger_queries.json[{i}]: query must be a non-empty string")
                if not isinstance(item["should_trigger"], bool):
                    errors.append(f"evals/trigger_queries.json[{i}]: should_trigger must be true or false")
            kinds = {item.get("should_trigger") for item in data if isinstance(item, dict)}
            if kinds != {True, False}:
                errors.append("evals/trigger_queries.json: needs both should_trigger true and false queries")
    ev = folder / "evals.json"
    if ev.is_file():
        try:
            data = json.loads(ev.read_text(encoding="utf-8"))
        except ValueError as e:
            return errors + [f"evals/evals.json: not valid JSON ({e})"]
        if not isinstance(data, dict) or data.get("skill_name") != skill.name:
            errors.append(f"evals/evals.json: must be an object with skill_name {skill.name!r}")
            return errors
        cases = data.get("evals")
        if not isinstance(cases, list) or not cases:
            errors.append("evals/evals.json: evals must be a non-empty list")
            return errors
        seen = set()
        for i, case in enumerate(cases):
            where = f"evals/evals.json evals[{i}]"
            if not isinstance(case, dict):
                errors.append(f"{where}: must be an object")
                continue
            extra = set(case) - {"id", "prompt", "expected_output", "files", "assertions"}
            if extra:
                errors.append(f"{where}: unknown key(s) {', '.join(sorted(extra))}")
            if not isinstance(case.get("id"), int) or case["id"] in seen:
                errors.append(f"{where}: id must be a unique whole number")
            else:
                seen.add(case["id"])
            for key in ("prompt", "expected_output"):
                if not isinstance(case.get(key), str) or not case[key].strip():
                    errors.append(f"{where}: {key} must be a non-empty string")
            for key in ("files", "assertions"):
                val = case.get(key, [])
                if not isinstance(val, list) or not all(isinstance(v, str) and v.strip() for v in val):
                    errors.append(f"{where}: {key} must be a list of strings")
            for f in case.get("files") or []:
                if isinstance(f, str) and not (skill / f).exists():
                    errors.append(f"{where}: file {f} is missing")
    return errors


def check_wrapper(root: Path, skill: Path, desc) -> list[str]:
    from skills_ref.parser import parse_frontmatter
    wrapper = root / "commands" / f"{skill.name}.md"
    if not wrapper.is_file():
        return []
    try:
        meta, _ = parse_frontmatter(wrapper.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001 - report any parse failure the same way
        return [f"commands/{skill.name}.md: bad frontmatter ({e})"]
    if meta.get("description") != desc:
        return [f"commands/{skill.name}.md: description differs from the skill's; copy it word for word"]
    return []


def check_skill(skill: Path, root: Path) -> list[str]:
    from skills_ref.errors import ParseError
    md = skill / "SKILL.md"
    text = md.read_text(encoding="utf-8")
    try:
        meta, body = frontmatter_and_body(text)
    except ParseError as e:
        return [f"frontmatter: {e}".splitlines()[0] + (" (quote the description or use a >- block)"
                                                       if "mapping values" in str(e) else "")]
    errors = check_frontmatter(skill, meta)
    errors += check_size(text, body)
    if "${CLAUDE_PLUGIN_ROOT}" in body and PLUGIN_ROOT_NOTE not in body:
        errors.append("uses ${CLAUDE_PLUGIN_ROOT} but lacks the one-line fallback: " + PLUGIN_ROOT_NOTE)
    for other in sorted(skill.rglob("*.md")):
        if "evals" in other.relative_to(skill).parts:
            continue
        other_text = text if other == md else other.read_text(encoding="utf-8")
        other_body = body if other == md else other_text
        if other != md and "${CLAUDE_PLUGIN_ROOT}" in other_text and "two levels above" not in other_text:
            errors.append(f"{other.relative_to(skill).as_posix()}: uses ${{CLAUDE_PLUGIN_ROOT}}, which is not filled in "
                          "for side files; add a line saying it is the plugin's folder, two levels above the skill folder")
        errors += check_links(skill, other, other_text)
        errors += check_paths(skill, other, other_body, root)
    errors += check_evals(skill)
    errors += check_wrapper(root, skill, meta.get("description"))
    return errors


def skill_dirs(root: Path, names: list[str]) -> list[Path]:
    base = root / "skills"
    if names:
        return [base / n for n in names]
    return sorted(p for p in base.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog="Token size is an estimate: body characters / 4. Limits: "
               f"{MAX_LINES} lines, about {MAX_TOKENS} tokens. Needs skills-ref (pip install skills-ref==0.1.1).",
    )
    parser.add_argument("skills", nargs="*", help="skill folder names (default: every skills/*/ with a SKILL.md)")
    parser.add_argument("--root", default=str(ROOT), help="plugin root (default: this repo)")
    parser.add_argument("--sizes", action="store_true", help="also print each body's line and token count")
    args = parser.parse_args(argv)
    try:
        import skills_ref  # noqa: F401
    except ImportError:
        print("check_skills: skills-ref is not installed (pip install skills-ref==0.1.1)", file=sys.stderr)
        return 2
    root = Path(args.root).resolve()
    failed = 0
    for skill in skill_dirs(root, args.skills):
        if not (skill / "SKILL.md").is_file():
            print(f"FAIL {skill.name}: no SKILL.md")
            failed += 1
            continue
        errors = check_skill(skill, root)
        if args.sizes:
            text = (skill / "SKILL.md").read_text(encoding="utf-8")
            body = text.split("---", 2)[2] if text.startswith("---") else text
            print(f"     {skill.name}: {text.count(chr(10)) + 1} lines, ~{len(body.strip()) // 4} tokens")
        if errors:
            failed += 1
            for e in errors:
                print(f"FAIL {skill.name}: {e}")
    total = len(skill_dirs(root, args.skills))
    if failed:
        print(f"check_skills: {failed} of {total} skill(s) failed")
        return 1
    print(f"check_skills: {total} skill(s) ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
