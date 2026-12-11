import configparser

from main import load_config_from_file


def test_load_config_reads_ai_as_independent_section(tmp_path):
    config_path = tmp_path / "config.ini"
    config_path.write_text(
        "[common]\n"
        "username = user\n"
        "password = pass\n\n"
        "[tiku]\n"
        "provider = TikuYanxi\n"
        "tokens = token\n\n"
        "[ai]\n"
        "enabled = true\n"
        "api_base = https://ai.example/v1\n"
        "api_key = secret\n"
        "model = fallback\n\n"
        "[notification]\n"
        "type = disable\n",
        encoding="utf-8",
    )

    common, tiku, ai, notification = load_config_from_file(config_path)

    assert common["username"] == "user"
    assert tiku == {"provider": "TikuYanxi", "tokens": "token"}
    assert ai == {
        "enabled": "true",
        "api_base": "https://ai.example/v1",
        "api_key": "secret",
        "model": "fallback",
    }
    assert notification["type"] == "disable"
