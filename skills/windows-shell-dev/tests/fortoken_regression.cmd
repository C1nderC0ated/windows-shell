@echo off
rem ===== for-token-var regression fixture for check_for_token_vars =====
rem A line containing MUSTFLAG must be reported for-token-var; every other line (the SAFE twins)
rem must not be. The file is analyzed, never run. Rule under test: a for /f fills consecutive
rem letters from its own variable, as many as its tokens= spec names.
setlocal EnableDelayedExpansion
set "hx=0123456789abcdef"
rem --- MUSTFLAG: the measured slip - the second token of %%h is %%i, not %%l ---
for /f "tokens=1,2" %%h in ("6 1") do set "o=!hx:~%%h,1!!hx:~%%l,1!" & rem MUSTFLAG
rem --- MUSTFLAG: a third letter after a two-token spec ---
for /f "tokens=1,2" %%a in ("x y") do echo %%a %%b %%c & rem MUSTFLAG
rem --- MUSTFLAG: the default is one token ---
for /f %%a in ("x y") do echo %%a %%b & rem MUSTFLAG
rem --- MUSTFLAG: a range counts its members, not two ---
for /f "tokens=2-3" %%a in ("x y z") do echo %%a %%b %%d & rem MUSTFLAG
rem --- SAFE: every letter the spec fills ---
for /f "tokens=1,2" %%h in ("6 1") do set "o=!hx:~%%h,1!!hx:~%%i,1!" & rem SAFE
for /f "tokens=1,2,*" %%a in ("x y z w") do echo %%a %%b %%c & rem SAFE
for /f "tokens=1-3" %%a in ("x y z") do echo %%a %%b %%c & rem SAFE
for /f "tokens=*" %%a in ("x y") do echo %%a & rem SAFE
for /f "delims=" %%L in ("x") do echo %%L & rem SAFE
rem --- SAFE: an outer loop's letter, bound on the line before or on the same line ---
for %%s in (0 8) do (
    for /f "tokens=1,2" %%h in ("6 1") do echo %%s %%h %%i & rem SAFE
)
for %%s in (0 8) do for /f "tokens=1" %%h in ("6") do echo %%s %%h & rem SAFE
rem --- SAFE: a modifier form and a doubled percent that is no variable ---
for /f "delims=" %%f in ("C:\x\y.txt") do echo %%~nxf 100%% & rem SAFE
