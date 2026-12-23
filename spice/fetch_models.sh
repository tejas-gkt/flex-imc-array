#!/bin/sh
# Fetch the open-source SKY130 device models (Apache-2.0, SkyWater PDK Authors)
# from the PyPI "sky130" wheel. They are not redistributed in this repository.
set -e
cd "$(dirname "$0")"
mkdir -p models && cd models
python3 -m pip download --no-deps "sky130==1.0.0" -d .
python3 -m zipfile -e sky130-1.0.0-*.whl .
rm -f sky130-1.0.0-*.whl
echo "models in $(pwd)/sky130/src/sky130_fd_pr"
