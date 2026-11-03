@echo off
rem ===== embedded-PowerShell regression fixture for extract_ps.py =====
rem A line holding MUSTFLAG-ALIAS must get ps-alias-function, one holding MUSTFLAG-INDEX must get
rem ps-index-in-call, and no other line may get either (the SAFE twins). Analyzed, never run.
rem --- MUSTFLAG-ALIAS: helpers named like built-in aliases ---
powershell -NoProfile -Command "function RI { 1 }; $g = RI" & rem MUSTFLAG-ALIAS
powershell -NoProfile -Command "function sc($x) { $x }; sc 5" & rem MUSTFLAG-ALIAS
powershell -NoProfile -Command "function R { 'again' }; R" & rem MUSTFLAG-ALIAS
powershell -NoProfile -Command "filter Del { $_ }; 1 | Del" & rem MUSTFLAG-ALIAS
rem --- SAFE: prefixed or unused names, and the word function inside a string ---
powershell -NoProfile -Command "function AnRead { 1 }; $g = AnRead" & rem SAFE
powershell -NoProfile -Command "function Get-Ri { 1 }; Get-Ri" & rem SAFE
powershell -NoProfile -Command "Write-Output 'function ri is a trap'" & rem SAFE
rem --- MUSTFLAG-INDEX: a two-index lookup at the top of a method call's arguments ---
powershell -NoProfile -Command "$sb.Append($all[$y, $x].Character)" & rem MUSTFLAG-INDEX
powershell -NoProfile -Command "[Math]::Max($a[1, 2], 0)" & rem MUSTFLAG-INDEX
powershell -NoProfile -Command "$x.M(1, $a[1, 2])" & rem MUSTFLAG-INDEX
powershell -NoProfile -Command "$x.M($a[(1), 2])" & rem MUSTFLAG-INDEX
rem --- SAFE: the same lookup where 5.1 parses it ---
powershell -NoProfile -Command "$c = $a[1, 2].Character" & rem SAFE
powershell -NoProfile -Command "Write-Output $a[1, 2]" & rem SAFE
powershell -NoProfile -Command "$sb.Append(($all[$y, $x]).Character)" & rem SAFE
powershell -NoProfile -Command "$x.M($a[@(1, 2)])" & rem SAFE
powershell -NoProfile -Command "[Math]::Max($a[1], 0)" & rem SAFE
powershell -NoProfile -Command "$h.Add('k', $a[1])" & rem SAFE
powershell -NoProfile -Command "$x.M('$a[1, 2]')" & rem SAFE
powershell -NoProfile -Command "$x.M($b[$i].Split(',')[0])" & rem SAFE
