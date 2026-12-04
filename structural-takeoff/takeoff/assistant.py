"""مساعد ذكي بيشتغل على نفس الجهاز (Ollama على localhost). ملفات المشروع ما بتطلعش برا الجهاز.

الأرقام كلها من البرنامج نفسه؛ المساعد بيشرح ويجاوب من ملخص النتيجة بس، وما بيحسبش كميات.

    python -m takeoff.assistant project.json "ليه وزن حديد البلاطة كبير؟" [--model qwen2.5:7b]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from urllib.parse import urlparse

from .project import TakeoffResult, run

DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:7b"          # لاب توب 16 جيجا رام؛ على 8 جيجا استخدم qwen2.5:3b
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
TIMEOUT = 600                         # ثانية: الموديل على المعالج بطيء

SYSTEM = """أنت مساعد مهندس إنشائي في مكتب هندسي مصري. جاوب بالعربي المصري وباختصار.
- الأرقام في "بيانات المشروع" محسوبة من البرنامج وهي المرجع الوحيد. ما تحسبش كميات جديدة وما تخمنش أرقام.
- لو الإجابة مش موجودة في البيانات قول كده صراحةً.
- لما تذكر شرط من الكود اكتب البند زي ما هو في البيانات، ولو جنبه "تحقق من الأصل" نبّه إنه محتاج مراجعة.
- القرار النهائي للمهندس المسؤول."""


def _check_local(host: str) -> None:
    h = urlparse(host).hostname
    if h not in LOCAL_HOSTS:
        raise ValueError(f"المساعد بيكلم موديل على نفس الجهاز بس (localhost)، مش {h!r}")


def project_context(res: TakeoffResult) -> str:
    """ملخص نصي للنتيجة: الكود، جدول الكميات، الحديد لكل قطر وعنصر، والمراجع المستخدمة."""
    p = res.project
    out = [f"المشروع: {p.get('name', '')}", f"الكود: {res.rules.name}، fc = {res.rules.concrete_strength:g}، "
           f"fy = {res.rules.fy:g} N/mm²", "", "جدول الكميات (صافي، هالك %):"]
    out += [f"- {b.item}: {b.net:.3f} {b.unit} (هالك {b.waste_pct:g}%)" for b in res.boq()]
    out += ["", "الحديد لكل قطر:"]
    out += [f"- T{d:g}: {v['length']:.1f} م، {v['weight']:.1f} كجم" for d, v in res.steel_by_dia().items()]
    out += ["", "العناصر:"]
    for e in res.elements:
        q = "، ".join(f"{x.description} {x.value:.2f} {x.unit}" for x in e.quantities)
        out.append(f"- {e.name} ({e.kind} × {e.count}): {q}؛ حديد {sum(b.weight for b in e.bars):.1f} كجم")
    out += ["", "مراجع الكود المستخدمة:"] + [f"- {r}" for r in res.rules.used.values()]
    return "\n".join(out)


def ask(question: str, context: str, model: str = DEFAULT_MODEL, host: str = DEFAULT_HOST) -> str:
    _check_local(host)
    body = {"model": model, "stream": False, "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"بيانات المشروع:\n{context}\n\nالسؤال: {question}"}]}
    req = urllib.request.Request(host.rstrip("/") + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    # من غير بروكسي: الطلب للجهاز نفسه بس
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            return json.load(r)["message"]["content"].strip()
    except OSError as e:
        raise RuntimeError(f"Ollama مش شغال على {host} ({e}). شغّله وحمّل الموديل: ollama pull {model}") from e


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="takeoff.assistant")
    ap.add_argument("project", help="ملف مشروع JSON")
    ap.add_argument("question")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--host", default=DEFAULT_HOST)
    a = ap.parse_args(argv)
    with open(a.project, encoding="utf-8") as f:
        ctx = project_context(run(json.load(f)))
    try:
        print(ask(a.question, ctx, a.model, a.host))
    except (ValueError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
