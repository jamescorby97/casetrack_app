import io
import json

from app.scripts.export_openapi import main


def test_exports_the_schema_with_api_paths() -> None:
    out = io.StringIO()

    main(out)

    schema = json.loads(out.getvalue())
    assert schema["info"]["title"] == "Casetrack API"
    assert "/api/cases/needs-action" in schema["paths"]
