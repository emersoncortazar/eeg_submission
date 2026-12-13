# Vitals: add this Windows machine to the data center. Run it with:  irm https://vitals-eeg.netlify.app/w | iex
# It says what it does and asks for a name before it downloads anything. Everything goes in one folder. No account, no
# administrator, nothing that starts by itself. It runs in this window only.
& {
  $ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
  $site = if ($env:VITALS_SITE) { $env:VITALS_SITE } else { 'https://vitals-eeg.netlify.app' }
  $server = if ($env:VITALS_SERVER) { $env:VITALS_SERVER } else { '__SERVER__' }
  $dir = if ($env:VITALS_DIR) { $env:VITALS_DIR } else { Join-Path $env:LOCALAPPDATA 'Vitals' }
  $arm = "$env:PROCESSOR_ARCHITECTURE $env:PROCESSOR_ARCHITEW6432" -match 'ARM64'

  # Each download is a fixed version, checked against the fingerprint its publisher lists.
  $pythonUrl = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-' + $(if ($arm) { 'arm64' } else { 'amd64' }) + '.zip'
  $pythonSum = if ($arm) { '3065efc3d382d1cda66757ac71ade11904fa6e350f5a97eb74811acd71ba5532' } else { '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3' }
  $llamaUrl = 'https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-vulkan-' + $(if ($arm) { 'arm64' } else { 'x64' }) + '.zip'
  $llamaSum = if ($arm) { '4c2ad3b5f810514ab27c8ff7de22aa9d43df7abda6717867481056d79605c225' } else { '71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd' }
  $modelUrl = 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf'
  $modelSum = '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'

  function Get-Checked($url, $file, $sum) {
    if ((Test-Path $file) -and (Get-FileHash $file -Algorithm SHA256).Hash -eq $sum) { return }
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
      $ErrorActionPreference = 'Continue'        # curl draws its progress bar on the error stream
      & curl.exe -fL --retry 3 --progress-bar -o $file $url
      $ErrorActionPreference = 'Stop'
    } else { Invoke-WebRequest $url -OutFile $file -UseBasicParsing }
    if (-not (Test-Path $file) -or (Get-FileHash $file -Algorithm SHA256).Hash -ne $sum) {
      Remove-Item $file -ErrorAction SilentlyContinue
      throw 'A download did not finish. Check the Wi-Fi and paste the line again.'
    }
  }
  function Expand-Once($zip, $to, $name) {
    $found = Get-ChildItem $to -Recurse -Filter $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $found) {
      Expand-Archive $zip $to -Force
      $found = Get-ChildItem $to -Recurse -Filter $name | Select-Object -First 1
    }
    $found.FullName
  }

  try {
    Write-Host ''
    Write-Host 'Join the Vitals data center' -ForegroundColor Cyan
    Write-Host 'Your machine will answer questions and run short training tasks that our team and visitors to the site send.'
    Write-Host "It downloads about 550 MB into one folder: $dir"
    Write-Host 'We see its chip, memory, speed and how busy it is. We cannot see your files or run anything else.'
    Write-Host 'It stays awake while this window is open. Close the window to stop.'
    Write-Host ''
    $name = "$(Read-Host 'To agree and join, type a name for this machine (or close this window)')".Trim() -replace '"', ''
    # Pasting the join line a second time lands here. A command is not a name: ask again.
    while ($name -match 'curl |https?://|\||irm |iex') {
      $name = "$(Read-Host "That looks like the command, not a name. Type a name, for example Maya's machine")".Trim() -replace '"', ''
    }
    if (-not $name) { Write-Host 'No name, so nothing was downloaded.'; return }

    New-Item -ItemType Directory -Force $dir | Out-Null
    Write-Host '1 of 3: the program that runs the model'
    Get-Checked $pythonUrl "$dir\python.zip" $pythonSum
    $python = Expand-Once "$dir\python.zip" "$dir\python" 'python.exe'
    Get-Checked $llamaUrl "$dir\llama.zip" $llamaSum
    $llama = Expand-Once "$dir\llama.zip" "$dir\llama" 'llama-server.exe'
    Write-Host '2 of 3: the AI model'
    Get-Checked $modelUrl "$dir\model.gguf" $modelSum
    Invoke-WebRequest "$site/agent.py" -OutFile "$dir\agent.py" -UseBasicParsing

    $awake = $null
    try {     # asks Windows not to sleep until this is done
      $awake = Add-Type -Name Awake -Namespace Vitals -PassThru -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
      [void]$awake::SetThreadExecutionState([uint32]2147483649)
    } catch {}
    Write-Host '3 of 3: joining. Leave this window open; you can close the browser.' -ForegroundColor Green
    $ErrorActionPreference = 'Continue'
    $code = ''
    while ($true) {
      & $python -u "$dir\agent.py" --server $server --name $name "--code=$code" --llama $llama "$dir\model.gguf" 'qwen2.5:0.5b'
      if ($LASTEXITCODE -ne 3) { break }         # 3: the server is asking for a join code
      $code = "$(Read-Host 'Join code')".Trim()
      if (-not $code) { break }
    }
    if ($awake) { [void]$awake::SetThreadExecutionState([uint32]2147483648) }
    Write-Host "This machine has left. To remove everything, delete $dir"
  } catch { Write-Host "Stopped: $($_.Exception.Message)" -ForegroundColor Yellow }
}
