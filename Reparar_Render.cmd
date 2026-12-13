@echo off
setlocal
echo Render - Abre Environment y edita las dos variables. No compartas las claves.
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $k=[IO.File]::ReadAllBytes((Join-Path $env:LOCALAPPDATA 'SiGAD-Evaluaciones/clave.bin')); if($k.Length -ne 32){throw 'Longitud incorrecta de clave.bin'}; $s=New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($s); $values=[ordered]@{DNI_KEY_HEX=$k;SESSION_SECRET=$s}; foreach($name in $values.Keys){$v=[BitConverter]::ToString($values[$name]).Replace('-','').ToLowerInvariant(); if($v.Length -ne 64){throw 'Error de longitud'}; Set-Clipboard -Value $v; if((Get-Clipboard -Raw).Trim() -cne $v){throw 'Error de copia'}; Write-Host ($name+' copiada y verificada. Pega en Render con Ctrl+V.'); [void](Read-Host 'Pulsa Enter DESPUES de pegar');}; Set-Clipboard -Value ' '; Write-Host 'Guarda los cambios en Render. El portapapeles actual se ha limpiado.'"
pause
