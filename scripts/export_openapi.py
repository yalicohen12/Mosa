"""Write the API contract for the web client (ADR 020): web/openapi.json and the zod validators + types generated from it,
plus the JSON Schema of the portable valuation file (docs/schemas/mosa.valuation-1.schema.json).

    python scripts/export_openapi.py           # regenerate after changing a request or response model
    python scripts/export_openapi.py --check   # CI: fail if either committed file is stale
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SPEC = ROOT / "web" / "openapi.json"
CLIENT = ROOT / "web" / "src" / "api" / "gen" / "schemas.ts"
FILE_SCHEMA = ROOT / "docs" / "schemas" / "mosa.valuation-1.schema.json"  # the portable valuation file format (#23)


def render() -> dict[Path, str]:
    from app.main import app
    from app.services.valuation_file import MosaValuationFile
    from scripts.api_codegen import generate
    spec = app.openapi()
    file_schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "mosa.valuation/1",
                   **MosaValuationFile.model_json_schema()}
    return {SPEC: json.dumps(spec, indent=2, sort_keys=True) + "\n", CLIENT: generate(spec),
            FILE_SCHEMA: json.dumps(file_schema, indent=2, sort_keys=True) + "\n"}


def main(argv: list[str]) -> int:
    files = render()
    if "--check" in argv:
        stale = [p.relative_to(ROOT).as_posix() for p, text in files.items() if not p.exists() or p.read_text() != text]
        if stale:
            print(f"stale: {', '.join(stale)}. Run `python scripts/export_openapi.py` and commit the result", file=sys.stderr)
            return 1
        print("API contract files are up to date")
        return 0
    for p, text in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        print(f"wrote {p.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
