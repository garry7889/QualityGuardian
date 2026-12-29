"""Local-only API for the evaluation workflow."""

import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import BackgroundTasks, Body, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from tortoise import Tortoise

from backend.adapters.knowledge import retrieve
from backend.datasets.service import import_cases, publish
from backend.experiments.api import router as experiments
from backend.runner import actions, batches, execution, service
from backend.runner.business import record_reviews
from backend.storage.database import connect, database_url


def create_app(url: str | None = None) -> FastAPI:
    url = url or database_url()

    @asynccontextmanager
    async def lifespan(app):
        await connect(url)
        try:
            yield
        finally:
            await Tortoise.close_connections()

    api = FastAPI(title="质量卫士 R3 评测", lifespan=lifespan)
    api.include_router(experiments)
    origin = os.getenv("FRONTEND_ORIGIN")
    api.add_middleware(
        CORSMiddleware,
        allow_origins=[origin] if origin else ["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @api.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # Do not echo raw user data, authorization headers or rejected fields.
        return JSONResponse(
            status_code=422,
            content={"detail": [{"loc": e["loc"], "type": e["type"]} for e in exc.errors()]},
        )

    api.post("/datasets/import")(import_cases)
    api.post("/datasets/{draft_id}/publish")(publish)

    @api.post("/runs", status_code=202)
    async def launch(background: BackgroundTasks, body: Annotated[service.StartRun, Body()]):
        run, fixtures = await service.start(body)
        if fixtures is not None:
            background.add_task(execution.execute, run, fixtures)
        return service.describe(run)

    api.post("/knowledge/retrieve")(retrieve)
    api.post("/runs/{run_id}/retry", status_code=202)(actions.retry)
    api.post("/runs/{run_id}/cases/{case_id}/resolve")(actions.resolve)
    api.post("/runs/{run_id}/business-reviews", status_code=201)(record_reviews)
    api.post("/reviews", status_code=201)(actions.review)
    api.get("/reviews")(actions.reviews)
    api.get("/runs")(service.list_runs)
    api.get("/runs/{run_id}")(service.summary)
    api.get("/runs/{run_id}/cases/{case_id}")(service.detail)
    api.get("/api/v1/evaluation/batches")(batches.list_batches)
    api.get("/api/v1/evaluation/batches/{batch_id}")(batches.get_batch)
    return api


app = create_app()
