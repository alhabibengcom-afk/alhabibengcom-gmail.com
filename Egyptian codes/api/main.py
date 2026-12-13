"""تطبيق FastAPI.

التشغيل:  uvicorn api.main:app --host 0.0.0.0 --port 8000   (من فولدر "Egyptian codes")

متغيرات البيئة:
- API_KEY       لو متحدد، كل طلبات التصميم لازم تبعت الهيدر X-API-Key بنفس القيمة.
- CORS_ORIGINS  قائمة مفصولة بفواصل للمواقع المسموح لها (فاضية = مفيش CORS).
- MAX_ITEMS     أقصى عدد عناصر في الطلب الواحد (الافتراضي 50).
"""
from __future__ import annotations

import os
import secrets
from typing import Any, Literal

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from . import registry
from .serialize import report_dict

VERSION = "1.0.0"
DISCLAIMER = "الحسابات للمساعدة والمراجعة فقط. لازم يراجعها ويعتمدها مهندس إنشائي مسؤول قبل التنفيذ."


def _require_key(x_api_key: str | None = Header(default=None)):
    expected = os.environ.get("API_KEY")
    if expected and not (x_api_key and secrets.compare_digest(x_api_key.encode(), expected.encode())):
        raise HTTPException(status_code=401, detail="X-API-Key ناقص أو غير صحيح")


def _run(kind: str, data: Any):
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail="المدخلات لازم تكون JSON object")
    if kind not in registry.FUNCS:
        raise HTTPException(status_code=404, detail=f"نوع العنصر غير معروف: {kind}. "
                                                    f"المتاح: {', '.join(sorted(registry.FUNCS))}")
    try:
        return registry.run(kind, data)
    except registry.InputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _respond(reports: list, fmt: str, single: bool):
    if fmt == "markdown":
        return PlainTextResponse("\n\n".join(r.to_markdown() for r in reports),
                                 media_type="text/markdown; charset=utf-8")
    out = [report_dict(r) for r in reports]
    if single:
        return {**out[0], "disclaimer": DISCLAIMER}
    return {"ok": all(r["ok"] for r in out), "count": len(out), "reports": out, "disclaimer": DISCLAIMER}


Format = Literal["json", "markdown"]


def create_app() -> FastAPI:
    app = FastAPI(title="Structural Design API — ECP 203-2020 / ACI 318-19 (PT)", version=VERSION,
                  description="تصميم ومراجعة العناصر الخرسانية. الوحدات: mm, kN, kN·m, N/mm², kN/m². " + DISCLAIMER)
    origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                           allow_headers=["Content-Type", "X-API-Key"])
    max_items = int(os.environ.get("MAX_ITEMS", "50"))

    @app.get("/health")
    def health():
        return {"status": "ok", "version": VERSION}

    @app.get("/elements")
    def elements():
        """كل أنواع العناصر المتاحة."""
        return [{k: v for k, v in registry.describe(kind).items() if k != "example"}
                for kind in sorted(registry.FUNCS)]

    @app.get("/elements/{kind}")
    def element(kind: str):
        """مدخلات نوع معيّن ومثال جاهز للإرسال."""
        if kind not in registry.FUNCS:
            raise HTTPException(status_code=404, detail=f"نوع العنصر غير معروف: {kind}")
        return registry.describe(kind)

    @app.post("/design/{kind}", dependencies=[Depends(_require_key)])
    def design_one(kind: str, data: dict = Body(...), format: Format = Query("json")):
        """صمم عنصر واحد. الـ body هو مدخلات الدالة (نفس ملفات examples/ من غير type)."""
        return _respond([_run(kind, data)], format, single=True)

    @app.post("/design", dependencies=[Depends(_require_key)])
    def design(data: Any = Body(...), format: Format = Query("json")):
        """نفس صيغة سطر الأوامر: عنصر واحد فيه "type" أو قائمة عناصر."""
        single = isinstance(data, dict)
        items = [data] if single else data
        if not isinstance(items, list) or not items:
            raise HTTPException(status_code=422, detail="ابعت عنصر واحد أو قائمة عناصر غير فاضية")
        if len(items) > max_items:
            raise HTTPException(status_code=413, detail=f"أقصى عدد عناصر في الطلب {max_items}")
        reports = []
        for i, item in enumerate(items):
            if not isinstance(item, dict) or not isinstance(item.get("type"), str):
                raise HTTPException(status_code=422, detail=f"العنصر رقم {i}: لازم يبقى object وفيه \"type\"")
            try:
                reports.append(_run(item["type"], item))
            except HTTPException as exc:
                if single:
                    raise
                raise HTTPException(status_code=exc.status_code, detail=f"العنصر رقم {i}: {exc.detail}") from exc
        return _respond(reports, format, single)

    return app


app = create_app()
