# Fixture for tests/test_ps1_regression.py: extract_ps.py reads this file as one script; it never
# runs. A line holding MUSTFLAG-ALIAS must get ps-alias-function, one holding MUSTFLAG-INDEX
# ps-index-in-call, one holding MUSTFLAG-NOT51 ps-not-in-51, one holding MUSTFLAG-DIFF51
# ps-51-differs, and no other line may get any of them.
# alias-shadow-ok lets the plugin's alias hook through; the analyzer reports the line all the same.

# --- MUSTFLAG-ALIAS: functions named like an alias ---
function rd($p) { [IO.File]::ReadAllText($p) }  # MUSTFLAG-ALIAS alias-shadow-ok
function global:gl { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok
${function:gv} = { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok
$function:sc = { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok
filter H { $_ }  # MUSTFLAG-ALIAS alias-shadow-ok
function gtz { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok - Microsoft.PowerShell.Management
function gcim { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok - CimCmdlets
function Initialize-Volume { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok - Storage, Format-Volume
function del  # MUSTFLAG-ALIAS alias-shadow-ok - the body starts on the next line
{
    'x'
}
$helper = @'
function cat($p) { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok - code a script writes out
'@

# --- SAFE: not a definition, or not an alias ---
function Read-TextFile($p) { [IO.File]::ReadAllText($p) }
function rd-Backup { 'x' }
function AnRead { 'x' }
Write-Output 'the function ls is a trap'
Write-Output "the function cd is a trap"
Get-Command -CommandType Function -Name rd
# the function gc reads a file

# --- MUSTFLAG-INDEX: a two-index lookup at the top of a method call's arguments ---
$null = $sb.Append($grid[$y, $x])  # MUSTFLAG-INDEX

# --- SAFE: the same lookup where 5.1 parses it ---
$v = $grid[$y, $x]
$null = $sb.Append(($grid[$y, $x]))
$null = $sb.Append("$grid[$y, $x]")

# --- MUSTFLAG-NOT51: PowerShell 7 syntax ---
$a = $null ?? 'default'  # MUSTFLAG-NOT51
$b ??= 'default'  # MUSTFLAG-NOT51
Get-Item . && Write-Output 'ok'  # MUSTFLAG-NOT51
$t = $true ? 'yes' : 'no'  # MUSTFLAG-NOT51
$j = 'a', 'b' | Join-String -Separator ','  # MUSTFLAG-NOT51

# --- SAFE: the same characters where they are not code ---
$m = "Press (y/n) && wait ?? done || not"
$n = 'a ?? b && c || d'
$here = @"
$a ?? $b && $c || $d
"@
<# a block comment: $a ?? $b && $c #>
$x = 1  # a comment: $a ? 'b' : 'c' and x && y
Get-ChildItem -Filter ??.log
Get-Process | ? { $_.Id -gt 4 }
if ($?) { 'the last command worked' }
$q = "it`"s && not code"

# --- MUSTFLAG-ALIAS: more ways to define a function ---
function <# c #> gl { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok
workflow gl { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok
Set-Item function:gl { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok
$function:global:gl = { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok

# --- MUSTFLAG-NOT51 and MUSTFLAG-INDEX: code in a string's $( ), and more index forms ---
Write-Host "Name: $($n ?? 'none')"  # MUSTFLAG-NOT51
$null = $sb.Append($this.grid[$y, $x])  # MUSTFLAG-INDEX
$null = $sb.Append(${grid}[$y, $x])  # MUSTFLAG-INDEX
$null = $sb.Append($grid[$y][$x, 1])  # MUSTFLAG-INDEX

# --- SAFE: a quote inside a $( ), a scriptblock argument, prose with a parenthesis ---
Write-Host "Using $($path.Trim('"'))"
$null = @(1,2).ForEach({ $grid[$_, 0] })
# Detect the function type (script, cmdlet or alias)

# --- SAFE: shapes only right reading of here-strings, # comments and <# #> comments hides ---
$here2 = @"
say "hi && go
"@
$z = 2  # see $sb.Append($grid[$y, $x])
<#
  in a block comment: a && b
#>

# --- MUSTFLAG: the second review's cases ---
New-Item -Path function: -Name gl -Value { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok
$function:gl += { 'x' }  # MUSTFLAG-ALIAS alias-shadow-ok
$lines = @('function sl($p)', '{', '}')  # MUSTFLAG-ALIAS alias-shadow-ok - written out line by line
$t = $c ? (Get-Item . | Select-Object -First 1) : $null  # MUSTFLAG-NOT51
$null = $x.Add(@{ k = $grid[$y, $x] })  # MUSTFLAG-INDEX

# --- SAFE: what only looks like a definition, or a trap ---
# Never write: function rd($p) { [IO.File]::ReadAllText($p) }
# Detect the function
foreach ($f in $files) { $f }
Write-Host ('Choose a filter type {0}' -f $n)
$html = @"
<script>function write(s) { return s }</script>
"@
$q2 = 'x'#comment with && in it

# --- MUSTFLAG-NOT51: more that 5.1 lacks (a parse error, or an error when the statement runs) ---
$n = ${a}?.Name  # MUSTFLAG-NOT51
$n = (Get-Item .)?.Name  # MUSTFLAG-NOT51
Get-Process &  # MUSTFLAG-NOT51
$e = [Array]::Empty[int]()  # MUSTFLAG-NOT51
enum Size : byte { Small }  # MUSTFLAG-NOT51
[uint]$u = 1  # MUSTFLAG-NOT51
$b2 = 0b1010  # MUSTFLAG-NOT51
$s = 1u  # MUSTFLAG-NOT51
$h = [Convert]::ToHexString($bytes)  # MUSTFLAG-NOT51
$up = Get-Uptime  # MUSTFLAG-NOT51
$o = Get-Content $p -Raw -Encoding UTF8 | ConvertFrom-Json -AsHashtable  # MUSTFLAG-NOT51
$names | ForEach-Object -Parallel { $_ }  # MUSTFLAG-NOT51
$top = $list | sort -Top 3  # MUSTFLAG-NOT51 - sort is Sort-Object
Set-Content -Path $p -Value 'x' -Encoding utf8NoBOM  # MUSTFLAG-NOT51
$full = Join-Path $root 'a' 'b'  # MUSTFLAG-NOT51
$c = 'a'..'e'  # MUSTFLAG-NOT51
$psi.RedirectStandardOutput = $true  # MUSTFLAG-NOT51

# --- MUSTFLAG-DIFF51: code 5.1 runs, but differently ---
$r = Invoke-WebRequest -Uri $url  # MUSTFLAG-DIFF51
$r = curl $url  # MUSTFLAG-DIFF51 - curl is Invoke-WebRequest in 5.1
$list | Export-Csv -Path $p  # MUSTFLAG-DIFF51
$parts = $line.Split(', ')  # MUSTFLAG-DIFF51
$rows = $text.Split("`r`n")  # MUSTFLAG-DIFF51
Start-Sleep 0.5  # MUSTFLAG-DIFF51
if ($IsWindows) { 'win' }  # MUSTFLAG-DIFF51
Write-Host "`e[32mgreen`e[0m"  # MUSTFLAG-DIFF51
$t = 'a1' -replace '\d', { [int]$_.Value + 1 }  # MUSTFLAG-DIFF51
$id = [Environment]::ProcessId  # MUSTFLAG-DIFF51
$cfg = Get-Content $p -Raw | ConvertFrom-Json  # MUSTFLAG-DIFF51
$now = Get-Date -UFormat %s  # MUSTFLAG-DIFF51
Move-Item -Path $src -Destination $dst -Filter *.log  # MUSTFLAG-DIFF51

# --- SAFE: the 5.1 forms, and the same words where they are not code ---
$n = if ($null -ne $a) { $a.Name }
& $exe /c 'x' 2>&1
$l = [System.Collections.Generic.List[int]]::new()
enum Color { Red }
$u32 = [uint32]1
$hex = 0x1b
$kb = 1kb
$h2 = [BitConverter]::ToString($bytes)
$w = 'Get-Uptime && $IsWindows ?. 0b1 [uint] -AsHashtable'
$o = Get-Content $p -Raw -Encoding UTF8 | ConvertFrom-Json
$top = $list | Sort-Object | Select-Object -First 3
Set-Content -Path $p -Value 'x' -Encoding UTF8
$full = Join-Path (Join-Path $root 'a') 'b'
$p2 = Join-Path -Path $root -ChildPath 'a'
$c = [char[]](97..101)
$r = Invoke-WebRequest -Uri $url -UseBasicParsing
$r = iwr $url -UseB
$r = curl.exe -s $url
$list | Export-Csv -Path $p -NoTypeInformation
$list | ConvertTo-Csv -NoType
$parts = $line.Split(',')
$parts = $line.Split([string[]]', ', 'None')
Start-Sleep -Milliseconds 500
Start-Sleep 2
Write-Host "$([char]27)[32mgreen"
Write-Host 'single-quoted `e stays text'
Write-Host "a doubled ``e is a backtick and an e"
$m = 'a1' -replace '\d', 'x'
$x = $total % 2
Get-ChildItem -Filter *.log | Move-Item -Destination $dst
$id = $PID
# Get-Uptime, $IsWindows, 'a'..'z', .Split('ab') and Start-Sleep 0.5 in a comment

# --- MUSTFLAG-NOT51 and SAFE: -Encoding written with a colon or as a code page, a hex literal, a probe ---
$s | Out-File -FilePath $p -Encoding:utf8NoBOM  # MUSTFLAG-NOT51
$t1251 = Get-Content $p -Encoding 1251  # MUSTFLAG-NOT51
$hex2 = 0x0b1
if (Get-Command Show-Markdown -ErrorAction SilentlyContinue) { 'has it' }

# --- the web question: -OutFile alone does not ask (measured), -PassThru does; curl's own options ---
Invoke-WebRequest -Uri $url -OutFile $f -PassThru  # MUSTFLAG-DIFF51
curl -s -o $f $url  # MUSTFLAG-DIFF51 - curl is Invoke-WebRequest in 5.1
Invoke-WebRequest -Uri $url -OutFile $f
Get-ChildItem $d -ProgressAction SilentlyContinue  # MUSTFLAG-NOT51
$ProgressPreference = 'SilentlyContinue'

# --- MUSTFLAG-ALIAS: the name on the line after the keyword, which 5.1 parses as a definition ---
function  # MUSTFLAG-ALIAS alias-shadow-ok - the name follows on the next line
rd { 'x' }

# --- MUSTFLAG: the third review's misses ---
function Get-Page($u) { return Invoke-WebRequest -Uri $u }  # MUSTFLAG-DIFF51 - a command after return
$cfg2 = (Get-Content -LiteralPath $p -Raw) | ConvertFrom-Json  # MUSTFLAG-DIFF51 - Get-Content in ( )
$path = $resp.data?.path  # MUSTFLAG-NOT51
$name2 = $items[0]?.Name  # MUSTFLAG-NOT51
[uint[]]$ids = 1, 2, 3  # MUSTFLAG-NOT51
$mask = 0xFFu  # MUSTFLAG-NOT51
$next = $count + 1u  # MUSTFLAG-NOT51
$strs = $list.ConvertAll[string]({ param($x) "$x" })  # MUSTFLAG-NOT51
$hits = $text | Select-String -Pattern 'x' -Raw  # MUSTFLAG-NOT51
$PSStyle.OutputRendering = 'PlainText'  # MUSTFLAG-NOT51
$files = Get-ChildItem -LiteralPath $dir -File
| Sort-Object LastWriteTime  # MUSTFLAG-NOT51 - a line that starts with |

# --- SAFE: commands over several lines, and what only looks like the traps ---
$resp2 = Invoke-WebRequest -Uri $url `
    -UseBasicParsing `
    -TimeoutSec 30
$rows | Export-Csv -LiteralPath $csv `
    -NoTypeInformation -Encoding UTF8
$post = Invoke-WebRequest -Uri $url -Method Post -Body @"
{"device":"$serial"}
"@ -ContentType 'application/json' -UseBasicParsing
$files2 = Get-ChildItem -LiteralPath $dir -File `
| Sort-Object LastWriteTime
$cfgPath = Join-Path $PSScriptRoot 'settings.json' -Resolve -ErrorAction SilentlyContinue
$both = Join-Path -Path $env:ProgramFiles, ${env:ProgramFiles(x86)} -ChildPath 'tool.exe'
& $adb shell perfetto -o /data/misc/t.pftrace -t 10s sched
& $kubectl rollout status deploy/web --timeout=120s
& $adb pull /sdcard/Movies/rec-30s.mp4 $dest
$tools = @{ curl = 'C:\Windows\System32\curl.exe' }
switch ($tool) { curl { 'c' } wget { 'w' } }
enum Downloader { Curl; Wget }
Start-Sleep -Seconds 2.0
workflow Test-Hosts {
    param([string[]]$hosts)
    foreach -parallel ($h in $hosts) { $h }
}
throw "Unknown filter type ($FilterType)"
$range = [char[]](68..90)
$len = $name?.Length
Write-Output Remove-Alias
function Save-Text($Path, $Encoding) { [IO.File]::WriteAllText($Path, 'x', [Text.Encoding]::GetEncoding($Encoding)) }
Save-Text -Path $p -Encoding 1251
