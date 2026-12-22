# Set this machine up for the delivery process (Windows).
#   powershell -ExecutionPolicy Bypass -File .\install.ps1            guided set-up; the team's tools are the defaults
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 --yes      take every default, ask nothing
# Safe to run again: it keeps your answers and only asks what is new.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  Write-Host 'git is needed first:  winget install --id Git.Git -e'
  exit 1
}
$py = $null
foreach ($c in @('py', 'python', 'python3')) {
  $cmd = Get-Command $c -ErrorAction SilentlyContinue
  if ($cmd) {
    $args0 = @(); if ($c -eq 'py') { $args0 = @('-3') }
    & $cmd.Source @args0 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>$null
    if ($LASTEXITCODE -eq 0) { $py = $cmd.Source; $pyArgs = $args0; break }
  }
}
if (-not $py) {
  Write-Host 'Python 3.9 or later is needed first:  winget install --id Python.Python.3.12 -e'
  exit 1
}
& $py @pyArgs (Join-Path $here 'setup\afp.py') install @args
exit $LASTEXITCODE
