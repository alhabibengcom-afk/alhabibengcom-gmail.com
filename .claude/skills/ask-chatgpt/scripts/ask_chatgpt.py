#!/usr/bin/env python3
"""Send a prompt (plus optional files) to ChatGPT via the OpenAI Responses API.

Stdlib only. Needs OPENAI_API_KEY in the environment.

Examples:
  ask_chatgpt.py "راجع التصميم ده"
  ask_chatgpt.py -f beam.md -f loads.csv "Check this beam design"
  echo "long text" | ask_chatgpt.py -
  ask_chatgpt.py --continue "وضّح النقطة التانية"   # follow-up in same thread
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/") + "/responses"
DEFAULT_MODEL = os.environ.get("OPENAI_MODEL", "gpt-5")
STATE_FILE = Path(os.environ.get("ASK_CHATGPT_STATE", Path.home() / ".cache" / "ask-chatgpt" / "last_response_id"))
MAX_FILE_CHARS = 200_000

SYSTEM = (
    "You are being consulted by another AI assistant (Claude) as a second opinion. "
    "Answer directly and concretely. Point out errors, disagreements and missing "
    "considerations explicitly. Reply in the same language as the question. "
    "Use metric (SI) units."
)


def build_input(prompt: str, files: list[str]) -> str:
    parts = []
    for f in files:
        p = Path(f)
        text = p.read_text(encoding="utf-8", errors="replace")
        if len(text) > MAX_FILE_CHARS:
            text = text[:MAX_FILE_CHARS] + "\n...[truncated]"
        parts.append(f"=== FILE: {p.name} ===\n{text}\n=== END FILE ===")
    parts.append(prompt)
    return "\n\n".join(parts)


def extract_text(data: dict) -> str:
    out = []
    for item in data.get("output", []):
        if item.get("type") == "message":
            for c in item.get("content", []):
                if c.get("type") == "output_text":
                    out.append(c.get("text", ""))
    return "\n".join(out).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", help="question text, or '-' to read from stdin")
    ap.add_argument("-f", "--file", action="append", default=[], help="attach a text file (repeatable)")
    ap.add_argument("-m", "--model", default=DEFAULT_MODEL, help=f"model id (default {DEFAULT_MODEL})")
    ap.add_argument("-s", "--system", default=SYSTEM, help="override system instructions")
    ap.add_argument("-e", "--effort", choices=["minimal", "low", "medium", "high"], help="reasoning effort (reasoning models only)")
    ap.add_argument("-c", "--continue", dest="cont", action="store_true", help="continue the previous conversation")
    ap.add_argument("--json", action="store_true", help="print raw JSON response")
    ap.add_argument("--timeout", type=int, default=600)
    args = ap.parse_args()

    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        print("ERROR: OPENAI_API_KEY is not set.", file=sys.stderr)
        return 2

    prompt = sys.stdin.read() if args.prompt == "-" else args.prompt
    body = {"model": args.model, "instructions": args.system, "input": build_input(prompt, args.file)}
    if args.effort:
        body["reasoning"] = {"effort": args.effort}
    if args.cont and STATE_FILE.exists():
        body["previous_response_id"] = STATE_FILE.read_text().strip()

    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        print(f"ERROR {e.code}: {e.read().decode(errors='replace')}", file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print(f"ERROR: network failure: {e.reason}", file=sys.stderr)
        return 1

    if data.get("id"):
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(data["id"])

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(extract_text(data) or "(empty response)")
        u = data.get("usage") or {}
        print(f"\n[model={data.get('model')} in={u.get('input_tokens')} out={u.get('output_tokens')}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
