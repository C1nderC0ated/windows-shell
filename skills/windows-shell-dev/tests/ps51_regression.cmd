@echo off
rem ===== PowerShell 7 regression fixture for extract_ps.py (ps-not-in-51, ps-51-differs) =====
rem A line holding MUSTFLAG-PS7 must get ps-not-in-51 and no other line may (the SAFE twins);
rem the same for MUSTFLAG-DIFF51 and ps-51-differs.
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
rem --- MUSTFLAG-PS7: more that 5.1 lacks; MUSTFLAG-DIFF51: what 5.1 runs differently ---
powershell -NoProfile -Command "$o = Get-Content -LiteralPath $env:TOOL_J -Raw -Encoding UTF8 | ConvertFrom-Json -AsHashtable; $o.Count" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "Set-Content -LiteralPath $env:TOOL_F -Value x -Encoding utf8NoBOM" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "$n = (Get-Item -LiteralPath $env:TOOL_P)?.Name; $n" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "Get-Uptime" & rem MUSTFLAG-PS7
powershell -NoProfile -Command "$r = Invoke-WebRequest -Uri $env:TOOL_U; $r.StatusCode" & rem MUSTFLAG-DIFF51
powershell -NoProfile -Command "Write-Host \"`e[32mok`e[0m\"" & rem MUSTFLAG-DIFF51
powershell -NoProfile -Command "$a = $env:TOOL_X.Split(', '); $a" & rem MUSTFLAG-DIFF51
rem --- SAFE: the 5.1 forms, and pwsh named by its full path ---
powershell -NoProfile -Command "$r = Invoke-WebRequest -Uri $env:TOOL_U -UseBasicParsing; $r.StatusCode" & rem SAFE
powershell -NoProfile -Command "Write-Host \"$([char]27)[32mok\"" & rem SAFE
C:\PROGRA~1\PowerShell\7\pwsh.exe -NoProfile -Command "$v = $env:TOOL_X ?? 'none'; Get-Uptime" & rem SAFE
"%ProgramFiles%\PowerShell\7\pwsh.exe" -NoProfile -Command "$v = $env:TOOL_X ?? 'none'" & rem SAFE
powershell -NoProfile -Command "Invoke-WebRequest -Uri $env:TOOL_U -OutFile $env:TOOL_F" & rem SAFE
rem --- the third review's cases ---
for /f "delims=" %%t in ('powershell -NoProfile -Command "Get-Date -UFormat %%s"') do set "NOW=%%t" & rem MUSTFLAG-DIFF51
if not exist "%ProgramFiles%\PowerShell\7\pwsh.exe" powershell -NoProfile -Command "$v = $env:TOOL_X ?? 1" & rem MUSTFLAG-PS7 - the program is powershell
start "PowerShell" pwsh -NoExit -Command "$v = $env:TOOL_X ?? 1" & rem SAFE - the program is pwsh
powershell -NoProfile -Command "$v = $env:TOOL_V.Split('\"'); $v" & rem SAFE
powershell -NoProfile -Command "$p = $env:TOOL_P.Split('%%'); $p" & rem SAFE
%ProgramData%\PowerShell\setup.exe -c "$a ?? $b" & rem SAFE - a program in a folder named PowerShell is not PowerShell
