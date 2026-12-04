@echo off
rem ===== label rule regression fixture for check_labels (pitfall 10) =====
rem cmd's goto and call take a line as a label when its first character is a
rem colon, or when its first character - any character - is followed only by
rem delimiters and then a colon. The name ends at a space or tab, < > | + & :
rem or CR, and a caret takes the next character as it is (measured on build
rem 26100). A line below "rem  FLAG:<code>" must be reported with that code,
rem and no other line may get goto-undefined, call-undefined, label-duplicate,
rem label-shadow, call-fallthrough or run-into-call. Never run this file: it
rem is read, not run. The CR, VT, FF, Unicode and 8,192-byte rows are built
rem by the test, since a lone CR would make the whole file mixed-EOL.
setlocal

rem --- these calls land: each target is defined only by a shape a ^: scan misses ---
call :P1
call :P2
call :P3
call :P4
call :P5
call :P6
call :P7
call :P8
call :P9
call :P10
call :P11
call :P12
call :P13
call :Part14
call :P15
call :P16
call :P17
call :P18
call :P20
call,:P21
goto P19

rem --- these find nothing: each target only looks defined ---
rem  FLAG:call-undefined
call :Q1
rem  FLAG:call-undefined
call :Q2
rem  FLAG:call-undefined
call :Q3
rem  FLAG:call-undefined
call :Q4
rem  FLAG:call-undefined
call :Q5
rem  FLAG:call-undefined
call :Q6
rem  FLAG:call-undefined
call :Q7
rem  FLAG:call-undefined
call :Q8
rem  FLAG:call-undefined
call :Q9
rem  FLAG:call-undefined
call :Q10
rem  FLAG:call-undefined
call :Q11
rem  FLAG:call-undefined
call :Q12
rem  FLAG:call-undefined
call :Q13
rem  FLAG:call-undefined
call :Q15
rem  FLAG:call-undefined
call :Q16
rem  FLAG:call-undefined
call :Q17
rem  FLAG:call-undefined
call,:Q18
rem  FLAG:goto-undefined
goto Q14

rem --- a comment written ": menu ..." is label :menu to cmd as well, and the
rem     goto's search reaches it before the real :menu, so the jump lands on
rem     the comment and runs the line after it ---
goto :menu
rem  FLAG:label-shadow
: menu is drawn further down; this note is a label too
echo this line runs when the jump lands on the note above
exit /b 0
:menu
echo menu
exit /b 0

rem --- a call right above a line that cmd reads as label :ft lands on that
rem     line: the code below it runs for the call and again by fall-through,
rem     and the routine :ft further down never runs ---
rem  FLAG:call-fallthrough
call :ft
rem  FLAG:label-shadow
: ft is described here
exit /b 0
:ft
exit /b 0

rem --- a note right above the real label runs the same code either way: no finding ---
goto :menu2
exit /b 0
: menu2 is the second menu
:menu2
exit /b 0

rem --- the same shapes with no jump to them are harmless: no finding ---
: notes about nothing
:notes
exit /b 0
.:dupe
x:dupe
exit /b 0

rem --- two classic labels: label-duplicate on the second ---
:twice
exit /b 0
rem  FLAG:label-duplicate
:TWICE
exit /b 0

rem --- the label lines the calls above land on, one shape each ---
@:P1
exit /b 0
;:P2
exit /b 0
x:P3
exit /b 0
.:P4
exit /b 0
x :P5
exit /b 0
,:P6
exit /b 0
   :P7
exit /b 0
@ :P8
exit /b 0
x,;= :P9
exit /b 0
: P10
exit /b 0
:P11+suffix
exit /b 0
:P12&rest
exit /b 0
:P13 trailing words
exit /b 0
:Pa^rt14
exit /b 0
":P15
exit /b 0
%:P16
exit /b 0
:,P17
exit /b 0
:^P18
exit /b 0
:P19:extra
exit /b 0
:P^20
exit /b 0
:P21
exit /b 0

rem --- lookalikes cmd does not take as the label their call names ---
xx:Q1
exit /b 0
@@:Q2
exit /b 0
x.:Q3
exit /b 0
  x:Q4
exit /b 0
:Q5,x
exit /b 0
:Q6(
exit /b 0
:Q7.x
exit /b 0
:Q8-x
exit /b 0
:Q9"
exit /b 0
::Q10
exit /b 0
: :Q11
exit /b 0
:+Q12
exit /b 0
x!:Q13
exit /b 0
x@:Q14
exit /b 0
:Q15^ x
exit /b 0
:^^Q16
exit /b 0
:Q17^&y
exit /b 0
:Q18;x
exit /b 0

