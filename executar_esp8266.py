#!/usr/bin/env python3
"""Compile and upload the firmware for the ESP8266 board."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "ESP8266"


def find_platformio():
    if sys.platform == "win32":
        local_platformio = ROOT / ".venv" / "Scripts" / "pio.exe"
    else:
        local_platformio = ROOT / ".venv" / "bin" / "pio"

    if local_platformio.is_file():
        return str(local_platformio)
    return shutil.which("pio")


def main():
    parser = argparse.ArgumentParser(
        description="Compila e grava o firmware na placa ESP8266."
    )
    parser.add_argument(
        "--port",
        help="porta serial da placa, por exemplo COM5 (por padrao, autodetectada)",
    )
    args = parser.parse_args()

    if not (PROJECT / "platformio.ini").is_file():
        print(f"Projeto PlatformIO nao encontrado: {PROJECT}", file=sys.stderr)
        return 1

    platformio = find_platformio()
    if not platformio:
        print(
            "PlatformIO nao encontrado. Instale-o no ambiente virtual com "
            '".venv\\Scripts\\python.exe -m pip install platformio".',
            file=sys.stderr,
        )
        return 1

    command = [
        platformio,
        "run",
        "--project-dir",
        str(PROJECT),
        "--target",
        "upload",
    ]
    if args.port:
        command.extend(["--upload-port", args.port])

    print("Compilando e gravando o firmware ESP8266...")
    if args.port:
        print(f"Porta serial: {args.port}")
    else:
        print("A porta serial sera detectada automaticamente.")

    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode != 0:
        print(
            "Falha na compilacao ou na gravacao. Verifique a placa, a porta "
            "serial e as mensagens acima.",
            file=sys.stderr,
        )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
