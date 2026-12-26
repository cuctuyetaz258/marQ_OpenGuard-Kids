"""API audit của OpenGuard Kids."""
from fastapi import APIRouter, Request


def build_router(db, parent, owned, history):
    router = APIRouter()

    @router.get("/parent/children/{child_id}/audit")
    def parent_audit(child_id: str, req: Request):
        with db.transaction() as conn:
            owned(conn, parent(req, conn), child_id)
            return history(conn, child_id)

    return router