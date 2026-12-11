from config_merge import merge_effective_config


def test_defaults_when_both_empty():
    cfg = merge_effective_config({}, None)

    assert cfg["speed"] == 1.0
    assert cfg["jobs"] == 4
    assert cfg["notopen_action"] == "retry"
    assert cfg["tiku_config"] == {}
    assert cfg["ai_config"] == {}
    assert cfg["notification_config"] == {}
    assert cfg["ocr_config"] == {}


def test_override_replaces_whole_group():
    global_cfg = {
        "speed": 1.5,
        "tiku_config": {"provider": "A", "delay": 1.0},
        "ocr_config": {"provider": "openai"},
    }
    override = {"tiku_config": {"provider": "B"}}

    cfg = merge_effective_config(global_cfg, override)

    # 整组覆盖：全局组里的其它键不带入
    assert cfg["tiku_config"] == {"provider": "B"}
    # 未覆盖的分组保留全局值
    assert cfg["ocr_config"] == {"provider": "openai"}
    assert cfg["speed"] == 1.5


def test_scalar_override():
    cfg = merge_effective_config({"jobs": 2}, {"jobs": 8, "notopen_action": "continue"})

    assert cfg["jobs"] == 8
    assert cfg["notopen_action"] == "continue"


def test_speed_clamped():
    assert merge_effective_config({"speed": 5.0}, None)["speed"] == 2.0
    assert merge_effective_config({}, {"speed": 0.5})["speed"] == 1.0
    assert merge_effective_config({}, {"speed": "1.7"})["speed"] == 1.7


def test_none_override_values_ignored():
    cfg = merge_effective_config({"jobs": 8}, {"jobs": None, "speed": None, "tiku_config": None})

    assert cfg["jobs"] == 8
    assert cfg["speed"] == 1.0
    assert cfg["tiku_config"] == {}


def test_ai_config_is_an_independent_replaceable_group():
    cfg = merge_effective_config(
        {"tiku_config": {"provider": "TikuYanxi"}, "ai_config": {"enabled": False}},
        {"ai_config": {"enabled": True, "model": "fallback"}},
    )

    assert cfg["tiku_config"] == {"provider": "TikuYanxi"}
    assert cfg["ai_config"] == {"enabled": True, "model": "fallback"}
