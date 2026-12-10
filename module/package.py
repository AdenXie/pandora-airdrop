#!/usr/bin/env python3
"""Build the pandora AirDrop KernelSU module zip.

usage: python package.py --inputs DIR [--firmware PATH] [--out DIR] [--strict]

DIR holds the built binaries under these names:
  qca_cld3_peach_v2.ko  wonder.ko  pandora_wonder_bridge.ko  pandora_mhi_fw.ko
  owly-xosd  wonder-init  xos-bridge.zip  Pandora-XOS-Compat.apk  fw-fetcher.zip
Without --firmware the zip carries no Samsung firmware (the form that may be redistributed); the installer then
fetches it on-device from Samsung FUS (or uses a copy cached on the phone). Each input is compared with the
SHA-256 of the verified build; a mismatch is a warning, or an error with --strict.
"""
import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXED_TIME = (2026, 11, 19, 0, 0, 0)
FW_REL = 'firmware/s26u-amss20.bin'
FW_SHA = '71fc5c2eb2df048b6c4b494564cfbef730db879a3d8b4426c31ad23b5d448860'

# payload path -> SHA-256 of the build tested on the phone
BINARIES = {
    'qca_cld3_peach_v2.ko': 'f3c3546426dfcae878b17f23424820d8401ebde8fcc920eb91b9da08d3f2abbb',
    'wonder.ko': '6d67be07d74c84344bba7eda2a84e267bc2f24e1fced8265aadec82fad840abe',
    'pandora_wonder_bridge.ko': '46e4ad7a425b0b7530431407b23a94fa4988a292db043ca50ccc6ea65dc39ceb',
    'pandora_mhi_fw.ko': 'e858a831e08bb7d849900da92923633b8b97a21de7d918824becd9e97319541b',
    'owly-xosd': '773417c5bbc81cefb0af9d36ac5eff09cacaff6f912a2106dd6d0ed6133b2e36',
    'wonder-init': '7e8516d73559a8dc25e20705289d8586446b3d0063b48e8c783b83e28bbe213a',
    'xos-bridge.zip': '71fc3c33ceafb91219666444fc6bb3e60a8a8849844a1121a659f33bc0eebb33',
}
APK = ('Pandora-XOS-Compat.apk', 'e3c35134a9c54bde45bff12e816e1a82eceac777cc3150d39409ca1ddaad9d95')
FW_FETCHER = ('fw-fetcher.zip', '7bcacccb80f5bebd525419eea3b100c51cad144729d12ae4fa1eb20ac3878a9b')
FW_RECIPE = HERE.parent / 'firmware' / 'recipe' / 'S948BXXS6BZK1.json'
# shell scripts that radio.sh's installation.sha256 covers, taken from the runtime source dir
RUNTIME_SCRIPTS = ['radio.sh', 'bridge-supervisor.sh']
MODULE_SCRIPTS = ['customize.sh', 'service.sh', 'action.sh', 'uninstall.sh', 'common.sh']
MODULE_TEXT = ['module.prop', 'README.txt', 'META-INF/com/google/android/updater-script']
UPDATE_BINARY = 'META-INF/com/google/android/update-binary'
EXEC = {'radio.sh', 'bridge-supervisor.sh', 'owly-xosd', 'wonder-init'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lf(data):
    return data.replace(b'\r\n', b'\n')


def add(zf, name, data, mode):
    info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
    info.external_attr = (0o100000 | mode) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    zf.writestr(info, data)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--inputs', required=True, type=Path)
    ap.add_argument('--runtime', type=Path, default=HERE.parent / 'runtime', help='dir with radio.sh, bridge-supervisor.sh')
    ap.add_argument('--firmware', type=Path, help='Samsung S26U amss20.bin to bundle (private builds only)')
    ap.add_argument('--out', type=Path, default=HERE.parent / 'dist')
    ap.add_argument('--strict', action='store_true', help='fail when an input differs from the tested build')
    ap.add_argument('--sync-update-json', action='store_true', help='rewrite repo update.json to match module.prop')
    a = ap.parse_args()

    def check(name, data, want):
        got = sha(data)
        if got != want:
            msg = f'{name}: sha256 {got} differs from the tested build {want}'
            if a.strict:
                sys.exit(msg)
            print('warning:', msg)

    payload = {}
    for s in RUNTIME_SCRIPTS:
        payload[s] = lf((a.runtime / s).read_bytes())
    if b'R=/data/local/tmp/xos/owly' not in payload['radio.sh']:
        sys.exit('radio.sh: runtime path is not /data/local/tmp/xos/owly')
    for name, want in BINARIES.items():
        data = (a.inputs / name).read_bytes()
        check(name, data, want)
        payload[name] = data
    apk = (a.inputs / APK[0]).read_bytes()
    check(APK[0], apk, APK[1])
    fetcher = (a.inputs / FW_FETCHER[0]).read_bytes()
    check(FW_FETCHER[0], fetcher, FW_FETCHER[1])
    recipe = lf(FW_RECIPE.read_bytes())
    fw = None
    if a.firmware:
        fw = a.firmware.read_bytes()
        if sha(fw) != FW_SHA:
            sys.exit(f'{a.firmware}: not the expected S948BXXS6BZK1 amss20.bin ({FW_SHA})')

    # radio.sh checks every listed file, the firmware included, so its line is always present.
    manifest = ''.join(f'{sha(d)}  {k}\n' for k, d in payload.items()) + f'{FW_SHA}  {FW_REL}\n'
    prop = (HERE / 'module.prop').read_text(encoding='utf-8')
    version = re.search(r'^version=(\S+)', prop, re.M).group(1)
    version_code = int(re.search(r'^versionCode=(\d+)', prop, re.M).group(1))
    update_json_path = HERE.parent / 'update.json'
    expected_update = {
        'version': version,
        'versionCode': version_code,
        'zipUrl': f'https://github.com/AdenXie/pandora-airdrop/releases/download/{version}/pandora-airdrop-{version}.zip',
        'changelog': 'https://raw.githubusercontent.com/AdenXie/pandora-airdrop/main/CHANGELOG.md',
    }
    if a.sync_update_json:
        update_json_path.write_text(json.dumps(expected_update, indent=2) + '\n', encoding='utf-8', newline='\n')
    elif update_json_path.exists():
        cur_update = json.loads(update_json_path.read_text(encoding='utf-8'))
        if cur_update != expected_update:
            msg = f'update.json ({cur_update.get("version")}/{cur_update.get("versionCode")}) differs from module.prop ({version}/{version_code}); run with --sync-update-json'
            if a.strict:
                sys.exit(msg)
            print('warning:', msg)
    a.out.mkdir(parents=True, exist_ok=True)
    zpath = a.out / f'pandora-airdrop-{version}{"-with-firmware" if fw else ""}.zip'
    with zipfile.ZipFile(zpath, 'w') as zf:
        add(zf, UPDATE_BINARY, lf((HERE / UPDATE_BINARY).read_bytes()), 0o755)
        for t in MODULE_TEXT:
            add(zf, t, lf((HERE / t).read_bytes()), 0o644)
        for s in MODULE_SCRIPTS:
            add(zf, s, lf((HERE / s).read_bytes()), 0o755)
        for k, data in payload.items():
            add(zf, f'payload/{k}', data, 0o755 if k in EXEC else 0o644)
        if fw:
            add(zf, f'payload/{FW_REL}', fw, 0o644)
        add(zf, 'payload/installation.sha256', manifest.encode(), 0o644)
        add(zf, f'apks/{APK[0]}', apk, 0o644)
        add(zf, 'apks/APKS.sha256', f'{sha(apk)}  {APK[0]}\n'.encode(), 0o644)
        add(zf, f'tools/{FW_FETCHER[0]}', fetcher, 0o644)
        add(zf, f'tools/{FW_RECIPE.name}', recipe, 0o644)
    print(zpath)
    print(manifest, end='')
    print('zip sha256', sha(zpath.read_bytes()), zpath.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()
