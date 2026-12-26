#!/bin/bash
mkdir -p ~/.claude
cat > ~/.claude/CLAUDE.md <<'PREFS'
# Personal preferences (all projects)
- In every chat and task, use the workstation-core plugin without being asked: its concise skill from your first reply, its session-start skill before reading
  or changing anything in a repo or project folder, and every other skill that fits.
- My rules for replies, questions, pull requests, deletes, clean-up and handoffs are on its one page, "Workstation rules, most important first".
  If you can't see that page in this chat, read references/rules-page.md in the concise skill before your first reply and follow it. No such skill: read
  https://raw.githubusercontent.com/living-relation/workstation/main/skills/concise/references/rules-page.md
- Only if that fails too: say in one line that workstation-core is not available here, carry on, and ask before you delete, overwrite or send anything.
- Friendly, optimistic and direct. Define a new term before using it. No long passages, no thinking out loud.
PREFS
# PowerShell (latest release, else 7.5.4), so every workstation-core hook runs in full here (D-2026-12-18-cloud-full-capability)
if ! command -v pwsh >/dev/null 2>&1; then
  case "$(uname -m)" in aarch64|arm64) arch=arm64 ;; *) arch=x64 ;; esac
  v=$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/PowerShell/PowerShell/releases/latest | sed -n 's|.*/tag/v||p')
  v="${v:-7.5.4}"
  d=/opt/microsoft/powershell/7
  if mkdir -p "$d" && curl -fsSL "https://github.com/PowerShell/PowerShell/releases/download/v$v/powershell-$v-linux-$arch.tar.gz" | tar xz -C "$d"; then
    chmod +x "$d/pwsh" && ln -sf "$d/pwsh" /usr/local/bin/pwsh
  else
    echo "PowerShell install failed: workstation-core hooks use their Python copies"
  fi
fi || true
