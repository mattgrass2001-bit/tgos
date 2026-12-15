"""Search a folder for this PC's own identifying values; print file, line and KIND only, never a value."""
import os, re, sys, glob, subprocess, pathlib, json
root = pathlib.Path(sys.argv[1])
tok = {}
def add(kind, v):
    v = (v or '').strip()
    if len(v) >= 3 and v.lower() not in ('none', 'n/a', 'default string', 'to be filled by o.e.m.', 'system serial number',
                                          'not specified', 'not applicable', '0'):
        tok.setdefault(v, kind)
add('host name', open('/etc/hostname').read() if os.path.exists('/etc/hostname') else '')
add('host name', os.uname().nodename)
add('pretty host name', subprocess.run(['hostnamectl', '--pretty'], capture_output=True, text=True).stdout)
for ln in open('/etc/passwd'):
    f = ln.rstrip('\n').split(':')
    if len(f) >= 7 and int(f[2]) >= 1000 and f[0] != 'nobody':
        add('local account name', f[0]); add('home folder', f[5])
        for part in f[4].split(','):
            add('real name (GECOS)', part)
            for w in part.split():
                add('real-name word (GECOS)', w)
add('local account name', os.environ.get('SUDO_USER'))
add('machine-id', open('/etc/machine-id').read())
add('boot id', open('/proc/sys/kernel/random/boot_id').read())
for p in glob.glob('/sys/class/dmi/id/*serial*') + glob.glob('/sys/class/dmi/id/*uuid*') + glob.glob('/sys/class/dmi/id/*asset_tag*'):
    try: add('firmware (DMI) ' + os.path.basename(p), open(p).read())
    except OSError: pass
for p in ('product_name', 'board_name', 'sys_vendor', 'board_vendor', 'product_version', 'board_version'):
    try: add('firmware (DMI) ' + p + ' (model name)', open('/sys/class/dmi/id/' + p).read())
    except OSError: pass
for p in glob.glob('/sys/class/net/*/address'):
    v = open(p).read().strip()
    if v != '00:00:00:00:00:00':
        add('MAC address', v); add('MAC address without colons', v.replace(':', '')); add('MAC address with dashes', v.replace(':', '-'))
for d in ('by-id', 'by-uuid', 'by-partuuid', 'by-label', 'by-partlabel', 'by-path', 'by-diskseq'):
    for p in glob.glob('/dev/disk/' + d + '/*'):
        n = os.path.basename(p).replace('\\x2d', '-').replace('\\x20', ' ')
        add('disk id (' + d + ')', n)
        if d == 'by-id':
            m = re.match(r'^(?:nvme-eui|nvme|ata|scsi|usb|wwn)[-.](.*?)(?:-part\d+)?$', n)
            if m: add('disk id without its prefix (model and serial)', m.group(1))
            s = re.sub(r'-part\d+$', '', n).rsplit('_', 1)
            if len(s) == 2: add('disk serial (from its id)', s[1])
for m in re.finditer(r'permaddr ([0-9a-f:]{17})', subprocess.run(['ip', '-d', 'link'], capture_output=True, text=True).stdout):
    v = m.group(1); add('permanent MAC address', v); add('permanent MAC address without colons', v.replace(':', ''))
    add('permanent MAC address with dashes', v.replace(':', '-'))
bt = subprocess.run(['bluetoothctl', 'list'], capture_output=True, text=True).stdout + subprocess.run(
    ['bluetoothctl', 'devices'], capture_output=True, text=True).stdout
for m in re.finditer(r'(?:Controller|Device) ([0-9A-F:]{17}) (.*)', bt):
    add('Bluetooth address', m.group(1)); add('Bluetooth address without colons', m.group(1).replace(':', ''))
    add('Bluetooth device or adapter name', m.group(2).replace(' [default]', ''))
for p in glob.glob('/var/lib/bluetooth/*') + glob.glob('/var/lib/bluetooth/*/*'):
    if re.fullmatch(r'[0-9A-F:]{17}', os.path.basename(p)): add('Bluetooth address', os.path.basename(p))
for p in glob.glob('/sys/class/drm/card*/device/unique_id'):
    try: add('graphics card unique id', open(p).read())
    except OSError: pass
for p in glob.glob('/sys/bus/usb/devices/*/serial') + glob.glob('/sys/class/input/*/uniq') + glob.glob('/sys/class/input/*/device/uniq'):
    try: add('USB or input device serial or id', open(p).read())
    except OSError: pass
add('time zone', subprocess.run(['timedatectl', 'show', '-p', 'Timezone', '--value'], capture_output=True, text=True).stdout)
try:
    for d in json.loads(subprocess.run(['rpm-ostree', 'status', '--json'], capture_output=True, text=True).stdout)['deployments']:
        for k in ('requested-packages', 'requested-local-packages', 'packages'):
            for n in d.get(k) or []: add('layered package name', n)
except (ValueError, KeyError): pass
for ln in subprocess.run(['flatpak', 'list', '--app', '--columns=application'], capture_output=True, text=True).stdout.splitlines():
    add('installed flatpak id', ln)
lsb = json.loads(subprocess.run(['lsblk', '-J', '-o', 'NAME,SERIAL,WWN,UUID,PARTUUID,LABEL,PARTLABEL,MODEL,PTUUID'],
                                capture_output=True, text=True).stdout)
def walk(n):
    for k in ('serial', 'wwn', 'uuid', 'partuuid', 'label', 'partlabel', 'model', 'ptuuid'):
        if n.get(k): add('disk ' + k + ' (lsblk)', n[k])
    for c in n.get('children', []): walk(c)
for n in lsb['blockdevices']: walk(n)
for p in glob.glob('/sys/class/nvme/*/serial') + glob.glob('/sys/class/nvme/*/model'):
    add('NVMe ' + os.path.basename(p), open(p).read())
for ln in subprocess.run(['nmcli', '-t', '-f', 'NAME', 'connection', 'show'], capture_output=True, text=True).stdout.splitlines():
    add('network connection name (Wi-Fi name and others)', ln)
for m in re.finditer(r'inet6? ([0-9a-f.:]+)/', subprocess.run(['ip', '-o', 'addr'], capture_output=True, text=True).stdout):
    if not m.group(1).startswith(('127.', '::1', 'fe80')): add('IP address', m.group(1))
for p in glob.glob('/sys/class/drm/*/edid'):
    b = open(p, 'rb').read()
    if len(b) >= 128:
        sn = int.from_bytes(b[12:16], 'little')
        if sn: add('monitor serial number (EDID)', str(sn))
        for i in range(54, 126, 18):
            if b[i:i + 3] == b'\0\0\0' and b[i + 3] in (0xff, 0xfc):
                add('monitor ' + ('serial text' if b[i + 3] == 0xff else 'name') + ' (EDID)', b[i + 5:i + 18].split(b'\n')[0].decode('latin1'))
try:
    for ln in open('/sys/class/tpm/tpm0/device/description' if os.path.exists('/sys/class/tpm/tpm0/device/description') else '/dev/null'):
        pass
except OSError: pass
GENERIC = re.compile(r'^(ext4|vfat|btrfs|xfs|swap|ntfs|EFI|EFI System Partition|boot|root|home|fedora|bazzite|tgos|system|'
                     r'Basic data partition|Microsoft reserved partition|Linux filesystem|[0-9]{1,3})$', re.I)
PATTERN = re.compile(r'/home/|/var/home|@[a-z0-9.-]+\.(com|org|net)|([0-9a-f]{2}[:-]){5}[0-9a-f]{2}|(?<![A-Za-z0-9])(ata|wwn|nvme|scsi|usb)(-|\\x2d)'
                     r'|BEGIN CERTIFICATE|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\b(?:\d{1,3}\.){3}\d{1,3}\b'
                     r'|[A-Za-z0-9+/]{64,}={0,2}', re.I)
def generic(v, kind):
    return kind in ('disk id (by-label)', 'disk id (by-partlabel)', 'disk label (lsblk)', 'disk partlabel (lsblk)', 'disk model (lsblk)',
                    'Bluetooth device or adapter name') and bool(GENERIC.match(v))
skipped = sorted({k for v, k in tok.items() if generic(v, k)})
print('values collected:', len(tok), '; kinds:', '; '.join(sorted(set(tok.values()))))
print('values not searched because they are generic words (by kind):', '; '.join(skipped) or 'none')
hits = 0
for f in sorted(root.rglob('*')):
    if not f.is_file(): continue
    for i, ln in enumerate(f.read_text(errors='replace').splitlines(), 1):
        for v, kind in tok.items():
            if generic(v, kind): continue
            if re.search(r'(?<![A-Za-z0-9])' + re.escape(v) + r'(?![A-Za-z0-9])', ln, re.I):
                print(f'VALUE   {f.relative_to(root)}:{i}: {kind}'); hits += 1
        for m in PATTERN.finditer(ln):
            s = m.group(0)
            kind = ('64-hex checksum' if re.fullmatch(r'[0-9a-f]{64,}', s) else 'path or text holding a 64-hex checksum' if re.search(r'[0-9a-f]{64}', s) else 'pattern ' + ('UUID' if s.count('-') == 4 else 'other'))
            print(f'PATTERN {f.relative_to(root)}:{i}: {kind}'); hits += 1
print('hits', hits)
