"""The built frontend is served beside the API without swallowing API 404s."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.core.lib.spa import SpaFiles


def _client(folder) -> TestClient:
    (folder / "assets").mkdir()
    (folder / "assets" / "app.js").write_text("js", encoding="utf-8")
    (folder / "index.html").write_text("page", encoding="utf-8")
    app = FastAPI()
    app.mount("/", SpaFiles(str(folder), "/api/v1"))
    return TestClient(app)


def test_files_and_app_routes(tmp_path):
    client = _client(tmp_path)
    assert client.get("/").text == "page"
    assert client.get("/assets/app.js").text == "js"
    assert client.get("/employees/emp-1").text == "page"


def test_missing_api_and_asset_addresses_stay_404(tmp_path):
    client = _client(tmp_path)
    assert client.get("/api/v1/nope").status_code == 404
    assert client.get("/assets/gone.js").status_code == 404
