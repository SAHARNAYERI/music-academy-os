"""Compile the self-contained per-user installer using official NSIS 3.11."""

import argparse
import subprocess
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--compiler", type=Path, required=True)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--test-build", action="store_true")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
subprocess.run(
    [
        str(args.compiler.resolve()),
        "/DSOURCE=" + str(args.source.resolve()),
        "/DOUTPUT=" + str(args.output.resolve()),
        "/DICON=" + str(root / "src/academy_os/assets/app.ico"),
        *(
            ["/DREGKEY=MusicAcademyOS-ReleaseTest", "/DMENUDIR=Music Academy OS ReleaseTest"]
            if args.test_build
            else []
        ),
        str(root / "tools/installer.nsi"),
    ],
    check=True,
)
