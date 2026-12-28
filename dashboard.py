"""Run the pipeline, then open the live dashboard.

    python dashboard.py --data coherent-clinical-data-csv
    python dashboard.py                 # reuse the last output/, no reload
"""
import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

import run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, help="folder with the four CSVs")
    parser.add_argument("--out", type=Path, default=Path("output"))
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    if args.data:
        if run.main(["--data", str(args.data), "--out", str(args.out)]) != 0:
            return 1
    elif not (args.out / "clean.duckdb").exists():
        print("no output yet: run again with --data FOLDER", file=sys.stderr)
        return 1

    os.environ["CLINIC_OUT"] = str(args.out)
    url = f"http://127.0.0.1:{args.port}"
    print(f"\nDashboard: {url}   (Ctrl+C stops it)")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run("clinic.api:app", host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
