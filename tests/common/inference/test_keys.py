import logging

import pytest

from scripts.common.inference.config import SHARED_KEY_PATH, load_config
from scripts.common.inference.keys import KeyError_, load_key
from tests.common.inference.conftest import tmp_config

SECRET = "sk-test-SECRETVALUE123"


def make(tmp_path, **ov):
    return load_config(tmp_config(tmp_path, **ov))


def test_email_group_reads_its_key_and_strips(tmp_path):
    (tmp_path / "key-email").write_text(SECRET + "\n")
    assert load_key(make(tmp_path), "email") == SECRET


def test_other_group_uses_own_path(tmp_path):
    (tmp_path / "key-email").write_text("wrong")
    (tmp_path / "key-other").write_text("right-key")
    cfg = make(tmp_path, budgets={"other": {"daily_cap_usd": 1.0,
               "key_source": {"type": "file", "path": str(tmp_path / "key-other")}}})
    assert load_key(cfg, "other") == "right-key"
    assert load_key(cfg, "email") == "wrong"


def test_local_returns_none_even_without_file(tmp_path):
    assert load_key(make(tmp_path), "email", local=True) is None


@pytest.mark.parametrize("content", [None, "", "  \n"])
def test_missing_or_empty_is_unavailable(tmp_path, content):
    if content is not None:
        (tmp_path / "key-email").write_text(content)
    with pytest.raises(KeyError_) as exc:
        load_key(make(tmp_path), "email")
    assert exc.value.code == "key_unavailable" and str(exc.value) == "key_unavailable"
    assert exc.value.__cause__ is None and exc.value.__context__ is None
    assert str(tmp_path) not in repr(exc.value)


def test_unreadable_binary_file_is_unavailable(tmp_path):
    (tmp_path / "key-email").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(KeyError_):
        load_key(make(tmp_path), "email")


def test_unknown_group_unavailable(tmp_path):
    with pytest.raises(KeyError_):
        load_key(make(tmp_path), "nope")


def test_shared_key_forbidden_for_email_and_smoke(tmp_path):
    cfg = make(tmp_path)
    for group in ("email", "smoke"):
        # Rewire the loaded config to the shared path (the loader itself also forbids it).
        object.__setattr__(cfg.budgets[group].key_source, "path", SHARED_KEY_PATH)
        with pytest.raises(KeyError_) as exc:
            load_key(cfg, group)
        assert exc.value.code == "key_shared_forbidden"
    object.__setattr__(cfg.budgets["email"].key_source, "path", "//data/./services/openclaw/secrets/anthropic")
    with pytest.raises(KeyError_) as exc:
        load_key(cfg, "email")
    assert exc.value.code == "key_shared_forbidden"


def test_symlink_to_shared_key_forbidden(tmp_path):
    link = tmp_path / "link"
    link.symlink_to(SHARED_KEY_PATH)
    cfg = make(tmp_path)
    object.__setattr__(cfg.budgets["email"].key_source, "path", str(link))
    with pytest.raises(KeyError_) as exc:
        load_key(cfg, "email")
    assert exc.value.code == "key_shared_forbidden"


def test_key_value_never_in_logs_or_errors(tmp_path, caplog):
    (tmp_path / "key-email").write_text(SECRET)
    cfg = make(tmp_path)
    with caplog.at_level(logging.DEBUG):
        assert load_key(cfg, "email") == SECRET  # positive control: file does hold it
    assert SECRET not in caplog.text
    (tmp_path / "key-email").write_text("")
    with pytest.raises(KeyError_) as exc:
        load_key(cfg, "email")
    assert SECRET not in str(exc.value) + repr(exc.value)
