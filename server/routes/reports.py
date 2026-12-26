"""API reports của OpenGuard Kids."""
from fastapi import APIRouter, Request


def build_router(db, parent, owned, fail, prune, report):
    router = APIRouter()

    @router.get("/parent/children/{child_id}/report")
    def parent_report(child_id: str, req: Request, days: int = 1):
        if days not in (1, 7):
            fail(422, "Use 1 or 7 days")
        with db.transaction() as conn:
            owned(conn, parent(req, conn), child_id)
            prune(conn)
            return report(conn, child_id, days)

    return router