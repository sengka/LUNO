from fastapi import APIRouter
from app.api.v1.auth import router as auth_router
from app.api.v1.users import router as users_router
from app.api.v1.projects import router as projects_router
from app.api.v1.invites import router as invites_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.labels import router as labels_router
from app.api.v1.comments import router as comments_router
from app.api.v1.files import router as files_router
from app.api.v1.sprints import router as sprints_router
from app.api.v1.sprint_reports import router as sprint_reports_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.reports import router as reports_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.ai import router as ai_router
from app.api.v1.workload import router as workload_router
from app.api.v1.report_exports import router as report_exports_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(projects_router)
api_router.include_router(invites_router)
api_router.include_router(tasks_router)
api_router.include_router(labels_router)
api_router.include_router(comments_router)
api_router.include_router(files_router)
api_router.include_router(sprints_router)
api_router.include_router(sprint_reports_router)
api_router.include_router(dashboard_router)
api_router.include_router(reports_router)
api_router.include_router(notifications_router)
api_router.include_router(ai_router)
api_router.include_router(workload_router)
api_router.include_router(report_exports_router)
