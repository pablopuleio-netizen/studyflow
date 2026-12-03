# Inicia o detiene los emuladores locales. No despliega ni factura.
param([ValidateSet("iniciar", "detener")][string]$Accion = "iniciar")
$env:JAVA_HOME = "C:\Users\pulei\AppData\Local\Programs\Microsoft\jdk-17.0.10.7-hotspot"
$env:Path = "$env:JAVA_HOME\bin;" + $env:Path
Set-Location $PSScriptRoot
if ($Accion -eq "detener") {
  Get-NetTCPConnection -LocalPort 8080,9099,9199 -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique |
    ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }
  Write-Output "Emuladores detenidos: Auth 9099, Firestore 8080, Storage 9199."
  exit 0
}
Write-Output "Auth http://127.0.0.1:9099"
Write-Output "Firestore http://127.0.0.1:8080"
Write-Output "Storage http://127.0.0.1:9199"
Write-Output "Para detener: .\emuladores.ps1 detener"
npx firebase emulators:start --only auth,firestore,storage --project studyflow-rules-test
