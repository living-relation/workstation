// Per-account home for the Desktop Commander phone remote (D-2026-12-03-dc-accounts-side-by-side).
// start-dc-remote.ps1 loads this with NODE_OPTIONS=--require and sets WORKSTATION_DC_HOME_DIR to the account home.
// Only the remote process itself is changed: os.homedir() returns the account home, so the remote reads that
// account's sign-in from <account home>\.desktop-commander-device. Every other node process in the chain (npx)
// is left alone. Right after, the env is put back, so the tool server the remote starts and every shell it
// opens see the real home (USERPROFILE and HOME are never changed) and the user's own NODE_OPTIONS.
'use strict';
const home = process.env.WORKSTATION_DC_HOME_DIR;
const script = String(process.argv[1] || '');
if (home && /desktop-commander[\\/]dist[\\/]index\.js$/i.test(script) && process.argv.slice(2).includes('remote')) {
  const os = require('os');
  os.homedir = () => home;
  try { require('module').syncBuiltinESMExports(); } catch (e) { /* older node: default import still patched */ }
  const orig = process.env.WORKSTATION_DC_NODE_OPTIONS_ORIG;
  if (orig) process.env.NODE_OPTIONS = orig; else delete process.env.NODE_OPTIONS;
  delete process.env.WORKSTATION_DC_NODE_OPTIONS_ORIG;
  delete process.env.WORKSTATION_DC_HOME_DIR;
}
