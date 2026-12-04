"""المساعد المحلي: بيكلم localhost بس، وبيبعت ملخص النتيجة كبيانات (سيرفر وهمي مكان Ollama)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from takeoff.assistant import ask, main, project_context
from takeoff.project import run

PROJECT = {"name": "تجربة", "code": "ECP", "concrete_strength": 30, "fy": 400,
           "elements": [{"type": "slab", "name": "S1", "lx": 5, "ly": 4, "thickness": 0.15,
                         "bottom": {"dia_x": 10, "s_x": 200, "dia_y": 10, "s_y": 200}}]}


@pytest.fixture
def fake_ollama():
    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            data = json.dumps({"models": [{"name": "qwen2.5:7b"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            seen["path"] = self.path
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            data = json.dumps({"message": {"role": "assistant", "content": " الإجابة "}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", seen
    srv.shutdown()


def test_context_has_program_numbers():
    ctx = project_context(run(PROJECT))
    assert "ECP 203-2020" in ctx and "S1" in ctx and "T10" in ctx and "مراجع الكود" in ctx


def test_ask_local(fake_ollama, tmp_path, capsys):
    host, seen = fake_ollama
    assert ask("كام طن حديد؟", "بيانات", "m", host) == "الإجابة"
    body = seen["body"]
    assert seen["path"] == "/api/chat" and body["model"] == "m" and body["stream"] is False
    assert "بيانات" in body["messages"][1]["content"] and "ما تخمنش" in body["messages"][0]["content"]
    p = tmp_path / "p.json"
    p.write_text(json.dumps(PROJECT, ensure_ascii=False), encoding="utf-8")
    assert main([str(p), "سؤال", "--host", host]) == 0 and "الإجابة" in capsys.readouterr().out


def test_refuses_remote_host_and_reports_missing_server():
    with pytest.raises(ValueError, match="سيرفر المكتب الداخلي"):
        ask("س", "ب", host="http://8.8.8.8:11434")
    with pytest.raises(ValueError, match="عنوان المساعد غلط"):
        ask("س", "ب", host="ftp://192.168.1.10")
    with pytest.raises(RuntimeError, match="ollama pull"):
        ask("س", "ب", host="http://127.0.0.1:9")


@pytest.mark.parametrize("host", ["http://192.168.1.10:11434", "http://10.0.0.5:11434", "http://172.16.3.4:11434",
                                  "http://localhost:11434", "http://[::1]:11434"])
def test_office_lan_hosts_allowed(host):
    from takeoff.assistant import _check_local
    _check_local(host)          # من غير استثناء


def test_check_server(fake_ollama, capsys):
    from takeoff.assistant import check_server
    host, _ = fake_ollama
    assert check_server(host, "qwen2.5:7b")[0]
    ok, msg = check_server(host, "qwen2.5:14b")
    assert not ok and "ollama pull qwen2.5:14b" in msg
    assert main(["--check", "--host", host, "--model", "qwen2.5:7b"]) == 0
    assert not check_server("http://127.0.0.1:9")[0]
