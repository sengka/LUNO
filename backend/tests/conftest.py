import os

# Testler için sabit anahtar. Settings içe aktarılırken okunduğu için app'ten önce ayarlanmalı.
os.environ["SECRET_KEY"] = "test-secret-key-yalnizca-testler-icin"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.main import app
from app.database import Base, enable_sqlite_foreign_keys, get_db
from app.models.project_member import ProjectMember
from app.models.user import SystemRole, User


@event.listens_for(Session, "before_flush")
def _default_project_role_from_system_role(session, _flush_context, _instances):
    """Testlerde proje rolü verilmeden eklenen üyeye migration 0013 kuralını uygular (#388).

    Eski testler üyeyi `ProjectMember(project_id=..., user_id=...)` ile ekler ve sistem rolü
    YONETICI olan kullanıcıyı projenin yöneticisi sayar. Migration 0013 mevcut veriyi de aynı
    kuralla taşır: sistem yöneticisi üye → proje yöneticisi, diğerleri → ekip üyesi.
    Proje rolünü açıkça veren testler (ör. test_project_roles.py) bu kuraldan etkilenmez.
    """
    for obj in session.new:
        if isinstance(obj, ProjectMember) and obj.project_role is None:
            user = obj.user or session.get(User, obj.user_id)
            is_admin = user is not None and user.role == SystemRole.YONETICI.value
            obj.project_role = "YONETICI" if is_admin else "EKIP_UYESI"

# Use in-memory SQLite database for testing
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
# Geliştirme ortamıyla aynı davranış: CASCADE ve SET NULL kuralları testlerde de uygulanır (#119).
enable_sqlite_foreign_keys(engine)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
