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

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  Write-Host 'Git for Windows not found (Claude Code needs it). Installing it now...'
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    winget install --id Git.Git -e --silent --accept-package-agreements --accept-source-agreements
    $env:Path = $env:Path + ';C:\Program Files\Git\cmd'
  }
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Write-Host 'Could not install Git automatically. Get it from https://git-scm.com/download/win then paste the line again.'; return }

if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Write-Host 'Claude Code not found. Installing it now...'
  Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
  $env:Path = $env:Path + ';' + $env:USERPROFILE + '\.local\bin'
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { Write-Host 'Claude Code did not install. Close this window, open a new PowerShell and paste the line again.'; return }

# One fixed source (this GitHub repo). Already added from the same source: fine. Added from a different
# source under the same name: remove it and add it again from GitHub.
$ErrorActionPreference = 'Continue'
claude plugin marketplace add $repo
if ($LASTEXITCODE -ne 0) {
  Write-Host ('Replacing the older ' + $market + ' source with the GitHub one...')
  claude plugin marketplace remove $market
  claude plugin marketplace add $repo
  if ($LASTEXITCODE -ne 0) { Write-Host 'Could not add the kit.'; return }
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
Write-Host 'Checking your setup for same-name tools...'
$null = Test-HaveAll 'kit-core'   # the parts need core, so it is always installed; a same-name hook of yours makes the kit copy switch itself off
claude plugin install ('kit-core@' + $market)
if ($LASTEXITCODE -ne 0) { Write-Host 'Could not install kit-core.'; return }
foreach ($p in $list) {
  if (Test-HaveAll ('kit-' + $p)) { Write-Host ('Skipping kit-' + $p + ': you already have all of it.'); continue }
  claude plugin install ('kit-' + $p + '@' + $market)
  if ($LASTEXITCODE -ne 0) { Write-Host ('Could not install ' + $p + '.'); return }
}
Write-Host 'Done. Start Claude Code with: claude'
