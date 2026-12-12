# Vitals: add this Windows laptop to the data center. Run it with:  irm https://vitals-eeg.netlify.app/w | iex
# It asks before it installs or downloads anything, runs in this window only, and never starts again by itself.
& {
  $ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
  $site = if ($env:VITALS_SITE) { $env:VITALS_SITE } else { 'https://vitals-eeg.netlify.app' }
  $server = if ($env:VITALS_SERVER) { $env:VITALS_SERVER } else { '__SERVER__' }
  $dir = if ($env:VITALS_DIR) { $env:VITALS_DIR } else { Join-Path $env:LOCALAPPDATA 'Vitals' }
  $model = 'llama3.2:1b'

  function Find-Ollama {
    $c = Get-Command ollama -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $p = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    if (Test-Path $p) { return $p }
  }
  function Find-Python {
    foreach ($p in @((Join-Path $dir 'python\python.exe'), 'python', 'py')) {
      try { if ("$(& $p -c 'import sys; print(sys.version_info >= (3, 9))' 2>$null)" -eq 'True') { return $p } } catch {}
    }
  }
  function Test-Ollama { try { [void](Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 3); $true } catch { $false } }

  try {
    $ollama = Find-Ollama; $python = Find-Python
    Write-Host ''
    Write-Host 'Join the Vitals data center' -ForegroundColor Cyan
    Write-Host 'Your laptop will answer questions and run short training tasks that our team sends.'
    Write-Host ''
    Write-Host 'If you agree, this will:'
    if (-not $ollama) { Write-Host '  - Install Ollama, free software that runs AI models (a large download from ollama.com)' }
    if (-not $python) { Write-Host "  - Put a small copy of Python in $dir (11 MB, from python.org)" }
    Write-Host "  - Download the AI model $model if you do not have it (about 1.3 GB)"
    Write-Host '  - Keep this laptop awake while this window is open'
    Write-Host '  - Tell us its chip, memory, speed and how busy it is'
    Write-Host 'We cannot see your files. It can only run the models and the training task written in its own code.'
    Write-Host 'Close this window, or press Ctrl-C, to stop.'
    Write-Host ''
    if ((Read-Host 'Do you agree? (y/n)') -notmatch '^\s*y') { Write-Host 'Nothing was installed.'; return }
    $name = ''
    while (-not $name) { $name = "$(Read-Host 'A name for this laptop that nobody else is using, such as Maya''s laptop')".Trim() -replace '"', '' }
    $code = "$(Read-Host 'Join code')".Trim()
    New-Item -ItemType Directory -Force $dir | Out-Null

    if (-not $python) {
      Write-Host 'Getting Python...'
      $arm = "$env:PROCESSOR_ARCHITECTURE $env:PROCESSOR_ARCHITEW6432" -match 'ARM64'
      $kind = if ($arm) { 'arm64' } else { 'amd64' }
      $sum = if ($arm) { '3065efc3d382d1cda66757ac71ade11904fa6e350f5a97eb74811acd71ba5532' } else { '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3' }
      $zip = Join-Path $dir 'python.zip'
      Invoke-WebRequest "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-$kind.zip" -OutFile $zip -UseBasicParsing
      if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sum) { throw 'The Python download was damaged. Run the line again.' }
      Expand-Archive $zip (Join-Path $dir 'python') -Force
      Remove-Item $zip
      $python = Find-Python
      if (-not $python) { throw 'Python did not start on this laptop.' }
    }
    if (-not $ollama) {
      Write-Host 'Installing Ollama. This is the longest step.'
      Invoke-RestMethod https://ollama.com/install.ps1 | Invoke-Expression
      $ollama = Find-Ollama
      if (-not $ollama) { throw 'Ollama did not install. Get it from https://ollama.com/download, then run the line again.' }
    }
    if (-not (Test-Ollama)) {
      Write-Host 'Starting Ollama...'
      Start-Process $ollama serve -WindowStyle Hidden
      foreach ($i in 1..30) { if (Test-Ollama) { break }; Start-Sleep 1 }
      if (-not (Test-Ollama)) { throw 'Ollama did not start. Open the Ollama app, then run the line again.' }
    }
    Write-Host 'Getting the model...'
    $ErrorActionPreference = 'Continue'          # Ollama writes its progress to the error stream
    & $ollama pull $model
    $pulled = $LASTEXITCODE -eq 0
    $ErrorActionPreference = 'Stop'
    if (-not $pulled) { throw 'The model did not download. Check the Wi-Fi and run the line again.' }

    $agent = Join-Path $dir 'agent.py'
    Invoke-WebRequest "$site/agent.py" -OutFile $agent -UseBasicParsing
    $awake = $null
    try {     # asks Windows not to sleep until this is done
      $awake = Add-Type -Name Awake -Namespace Vitals -PassThru -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
      [void]$awake::SetThreadExecutionState([uint32]2147483649)
    } catch {}
    Write-Host ''
    Write-Host 'Joining. Leave this window open; you can close the browser.' -ForegroundColor Green
    $ErrorActionPreference = 'Continue'
    while ($true) {
      & $python -u $agent --server $server --name $name --code $code
      if ($LASTEXITCODE -ne 3) { break }
      $code = "$(Read-Host 'Join code')".Trim()
      if (-not $code) { break }
    }
    if ($awake) { [void]$awake::SetThreadExecutionState([uint32]2147483648) }
    Write-Host "This laptop has left. To remove everything: delete $dir, and uninstall Ollama in Settings if you do not want it."
  } catch { Write-Host "Stopped: $($_.Exception.Message)" -ForegroundColor Yellow }
}
