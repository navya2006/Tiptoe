"""Show how the pipeline responds to bad input, on made-up data.

    python demo.py
"""
import sys

from clinic.badinputs import run_all


def main() -> int:
    cases = run_all()
    for number, case in enumerate(cases, 1):
        print(f"{number}. {case['title']}\n   in:  {case['input']}\n   out: {case['response']}")
    handled = sum(case["passed"] for case in cases)
    print(f"\n{handled} of {len(cases)} handled as intended")
    return 0 if handled == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
