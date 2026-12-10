# Write an installer ISO onto a USB flash drive, sector by sector, and read it back to prove that the drive holds exactly the ISO.
# Needs administrator rights. Everything on the drive is lost.
#
#   write-usb.ps1 -DiskNumber N -ExpectSerial SERIAL -Iso FILE -ExpectSha256 HEX -Log FILE
#
# Safety: the disk must be a USB disk with exactly this serial number, not the boot or system disk, and smaller than 300 GB.
# Order of writing: everything after the first MiB first, the first MiB (with the partition tables) last. Until then Windows sees an empty disk,
# mounts nothing on it and therefore does not block any sector.
param(
  [Parameter(Mandatory)] [int]$DiskNumber,
  [Parameter(Mandatory)] [string]$ExpectSerial,
  [Parameter(Mandatory)] [string]$Iso,
  [Parameter(Mandatory)] [string]$ExpectSha256,
  [Parameter(Mandatory)] [string]$Log,
  [string]$TestFile = ''          # for a test of this script only: an ordinary file takes the place of the drive, and no disk is looked at or cleared
)
$ErrorActionPreference = 'Stop'
function Say([string]$m) { Add-Content -Path $Log -Value ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $m) -Encoding utf8 }
function Hex([byte[]]$b) { -join ($b | ForEach-Object { $_.ToString('x2') }) }
# .NET's FileStream refuses paths of devices (\\.\...), so the drive is opened with CreateFile.
Add-Type -Namespace Native -Name Disk -MemberDefinition @'
[DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
public static extern Microsoft.Win32.SafeHandles.SafeFileHandle CreateFile(string name, uint access, uint share, System.IntPtr security, uint disposition, uint flags, System.IntPtr template);
'@
function Open-Drive([int]$number, [bool]$write) {
  $access = if ($write) { [uint32]3221225472 } else { [uint32]2147483648 }           # GENERIC_READ | GENERIC_WRITE, or GENERIC_READ
  $name = if ($TestFile) { $TestFile } else { "\\.\PhysicalDrive$number" }
  $h = [Native.Disk]::CreateFile($name, $access, [uint32]3, [IntPtr]::Zero, [uint32]3, [uint32]0, [IntPtr]::Zero)   # share read+write, OPEN_EXISTING
  if ($h.IsInvalid) { throw "cannot open $name (Windows error $([Runtime.InteropServices.Marshal]::GetLastWin32Error()))" }
  $mode = if ($write) { [System.IO.FileAccess]::ReadWrite } else { [System.IO.FileAccess]::Read }
  New-Object System.IO.FileStream($h, $mode, 1)
}
$CHUNK = 4MB; $HEAD = 1MB
try {
  Set-Content -Path $Log -Value "" -Encoding utf8
  if (-not $TestFile -and -not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "not running as administrator" }
  $d = if ($TestFile) { [pscustomobject]@{BusType = 'USB'; IsBoot = $false; IsSystem = $false; SerialNumber = $ExpectSerial; Size = (Get-Item -LiteralPath $TestFile).Length; IsReadOnly = $false; LogicalSectorSize = 512; FriendlyName = 'TEST FILE'} } else { Get-Disk -Number $DiskNumber }
  if ($d.BusType -ne 'USB') { throw "disk $DiskNumber is not a USB disk but $($d.BusType)" }
  if ($d.IsBoot -or $d.IsSystem) { throw "disk $DiskNumber is the boot or system disk" }
  if ($d.SerialNumber.Trim() -ne $ExpectSerial) { throw "disk $DiskNumber has serial '$($d.SerialNumber.Trim())', expected '$ExpectSerial'" }
  if ($d.Size -gt 300GB) { throw "disk $DiskNumber has $($d.Size) bytes: too large for a flash drive" }
  if ($d.IsReadOnly) { throw "disk $DiskNumber is read-only" }
  $len = (Get-Item -LiteralPath $Iso).Length
  if ($len -gt $d.Size) { throw "the ISO ($len bytes) is larger than the disk ($($d.Size) bytes)" }
  if ($len % $d.LogicalSectorSize -ne 0 -or $len -le $HEAD) { throw "unexpected ISO size $len" }
  Say "target: disk $DiskNumber '$($d.FriendlyName)' serial $ExpectSerial, $($d.Size) bytes, sector $($d.LogicalSectorSize)"
  Say "source: $Iso, $len bytes"

  $sha = [System.Security.Cryptography.SHA256]::Create()
  $in = [System.IO.File]::OpenRead($Iso)
  try { $have = Hex $sha.ComputeHash($in) } finally { $in.Dispose() }
  if ($have -ne $ExpectSha256.ToLower()) { throw "the ISO has SHA-256 $have, expected $ExpectSha256" }
  Say "the ISO file has the expected SHA-256 $have"

  Say "removing the old partitions of disk $DiskNumber"
  if (-not $TestFile) {
    if ($d.PartitionStyle -ne 'RAW') { Clear-Disk -Number $DiskNumber -RemoveData -RemoveOEM -Confirm:$false; Start-Sleep -Seconds 2 } else { Say "the disk has no partitions (already cleared)" }
  }

  $buf = New-Object byte[] $CHUNK
  $in = [System.IO.File]::OpenRead($Iso)
  $out = Open-Drive $DiskNumber $true
  try {
    $t0 = Get-Date; $next = 0
    foreach ($part in @(@{From = $HEAD; To = $len}, @{From = 0; To = $HEAD})) {      # the first MiB last
      $from = [long]$part.From; $to = [long]$part.To
      [void]$in.Seek($from, [System.IO.SeekOrigin]::Begin); [void]$out.Seek($from, [System.IO.SeekOrigin]::Begin)
      $pos = $from
      while ($pos -lt $to) {
        $want = [int][Math]::Min([long]$CHUNK, [long]($to - $pos))
        $got = 0
        while ($got -lt $want) { $n = $in.Read($buf, $got, $want - $got); if ($n -le 0) { throw "the ISO ended early at $($pos + $got)" }; $got += $n }
        $out.Write($buf, 0, $want)
        $pos += $want
        if ($part.From -ne 0 -and ($pos * 100 / $len) -ge $next) { Say ("written {0}% ({1:N0} MiB, {2:N1} MiB/s)" -f [int]($pos * 100 / $len), ($pos / 1MB), (($pos - $HEAD) / 1MB / [Math]::Max(1, ((Get-Date) - $t0).TotalSeconds))); $next += 10 }
      }
    }
    $out.Flush($true)
    Say ("all {0:N0} bytes written in {1:N0} s, flushed" -f $len, ((Get-Date) - $t0).TotalSeconds)
  } finally { $out.Dispose(); $in.Dispose() }

  Say "reading the drive back"
  $sha = [System.Security.Cryptography.SHA256]::Create()
  $dev = Open-Drive $DiskNumber $false
  try {
    $pos = [long]0; $next = 25
    while ($pos -lt $len) {
      $want = [int][Math]::Min([long]$CHUNK, [long]($len - $pos))
      $got = 0
      while ($got -lt $want) { $n = $dev.Read($buf, $got, $want - $got); if ($n -le 0) { throw "the drive ended early at $($pos + $got)" }; $got += $n }
      [void]$sha.TransformBlock($buf, 0, $want, $null, 0)
      $pos += $want
      if (($pos * 100 / $len) -ge $next) { Say ("read back {0}%" -f [int]($pos * 100 / $len)); $next += 25 }
    }
    [void]$sha.TransformFinalBlock($buf, 0, 0)
  } finally { $dev.Dispose() }
  $back = Hex $sha.Hash
  if ($back -ne $have) { throw "the drive holds other data than the ISO: SHA-256 of the first $len bytes is $back" }
  Say "the first $len bytes of the drive have SHA-256 ${back}, identical to the ISO"
  if (-not $TestFile) { Update-HostStorageCache }
  Say "RESULT: PASS"
} catch {
  Say ("RESULT: FAIL: " + $_.Exception.Message)
  exit 1
}
