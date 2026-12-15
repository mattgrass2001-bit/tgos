#!/bin/bash
# Build a fake sysfs under $1 (mounted on /sys in a private namespace by udevtest.sh). Devices:
#   misc uhid, uinput, vhci;
#   input50/event50: an input device made with /dev/uinput (virtual, name "Evil Keyboard", Logitech's numbers);
#   0003:046D:C31C.0007 below uhid: a HID device made with /dev/uhid, with hidraw7 and input51/event51;
#   a real USB keyboard 1-1 (046d:c31c), interface 1-1:1.0, HID device 0003:046D:C31C.0008 with input52/event52 and hidraw8.
S=$1
mk() { mkdir -p "$S/$1"; }
link() { mkdir -p "$(dirname "$S/$1")"; ln -sfnr "$S/$2" "$S/$1"; }     # link LINK TARGET, both relative to the root of sysfs
node() { mk "$1"; printf 'MAJOR=%s\nMINOR=%s\nDEVNAME=%s\n' "$2" "$3" "$4" > "$S/$1/uevent"; echo "$2:$3" > "$S/$1/dev"; link "$1/subsystem" "class/$5"; link "class/$5/${1##*/}" "$1"; }
mk class/misc; mk class/input; mk class/hidraw; mk bus/hid; mk bus/usb
for d in "uhid 239" "uinput 223" "vhci 137"; do set -- $d; node devices/virtual/misc/$1 10 $2 $1 misc; done
inputdev() {  # inputdev PATH NAME PHYS
  mk $1/id; mk $1/capabilities
  echo "$2" > $S/$1/name; echo "$3" > $S/$1/phys; : > $S/$1/uniq
  echo 0003 > $S/$1/id/bustype; echo 046d > $S/$1/id/vendor; echo c31c > $S/$1/id/product; echo 0110 > $S/$1/id/version
  echo 120013 > $S/$1/capabilities/ev; echo "fffffffffffffffe" > $S/$1/capabilities/key; echo 10 > $S/$1/capabilities/msc; echo 7 > $S/$1/capabilities/led
  for c in abs rel snd ff sw; do echo 0 > $S/$1/capabilities/$c; done; echo 0 > $S/$1/properties
  echo "input:b0003v046DpC31Ce0110-e0,1,4,11,14,k71,72,73,ramlsfw" > $S/$1/modalias
  printf 'PRODUCT=3/46d/c31c/110\nNAME="%s"\nPHYS="%s"\nPROP=0\nEV=120013\nKEY=fffffffffffffffe\nMSC=10\nLED=7\nMODALIAS=input:b0003v046DpC31Ce0110-e0,1,4,11,14,k71,72,73,ramlsfw\n' "$2" "$3" > $S/$1/uevent
  link $1/subsystem class/input; link class/input/${1##*/} $1
}
hiddev() {  # hiddev PATH NAME PHYS
  mk $1; printf 'DRIVER=hid-generic\nHID_ID=0003:0000046D:0000C31C\nHID_NAME=%s\nHID_PHYS=%s\nHID_UNIQ=\nMODALIAS=hid:b0003g0001v0000046Dp0000C31C\n' "$2" "$3" > $S/$1/uevent
  link $1/subsystem bus/hid
}
I=devices/virtual/input/input50; inputdev $I "Evil Keyboard" ""; node $I/event50 13 114 input/event50 input
H=devices/virtual/misc/uhid/0003:046D:C31C.0007; hiddev $H "Evil Keyboard" ""
node $H/hidraw/hidraw7 240 7 hidraw7 hidraw; inputdev $H/input/input51 "Evil Keyboard" ""; node $H/input/input51/event51 13 115 input/event51 input
U=devices/pci0000:00/0000:00:14.0/usb1/1-1; mk $U
printf 'MAJOR=189\nMINOR=1\nDEVNAME=bus/usb/001/002\nDEVTYPE=usb_device\nDRIVER=usb\nPRODUCT=46d/c31c/6400\nTYPE=0/0/0\nBUSNUM=001\nDEVNUM=002\n' > $S/$U/uevent; echo 189:1 > $S/$U/dev
echo 046d > $S/$U/idVendor; echo c31c > $S/$U/idProduct; echo Logitech > $S/$U/manufacturer; echo "USB Keyboard" > $S/$U/product; echo 6400 > $S/$U/bcdDevice; link $U/subsystem bus/usb
UI=$U/1-1:1.0; mk $UI; printf 'DEVTYPE=usb_interface\nDRIVER=usbhid\nPRODUCT=46d/c31c/6400\nINTERFACE=3/1/1\nMODALIAS=usb:v046DpC31Cd6400dc00dsc00dp00ic03isc01ip01in00\n' > $S/$UI/uevent
echo 03 > $S/$UI/bInterfaceClass; echo 01 > $S/$UI/bInterfaceSubClass; echo 01 > $S/$UI/bInterfaceProtocol; echo 00 > $S/$UI/bInterfaceNumber; link $UI/subsystem bus/usb
K=$UI/0003:046D:C31C.0008; hiddev $K "Logitech USB Keyboard" "usb-0000:00:14.0-1/input0"
node $K/hidraw/hidraw8 240 8 hidraw8 hidraw; inputdev $K/input/input52 "Logitech USB Keyboard" "usb-0000:00:14.0-1/input0"; node $K/input/input52/event52 13 116 input/event52 input
