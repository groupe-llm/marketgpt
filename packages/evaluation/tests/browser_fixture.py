"""Start the local browser-test server with an isolated, temporary synthetic study."""

import sys
import tempfile
from pathlib import Path
from threading import Thread

import pytest
import uvicorn
from fastapi.staticfiles import StaticFiles
from marketgpt_api.main import app
from marketgpt_eval import experiments
from test_experiment_workspace import install_fixture

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root, pytest.MonkeyPatch.context() as patches:
        install_fixture(root, patches)
        patches.setattr(
            experiments,
            "launch",
            lambda key, accept_drift=False: Thread(
                target=experiments.work, args=(key, accept_drift), daemon=True
            ).start(),
        )
        app.mount("/", StaticFiles(directory=Path("apps/web/dist"), html=True))
        uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
