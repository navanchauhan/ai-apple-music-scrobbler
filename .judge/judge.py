#!/usr/bin/env python3
"""Judge a program against the Needle spec, from the outside.

    python3 judge.py --app PATH/TO/run [GROUP ...]

Exit codes: 0 every requested check passed, 1 at least one failed, 77 something could not run.
"""

import argparse
import json
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True

from harness import Failure, World, running_on_mac  # noqa: E402
from providers import make_certificates  # noqa: E402
import scenarios  # noqa: E402
import published  # noqa: E402,F401


def all_checks():
    checks = list(scenarios.CHECKS)
    import browser
    return checks + browser.CHECKS


def run(check, options):
    began = time.time()
    result = {"id": check["id"], "requirements": list(check["requirements"]), "status": "passed", "detail": ""}
    try:
        with World(options, check["id"]) as world:
            check["run"](world)
    except Failure as error:
        result.update(status="failed", detail=str(error))
    except Exception as error:
        where = traceback.extract_tb(error.__traceback__)[-1]
        result.update(status="failed", detail=f"{type(error).__name__}: {error} ({Path(where.filename).name}:{where.lineno})")
    result["seconds"] = round(time.time() - began, 1)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("groups", nargs="*", help="groups or single checks; all by default")
    parser.add_argument("--app", type=Path, default=Path("program/run"))
    parser.add_argument("--seed", help="fixture seed; a fresh secret one by default")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--json", type=Path, help="also write the results here")
    parser.add_argument("--no-sandbox", dest="sandbox", action="store_false", default=running_on_mac(),
                        help="macOS: do not confine the program to this machine")
    parser.add_argument("--keep", action="store_true", help="keep the folders of failed checks")
    parser.add_argument("--list", action="store_true")
    options = parser.parse_args()
    checks = [c for c in all_checks() if not options.groups or c["group"] in options.groups or c["id"] in options.groups]
    if options.list:
        for c in checks:
            print(c["id"], *c["requirements"])
        return 0
    if not checks:
        parser.error("no such check")
    options.app = options.app.resolve()
    if not options.app.is_file():
        print(f"cannot run: {options.app} does not exist")
        return 1
    if options.seed is None:
        import secrets
        options.seed = secrets.token_hex(8)
    print(f"seed {options.seed}", flush=True)
    with tempfile.TemporaryDirectory(prefix="needle-ca-") as folder:
        options.ca_pem, options.server_pem = make_certificates(Path(folder))
        checks.sort(key=lambda c: not c["slow"])
        with ThreadPoolExecutor(options.jobs) as pool:
            results = []
            for result in pool.map(lambda c: run(c, options), checks):
                results.append(result)
                line = f"{result['status']:7} {result['id']} ({result['seconds']}s)"
                print(line + (f"\n        {result['detail'][:700]}" if result["detail"] else ""), flush=True)
    failed = [r["id"] for r in results if r["status"] == "failed"]
    skipped = [r["id"] for r in results if r["status"] == "skipped"]
    print(f"{len(results) - len(failed) - len(skipped)} passed, {len(failed)} failed, {len(skipped)} skipped")
    if options.json:
        options.json.write_text(json.dumps({"seed": options.seed, "results": results}, indent=1) + "\n")
    return 1 if failed else 77 if skipped else 0


if __name__ == "__main__":
    raise SystemExit(main())
