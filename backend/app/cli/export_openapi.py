"""Usage: python -m app.cli.export_openapi [OUTPUT]   (default: ../frontend/lib/api/openapi.json)

Writes the API schema without starting the server. The frontend generates its TypeScript
types from this file, so a changed endpoint shows up as a type error instead of a runtime bug.
"""

import json
import sys
from pathlib import Path

from app.main import app

DEFAULT_OUTPUT = Path("../frontend/lib/api/openapi.json")


def main() -> None:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
