"""Run the Garden Monitor analysis on a photo from your computer.

Uses the exact prompt and parsing the Home Assistant integration uses, so you
can check results (and cost) before the hardware arrives.

    pip install aiohttp pillow
    export ANTHROPIC_API_KEY=sk-ant-...        # PowerShell: $env:ANTHROPIC_API_KEY="sk-ant-..."
    python tools/try_analysis.py photo.jpg --reading "Tent humidity=78 %" --reading "Tent temperature=79 °F"
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import sys
from pathlib import Path

# Load analysis.py directly so Home Assistant doesn't need to be installed.
_PATH = Path(__file__).resolve().parents[1] / "custom_components" / "garden_monitor" / "analysis.py"
_spec = importlib.util.spec_from_file_location("garden_analysis", _PATH)
analysis = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analysis)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("photo", type=Path)
    parser.add_argument("--model", default="claude-sonnet-5-5")
    parser.add_argument(
        "--reading", action="append", default=[], metavar="NAME=VALUE",
        help="A sensor reading to include, can be repeated",
    )
    parser.add_argument("--raw", action="store_true", help="Also print Claude's raw reply")
    args = parser.parse_args()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Set ANTHROPIC_API_KEY first.", file=sys.stderr)
        return 2

    import aiohttp

    readings = dict(r.split("=", 1) for r in args.reading if "=" in r)
    image = analysis.prepare_image(args.photo.read_bytes())
    payload = analysis.build_request(args.model, image, analysis.build_user_text(readings))

    async with aiohttp.ClientSession() as session:
        try:
            reply = await analysis.call_claude(session, api_key, payload)
            report = analysis.parse_report(reply)
        except analysis.AnalysisError as err:
            print(f"Analysis failed: {err}", file=sys.stderr)
            return 1

    if args.raw:
        print(reply, "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
