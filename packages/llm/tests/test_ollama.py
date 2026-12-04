"""OllamaClient sans vrai Ollama : transport simulé, puis faux serveur HTTP local."""

import json
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from marketgpt_llm import FakeLLM, LLMUnavailableError, OllamaClient, get_client
from marketgpt_llm.clients import normalize_host

MESSAGES = [{"role": "user", "content": "SPY ?"}]


class Recorder:
    """Transport simulé : enregistre la requête, renvoie une réponse fixe."""

    def __init__(self, response):
        self.response = response
        self.calls = []

    def __call__(self, url, payload, timeout):
        self.calls.append((url, payload, timeout))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def chat_response(content):
    return {"message": {"role": "assistant", "content": content}, "done": True}


def test_payload_is_reproducible_and_bounded():
    transport = Recorder(chat_response('{"action": "hold"}'))
    client = OllamaClient(host="127.0.0.1:11434", num_ctx=8192, transport=transport)
    assert client.complete(MESSAGES) == '{"action": "hold"}'
    url, payload, timeout = transport.calls[0]
    assert url == "http://127.0.0.1:11434/api/chat" and timeout == 120.0
    assert payload["model"] == "qwen3:8b" and payload["messages"] == MESSAGES
    assert payload["stream"] is False and payload["think"] is False
    assert payload["format"] == "json"
    assert payload["options"] == {"temperature": 0.0, "num_ctx": 8192}


def test_complete_json_sends_the_schema_and_strips_reasoning():
    schema = {"type": "object", "properties": {"x": {"type": "integer"}}}
    transport = Recorder(chat_response('<think>calcul</think>\n{"x": 1}'))
    client = OllamaClient(transport=transport)
    assert client.complete_json(MESSAGES, schema) == '{"x": 1}'
    assert transport.calls[0][1]["format"] == schema


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (urllib.error.URLError("Connection refused"), "ollama serve"),
        (TimeoutError("timed out"), "injoignable"),
        ({"error": "out of memory"}, "out of memory"),
        ({"done": True}, "inattendue"),
    ],
)
def test_failures_are_explained(response, message):
    client = OllamaClient(transport=Recorder(response))
    with pytest.raises(LLMUnavailableError, match=message):
        client.complete(MESSAGES)


def test_get_client_follows_env(monkeypatch):
    monkeypatch.delenv("MARKETGPT_LLM", raising=False)
    assert isinstance(get_client(), FakeLLM)
    monkeypatch.setenv("MARKETGPT_LLM", "Ollama")
    monkeypatch.setenv("OLLAMA_HOST", "0.0.0.0:11500/")
    monkeypatch.setenv("MARKETGPT_LLM_MODEL", "qwen3:4b")
    monkeypatch.setenv("MARKETGPT_NUM_CTX", "4096")
    client = get_client()
    assert isinstance(client, OllamaClient)
    assert (client.host, client.model, client.num_ctx) == ("http://0.0.0.0:11500", "qwen3:4b", 4096)
    monkeypatch.setenv("MARKETGPT_LLM", "gpt")
    with pytest.raises(NotImplementedError, match="ollama"):
        get_client()


def test_normalize_host():
    assert normalize_host("https://gpu.example/") == "https://gpu.example"
    assert normalize_host("localhost:11434") == "http://localhost:11434"


class FakeOllama(BaseHTTPRequestHandler):
    """Imite /api/chat : renvoie la dernière question en écho, 404 pour un modèle inconnu."""

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if payload["model"] != "qwen3:8b":
            body, status = {"error": f"model '{payload['model']}' not found"}, 404
        else:
            echo = json.dumps({"echo": payload["messages"][-1]["content"]})
            body, status = chat_response(echo), 200
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    httpd = HTTPServer(("127.0.0.1", 0), FakeOllama)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_real_http_round_trip(server):
    assert json.loads(OllamaClient(host=server).complete(MESSAGES)) == {"echo": "SPY ?"}


def test_missing_model_says_how_to_install_it(server):
    with pytest.raises(LLMUnavailableError, match="ollama pull mistral"):
        OllamaClient(host=server, model="mistral").complete(MESSAGES)


def test_closed_port_is_reported():
    with pytest.raises(LLMUnavailableError, match="injoignable"):
        OllamaClient(host="127.0.0.1:9", timeout=2).complete(MESSAGES)
