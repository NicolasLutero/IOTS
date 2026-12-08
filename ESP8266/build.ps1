param(
    [string]$Port
)

$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$pioCommand = Get-Command pio -ErrorAction SilentlyContinue

if ($pioCommand) {
    $pioPath = $pioCommand.Source
} else {
    $localPio = Join-Path $repositoryRoot ".venv\Scripts\pio.exe"
    if (Test-Path $localPio) {
        $pioPath = $localPio
    } else {
        throw "PlatformIO nao encontrado. Instale com: .venv\Scripts\python.exe -m pip install platformio"
    }
}

Push-Location $PSScriptRoot
try {
    & $pioPath run
    if ($LASTEXITCODE -ne 0) {
        throw "A compilacao do firmware falhou."
    }

    if ($Port) {
        & $pioPath run --target upload --upload-port $Port
        if ($LASTEXITCODE -ne 0) {
            throw "O envio do firmware para $Port falhou."
        }
        return
    }

    $ports = [System.IO.Ports.SerialPort]::GetPortNames()
    if ($ports.Count -eq 0) {
        Write-Host "Nenhuma porta serial encontrada; firmware compilado, sem envio."
    } elseif ($ports.Count -eq 1) {
        Write-Host "Enviando firmware pela porta $($ports[0])..."
        & $pioPath run --target upload --upload-port $ports[0]
        if ($LASTEXITCODE -ne 0) {
            throw "O envio do firmware para $($ports[0]) falhou."
        }
    } else {
        Write-Host "Firmware compilado. Mais de uma porta serial encontrada: $($ports -join ', ')."
        Write-Host "Para escolher a porta da placa, execute: .\ESP8266\build.ps1 -Port COMx"
    }
} finally {
    Pop-Location
}
