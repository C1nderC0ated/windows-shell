<#
.SYNOPSIS
    Parse-validate every embedded PowerShell command inside a .cmd/.bat file,
    and optionally a PS1 test harness, using the real PowerShell parser.

.DESCRIPTION
    extract_ps.py gives a fast dependency-free lint, but only the actual
    PowerShell language parser can tell you a one-liner is genuinely valid.
    This script extracts each `powershell ... -Command "..."` body and runs it
    through [System.Management.Automation.Language.Parser]::ParseInput, and can
    also parse-check (and run) a harness such as tests/Run-Tests.ps1.

    Exit code is nonzero if any snippet or the harness fails to parse, so it
    slots into CI next to the batch analyzer. Exit codes: 0 = valid (or no
    embedded PowerShell found - a warning is printed then), 1 = a snippet or the
    harness is bad, 2 = a file named on the command line does not exist.

    Works in Windows PowerShell 5.1 (powershell.exe, built into Windows) and in
    pwsh 7, but only the 5.1 run checks what a batch's powershell does. Under
    pwsh 7 the parse also accepts syntax that powershell.exe 5.1 rejects (? :,
    ??, ??=, &&, ||, ${x}?.Name, ${x}?[0], a trailing &, [T]::M[int](),
    enum E : byte, and from 7.4 $x.M($a[$i, $j])), and -RunHarness runs the
    harness under 7. No parse sees what fails only when it runs (Join-String,
    ConvertFrom-Json -AsHashtable) or what 5.1 runs differently. extract_ps.py
    reports these as ps-not-in-51 (the index case as ps-index-in-call) and
    ps-51-differs, so run both. In a snippet, \" (the way powershell.exe's
    command line writes a quote) is turned into " before parsing. Under 5.1 a
    one-liner started with pwsh (the program, also by a full path) is parsed
    but its errors are not counted: PowerShell 7 runs it.

.PARAMETER CmdFile
    Path to the .cmd/.bat file whose embedded PowerShell should be validated.

.PARAMETER Harness
    Optional path to a .ps1 test harness to parse-check. A standalone .ps1 or
    .psm1 is parse-checked the same way, with its path given as -CmdFile too.

.PARAMETER RunHarness
    If set, also execute the harness (after it parses cleanly) in this process:
    it inherits $ErrorActionPreference = 'Stop' unless it sets its own, and its
    result is read from $LASTEXITCODE, so it must end with exit 0 or exit 1.
    One that just ends is reported as failed with an empty code, or passes or
    fails on the code of its last native command.

.EXAMPLE
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File Validate-Embedded.ps1 -CmdFile script.cmd
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File Validate-Embedded.ps1 -CmdFile script.cmd -Harness tests/Run-Tests.ps1 -RunHarness
    pwsh -NoProfile -File Validate-Embedded.ps1 -CmdFile script.cmd    (Linux, no powershell.exe: a 7 parse)
#>
param(
    [Parameter(Mandatory = $true)] [string] $CmdFile,
    [string] $Harness,
    [switch] $RunHarness
)

$ErrorActionPreference = 'Stop'
$failures = 0

# Parser messages are localized. When the output goes to a pipe (Git Bash, an agent's shell tool) Windows
# PowerShell encodes it in the OEM code page (cp866 on a Russian Windows) and the caller shows garbage.
# Use UTF-8 for this run only; the finally below gives the console its encoding back, after an error too.
$script:prevOutEnc = $null
if ([Console]::IsOutputRedirected) {
    try {
        $script:prevOutEnc = [Console]::OutputEncoding
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    } catch { $script:prevOutEnc = $null }
}
try {
    function Test-Snippet([string] $code) {
        $errs = $null
        [System.Management.Automation.Language.Parser]::ParseInput(
            $code, [ref]$null, [ref]$errs) | Out-Null
        return $errs
    }

    # Exit codes (documented): 0 = all valid, 1 = a snippet or the harness is bad,
    # 2 = a file named on the command line does not exist. Write-Error would throw
    # under $ErrorActionPreference = 'Stop' and turn the 2 into a 1, so print instead.
    if (-not (Test-Path -LiteralPath $CmdFile)) {
        [Console]::Error.WriteLine("CmdFile not found: $CmdFile")
        exit 2
    }

    $text = [IO.File]::ReadAllText((Resolve-Path -LiteralPath $CmdFile))

    # Same shape as extract_ps.py's INVOKE_RE: powershell|pwsh ... -Command "body", with \"
    # treated as an escaped quote so commands containing literal quotes aren't truncated. The
    # program is the last powershell or pwsh word before -Command and the last part of a path,
    # quoted or not (a folder named PowerShell, or a window title, is not it).
    $prog = '\b(?:powershell|pwsh)(?:\.exe)?\b(?![\\/])'
    $rx = [regex]('(?i)' + $prog + '"?(?:(?!' + $prog + ')[^"\r\n])*?\s(?:-Command|-c|/c)\s+"((?:[^"\\]|\\.)*)"')
    $found = $rx.Matches($text)
    $desktop = $PSVersionTable.PSEdition -ne 'Core'   # this run parses as Windows PowerShell 5.1
    $notJudged = 0

    Write-Host "Found $($found.Count) embedded PowerShell command(s) in $CmdFile"
    $idx = 0
    foreach ($m in $found) {
        $idx++
        # Inside the cmd line, \" is how the powershell.exe command line writes a quote;
        # the PowerShell parser must see the quote itself, not the backslash.
        $code = $m.Groups[1].Value.Replace('\"', '"')
        $errs = Test-Snippet $code
        if ($errs.Count -eq 0) {
            Write-Host ("  [OK ] snippet #{0} ({1} chars)" -f $idx, $code.Length)
        }
        elseif ($desktop -and $m.Value -match '^pwsh') {
            # A pwsh line runs under PowerShell 7, which may take what 5.1 rejects: not a failure here.
            $notJudged++
            Write-Host ("  [7  ] snippet #{0}: started with pwsh; {1} 5.1 parse error(s) not counted - parse it under pwsh" -f $idx, $errs.Count)
        }
        else {
            $failures++
            $preview = $code.Substring(0, [Math]::Min(70, $code.Length))
            Write-Host ("  [BAD] snippet #{0}: {1}..." -f $idx, $preview)
            foreach ($e in $errs) { Write-Host ("        - " + $e.Message) }
        }
    }

    if ($Harness) {
        if (-not (Test-Path -LiteralPath $Harness)) {
            [Console]::Error.WriteLine("Harness not found: $Harness")
            exit 2
        }
        $herrs = $null
        [System.Management.Automation.Language.Parser]::ParseFile(
            (Resolve-Path -LiteralPath $Harness), [ref]$null, [ref]$herrs) | Out-Null
        if ($herrs.Count -eq 0) {
            Write-Host "Harness parses clean: $Harness"
        }
        else {
            $failures++
            Write-Host "Harness PARSE ERRORS in ${Harness}:"
            foreach ($e in $herrs) { Write-Host ("  - " + $e.Message) }
        }

        # The harness runs in this process: it inherits Stop, and its exit statement is its result.
        if ($RunHarness -and $herrs.Count -eq 0) {
            Write-Host "`n--- running harness ---"
            & (Resolve-Path -LiteralPath $Harness)
            if ($LASTEXITCODE -ne 0) {
                $failures++
                Write-Host "Harness exited with code $LASTEXITCODE"
            }
        }
    }

    Write-Host ""
    if ($failures -gt 0) {
        Write-Host "FAILED: $failures problem(s)."
        exit 1
    }
    if ($found.Count -eq 0) {
        # Nothing was parsed: do not print the green line. Either the file has no
        # embedded PowerShell, or the regex missed the way it is written (e.g. the
        # body is not in double quotes, or it is built from variables).
        Write-Host "WARNING: no embedded PowerShell found in $CmdFile - nothing was validated."
        if ($Harness) { Write-Host "(The harness was checked above.)" }
        exit 0
    }
    if ($notJudged -gt 0) {
        Write-Host ("No 5.1 parse error in the {0} command(s) checked; {1} pwsh one-liner(s) not judged - parse them under pwsh." -f ($found.Count - $notJudged), $notJudged)
        exit 0
    }
    Write-Host "All embedded PowerShell valid ($($found.Count) command(s) checked)."
    exit 0
}
finally {
    if ($script:prevOutEnc) { try { [Console]::OutputEncoding = $script:prevOutEnc } catch { } }
}
