"""مساعد ذكي على جهاز المهندس أو على سيرفر المكتب الداخلي (Ollama). ملفات المشروع ما بتطلعش برا شبكة المكتب.

عنوان السيرفر بيتحدد مرة واحدة في متغير البيئة TAKEOFF_AI_HOST (مثلاً http://192.168.1.10:11434)،
والموديل في TAKEOFF_AI_MODEL. البرنامج بيرفض أي عنوان على النت: لازم يكون الجهاز نفسه أو عنوان شبكة داخلية.

الأرقام كلها من البرنامج نفسه؛ المساعد بيشرح ويجاوب من ملخص النتيجة بس، وما بيحسبش كميات.

    python -m takeoff.assistant project.json "ليه وزن حديد البلاطة كبير؟" [--model qwen2.5:7b] [--host http://server:11434]
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import socket
import sys
import urllib.request
from urllib.parse import urlparse

from .project import TakeoffResult, run

DEFAULT_HOST = os.environ.get("TAKEOFF_AI_HOST", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("TAKEOFF_AI_MODEL", "qwen2.5:7b")   # 16 جيجا رام؛ على 8 جيجا qwen2.5:3b
TIMEOUT = 600                         # ثانية: الموديل على المعالج بطيء

SYSTEM = """أنت مساعد مهندس إنشائي في مكتب هندسي مصري. جاوب بالعربي المصري وباختصار.
- الأرقام في "بيانات المشروع" محسوبة من البرنامج وهي المرجع الوحيد. ما تحسبش كميات جديدة وما تخمنش أرقام.
- لو الإجابة مش موجودة في البيانات قول كده صراحةً.
- لما تذكر شرط من الكود اكتب البند زي ما هو في البيانات، ولو جنبه "تحقق من الأصل" نبّه إنه محتاج مراجعة.
- القرار النهائي للمهندس المسؤول."""


def _check_local(host: str) -> None:
    """الجهاز نفسه أو شبكة المكتب الداخلية بس. الاسم بيتحول لعنوان، وكل عناوينه لازم تكون داخلية."""
    u = urlparse(host)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"عنوان المساعد غلط: {host!r} (المفروض زي http://192.168.1.10:11434)")
    try:
        addrs = {a[4][0] for a in socket.getaddrinfo(u.hostname, None)}
    except OSError as e:
        raise RuntimeError(f"مش لاقي السيرفر {u.hostname!r} على الشبكة ({e})") from e
    public = [a for a in addrs if not (ipaddress.ip_address(a.split("%")[0]).is_private
                                        or ipaddress.ip_address(a.split("%")[0]).is_loopback)]
    if public:
        raise ValueError(f"المساعد بيشتغل على الجهاز أو سيرفر المكتب الداخلي بس؛ {u.hostname!r} عنوانه على النت "
                         f"({', '.join(sorted(public))})")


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
        raise RuntimeError(f"Ollama مش شغال على {host} ({e}). شغّله على السيرفر وحمّل الموديل: ollama pull {model}") from e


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
