#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 -m venv .build-venv
. .build-venv/bin/activate
python -m pip install -r scripts/requirements-build.txt
python src/tests.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name LANward --collect-submodules keyring.backends --collect-submodules paramiko --collect-all tkinterdnd2 src/localftp.py
printf '\nBuilt: dist/LANward\n'
