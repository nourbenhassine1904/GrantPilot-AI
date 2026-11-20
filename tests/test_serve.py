"""Single-process mode: API under /api, React build under / with client-route fallback."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from grantpilot import catalog, serve


@pytest.fixture
def site(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<title>GrantPilot AI</title>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('app')", encoding="utf-8")
    db = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(db)):
        pass
    return TestClient(serve.create_site(dist, db))


def test_api_is_mounted_under_api(site):
    assert site.get("/api/health").json() == {"status": "ok", "catalog": True, "mcp": "stopped"}
    assert site.get("/api/calls").json() == {"count": 0, "results": []}
    assert site.get("/api/calls/HORIZON-X").status_code == 404  # API errors are not replaced by the page


def test_static_files_and_client_routes_fall_back_to_index(site):
    assert site.get("/assets/app.js").text == "console.log('app')"
    for path in ("/", "/explorer", "/explorer/HORIZON-CL5-2027-02-D3-24", "/compare?ids=a,b"):
        response = site.get(path)
        assert response.status_code == 200 and "<title>GrantPilot AI</title>" in response.text


def test_missing_build_is_reported(tmp_path, capsys):
    with pytest.raises(FileNotFoundError, match="npm run build"):
        serve.create_site(tmp_path / "nothing")
    assert serve.main(["--dist", str(tmp_path / "nothing")]) == 1
    assert "npm run build" in capsys.readouterr().err
