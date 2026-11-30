import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        min_days_between_donations=56,
        low_stock_units=10,
        critical_stock_units=3,
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def centre(client) -> str:
    response = client.post(
        "/centres", json={"code": "MI-NIGUARDA", "name": "Niguarda Blood Centre", "city": "Milan"}
    )
    assert response.status_code == 201
    return "MI-NIGUARDA"


@pytest.fixture
def donor(client) -> dict:
    response = client.post("/donors", json={"blood_type": "O-"})
    assert response.status_code == 201
    return response.json()
