"""Two packaged desktop processes, two isolated profiles, one in-memory loopback service."""

import os
import shutil
import subprocess
import sys
from pathlib import Path


def check(program):
    folder = Path(__file__).resolve().parent
    if not program.is_file() or program.name != "BiDuanWindow.exe":
        raise ValueError("Provide the packaged desktop executable, not the installer")
    with subprocess.Popen(
        [shutil.which("node"), str(folder / "service" / "relay.mjs"), "--test-stdin"],
        env={
            **os.environ,
            "PORT": "0",
            "BIDUAN_DB": ":memory:",
            "BIDUAN_BEHIND_PROXY": "0",
        },
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as service:
        try:
            line = service.stdout.readline().strip()
            if not line.startswith("READY "):
                raise RuntimeError("The local relay did not start")
            port = int(line.split()[1])
            if not 1 <= port <= 65535:
                raise RuntimeError("No loopback port")
            subprocess.run(
                [
                    shutil.which("pwsh"),
                    "-NoProfile",
                    "-File",
                    str(folder / "verify_windows.ps1"),
                    "-Program",
                    str(program),
                    "-ServicePort",
                    str(port),
                ],
                check=True,
            )
        finally:
            service.stdin.close()
            service.wait(timeout=10)
        if service.returncode:
            raise RuntimeError("Failed to close test service")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
