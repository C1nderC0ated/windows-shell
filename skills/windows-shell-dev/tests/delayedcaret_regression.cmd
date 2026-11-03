@echo off
rem ===== delayed-caret regression fixture for check_delayed_caret =====
rem A line containing MUSTFLAG must be reported delayed-caret; every other
rem line (the SAFE twins) must not be. The file is analyzed, never run.
rem Rule under test: once delayed expansion is on, a command that holds a
rem "!" goes through the delayed pass, which consumes every "^" - quoted or
rem not. A "!" in a redirect target or on the other side of a pipe does not
rem count, and neither does a region under setlocal DisableDelayedExpansion.
setlocal EnableDelayedExpansion
set "F=x.txt"
set "x=aX"

rem --- MUSTFLAG: the anchor and a !var! argument on one command ---
findstr /n "^" "!F!" & rem MUSTFLAG
rem --- MUSTFLAG: an echoed quoted caret with a bang ---
echo "a^b" !x! & rem MUSTFLAG
rem --- MUSTFLAG: the IN set and the DO clause of a for do get the delayed pass ---
for %%c in ("a^b" !x!) do echo [%%c] & rem MUSTFLAG
for %%c in (1) do echo "a^b" !x! & rem MUSTFLAG
rem --- MUSTFLAG: second command of a line, after a safe first one ---
echo plain & findstr /c:"^X" "!F!" & rem MUSTFLAG

rem --- SAFE: the bang sits only in the redirect target ---
echo "a^b" >"!F!.out"
findstr /n "^" x.txt >"!F!.out" 2>nul
rem --- SAFE: the bang is on the other side of the pipe ---
echo !F!| findstr "^x"
rem --- SAFE: doubled caret, the deliberate escape ---
findstr /n "^^" "!F!"
rem --- SAFE: a caret escaping a bang ---
echo "done^!" !F!
rem --- SAFE: the caret inside a !var:^=_! substitution ---
if not "!F:^=_!"=="!F!" echo has caret
rem --- SAFE: percent expansion, no bang on the command ---
findstr /n "^" "%F%"
rem --- SAFE: an unquoted caret is the normal pass's business, not this check's ---
echo [%g%^^!%w%] !F!
rem --- SAFE: delayed expansion off inside the block ---
(
    setlocal DisableDelayedExpansion
    findstr /r /c:"^[^#].*!" /c:"^!" "%F%"
    endlocal
)
rem --- SAFE: a for /f options string is parsed in the normal pass only: ^! lists ^ and ! as delimiters ---
for /f "eol=A delims=^!#[\]^_ " %%c in ("!x!") do set "_na=1"
rem --- SAFE: a routine that disables it and leaves with exit /b ---
:_quiet
setlocal DisableDelayedExpansion
findstr /n "^" "%F%" & echo "a^b" !x!
exit /b
rem --- the next routine starts in the file's state again ---
:_loud
echo "c^d" !x! & rem MUSTFLAG
exit /b
