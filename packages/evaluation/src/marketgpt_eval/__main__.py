"""Usage : uv run python -m marketgpt_eval {plan|run|batch|resume|inspect|export|...}

Alias of `python -m marketgpt_eval.experiments`, the frozen cohort runner.
"""

from .experiments import cli

if __name__ == "__main__":
    cli()
