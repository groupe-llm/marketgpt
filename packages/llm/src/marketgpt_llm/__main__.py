"""Usage : uv run python -m marketgpt_llm "SPY au 2025-03-14, j'achète ou je vends ?" """

import sys

from .pipeline import answer

if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "SPY au 2025-03-14, j'achète ou je vends ?"
    print(answer(question).model_dump_json(indent=2))
