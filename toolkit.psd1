# Workstation toolkit names: the ONE place to change when the toolkit or its scripts are renamed.
# Read by install.ps1, uninstall.ps1 and preflight.ps1. Script paths are relative to the toolkit.
@{
  # The toolkit runs straight from the package: the package home %LOCALAPPDATA%\Workstation\package (install copies a
  # plugin copy or a download there), or a clone. PackageFolder is the folder inside the package that holds the
  # scripts. Nothing is copied under <Projects>.
  PackageFolder      = 'workstation'
  # Folders under <Projects> that held an installed COPY of the toolkit in older setups: '_bridge' (until 2026-10-08)
  # and '_workstation' (until the toolkit ran from the repo clone). Preflight and Health check WARN while one
  # still exists; install never moves or deletes it (stop anything still running from it, then archive it by hand).
  LegacyFolders      = @('_bridge', '_workstation')

  # Per-user runtime folder under %LOCALAPPDATA% (never inside the clone): the config file install.ps1 writes
  # (ConfigFile: projectsRoot) and logs.
  StateFolder        = 'Workstation'
  ConfigFile         = 'workstation.json'

  # Second Claude Code profile folders (under the user's home) that share the memory store with ~\.claude
  # (D-2026-12-22-memory-all-profiles). '.claude-personal' is the folder the Claude Code (Personal) launcher uses.
  # A ~\.claude-* folder with plugins\installed_plugins.json counts too; other ~\.claude-* folders are not profiles.
  ClaudeProfiles     = @('.claude-personal')

  CommonScript       = 'health\workstation-common.ps1'
  HealthScript       = 'health\workstation-status.ps1'
  StatusScript       = 'repo-status.ps1'
  ShortcutsInstaller = 'make-shortcuts.ps1'

  # Manual shortcuts only. make-shortcuts.ps1 writes them in ShortcutFolder (gitignored .lnk files).
  # Desktop = $true also writes that link on this PC's Desktop. The Desktop is not a shared folder, so the
  # .lnk is generated here from this PC's projectsRoot (D-2026-12-07-claude-code-shortcuts). It is never committed.
  # A link whose Args contain -Wsl is created only when `wsl -l -q` lists a distro.
  # Nothing in this list starts at sign-in. No Startup item, no Run key, and no scheduled task.
  # Prune caches is manual (maintenance\prune-caches.ps1; D-2026-12-07-prune-caches-manual). It is not on the Desktop.
  ShortcutFolder     = 'shortcuts'
  Shortcuts          = @(
    # Re-runs PC setup from the newest workstation-core on this PC, no clone needed (D-2026-12-18-no-clone-setup).
    # Always = $true: made on every install run, even when part shortcuts is not chosen (D-2026-12-22-setup-shortcut-always).
    @{ Name = 'Workstation setup'; Script = 'pc-setup.ps1'; Icon = 162; Desktop = $true; Always = $true }
    @{ Name = 'Health check'; Script = 'health\workstation-status.ps1'; Icon = 23 }
    @{ Name = 'Prune caches'; Script = 'maintenance\prune-caches.ps1'; Icon = 32 }
    @{ Name = 'Start Cursor worker'; Script = 'cursor-worker\start-cursor-worker.ps1'; Icon = 137 }
    @{ Name = 'Stop Cursor worker';  Script = 'cursor-worker\stop-cursor-worker.ps1'; Icon = 131 }
    # One Start per Desktop Commander account (D-2026-11-30-dc-account-shortcuts). The accounts run side by side,
    # each its own copy with its own home; Start never touches the other account (D-2026-12-03-dc-accounts-side-by-side).
    # Stop Desktop Commander stops all accounts.
    @{ Name = 'Start Desktop Commander - Personal'; Script = 'desktop-commander-remote\start-dc-remote.ps1'; Args = '-Show -Account personal'; Icon = 137 }
    @{ Name = 'Start Desktop Commander - Work';     Script = 'desktop-commander-remote\start-dc-remote.ps1'; Args = '-Show -Account work'; Icon = 137 }
    @{ Name = 'Stop Desktop Commander';  Script = 'desktop-commander-remote\stop-dc-remote.ps1'; Icon = 131 }
    @{ Name = 'DC remote status';        Script = 'desktop-commander-remote\dc-remote-status.ps1'; Icon = 23 }
    @{ Name = 'Kill orphaned remote processes'; Script = 'kill-orphans.ps1'; Icon = 131 }
    # Generated per PC (D-2026-12-07-claude-code-shortcuts). Icon is claude.exe when that file is present.
    @{ Name = 'Claude Code (Personal)'; Script = 'claude-launch\start-claude-code.ps1'; Args = '-Account personal'; Icon = '$HOME\.local\bin\claude.exe'; Desktop = $true }
    @{ Name = 'Claude Code (Work)'; Script = 'claude-launch\start-claude-code.ps1'; Args = '-Account work'; Icon = '$HOME\.local\bin\claude.exe'; Desktop = $true }
    @{ Name = 'Claude Code WSL (Personal)'; Script = 'claude-launch\start-claude-code.ps1'; Args = '-Account personal -Wsl'; Icon = '$HOME\.local\bin\claude.exe'; Desktop = $true }
    @{ Name = 'Claude Code WSL (Work)'; Script = 'claude-launch\start-claude-code.ps1'; Args = '-Account work -Wsl'; Icon = '$HOME\.local\bin\claude.exe'; Desktop = $true }
  )

  # No sign-in links. An old Startup link that still runs the start script is removed (no backup kept).
  StartupLinks        = @()
  RetiredStartupLinks = @(
    @{ Name = 'Desktop Commander Remote'; Script = 'start-dc-remote.ps1' }
  )

  # Shortcuts in ShortcutFolder that a newer list replaced. make-shortcuts.ps1 removes one (no backup kept)
  # only while it still runs the listed script; a link changed by hand stays.
  RetiredShortcuts    = @(
    @{ Name = 'Start Desktop Commander'; Script = 'start-dc-remote.ps1' }
  )

  LegacyShortcutFolders = @('Bridge', 'Workstation')
  LegacyShortcutNames   = @('Bridge Start', 'Bridge Stop', 'Bridge Status')
  LegacyScripts         = @('bridge-start.ps1', 'bridge-stop.ps1', 'bridge-status.ps1', 'bridge-common.ps1')
}
