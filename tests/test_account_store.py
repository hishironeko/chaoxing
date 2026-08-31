import pytest

from accounts_store import AccountsStore


def test_add_and_get_roundtrip(tmp_path):
    store = AccountsStore(str(tmp_path / "accounts.json"))

    record = store.add("13800000001", "pw", note="客户A", selected_courses=["课程1"])

    assert record["username"] == "13800000001"
    assert record["note"] == "客户A"
    assert record["override"] is None
    assert record["selected_courses"] == ["课程1"]
    assert "created_at" in record

    fetched = store.get("13800000001")
    assert fetched["password"] == "pw"


def test_duplicate_add_rejected(tmp_path):
    store = AccountsStore(str(tmp_path / "accounts.json"))
    store.add("13800000001", "pw")

    with pytest.raises(ValueError):
        store.add("13800000001", "other")


def test_update_allowed_fields_only(tmp_path):
    store = AccountsStore(str(tmp_path / "accounts.json"))
    store.add("13800000001", "pw")

    updated = store.update("13800000001", password="new", note="改备注", override={"speed": 1.5}, hacker="x")

    assert updated["password"] == "new"
    assert updated["note"] == "改备注"
    assert updated["override"] == {"speed": 1.5}
    assert "hacker" not in updated


def test_update_missing_account_raises(tmp_path):
    store = AccountsStore(str(tmp_path / "accounts.json"))

    with pytest.raises(KeyError):
        store.update("nobody", note="x")


def test_remove(tmp_path):
    store = AccountsStore(str(tmp_path / "accounts.json"))
    store.add("13800000001", "pw")

    store.remove("13800000001")
    assert store.get("13800000001") is None

    with pytest.raises(KeyError):
        store.remove("13800000001")


def test_persists_across_instances(tmp_path):
    path = str(tmp_path / "accounts.json")
    AccountsStore(path).add("13800000001", "pw", note="客户A")

    reloaded = AccountsStore(path)
    assert reloaded.get("13800000001")["note"] == "客户A"
    assert [a["username"] for a in reloaded.list()] == ["13800000001"]
