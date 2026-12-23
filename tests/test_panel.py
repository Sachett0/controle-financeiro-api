import pytest


def test_home_opens_the_panel(client):
    response = client.get("/")
    assert response.url.path == "/app/"
    assert response.status_code == 200
    assert "Controle Financeiro" in response.text


@pytest.mark.parametrize(
    ("name", "content_type"),
    [("app.js", "text/javascript"), ("api.js", "text/javascript"), ("style.css", "text/css")],
)
def test_assets_have_a_type_the_browser_accepts(client, name, content_type):
    response = client.get(f"/app/{name}")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(content_type)
