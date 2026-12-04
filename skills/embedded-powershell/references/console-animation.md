# Animating part of the screen while a batch waits at a prompt

Built for two animations - rain behind a main-menu logo, and a logo glitching sideways on a
splash screen and a main menu - and measured in conhost and Windows Terminal on 2026-10-12. A batch
cannot draw while `set /p`, `pause` or `choice` waits, so the drawing is another process's job.
Everything below is about keeping that process out of the menu's way.

## The shape

- **One background PowerShell per session**, started at the first prompt:
  `start "" /b /low powershell -NoProfile -NonInteractive -Command "<one-liner>" <nul >nul 2>&1`.
  `/b` shares the console, `/low` yields to everything else, and the redirects keep it silent
  while the console stays reachable through `$Host.UI.RawUI`. PowerShell's start costs from a
  third of a second to over three seconds of CPU (three on a hardened PC), so never one per prompt.
- **Cells only.** Draw with `$Host.UI.RawUI.GetBufferContents` and `SetBufferContents`: whole
  cells in one call per frame, no cursor move, no input read, no console mode change, no VT. Never
  `[Console]::Write`, `SetCursorPosition` or escape sequences: a cursor move between two calls
  races the user's typing, and cmd turns VT off whenever a foreground program runs (pitfall 78).
- **Find the thing on screen** from the script's own echo lines (the logo routine), taking the
  bottom-most full match in the visible window. A logo edited later needs no second copy, and a
  logo that is not fully visible means there is nothing to do.
- **Check before every write.** Anchor cells - the first and last letter of each logo row - must
  still show what the animator drew there last; a scroll, a `cls` or a resize changes them, and it
  stops without writing.
- **Put it back exactly.** Keep the band's original cells and write them back when told to stop:
  afterwards the screen is identical, cell for cell and colour for colour, to one never animated.
  Under ConPTY that holds for the console's cells, not for what the terminal is sent: text printed
  bold (`ESC[1m`) went out again as a bright colour ([Cells across hosts](#cells-across-hosts)).
- **Enter on the bottom row scrolls.** When the prompt sits on the window's last row, the Enter
  that answers it moves everything up a row before the stop arrives; the anchors no longer match
  and the last frame stays behind, one row up. Check the anchors one row higher and put the logo
  back there. A band already on the top row cannot follow, so that round does not animate.
- **The console must be the size the terminal shows.** A Windows Terminal tab hosts a pseudo
  console sized to the tab, and `mode` resizes only that console. In a tab shorter than a screen
  the tab scrolls and the console does not, so the animator's cells land in the tab rows below the
  logo, over the menu. The anchor check cannot see it: the console's cells never moved. Skip `mode`
  in a pseudo console (pitfall 91); then the tab and the console scroll together, a logo scrolled
  partly off has nothing to animate, and Enter on the bottom row is the case above. Measured
  2026-10-18 in pseudo consoles of 30, 34 and 45 rows and of 80 columns.
- **Fit the busiest framed screen in 30 rows, prompt included.** A new Windows Terminal window is
  120x30 (`initialRows` defaults to 30 on Microsoft's Startup settings page). A taller screen
  scrolls the logo up, and once its band reaches the top row no round animates. An ADB front-end's
  main menu was 34 rows; four blank lines fewer made it 30, the prompt on the bottom row, and it
  animated in tabs of 30 and 31 rows with every rendered screen equal to the still control.
- **More menus, same three lines.** Any prompt on a screen that shows the logo can be framed:
  the go call on the line before it, the stop call on the line after it, before anything prints.
  Frame the main menu, the sub-menus and any splash screen; questions and action screens stay
  still. Have a test list the framed prompts and count the go and stop lines in the whole file:
  a go without its stop lets the animator draw over the next screen, and a count catches a frame
  added or lost anywhere.
- **A far menu pays a file scan per call.** A call scans forward from the caller and wraps at the
  end, so the routines sit beside the busiest prompt. Measured with 60 calls (cmd's start spread
  over them): about 6 ms a call to a label just below, 18 ms at 450 KB and 22 ms at 620 KB when
  the scan wraps round the file. Two such calls per prompt go unnoticed; a wait loop does not
  (pitfall 77).
- **Start the PowerShell at code page 437.** A classic console at 65001 while powershell.exe
  starts switches to the raster font Terminal, and box-drawing lines show as `?` (pitfall 80).
  A script that runs at 65001 switches to 437 for the start, lets the animator make a marker
  file as its first statement, and goes back to 65001 right after the prompt once that file is
  there. A prompt answered before then waits for it.

## The handshake

Files in a per-session folder under `TEMP`, or in the script's per-window scratch folder if it has one:

| File | Made by | Meaning |
|---|---|---|
| `go` | batch, before each prompt | the round number N |
| `sN` | batch, right after the prompt returns | stop round N |
| `rN` | animator, delete-on-close | it may still draw round N; the batch waits while it exists |
| `alive` | animator, delete-on-close | held for its whole life |
| `starting` | batch, when it starts one | removed once set up, put back on an error exit |
| `quit` | batch, on exit | the animator removes the folder on its way out |

The animator also watches the cmd that started it (its parent, looked up once through WMI):
when the batch ends without `quit` - Ctrl+C, then Y - it ends too, or a double-clicked window stays
open for minutes with nobody in it.

In a prompt that stays open that cmd is the shell's own and outlives the batch, and the `start /b`
animator never sees the Ctrl+C itself (it starts with Ctrl+C ignored). The rain animation went on
for its three-minute cap and the PowerShell stayed five minutes more. Watch the screen instead:

- cmd answers Ctrl+C at a `set /p` with `^CTerminate batch job (Y/N)?` on the prompt's own row; the
  cursor leaves that row only when the question is answered (measured, 2026-10-16). End the round when
  the cursor row differs from the one read at the round's start, or when a scroll moves the anchors
  (on the bottom row of a buffer no taller than the window the row stays and the screen moves).
- Do not end it on any cursor move: the batch writes `go` before `set /p` prints its prompt, so an
  animator that reads the cursor first sees the prompt text move it and never draws.
- A round that ended that way and got no `sN` means the batch left the prompt without saying so:
  end after seconds instead of minutes, and remove the files and the folder. After Enter the `sN`
  comes within milliseconds, and after a Ctrl+C answered N as well, since the batch goes on.

- The batch makes `sN`, then looks for `rN`; the animator makes `rN`, then looks for `sN`. One of
  them always sees the other, so either the batch waits or the animator never draws.
- The batch starts an animator only when neither `alive` nor `starting` exists: a PowerShell that
  is blocked, or that ends on an error, costs one try per session, not one per prompt.
- Never delete a flag the other side may still read. The `sN` files stay until exit. At exit the
  batch waits for `alive` to go, then claims the name with `md "!dir!\alive" 2>nul && rd /s /q
  "!dir!"`: an animator still starting can no longer take `alive` and ends, and one that holds it
  keeps its `quit`. Emptying the folder under a live animator took `quit` away from it, and it idled
  on for minutes.
- The animator closes its `FileSystemWatcher` before it lets go of `alive`: the watcher holds the
  folder open, and a parent folder cannot go while a child is still delete-pending.
- The batch's wait is a bounded `for /l` in a called routine (pitfall 77), never a `goto` loop.
- Delete-on-close needs typed enums (pitfall 75); helper names must not be aliases (pitfall 74).

## Keep it light

- Measured on the test PC: about 2.5 ms of CPU per frame at about nine frames a second, some 2% of
  one core, nearly all of it PowerShell's interpreter. `GetBufferContents` of a 7x42 band took about
  0.2 ms and `SetBufferContents` about 0.1 ms.
- Wait with `FileSystemWatcher.WaitForChanged(All, ms)` instead of short sleeps: it wakes the
  moment the batch writes a flag and costs nothing between bursts. Keep the `Exists` checks as the
  truth - a change between two waits is not reported.
- Precompute the cells (`BufferCell` objects) and start each frame from `$base.Clone()`: in 5.1
  every function call, property read and 2-D index costs microseconds.
- An animator killed mid-frame leaves its frame on screen. The next one still finds the logo - a
  template blank may hold an animation character - turns those back into blanks with the colours
  of the cell left of the band, and gives a letter left in a flash colour its row's colour back.
  A sideways glitch frame cannot be recognised that way; it stays until the next redraw.
- Keep the one-liner well under cmd's 8191-character line. Squeezing the whitespace PowerShell does
  not need around `; { } ( ) , = +` outside string literals took the animator from 7.9 KB to 7.0 KB;
  compare the squeezed line's syntax tree with the readable source's, node for node, before trusting it.
- Hold still after a few minutes on one prompt, exit after a few minutes without one, and stay off
  in a remote session (`GlassSessionId` differs from the process's session), on one logical
  processor, and when an environment switch says so.

## An exact colour

A cell holds one of the window's 16 palette slots, not a colour, so an exact colour means changing a
slot for this window. Measured in conhost and Windows Terminal on 2026-10-12:

- `ESC ] 4 ; 14 ; rgb:00/ff/ff ESC \` sets bright cyan to #00FFFF. OSC 4 counts in xterm order,
  where 14 is bright cyan; the console's own attribute for it is 11 (`0x0B`), and slot 11 of the
  console's table is the one that changed (`GetConsoleScreenBufferInfoEx`).
- Every cell in that slot changes at once, text included, so pick one the script prints nothing
  else in. Send the sequence from the batch with `<nul set /p`, where VT is on; the animator's cells
  just use attribute `0x0B`.
- Restore it on every way out the script controls, in two steps: OSC 4 with the default from
  `HKCU\Console` (`ColorTable11`, a `0x00BBGGRR` DWORD; Campbell's #61D6D6 when the value is
  missing), then `ESC ] 104 ; 14 ESC \`. The classic console has no OSC 104 and left its table
  unchanged, with and without the index, so the first step stands there; under Windows Terminal the
  table read back as #61D6D6 after OSC 104;14 alone. Do not choose between them by `WT_SESSION`: a
  classic window started from a Terminal tab inherits it, got only the reset, and kept #00FFFF.
- The registry holds the console's default, not necessarily this window's: a shortcut or a
  per-title key under `HKCU\Console` can give a window its own table. Ctrl+C never reaches the
  restore, so the slot stays changed until that window closes.
- Build the restore with a hex lookup and test its shape by running it: one letter slip in a
  `for /f` (pitfall 79) produced `rgb:6_anhx:~%l,1/...`, which the console ignored.

## Cells across hosts

For a helper that draws in or reads back cells beyond the animator's band, such as a menu that
lights the item under the pointer or a test that reads the screen; the animator itself stays with
cells only. Measured on build 26100 in a windowless classic console and in Windows' own pseudo
console, and, where marked, in real windows of classic conhost and Windows Terminal 1.24:

- **The last cell keeps the cursor.** With VT processing on, a character written into a row's last
  cell leaves the cursor on that cell, and an `ESC[K` or `ESC[0J` sent there erases it. Take the
  next position from what was written, not from the cursor. cmd turns VT on for its own output: in
  a 120-column classic console its `echo` of 119 or 120 characters took one row, and of 121 or 240
  two. Moving the cursor up a fixed count to rewrite lines breaks once they wrap: count the rows
  with the width at that moment, or clear and reprint.
- **A widened window joins lines** (in a real window). A write into a line's last cell can mark
  the line wrapped, and a later widening joins the next line onto it. In classic conhost VT text
  there did it and an attribute-only write (`WriteConsoleOutputAttribute`) did not; Windows
  Terminal 1.24 showed the reverse. A classic menu lit at 80 or 95 columns and widened to 100 had 2
  of its 13 rows still starting a line (13 of 13 unlit). Recolour with attribute writes in classic
  conhost and with VT text in Windows Terminal, and keep the last cell free unless the row's own
  text reaches it.
- **A wide glyph is one character in a string read** (in a real window).
  `ReadConsoleOutputCharacterW` returns a double-width glyph once for its two cells, so every later
  index on that row is one less than its column. Read with `ReadConsoleOutputW`, put a placeholder
  at each cell flagged `COMMON_LVB_TRAILING_BYTE` (0x0200), and find typed text by walking cells
  from a known position. Put such a glyph on screen through a UTF-16 path: Windows PowerShell
  5.1's `[Console]::Out` wrote `?` for U+4E2D at code page 437 (both windowless hosts), and a
  fixture built that way tests nothing.
- **Bold does not survive a round trip under ConPTY.** In the pseudo console, text printed with
  `ESC[1m` on the default colour reads back as attribute 0x0F; written back unchanged with
  `WriteConsoleOutputAttribute`, it went out as `ESC[38;5;15m`, explicit bright white (Windows
  Terminal's OpenConsole 1.24: `ESC[0;97m`), and `ESC[1;31m` text as `ESC[38;5;9m`, while the
  attributes read the same before and after. Restore such cells with VT SGR, and check them on the
  VT stream, not in an attribute dump.
- **One resize, two records** (in a real window). One API resize gave two
  `WINDOW_BUFFER_SIZE_EVENT` records in classic conhost and one in Windows Terminal: re-read the
  geometry on every record.

## Testing it

- **It needs a real console.** A small C# helper built with the Framework's `csc.exe` does the
  measuring from inside the window: sample `GetConsoleMode` every 10 ms, type keys with
  `WriteConsoleInput` into its own console, and dump the screen with `ReadConsoleOutput`. Start the
  test as `conhost.exe cmd /d /c t.cmd` (and once with `wt -w new cmd /d /c t.cmd`), let it close
  itself, and read the files it left.
- **A test window can take the user's typing.** A new console window comes to the front, and keys
  the user was typing elsewhere land in its prompt: two runs on 2026-10-22 read such stray keys
  instead of the test's keys, and their screens differed for that reason alone. Record each
  prompt's answer and refuse a run whose answers are not the ones the test typed: that is the
  guard. Host the test windows on a desktop of their own (`CreateDesktop`, `lpDesktop` set to
  `WinSta0\<name>`), not on the user's. `STARTF_USESHOWWINDOW` with `SW_SHOWNOACTIVATE` (4) made it
  rarer but did not stop the second run, and on Windows 11 it can hand the console to Windows
  Terminal (next bullet). Not minimized (`SW_SHOWMINNOACTIVE`): one minimized window kept a
  120-column buffer after `mode con: cols=100`.
- **Check which host a test console got.** Measured on Windows 11 24H2 (build 26100) with the
  default terminal at *Let Windows decide*: a console started with `CREATE_NEW_CONSOLE` and
  `SW_SHOWNOACTIVATE`, and a console program started by a process with no console (a windowless
  runner's `cmd /c taskkill`), opened in Windows Terminal on the user's desktop, whatever desktop
  `STARTUPINFO.lpDesktop` named; one started with `SW_HIDE` or through an explicit `conhost.exe`
  did not. Results meant for the classic console had come from Terminal. Start classic test
  consoles hidden or through `conhost.exe`, and helper tools with `UseShellExecute = false` and
  `CreateNoWindow = true`. Log the class of `GetConsoleWindow()` in every case, `ConsoleWindowClass`
  in classic conhost and `PseudoConsoleWindow` under ConPTY, and fail a case on the wrong one; a
  `CreateNoWindow` console has no window, and `GetConsoleWindow()` returns 0 there.
- **A desktop of its own still shares the clipboard.** A clipboard write from a hidden desktop in
  `WinSta0` replaced the user's clipboard, and one from a window station of its own did not (one
  classic run each): give a test that writes the clipboard a window station of its own.
- **End every Windows Terminal the test started**, on every path, and before each run end the
  strays an earlier run left (mark the ones the test starts, so it can tell them apart), while
  holding the lock that keeps two runs from overlapping. With a portable Terminal left alive by an
  earlier failed run, a full suite passed 0 of 70, its hosted cmd never appearing, and 70 of 70
  once that Terminal was ended.
- **Run every case twice**, with the feature on and with its off switch, and compare the
  after-stop snapshots cell for cell, colours included. Mid-run snapshots may differ only inside
  the band, and only by the animation's own characters.
- **Build the driver from the routines as they stand in the script**, not from a copy.
- **Record the font, not only the cells.** `ReadConsoleOutput` returns what the cells hold, not
  how the window draws them: when the window switched to a raster font every snapshot still
  matched, and only a person looking saw `?` where the box lines were (pitfall 80). Log
  `GetCurrentConsoleFontEx` after start, after each round and after quit; it must not change.
- **Draw each screen at its tallest.** Take one line from each if/else chain and count the
  lines a call prints, so a screen that fills the window is tested as one: that is where Enter
  on the bottom row scrolls the logo away from the animator. A menu that asks again in place
  after an empty answer grows one line per Enter, so also type a run of empty answers through
  its own loop, then let the last round draw: that is how a user fills the window.
- **Test what a terminal shows, not only the console's cells.** In a Windows Terminal tab the
  console's snapshot looked right while the tab showed two logos (pitfall 91). Host the case in a
  pseudo console of the tab's size, with no window, keep the VT stream it writes, and replay it
  through a small terminal model with scrollback. ConPTY sends a `cls` as an erase and a CRLF per
  row, so take each screen where such a run starts, and compare every one with the off control.
  ConPTY writes cells set through the console API with a 256-colour index (`38;5;13`), not `95`:
  map indexes 0-15 to the same colours, or every restored cell reads as changed. Text printed bold
  comes back as a bright index (`ESC[1m` on the default colour as 15), which such a map leaves
  different, and rightly ([Cells across hosts](#cells-across-hosts)). Add rows to a screen to
  stand in for a long list (many phones, many backups).
- **A harness in a hidden console** (`CreateNoWindow`) still exercises the protocol: there is no
  logo to draw on, so only the files move - start once, hand over, stop, quit, folder gone. Give
  such a driver files, not pipes, for its output (pitfall 78), and post `quit` in a `finally`.
- **A test's Ctrl+C must come through the console's own key handling.** Measured on 2026-10-16:
  `GenerateConsoleCtrlEvent(CTRL_C_EVENT, 0)` only calls the handlers - cmd echoed `^C`, `set /p`
  kept reading, and the next Enter returned the typed text with no termination question. A Ctrl+C
  key record written with `WriteConsoleInput` was read as character 3 (echoed `^C`) and raised
  nothing: processed input keeps Ctrl+C out of the buffer when it comes from the keyboard, not when
  a program writes it there. Byte 3 written to a pseudoconsole's input is a real Ctrl+C (the signal,
  and the read ends), as Windows Terminal delivers it: host the case with `CreatePseudoConsole`, no
  window, and type `^C`, `y` and `exit` at set times. Start that host with console handles, not
  pipes, as its own standard handles: the child inherits redirected ones and writes there instead of
  into the pseudoconsole. And give a probe a few commands after the prompt - a batch that ends within
  milliseconds of the aborted read was never asked Terminate batch job.
