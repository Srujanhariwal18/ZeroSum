"""The loopback launcher must isolate credentials and protect existing ledgers."""

import json
import os
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

import local


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name in (*local.KEYS, "LOCAL_FILE", "SHEET_ID", "GOOGLE_SERVICE_ACCOUNT_JSON"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(local, "ROOT", tmp_path / "project")
    monkeypatch.setenv("ZEROSUM_HOME", str(tmp_path / "private storage"))
    with patch.dict(os.environ, {}):
        yield local.data_home()


def test_local_setup_outside_source(home, monkeypatch):
    folder, new = local.configure_local(home)
    assert new and not folder.is_relative_to(local.ROOT)
    config = json.loads((folder / "config.json").read_text())
    assert len(config["APP_SECRET"]) >= 32 and len(config["SETUP_KEY"]) >= 16
    Path(os.environ["LOCAL_FILE"]).write_text("{}")
    assert local.configure_local(home) == (folder, False)
    assert config == {k: os.environ[k] for k in local.KEYS}
    monkeypatch.setenv("ZEROSUM_HOME", str(local.ROOT / "private"))
    with pytest.raises(SystemExit):
        local.data_home()


def test_copy_legacy_only_once(home):
    old = local.ROOT / ".local"
    old.mkdir(parents=True)
    (old / "config.json").write_text(json.dumps({k: "x" * 36 for k in local.KEYS}))
    (old / "ledger.json").write_text('{"MEMBERS":[]}')
    target, new = local.configure_local(home)
    assert not new
    assert (target / "ledger.json").read_bytes() == (old / "ledger.json").read_bytes()
    (target / "ledger.json").write_text("{}")
    local.configure_local(home)
    assert (target / "ledger.json").read_text() == "{}"
    assert (old / "ledger.json").read_text() == '{"MEMBERS":[]}'


def test_sheets_mode_uses_separate_config(home, monkeypatch):
    service = Mock()
    monkeypatch.setattr(local, "Sheets", service)
    with pytest.raises(SystemExit):
        local.configure_sheets(home)
    service.return_value.load.return_value = {"MEMBERS": []}
    monkeypatch.setenv("SHEET_ID", "example_workbook")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_JSON", "example credential")
    monkeypatch.setenv("LOCAL_FILE", "unused")
    folder, new = local.configure_sheets(home)
    assert new and "LOCAL_FILE" not in os.environ
    saved = (folder / "config.json").read_text()
    assert "example credential" not in saved
    for key in local.KEYS:
        monkeypatch.delenv(key)
    service.return_value.load.return_value = {"MEMBERS": [{}]}
    assert local.configure_sheets(home) == (folder, False)
    assert os.environ["APP_SECRET"] == json.loads(saved)["APP_SECRET"]
    for key in local.KEYS:
        monkeypatch.delenv(key)
    monkeypatch.setenv("SHEET_ID", "other_workbook")
    with pytest.raises(SystemExit, match="Existing ledger"):
        local.configure_sheets(home)
    for key in local.KEYS:
        monkeypatch.setenv(key, "x" * 36)
    other, new = local.configure_sheets(home)
    assert folder != other and not new and not (other / "config.json").exists()


def test_saved_connection_shared_by_launchers(home, monkeypatch):
    home.mkdir(parents=True)
    key = home / "key.json"
    key.write_text("test value")
    (home / "connection.json").write_text(
        json.dumps({"workbook": "demo", "credential": str(key)}), encoding="utf-8-sig"
    )
    with pytest.raises(SystemExit, match="Existing ledger"):
        local.configure_sheets(home)
    directory = local.sheet_directory(home, "demo")
    directory.mkdir(parents=True)
    local.configure_keys(directory, False)
    monkeypatch.setenv("SHEET_ID", "unrelated")
    monkeypatch.setenv("LOCAL_FILE", "other")
    assert local.configure_sheets(home, saved=True) == (directory, False)
    assert os.getenv("SHEET_ID") == "demo"
    assert os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON") == "test value"
    assert "LOCAL_FILE" not in os.environ
    for k in ("SHEET_ID", "GOOGLE_SERVICE_ACCOUNT_JSON"):
        monkeypatch.delenv(k)
    assert local.configure_sheets(home) == (directory, False)
    key.unlink()
    with pytest.raises(SystemExit, match="Google key"):
        local.configure_sheets(home, saved=True)


def test_overview_is_additive_and_repeatable():
    from overview import install
    from storage import FIELDS

    service = Mock()
    tabs = [
        {"properties": {"title": title, "sheetId": i}} for i, title in enumerate(FIELDS)
    ]
    service.call.return_value = {"sheets": tabs}
    gid = install(service)
    requests = service.call.call_args.args[1]["requests"]
    assert requests[0]["addSheet"]["properties"]["title"] == "ZeroSum"
    assert requests[1]["updateCells"]["start"]["sheetId"] == gid
    tabs.append({"properties": {"title": "ZeroSum", "sheetId": gid}})
    service.reset_mock()
    assert install(service) == gid
    assert service.call.call_count == 1


def test_changed_blocks():
    from storage import changed_blocks

    assert list(changed_blocks([1, 2, 3, 4], [0, 2, 0, 4, 5, 6])) == [
        (0, 1),
        (2, 3),
        (4, 6),
    ]
    assert list(changed_blocks([1, 2], [1])) == []
    assert list(changed_blocks([], [])) == []
