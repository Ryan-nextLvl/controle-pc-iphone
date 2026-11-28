#Requires -RunAsAdministrator
# Instala o app em C:\ProgramData\ControlePC e cria a tarefa que o inicia junto com o Windows.
# Pode ser rodado de novo para atualizar; a configuração é mantida.
$ErrorActionPreference = 'Stop'

$source = Split-Path $PSScriptRoot -Parent
$base = Join-Path $env:ProgramData 'ControlePC'
$app = Join-Path $base 'app'
$task = 'ControlePC'
$admins = '*S-1-5-32-544'; $system = '*S-1-5-18'; $localService = '*S-1-5-19'

function Invoke-Checked([scriptblock]$command) {
    & $command
    if ($LASTEXITCODE -ne 0) { throw "Falhou: $command" }
}

$uv = (Get-Command uv).Source

if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $task
    Start-Sleep -Seconds 2
}

# Qualquer usuário cria pastas em ProgramData: não confiamos em uma que já exista.
foreach ($folder in $base, $app) {
    if ((Test-Path $folder) -and ((Get-Item $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "$folder é um atalho/junção. Apague-o e rode de novo."
    }
}
New-Item -ItemType Directory -Force $base | Out-Null
Invoke-Checked { icacls $base /setowner $admins /T /C /Q }
Invoke-Checked { icacls $base /inheritance:r /grant:r "${admins}:(OI)(CI)F" "${system}:(OI)(CI)F" /Q }
Invoke-Checked { icacls $base /reset /T /C /Q }
Invoke-Checked { icacls $base /inheritance:r /grant:r "${admins}:(OI)(CI)F" "${system}:(OI)(CI)F" /Q }

if (Test-Path $app) { Remove-Item -Recurse -Force $app }
New-Item -ItemType Directory $app | Out-Null
foreach ($item in 'controle', 'static', 'pyproject.toml', 'uv.lock') {
    Copy-Item -Recurse (Join-Path $source $item) $app
}
Get-ChildItem $app -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force

# Python e bibliotecas dentro da pasta protegida, copiados (nunca ligados ao cache do usuário).
$env:UV_PYTHON_INSTALL_DIR = Join-Path $app 'python'
$env:UV_CACHE_DIR = Join-Path $app '.cache'
Invoke-Checked { & $uv sync --project $app --no-config --frozen --no-dev --python 3.12 --managed-python --link-mode=copy }
Remove-Item -Recurse -Force $env:UV_CACHE_DIR

# A conta do serviço grava só nos dados; no programa, apenas lê. Outros usuários: nada.
Invoke-Checked { icacls $base /grant:r "${localService}:(OI)(CI)M" /Q }
Invoke-Checked { icacls "$app\*" /reset /T /C /Q }
Invoke-Checked { icacls $app /inheritance:r /grant:r "${admins}:(OI)(CI)F" "${system}:(OI)(CI)F" "${localService}:(OI)(CI)RX" /Q }

# NumLock ligado na tela de login: o app manda o "6" pelo teclado numérico (ver static/keys.js).
Set-ItemProperty 'Registry::HKEY_USERS\.DEFAULT\Control Panel\Keyboard' InitialKeyboardIndicators '2147483650'

$python = Join-Path $app '.venv\Scripts\python.exe'
$action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $app -Argument `
    '-m uvicorn --factory controle.app:from_disk --host 127.0.0.1 --port 8765 --no-server-header --no-access-log'
$trigger = New-ScheduledTaskTrigger -AtStartup
# SID e não o nome: no Windows em português a conta é "SERVIÇO LOCAL".
$principal = New-ScheduledTaskPrincipal -UserId 'S-1-5-19' -LogonType ServiceAccount
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Force -ErrorAction Stop | Out-Null

if (Test-Path (Join-Path $base 'config.json')) {
    Start-ScheduledTask -TaskName $task
    Write-Host 'Instalado e iniciado.'
} else {
    Write-Host 'Instalado. Agora configure e inicie (neste mesmo PowerShell de administrador):'
    Write-Host "  cd `"$app`"; .\.venv\Scripts\python.exe -m controle.setup; Start-ScheduledTask $task"
}
