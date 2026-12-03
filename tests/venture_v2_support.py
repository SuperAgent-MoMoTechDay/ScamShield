import asyncio
import copy
from backend.Database.venture_v2_projects import Projects
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.schemas import Input
from backend.VentureAdvisor_V2.service import Service


class MemoryProjects(Projects):
    """Test double only: atomic preconditions, per-document storage, no Firebase requests."""

    def __init__(self):
        self.docs = {}
        self.counter = 0
        self.fail_next = False
        self.accounts = self

    async def uid(self, token):
        if token not in ("alice", "bob"):
            from backend.Database.user_account import FirebaseError
            raise FirebaseError("INVALID_ID_TOKEN")
        return token

    async def get_personal_cashflow(self, token):
        return {"personal_cashflow": {"income": 0, "non_essential": 0, "invest": 0,
                                      "essential_spending": 1000, "repay": 0, "liquidity": 5000}}

    async def get(self, path, optional=False):
        await asyncio.sleep(0)
        value = self.docs.get(path)
        if value is None and not optional:
            raise V2Error("not_found", "Không tìm thấy dữ liệu.", 404)
        return copy.deepcopy(value)

    async def get_many(self, paths):
        await asyncio.sleep(0)
        return {p: copy.deepcopy(self.docs[p]) for p in dict.fromkeys(paths) if p in self.docs}

    def write(self, path, value, previous=None, create=False):
        return path, copy.deepcopy(value), copy.deepcopy(previous), create

    def remove_staging(self, path):
        return path, None, None, False

    async def commit(self, writes):
        if self.fail_next:
            self.fail_next = False
            raise V2Error("storage_unavailable", "Lỗi lưu thử nghiệm.", 503)
        for path, value, prior, create in writes:
            current = self.docs.get(path)
            if (create and current) or (prior and (
                    not current or current["_update_time"] != prior["_update_time"])):
                raise V2Error("version_conflict", "Xung đột phiên bản.", 409)
        for path, value, _, _ in writes:
            if value is None:
                self.docs.pop(path, None)
                continue
            self.counter += 1
            self.docs[path] = {**value, "id": path.rsplit("/", 1)[-1], "_update_time": str(self.counter)}

    async def list(self, path, limit=30, cursor=None, order="created_at desc, __name__ desc", filters=None):
        values = [
            copy.deepcopy(v) for k,
            v in self.docs.items() if k.startswith(
                path +
                "/") and k.count("/") == path.count("/") +
            1]
        key = order.split()[0]
        values.sort(key=lambda v: (str(v.get(key, "")), v["id"]), reverse="desc" in order)
        offset = int(cursor or 0)
        return {"items": values[offset:offset + limit],
                "next_cursor": str(offset + limit) if len(values) > offset + limit else None}

    async def query(self, collection, filters, limit=20):
        rows = [
            copy.deepcopy(v) for k,
            v in self.docs.items() if k.startswith(
                collection +
                "/") and k.count("/") == 1]
        for field, op, value in filters:
            if op == "EQUAL":
                rows = [r for r in rows if r.get(field) == value]
            elif op == "LESS_THAN":
                rows = [r for r in rows if r.get(field) and r[field] < value]
            elif op == "LESS_THAN_OR_EQUAL":
                rows = [r for r in rows if r.get(field) and r[field] <= value]
        return rows[:limit]


INPUT = {"idea_text": "Dạy kèm toán cho học sinh gần trường", "capital_vnd": 100000, "weekly_hours": 8,
         "minimum_reserve_months": 2, "use_saved_cashflow": False, "user_overrides": {}, "schema_version": 2}
ARTIFACTS = {"sales_copy": "Dạy kèm toán, đăng ký buổi thử", "order_form": {"title": "Buổi thử"},
             "costs": {"unit": "buổi", "period": "week"}, "metrics": ["Khách hỏi thêm và thanh toán"],
             "tasks": [{"title": "Hỏi ba khách", "estimated_minutes": 30}]}


async def seeded():
    repo = MemoryProjects()
    svc = Service(repo)
    p = await svc.create_project("alice", {"title": "Dạy kèm", "current_input": Input.model_validate(INPUT).model_dump()}, "project-key")
    from backend.VentureAdvisor_V2.schemas import ExperimentInput
    e = await svc.create_experiment("alice", p["id"], ExperimentInput(hypothesis="Có khách cần buổi học", segment="Học sinh gần trường", budget_cap=10000, time_cap=4).model_dump(), "experiment-key")
    return repo, svc, p, e
