"""Routes of the public reporting surface. No cookies are read or set and cross-origin calls are refused."""
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import ValidationError

from tara.core.web import Refused, client_address, json_only, same_origin

from . import pages, reports, sample

BODY = 32 * 1024
FIELDS = {"message": reports.SHORT, "contact": "Tulis kontak paling banyak 120 karakter.",
          "name": "Tulis nama paling banyak 80 karakter."}


class Route(APIRoute):
    """Adds the same headers to every answer and gives refusals one shape."""
    def get_route_handler(self):
        inner = super().get_route_handler()

        async def handle(request):
            try:
                response = await inner(request)
            except Refused as exc:
                content = {"detail": exc.detail, **({"code": exc.code} if exc.code else {})}
                response = JSONResponse(content, exc.status_code, exc.headers)
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response
        return handle


def build(ctx):
    router = APIRouter(route_class=Route, include_in_schema=False)
    key = ctx.settings.signing_key()

    async def body(request, model):
        same_origin(request, ctx.settings.intake_origin)
        json_only(request)
        raw = bytearray()
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > BODY:
                raise Refused(413, "Laporan ini terlalu besar. Persingkat tulisannya, lalu coba lagi.")
        try:
            return model.model_validate_json(bytes(raw))
        except ValidationError as exc:
            field = next((e["loc"][0] for e in exc.errors(include_input=False) if e["loc"]), None)
            raise Refused(422, FIELDS.get(field, "Isi laporan tidak dapat dibaca. Muat ulang halaman, lalu coba lagi."),
                          "form") from None

    def address(request):
        return client_address(request, ctx.settings)

    @router.get("/widget/integrity.json")
    def integrity():
        return pages.asset(pages.DIST, "integrity.json", pages.PUBLIC)

    @router.get("/widget/assets/{name}")
    def bundle(name: str):
        return pages.bundle(name)

    @router.get("/widget/{name}")
    def loader(name: str):
        return pages.loader(name)

    @router.get("/frame/{site_key}")
    def frame(site_key: str, request: Request):
        return pages.frame(ctx, key, site_key, request)

    @router.get("/r/{site_key}")
    def hosted(site_key: str):
        return pages.hosted(ctx, key, site_key)

    @router.get("/t/")
    def receipt():
        return pages.receipt()

    @router.get("/sample/{site_key}")
    def sample_page(site_key: str):
        return sample.page(ctx, site_key)

    @router.get("/sample/{site_key}/checkout.js")
    def sample_script(site_key: str):
        return sample.checkout(ctx, site_key)

    @router.post("/intake/{site_key}/seen")
    async def seen(site_key: str, request: Request):
        data = await body(request, reports.Seen)
        return await run_in_threadpool(reports.seen, ctx, key, site_key, data, address(request))

    @router.post("/intake/receipts/read")
    async def read(request: Request):
        data = await body(request, reports.Read)
        return await run_in_threadpool(reports.read, ctx, data.receipt, address(request))

    @router.post("/intake/receipts/answer")
    async def answer(request: Request):
        data = await body(request, reports.Answer)
        return await run_in_threadpool(reports.change, ctx, data.receipt, address(request), reports.answer(data.answer))

    @router.post("/intake/receipts/confirm")
    async def confirm(request: Request):
        data = await body(request, reports.Confirm)
        return await run_in_threadpool(reports.change, ctx, data.receipt, address(request),
                                       reports.confirm(data.works, data.detail))

    @router.post("/intake/receipts/reply")
    async def reply(request: Request):
        data = await body(request, reports.Reply)
        return await run_in_threadpool(reports.change, ctx, data.receipt, address(request), reports.reply(data.body))

    @router.post("/intake/{site_key}/reports", status_code=201)
    async def submit(site_key: str, request: Request):
        data = await body(request, reports.Report)
        return await run_in_threadpool(reports.submit, ctx, key, site_key, data, address(request))

    @router.post("/intake/{site_key}/mine")
    async def mine(site_key: str, request: Request):
        data = await body(request, reports.Mine)
        return await run_in_threadpool(reports.mine, ctx, key, site_key, data, address(request))

    return router
