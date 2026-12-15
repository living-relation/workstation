// Per-account home for the Desktop Commander phone remote (D-2026-12-03-dc-accounts-side-by-side).
// start-dc-remote.ps1 loads this with NODE_OPTIONS=--require and sets WORKSTATION_DC_HOME_DIR to the account home.
// Only the remote process itself is changed: os.homedir() returns the account home, so the remote reads that
// account's sign-in from <account home>\.desktop-commander-device. Every other node process in the chain (npx)
// is left alone. Right after, the env is put back, so the tool server the remote starts and every shell it
// opens see the real home (USERPROFILE and HOME are never changed) and the user's own NODE_OPTIONS.
//
// Optional Chrome profile for the first sign-in link (D-2026-12-15-dc-chrome-signin-profile).
// Desktop Commander calls open(verification_uri_complete). open 11 on Windows spawns
// powershell.exe -EncodedCommand with: $ProgressPreference = 'SilentlyContinue'; Start '<url>'
// which uses the default browser (the last Chrome profile). When Start set
// WORKSTATION_DC_CHROME_EXE and WORKSTATION_DC_CHROME_PROFILE, this rewrites only that
// encoded command so PowerShell starts chrome.exe --profile-directory="<dir>" <verify url>.
// Windows PowerShell 5.1 joins Start-Process -ArgumentList with spaces and does not add quotes,
// so '--profile-directory=Profile 1','<url>' reached Chrome as profile "Profile" plus a stray "1".
// The rewrite passes one argument string that already contains the quotes (--profile-directory="Profile 1").
// Chrome stays a grandchild of Start-Process, same as open, so stopping the remote does not
// kill the browser. Any other spawn, or any mismatch, is the original launch.
'use strict';

const VERIFY_PREFIX = "$ProgressPreference = 'SilentlyContinue'; ";

function isValidChromeProfile(name) {
  if (typeof name !== 'string' || name.length < 1 || name.length > 64) return false;
  if (!/^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$/.test(name)) return false;
  if (name.endsWith(' ') || name.endsWith('.')) return false;
  if (name.indexOf('..') !== -1) return false;
  return true;
}

function isValidChromeExe(exe) {
  if (typeof exe !== 'string' || exe.length < 12 || exe.length > 300) return false;
  if (/[\r\n\0'"`$&|;%^!`]/.test(exe)) return false;
  if (exe.indexOf('..') !== -1) return false;
  if (!/[/\\]chrome\.exe$/i.test(exe)) return false;
  return true;
}

// PowerShell single-quoted literal. Doubles the quote characters PowerShell treats as quotes.
function psQuote(value) {
  return "'" + String(value).replace(/['\u2018\u2019\u201A\u201B]/g, function (ch) { return ch + ch; }) + "'";
}

function isPowerShellCommand(command) {
  if (typeof command !== 'string' || !command) return false;
  const base = command.split(/[/\\]/).pop().toLowerCase();
  return base === 'powershell.exe' || base === 'powershell' || base === 'pwsh.exe' || base === 'pwsh';
}

function encodedCommandValue(args) {
  if (!Array.isArray(args)) return null;
  for (let i = 0; i < args.length; i++) {
    if (typeof args[i] === 'string' && args[i].toLowerCase() === '-encodedcommand' && i + 1 < args.length) {
      return { index: i + 1, value: String(args[i + 1]) };
    }
  }
  return null;
}

function decodeEncodedCommand(value) {
  if (typeof value !== 'string' || !/^[A-Za-z0-9+/]+=*$/.test(value) || value.length < 4) return null;
  try {
    return Buffer.from(value, 'base64').toString('utf16le');
  } catch (err) {
    return null;
  }
}

function canonicalVerifyUrl(raw) {
  if (typeof raw !== 'string' || raw.length < 1 || raw.length > 500) return null;
  let parsed;
  try { parsed = new URL(raw); } catch (err) { return null; }
  if (parsed.protocol !== 'https:' || parsed.hostname !== 'mcp.desktopcommander.app') return null;
  if (parsed.port || parsed.username || parsed.password || parsed.hash) return null;
  if (parsed.pathname !== '/device/verify') return null;
  const codes = parsed.searchParams.getAll('user_code');
  const keys = Array.from(parsed.searchParams.keys());
  if (codes.length !== 1 || keys.length !== 1 || keys[0] !== 'user_code') return null;
  const code = codes[0];
  if (!/^[A-Za-z0-9._~-]{1,128}$/.test(code)) return null;
  return 'https://mcp.desktopcommander.app/device/verify?user_code=' + code;
}

// The text open encodes, or a bare Start '<url>' / Start "<url>". Anything else is not our launch.
function verifyUrlFromOpenText(text) {
  if (typeof text !== 'string') return null;
  let rest = text.trim();
  if (rest.indexOf(VERIFY_PREFIX) === 0) rest = rest.slice(VERIFY_PREFIX.length);
  const match = rest.match(/^Start(?:-Process)?\s+(?:'((?:''|[^'])*)'|"((?:""|[^"])*)")\s*$/);
  if (!match) return null;
  const raw = match[1] != null ? match[1].replace(/''/g, "'") : match[2].replace(/""/g, '"');
  return canonicalVerifyUrl(raw);
}

// Quotes for CommandLineToArgvW (what CreateProcess hands to Chrome). A backslash before a
// quote is escaped; a trailing backslash is doubled so it does not escape the closing quote.
function quoteCmdArg(value) {
  const escaped = String(value).replace(/(\\*)"/g, '$1$1\\"').replace(/(\\+)$/g, '$1$1');
  return '"' + escaped + '"';
}

// One string, not a PowerShell array. 5.1 would split "Profile 1" if this were two elements.
function chromeArgumentsString(profile, url) {
  return '--profile-directory=' + quoteCmdArg(profile) + ' ' + quoteCmdArg(url);
}

function buildChromeOpenCommand(exe, profile, url) {
  return VERIFY_PREFIX + 'Start ' + psQuote(exe) + ' -ArgumentList ' + psQuote(chromeArgumentsString(profile, url));
}

// null means "run the original spawn". fileOk is false when chrome.exe is not a real file.
function planDcVerifySwap(command, args, options, cfg) {
  if (!cfg || cfg.fileOk !== true) return null;
  if (!isValidChromeProfile(cfg.profile) || !isValidChromeExe(cfg.exe)) return null;
  if (!isPowerShellCommand(command)) return null;
  const encoded = encodedCommandValue(args);
  if (!encoded) return null;
  const text = decodeEncodedCommand(encoded.value);
  if (text == null) return null;
  const url = verifyUrlFromOpenText(text);
  if (!url) return null;
  const script = buildChromeOpenCommand(cfg.exe, cfg.profile, url);
  const next = Buffer.from(script, 'utf16le').toString('base64');
  const newArgs = args.slice();
  newArgs[encoded.index] = next;
  return { command: command, args: newArgs, options: options };
}

function installDcChromeHook(cp, getCfg) {
  const orig = cp.spawn;
  function workstationDcSpawn(command, args, options) {
    if (!isPowerShellCommand(command)) return orig.apply(this, arguments);
    try {
      const swapped = planDcVerifySwap(command, args, options, getCfg());
      if (swapped) return orig.call(this, swapped.command, swapped.args, swapped.options);
    } catch (err) { /* a bad config or a check threw: original launch */ }
    return orig.apply(this, arguments);
  }
  workstationDcSpawn.dcChromeHook = true;
  cp.spawn = workstationDcSpawn;
  return workstationDcSpawn;
}

(function applyRemotePreload() {
  const home = process.env.WORKSTATION_DC_HOME_DIR;
  const script = String(process.argv[1] || '');
  const remote = /desktop-commander[\\/]dist[\\/]index\.js$/i.test(script) && process.argv.slice(2).indexOf('remote') !== -1;
  if (!home || !remote) return;

  const os = require('os');
  os.homedir = function () { return home; };

  const chromeExe = process.env.WORKSTATION_DC_CHROME_EXE;
  const chromeProfile = process.env.WORKSTATION_DC_CHROME_PROFILE;
  delete process.env.WORKSTATION_DC_CHROME_EXE;
  delete process.env.WORKSTATION_DC_CHROME_PROFILE;

  const orig = process.env.WORKSTATION_DC_NODE_OPTIONS_ORIG;
  if (orig) process.env.NODE_OPTIONS = orig; else delete process.env.NODE_OPTIONS;
  delete process.env.WORKSTATION_DC_NODE_OPTIONS_ORIG;
  delete process.env.WORKSTATION_DC_HOME_DIR;

  if (isValidChromeProfile(chromeProfile) && isValidChromeExe(chromeExe)) {
    const fs = require('fs');
    installDcChromeHook(require('child_process'), function () {
      let fileOk = false;
      try { fileOk = fs.existsSync(chromeExe) && fs.statSync(chromeExe).isFile(); } catch (err) { fileOk = false; }
      return { exe: chromeExe, profile: chromeProfile, fileOk: fileOk };
    });
  }

  try { require('module').syncBuiltinESMExports(); } catch (err) { /* older node: default import still patched */ }
})();

module.exports = {
  isValidChromeProfile: isValidChromeProfile,
  isValidChromeExe: isValidChromeExe,
  psQuote: psQuote,
  chromeArgumentsString: chromeArgumentsString,
  planDcVerifySwap: planDcVerifySwap,
  installDcChromeHook: installDcChromeHook,
  verifyUrlFromOpenText: verifyUrlFromOpenText,
};
