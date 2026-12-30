# Ironstrike Claude Code starter kit for Windows.
# Everything comes from github.com (this repo). Nothing else is contacted except Microsoft's winget
# (for Git) and Anthropic's own Claude Code installer, and only when those are missing.
#
#   irm https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.ps1 | iex
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.ps1))) -Parts many-chats,decision-cards
#
# No -Parts means Everything. Core is always installed.
param([string[]]$Parts)

$ErrorActionPreference = 'Stop'
$repo = 'ironstrikeai/hub-starter'
$market = 'ironstrike-kit'
$all = @('many-chats', 'decision-cards', 'capped-builder', 'measure-improve', 'always-running')
if (-not $Parts -or $Parts.Count -eq 0) { $Parts = $all }
$list = @()
foreach ($chunk in $Parts) {
  foreach ($p in ($chunk -split ',')) {
    $p = $p.Trim()
    if (-not $p -or $p -eq 'core') { continue }
    if ($all -notcontains $p) { Write-Host ('Unknown part: ' + $p); Write-Host ('Parts are: ' + ($all -join ', ')); return }
    if ($list -notcontains $p) { $list += $p }
  }
}

$company = 'If this computer belongs to a company and it blocks this, ask whoever runs it.'
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  Write-Host 'Installing Git (the kit needs it)...'
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    # --scope user: install for you only, not for the whole computer
    winget install --id Git.Git -e --scope user --silent --accept-package-agreements --accept-source-agreements
    $env:Path = $env:Path + ';' + $env:LOCALAPPDATA + '\Programs\Git\cmd;C:\Program Files\Git\cmd'
  }
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  Write-Host 'Git did not install. Get it from https://git-scm.com/download/win , then paste the line again.'
  Write-Host $company; return
}

if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Write-Host 'Installing Claude Code...'
  try { Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression } catch { Write-Host $_.Exception.Message }
  $env:Path = $env:Path + ';' + $env:USERPROFILE + '\.local\bin'
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Write-Host 'Claude Code did not install. Close this window, open a new PowerShell and paste the line again.'
  Write-Host $company; return
}
# Anthropic's installer does not add its folder to PATH; without this "claude" is gone in the next window.
if ($env:OS -eq 'Windows_NT') {
  $bin = $env:USERPROFILE + '\.local\bin'
  $userPath = [Environment]::GetEnvironmentVariable('PATH', 'User')
  if ((Test-Path ($bin + '\claude.exe')) -and (($userPath -split ';') -notcontains $bin)) {
    [Environment]::SetEnvironmentVariable('PATH', (("$userPath;$bin" -replace ';+', ';').TrimStart(';')), 'User')
  }
}

# One fixed source (this GitHub repo). Already added from the same source: fine. Added from a different
# source under the same name: remove it and add it again from GitHub.
$ErrorActionPreference = 'Continue'
# An older Claude Code has no plugin commands: update it first.
if ((claude plugin --help 2>&1 | Out-String) -notmatch 'marketplace') { claude update }
claude plugin marketplace add $repo
if ($LASTEXITCODE -ne 0) {
  Write-Host ('Replacing the older ' + $market + ' source with the GitHub one...')
  claude plugin marketplace remove $market
  claude plugin marketplace add $repo
  if ($LASTEXITCODE -ne 0) { Write-Host 'Could not add the kit. Check the internet, then paste the line again.'; Write-Host $company; return }
}
claude plugin marketplace update $market

# Same-name check (no double runs): what the kit would add is compared with what you already have in ~/.claude.
$cdir = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' }
$items = @()
try {
  if ($env:KIT_ITEMS_FILE) { $items = Get-Content $env:KIT_ITEMS_FILE }
  else { $items = (Invoke-RestMethod ('https://raw.githubusercontent.com/' + $repo + '/main/kit-items.txt')) -split "`n" }
} catch { $items = @() }
$items = @($items | Where-Object { $_ -and -not $_.StartsWith('#') })
function Test-Have($kind, $name) {
  if ($kind -eq 'agent') { return (Test-Path (Join-Path $cdir ('agents/' + $name + '.md'))) }
  if ($kind -eq 'command') { return (Test-Path (Join-Path $cdir ('commands/' + $name + '.md'))) }
  if ($kind -eq 'hook') {
    foreach ($f in 'settings.json', 'settings.local.json') {
      $fp = Join-Path $cdir $f
      if ((Test-Path $fp) -and ((Get-Content $fp -Raw) -like ('*' + $name + '*'))) { return $true }
    }
  }
  return $false
}
# prints "already have" lines; returns $true when EVERY item of the plugin is already yours
function Test-HaveAll($plugin) {
  $total = 0; $got = 0
  foreach ($line in $items) {
    $w = $line -split '\s+'
    if ($w.Count -lt 3 -or $w[0] -ne $plugin) { continue }
    $total++
    if (Test-Have $w[1] $w[2]) { $got++; Write-Host ('  already have ' + $w[2] + ' (' + $w[1] + ')') }
  }
  return ($total -gt 0 -and $got -eq $total)
}
$null = Test-HaveAll 'kit-core'   # the parts need core, so it is always installed; a same-name hook of yours makes the kit copy switch itself off
claude plugin install ('kit-core@' + $market)
if ($LASTEXITCODE -ne 0) { Write-Host 'Could not install kit-core.'; return }
foreach ($p in $list) {
  if (Test-HaveAll ('kit-' + $p)) { Write-Host ('Skipping kit-' + $p + ': you already have all of it.'); continue }
  claude plugin install ('kit-' + $p + '@' + $market)
  if ($LASTEXITCODE -ne 0) { Write-Host ('Could not install ' + $p + '.'); return }
}

# Working mode: notes Claude reads at the start of every new chat. Never touches a file you already have.
$notes = Join-Path $cdir 'CLAUDE.md'
$mode = @'
<!-- ironstrike-kit working mode -->
# How to work with me
I am not a programmer. Use plain words and short answers. If you use a word I may not know, explain it.
- Keep my to-do list in todo.md, in the same folder as this file. Add what I ask for, tick it only when you can show it is done, and tell me what is waiting on me.
- For a bigger job, hand it to a helper and check the result.
- Remember what I tell you about me, my work and how I like answers.
- You may read my email and calendar if I connect them. Never send, delete or buy anything unless I say so that time.
- When I say I am closing the computer, write down what we did and what comes next.
Delete this file to turn this off.
'@
if (-not (Test-Path -LiteralPath $notes)) {
  $null = New-Item -ItemType Directory -Force -Path $cdir
  Set-Content -LiteralPath $notes -Value $mode -Encoding utf8
} elseif (-not (Select-String -LiteralPath $notes -SimpleMatch 'ironstrike-kit working mode' -Quiet)) {
  Write-Host 'You already have your own CLAUDE.md, so it was left as it is.'
}

Write-Host @'
==============================================
 You are set up.

 Any day, three things:
   1. Open PowerShell
   2. Type  claude           and press Enter
   3. Type  /remote-control  and press Enter
 Then use the Claude app on your phone or computer
 (same account). Tap Code.

 Only two things: in Claude type /config and turn on
 "Enable Remote Control for all sessions".

 The first time, Claude asks you to sign in.
 First thing to ask:
 Make me a private dashboard page with my to-dos for work and home. Put what needs me on top with buttons I can tap, and keep it up to date.
==============================================
'@
