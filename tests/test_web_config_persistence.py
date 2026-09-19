import app as app_module


def test_config_partial_save_survives_reload_without_dropping_other_groups(tmp_path, monkeypatch):
    config_path = tmp_path / "web_config.json"
    monkeypatch.setattr(app_module, "CONFIG_FILE", str(config_path))
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()
    original = {
        "speed": 1.5,
        "jobs": 2,
        "tiku_config": {"provider": "TikuYanxi", "tokens": "token"},
        "ai_config": {"enabled": True, "model": "fallback"},
    }

    assert client.post("/api/config", json=original).status_code == 200
    assert client.post("/api/config", json={"speed": 1.8}).status_code == 200

    reloaded = app_module.load_web_config()
    assert reloaded == {
        "speed": 1.8,
        "jobs": 2,
        "tiku_config": {"provider": "TikuYanxi", "tokens": "token"},
        "ai_config": {"enabled": True, "model": "fallback"},
    }


def test_config_save_recovers_from_non_mapping_json(tmp_path, monkeypatch):
    config_path = tmp_path / "web_config.json"
    config_path.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(app_module, "CONFIG_FILE", str(config_path))
    app_module.app.config["TESTING"] = True

    response = app_module.app.test_client().post("/api/config", json={"speed": 1.8})

    assert response.status_code == 200
    assert app_module.load_web_config() == {"speed": 1.8}
