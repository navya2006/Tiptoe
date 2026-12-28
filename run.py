"""Run the whole pipeline on a data folder."""
import argparse
import json
import sys
from pathlib import Path

from clinic import ingest, normalize, privacy, query, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path, help="folder with the four CSVs")
    parser.add_argument("--out", default=Path("output"), type=Path, help="output folder")
    parser.add_argument("--key", default=privacy.DEFAULT_KEY, type=Path,
                        help="secret for made-up IDs; created if missing")
    parser.add_argument("--no-date-shift", action="store_true",
                        help="only to check that shifting does not change the answer")
    parser.add_argument("--debug", action="store_true",
                        help="show full tracebacks (they may quote raw rows)")
    args = parser.parse_args(argv)

    try:
        con = ingest.load_raw(args.data)
        normalize.normalize(con)
        privacy.publish(con, args.out, privacy.load_key(args.key), shift=not args.no_date_shift)
    except (ingest.IngestError, privacy.LeakError) as error:
        print(f"stopped: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # a library message could quote a raw row
        if args.debug:
            raise
        print(f"stopped: unexpected {type(error).__name__} (--debug shows details)",
              file=sys.stderr)
        return 1

    summary = json.loads((args.out / "summary.json").read_text(encoding="utf-8"))
    for name, totals in summary["files"].items():
        print(f"{name:<13}" + "".join(f"  {k} {v:>9,}" for k, v in totals.items()))
    print("\nrules applied:")
    for rule in summary["rules"]:
        print(f"  {rule['file']:<13} {rule['action']:<8} {rule['rows']:>7,}  {rule['rule']}")
    print("\n" + report.sensitivity(con, args.out))

    try:
        print(f"RESEARCH ANSWER: {query.research_question(args.out)} patients")
    except query.Refused as refusal:
        print(f"RESEARCH ANSWER: {refusal}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
