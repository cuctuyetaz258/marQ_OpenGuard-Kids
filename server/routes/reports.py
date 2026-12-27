"""API reports của OpenGuard Kids."""
import csv
import io

from fastapi import APIRouter, Request, Response


def week_csv(data: dict) -> str:
    """Báo cáo 7 ngày dạng bảng. BOM ở đầu để Excel đọc đúng tiếng Việt."""
    def cell(name):
        # Tên ứng dụng do máy của trẻ gửi lên: không để Excel hiểu thành công thức
        return "'" + name if name[:1] in ("=", "+", "-", "@") else name

    def minutes(seconds):
        return int(seconds / 60 + 0.5)

    out = io.StringIO()
    table = csv.writer(out)
    table.writerow(["Mục", "Tên", "Giá trị", "Đơn vị"])
    for day in data["usage_by_day"]:
        table.writerow(["Thời gian dùng máy", day["date"], minutes(day["seconds"]), "phút"])
    table.writerow(["Số lần bị chặn", "7 ngày qua", data["blocked"], "lần"])
    for app in data["apps"]:
        table.writerow(["Ứng dụng dùng nhiều nhất", cell(app["subject"]), minutes(app["seconds"]), "phút"])
    for domain in data["domains"]:
        table.writerow(["Tên miền truy cập nhiều nhất", cell(domain["subject"]), domain["count"], "lượt"])
    return "\ufeff" + out.getvalue()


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

    @router.get("/parent/children/{child_id}/report.csv")
    def parent_report_csv(child_id: str, req: Request):
        with db.transaction() as conn:
            owned(conn, parent(req, conn), child_id)
            prune(conn)
            data = report(conn, child_id, 7)
        name = f"OpenGuardKids_bao_cao_tuan_{data['usage_by_day'][-1]['date']}.csv"
        return Response(
            week_csv(data).encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
        )

    return router