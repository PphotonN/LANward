#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -m venv .build-venv
. .build-venv/bin/activate
python -m pip install -r requirements-build.txt
python tests.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name LANward --collect-submodules keyring.backends --collect-submodules paramiko --collect-all tkinterdnd2 localftp.py
printf '\nBuilt: dist/LANward\n'
