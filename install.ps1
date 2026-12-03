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
claude plugin install ('kit-core@' + $market)
if ($LASTEXITCODE -ne 0) { Write-Host 'Could not install kit-core.'; return }
foreach ($p in $list) {
  claude plugin install ('kit-' + $p + '@' + $market)
  if ($LASTEXITCODE -ne 0) { Write-Host ('Could not install ' + $p + '.'); return }
}
Write-Host 'Done. Start Claude Code with: claude'
