"""Write the API's OpenAPI document (input of `npm run gen:api` in apps/web).

uv run python -m marketgpt_api.openapi apps/web/openapi.json
"""

import json
import sys
from pathlib import Path

from .main import app


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    document = json.dumps(app.openapi(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if args:
        Path(args[0]).write_text(document, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(document)


if __name__ == "__main__":
    main()
