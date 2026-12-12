"""Testler için geçici SQLite veritabanı ve oturum açmış test istemcisi.

AUTOCARE_DATABASE_URL, app.database import edilmeden önce ayarlanır; böylece
testler kullanıcının gerçek autocare.db dosyasına dokunmaz.
"""

import os
import tempfile

TEST_DIRECTORY = tempfile.mkdtemp(prefix="autocare-tests-")
os.environ["AUTOCARE_DATABASE_URL"] = (
    f"sqlite:///{os.path.join(TEST_DIRECTORY, 'test.db')}"
)

import pytest
from fastapi.testclient import TestClient

from app import ratelimit
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Maintenance, Session as UserSession, User, Vehicle

TEST_EMAIL = "test@autocare.local"
TEST_PASSWORD = "GuvenliTestParolasi123!"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class AuthClient(TestClient):
    """State-changing isteklerde CSRF header'ını otomatik ekleyen istemci."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.csrf_token = ""

    def request(self, method, url, **kwargs):
        if method.upper() in UNSAFE_METHODS and self.csrf_token:
            headers = dict(kwargs.get("headers") or {})
            if not any(key.lower() == "x-csrf-token" for key in headers):
                headers["X-CSRF-Token"] = self.csrf_token
            kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


def _reset_data() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.query(Maintenance).delete()
        db.query(Vehicle).delete()
        db.query(UserSession).delete()
        db.query(User).delete()
        db.commit()


@pytest.fixture(autouse=True)
def reset_rate_limits():
    """Her test hız sınırı geçmişinden bağımsız başlar."""
    ratelimit.reset_all()
    yield
    ratelimit.reset_all()


@pytest.fixture()
def credentials():
    return {"email": TEST_EMAIL, "password": TEST_PASSWORD}


@pytest.fixture()
def client():
    """Kayıtlı ve oturum açmış kullanıcıya sahip test istemcisi."""
    _reset_data()
    with AuthClient(app) as test_client:
        test_client.csrf_token = test_client.get("/api/auth/csrf").json()["csrf_token"]
        response = test_client.post(
            "/api/auth/register", json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        assert response.status_code == 201, response.text
        test_client.csrf_token = response.json()["csrf_token"]
        yield test_client


@pytest.fixture()
def other_client(client):
    """İkinci kullanıcı: ayrı cookie jar ve ayrı oturum."""
    with AuthClient(app) as test_client:
        test_client.csrf_token = test_client.get("/api/auth/csrf").json()["csrf_token"]
        response = test_client.post(
            "/api/auth/register",
            json={"email": "ikinci@autocare.local", "password": TEST_PASSWORD},
        )
        assert response.status_code == 201, response.text
        test_client.csrf_token = response.json()["csrf_token"]
        yield test_client


@pytest.fixture()
def anonymous_client():
    """Oturum açmamış, CSRF header'ı otomatik eklenmeyen test istemcisi."""
    with TestClient(app) as test_client:
        yield test_client
