"""Write the API's OpenAPI schema to web/openapi.json, the source the web client's types are generated from (ADR 020).

    python scripts/export_openapi.py           # regenerate after changing a request or response model
    python scripts/export_openapi.py --check   # CI: fail if the committed schema is stale
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "web" / "openapi.json"


def render() -> str:
    from app.main import app
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    spec = render()
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text() != spec:
            print("web/openapi.json is stale: run `python scripts/export_openapi.py`, then commit it",
                  file=sys.stderr)
            return 1
        print("web/openapi.json is up to date")
        return 0
    OUT.write_text(spec)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
