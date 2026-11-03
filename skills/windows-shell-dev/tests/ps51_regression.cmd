@echo off
rem ===== PowerShell 7 syntax regression fixture for extract_ps.py (ps-not-in-51) =====
rem A line holding MUSTFLAG-PS7 must get ps-not-in-51 and no other line may (the SAFE twins).
rem powershell is Windows PowerShell 5.1; a pwsh line may use 7. Analyzed, never run.
rem --- MUSTFLAG-PS7: PowerShell 7 syntax and cmdlets in a powershell one-liner ---
powershell -NoProfile -Command "$v = $env:TOOL_X ?? 'none'; Write-Output $v" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "$c = $null; $c ??= 5; Write-Output $c" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "$m = (Test-Path -LiteralPath $env:TOOL_P) ? 'yes' : 'no'; $m" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "$n = 3; Write-Output ($n -gt 2 ? 'big' : 'small')" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "Get-Item -LiteralPath $env:TOOL_P && Write-Output ok" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "Remove-Item -LiteralPath $env:TOOL_F || exit 1" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "1..3 | Join-String -Separator ','" & rem MUSTFLAG-PS7
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$s = (Get-ChildItem | Join-String -Property Name)" & rem MUSTFLAG-PS7
powershell -c "$v = $h.Value ?? (Get-Date)" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "Write-Output \"a\" && Write-Output 'b'" & rem MUSTFLAG-PS7
rem --- SAFE: the 5.1 forms, the ? alias, $?, text in quotes and comments, wildcards, pwsh ---
powershell -NoProfile -Command "$v = if ($null -ne $env:TOOL_X) { $env:TOOL_X } else { 'none' }; $v" & rem SAFE
powershell -NoProfile -Command "Get-Item -LiteralPath $env:TOOL_P; if ($?) { Write-Output ok }" & rem SAFE
powershell -NoProfile -Command "Remove-Item -LiteralPath $env:TOOL_F; if (-not $?) { exit 1 }" & rem SAFE
powershell -NoProfile -Command "(1..3) -join ','" & rem SAFE
powershell -NoProfile -Command "Get-Process | ? { $_.CPU -gt 1 } | Select-Object -First 1" & rem SAFE
powershell -NoProfile -Command "$r = @(1, 2) |?{ $_ -gt 1 }; $r" & rem SAFE
powershell -NoProfile -Command "Write-Output 'a && b || c ?? d ? e : f'" & rem SAFE
powershell -NoProfile -Command "Write-Output \"x ?? y && z ? 1 : 2\"" & rem SAFE
powershell -NoProfile -Command "if ('aab' -match 'a??b') { 'lazy' }" & rem SAFE
powershell -NoProfile -Command "Get-ChildItem -Filter ?? -Name" & rem SAFE
powershell -NoProfile -Command "Get-ChildItem $env:TEMP ??.log" & rem SAFE
powershell -NoProfile -Command "Get-ChildItem $env:TEMP\?? -Name" & rem SAFE
powershell -NoProfile -Command "Write-Output ? : 1" & rem SAFE
powershell -NoProfile -Command "Get-ChildItem $env:TEMP ? -Name" & rem SAFE
powershell -NoProfile -Command "Get-ChildItem $env:TEMP ? -Name ; class ToolErr : System.Exception {}" & rem SAFE
powershell -NoProfile -Command "${a?} = 1; ${a?}" & rem SAFE
powershell -NoProfile -Command "Get-Date <# a ?? b && c #>; Get-Date # x || y ? 1 : 2" & rem SAFE
powershell -NoProfile -Command "if (Get-Command Join-String -ErrorAction SilentlyContinue) { 'has it' }" & rem SAFE
powershell -NoProfile -Command "[IO.Path]::Combine('C:', 'x'); $env:TOOL_X" & rem SAFE
pwsh -NoProfile -Command "$v = $env:TOOL_X ?? 'none'; 1..3 | Join-String -Separator ','" & rem SAFE
