# Export this Windows PC's devices for tools/hw-support.py: does a TGOS image have the drivers and firmware for them?
# Read-only, no administrator rights needed. Writes devices.json into the folder given (default: the current folder).
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\windows-devices.ps1 [FOLDER]
#
# What it exports: every present PCI device (vendor, device, subsystem, revision, class code, Windows' name), the Bluetooth part
# of a Realtek RTL8922AE if present, and the TPM's ACPI ID. No serial numbers, no user data.
param([string]$Folder = '.')
$devs = foreach ($d in (Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match '^PCI\\VEN_' })) {
  $id = $d.InstanceId
  if ($id -notmatch '^PCI\\VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})&SUBSYS_([0-9A-F]{4})([0-9A-F]{4})&REV_([0-9A-F]{2})') { continue }
  $ven = $matches[1]; $dev = $matches[2]; $sdev = $matches[3]; $sven = $matches[4]; $rev = $matches[5]
  $cc = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_CompatibleIds -ErrorAction SilentlyContinue).Data |
    Where-Object { $_ -match '^PCI\\CC_[0-9A-F]{6}$' } | Select-Object -First 1
  [pscustomobject]@{ bus = 'pci'; vendor = $ven; device = $dev; subvendor = $sven; subdevice = $sdev; rev = $rev; class = ($cc -replace '^PCI\\CC_', ''); name = $d.FriendlyName }
}
$usb = foreach ($d in (Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match '^USB\\VID_0BDA&PID_8922' })) {
  [pscustomobject]@{ bus = 'usb'; vendor = '0BDA'; device = '8922'; class = 'E00101'; name = $d.FriendlyName }
}
$tpm = Get-PnpDevice -PresentOnly -Class SecurityDevices -ErrorAction SilentlyContinue |
  ForEach-Object { [pscustomobject]@{ bus = 'acpi'; hid = (($_.InstanceId -split '\\')[1]); name = $_.FriendlyName } }
# -Unique over the whole identity that goes into the modalias: two cards with the same vendor:device both stay in the list.
$all = @($devs | Sort-Object vendor, device, subvendor, subdevice, class, rev -Unique) + @($usb | Select-Object -First 1) + @($tpm)
$out = Join-Path (Resolve-Path $Folder) 'devices.json'
$all | ConvertTo-Json -Depth 3 | Set-Content -Encoding utf8 $out
"wrote $out ($(@($all).Count) devices)"
