@echo off
setlocal EnableDelayedExpansion
rem ============================================================
rem  Regression fixture for check_for_delims_space in analyze_batch.py.
rem  The line after each "rem --- FLAG:" comment must be reported
rem  for-delims-space. Every other line stays clean.
rem
rem  A space ends the delims= value unless it is the last character.
rem  Another option may follow it; any other text makes cmd stop the
rem  for /f with "... was unexpected at this time.", errorlevel 0,
rem  body never run - a validator then accepts everything.
rem ============================================================
set "v=Pixel&7"

rem --- FLAG: space in the middle of a whitelist
for /f "eol=a delims=abcdefghijklmnopqrstuvwxyz0123456789 ._+-" %%c in ("!v!") do set "_bad=1"

rem --- FLAG: space first, then more delimiters
for /f "delims= #" %%a in ("a#b") do echo %%a

rem --- FLAG: upper-case /F, space between two delimiters
for /F "tokens=1-4 delims=# ," %%a in ("a#b c,d") do echo %%a %%b

(
    rem --- FLAG: inside a block, usebackq first
    for /f "usebackq delims=a b" %%a in ("list.txt") do echo %%a
)

rem --- CLEAN: space last
for /f "tokens=1-4 delims=# " %%a in ("a#b c") do echo %%a %%b %%c

rem --- CLEAN: space last after two others
for /f "eol=a delims=abcdefghijklmnopqrstuvwxyz0123456789._+- " %%c in ("!v!") do set "_bad=1"

rem --- CLEAN: another option after the space
for /f "delims=# tokens=1" %%a in ("a#b") do echo %%a
for /f "delims= eol=x" %%a in ("a b") do echo %%a
for /f "delims=# usebackq" %%a in ("list.txt") do echo %%a
for /f "delims=: skip=1" %%a in ("a:b") do echo %%a

rem --- CLEAN: no space in the list
for /f "tokens=* delims=" %%a in ("a b") do echo %%a
for /f "tokens=2 delims=:" %%p in ('chcp') do echo %%p
for /f "delims==" %%v in ('set _x 2^>nul') do set "%%v="

rem --- CLEAN: comments that only mention the bad shape
rem for /f "delims=a b" %%a in ("x") do echo %%a
:: for /f "delims=a b" %%a in ("x") do echo %%a
exit /b 0
