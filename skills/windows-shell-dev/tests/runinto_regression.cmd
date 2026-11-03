@echo off
rem ============================================================
rem  Regression fixture for check_labels' run-into-call rule in
rem  analyze_batch.py (pitfall 29). Every case was also run on
rem  its own in real cmd with C=0 and C=1: a FLAG label is run
rem  into for some input, a CLEAN label never is.
rem
rem  A label directly under "rem --- FLAG-RI:" must be reported
rem  run-into-call; nothing else may be. Every routine below is
rem  called from the dispatch block (h_one through a computed
rem  call), so each is a subroutine, and what decides the finding
rem  is the statement above its label.
rem ============================================================
setlocal EnableDelayedExpansion
set "K=one"
call :h_%K%
call :listed
call :cond_goto
call :and_and
call :pipe_or
call :quoted_amp
call :caret_amp
call :rem_eats
call :caret_if
call :if_block
call :one_branch
call :for_body
call :after_goto
call :after_chain
call :after_eof
call :after_exit
call :after_exit_rc
call :after_alias
call :ifelse_multi
call :ifelse_line
call :else_if
call :block_goto
call :group_goto
call :banner_eq
call :banner_space
call :banner_atrem
call :banner_remdot
call :exit_nospace
call :at_goto
call :at_exit
call :goto_rem
call :goto_dead
call :goto_redir
call :redir_goto
call :goto_note
call :self_above
goto main

:main
echo menu
goto :eof

:done
goto :eof

echo  1. a backup
echo  0. Back
rem --- FLAG-RI: a listing runs into a routine (the preset-picker bug)
:listed
echo in listed
goto :eof

if errorlevel 1 goto main
rem --- FLAG-RI: a conditional goto is no wall
:cond_goto
echo in cond_goto
goto :eof

cmd /d /c exit %C% && goto main
rem --- FLAG-RI: && makes the goto conditional
:and_and
echo in and_and
goto :eof

cmd /d /c exit %C% || goto main
rem --- FLAG-RI: || makes the goto conditional
:pipe_or
echo in pipe_or
goto :eof

set "m=a & goto main"
rem --- FLAG-RI: a goto inside quotes is text, not a jump
:quoted_amp
echo in quoted_amp
goto :eof

echo   1. Backup
echo   2. Save ^& exit
rem --- FLAG-RI: ^& in echo text is text, so the exit after it is too
:caret_amp
echo in caret_amp
goto :eof

echo hi & rem x & goto :done
rem --- FLAG-RI: a rem eats the goto behind it
:rem_eats
echo in rem_eats
goto :eof

if "%C%"=="1" ^
goto :done
rem --- FLAG-RI: an if continued by ^ onto the goto's line
:caret_if
echo in caret_if
goto :eof

if "%C%"=="1" (
    goto :done
)
rem --- FLAG-RI: an if block without else
:if_block
echo in if_block
goto :eof

if "%C%"=="1" (goto :done) else (echo stay)
rem --- FLAG-RI: only one branch of if/else jumps
:one_branch
echo in one_branch
goto :eof

for %%a in (%EMPTY%) do goto :done
rem --- FLAG-RI: a for loop may run its body zero times
:for_body
echo in for_body
goto :eof

echo before h_one
rem --- FLAG-RI: a computed call reaches this label
:h_one
echo in h_one
goto :eof

rem --- CLEAN: a plain goto above the label
goto main
:after_goto
echo in after_goto
goto :eof

rem --- CLEAN: an & chain that ends in exit /b
endlocal & set "v=1" & exit /b 1
:after_chain
echo in after_chain
goto :eof

rem --- CLEAN: goto :eof above the label
goto :eof

:after_eof
echo in after_eof
goto :eof

rem --- CLEAN: exit /b above the label
exit /b

:after_exit
echo in after_exit
goto :eof

rem --- CLEAN: exit /b with a code
exit /b !_rc!
:after_exit_rc
echo in after_exit_rc
goto :eof

rem --- CLEAN: an alias label between the exit and the routine
goto :eof
:alias_only
:after_alias
echo in after_alias
goto :eof

rem --- CLEAN: if/else over several lines, both branches exit
if "%C%"=="1" (
    echo one
    exit /b 1
) else (
    echo other
    exit /b 0
)
:ifelse_multi
echo in ifelse_multi
goto :eof

rem --- CLEAN: if/else on one line, both branches goto
if "%C%"=="1" (goto :done) else (goto :done)
:ifelse_line
echo in ifelse_line
goto :eof

rem --- CLEAN: an else-if chain whose every branch jumps
if "%C%"=="1" (goto :done) else if "%C%"=="0" (goto :done) else (exit /b)
:else_if
echo in else_if
goto :eof

rem --- CLEAN: a block that ends in goto
(
    echo a
    goto :done
)
:block_goto
echo in block_goto
goto :eof

rem --- CLEAN: a one-line group holding a goto
(goto :done)
:group_goto
echo in group_goto
goto :eof

rem --- CLEAN: a banner label line after the exit
goto :eof
:==============================
:banner_eq
echo in banner_eq
goto :eof

rem --- CLEAN: a banner with a space after the colon
goto :eof
: ---- helper routines ----
:banner_space
echo in banner_space
goto :eof

rem --- CLEAN: an @rem banner after the exit
goto :eof
@rem ---- helpers ----
:banner_atrem
echo in banner_atrem
goto :eof

rem --- CLEAN: a rem. banner after the exit
goto :eof
rem. ----
:banner_remdot
echo in banner_remdot
goto :eof

rem --- CLEAN: exit/b with no space
exit/b 3
:exit_nospace
echo in exit_nospace
goto :eof

rem --- CLEAN: @goto
@goto :done
:at_goto
echo in at_goto
goto :eof

rem --- CLEAN: @exit /b
@exit /b 0
:at_exit
echo in at_exit
goto :eof

rem --- CLEAN: goto, then & rem
goto :done & rem why
:goto_rem
echo in goto_rem
goto :eof

rem --- CLEAN: goto, then dead code behind &
goto :done & echo dead
:goto_dead
echo in goto_dead
goto :eof

rem --- CLEAN: goto with a redirect after it
goto :done 2>nul
:goto_redir
echo in goto_redir
goto :eof

rem --- CLEAN: goto with a redirect before it
>nul goto :done
:redir_goto
echo in redir_goto
goto :eof

rem --- CLEAN: goto with a :: note after it
goto :done :: why
:goto_note
echo in goto_note
goto :eof

rem --- CLEAN: run into a label nobody calls (a plain goto target)
echo work
:not_called
echo in not_called
goto :eof

rem --- CLEAN: call :x directly above :x is call-fallthrough's
call :self_above
:self_above
echo in self_above
goto :eof
