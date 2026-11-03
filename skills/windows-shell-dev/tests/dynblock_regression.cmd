@echo off
rem ============================================================
rem  Regression fixture for check_dynamic_in_block's
rem  percent-dynamic-in-block rule in analyze_batch.py (pitfall 94).
rem
rem  A line under "rem --- FLAG-DB:" must be reported
rem  percent-dynamic-in-block; nothing else may be. The block is
rem  parsed whole, so a ")" in %date%, %time% or %CD% ends it early.
rem ============================================================
setlocal EnableDelayedExpansion
set "OUT=%TEMP%\dynblock.txt"

rem --- CLEAN: at top level a ")" in the value is literal
echo created %date% %time%

rem --- CLEAN: a quoted set, in a block or not, keeps the ")" inside the quotes
(
    set "TS=%date%_%time%"
    echo quoted set
) > "%OUT%"

(
rem --- FLAG-DB: an unquoted %date% inside a block
    echo :: created %date%
rem --- FLAG-DB: %time% with a substring
    echo at %time:~0,5%
rem --- FLAG-DB: %CD% can hold a ")" too (a folder named "x (1)")
    echo in %CD%
rem --- CLEAN: read late, the text is inserted after the block is parsed
    echo late !date! !time! !CD!
rem --- CLEAN: a rem line in a block is not run
    rem written %date%
) > "%OUT%"

rem --- FLAG-DB: a one-line block
if exist "%OUT%" ( echo seen %DATE% )

rem --- CLEAN: a one-line block whose value is quoted
if exist "%OUT%" ( set "when=%date%" )

rem --- FLAG-DB: a block opened after a leading redirect
> "%OUT%" ( echo first %date% )

rem --- CLEAN: a doubled percent is a literal one (a .bat that writes a .bat)
( echo echo created %%date%% %%time:~0,5%% %%CD%% ) > "%OUT%"

rem --- CLEAN: an @rem line inside a block is not run
(
    @rem written %date%
    echo x
) > "%OUT%"

rem --- CLEAN: %dates% and %timeout% are other variables
set "dates=1" & set "timeout=2"
( echo %dates% %timeout% ) > "%OUT%"
exit /b 0
