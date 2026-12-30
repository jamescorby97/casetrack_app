"""Print the API's OpenAPI schema as JSON, for generating the web app's client.

    uv run python -m app.scripts.export_openapi > ../web/openapi.json

Needs no database or secrets: it only describes the endpoints.
"""

import json
import sys
from typing import TextIO

from app.main import app


def main(out: TextIO = sys.stdout) -> None:
    json.dump(app.openapi(), out, indent=2, sort_keys=True)
    out.write("\n")


if __name__ == "__main__":
    main()
