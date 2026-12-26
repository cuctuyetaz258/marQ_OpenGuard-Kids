"""API events của OpenGuard Kids."""
from fastapi import APIRouter, Request


def build_router(upload):
    router = APIRouter()

    @router.post("/events")
    def events(body: dict, req: Request):
        return upload("events", body, req)

    return router