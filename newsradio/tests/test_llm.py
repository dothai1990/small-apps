import subprocess

import pytest

from newsradio import llm

OFF = {"enabled": False, "provider": "off"}
CMD = {"enabled": True, "provider": "command", "timeout_sec": 5,
       "command": {"argv": ["dummy"]}}


def test_disabled_returns_none_so_caller_falls_back_to_template():
    assert llm.complete("bất kỳ", OFF) is None
    assert llm.is_enabled(OFF) is False
    assert llm.is_enabled({"enabled": True, "provider": "off"}) is False


def test_command_provider_sends_prompt_on_stdin(monkeypatch):
    seen = {}

    def fake_run(argv, **kw):
        seen["argv"], seen["input"] = argv, kw["input"]
        return subprocess.CompletedProcess(argv, 0, stdout="  kết quả  ", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert llm.complete("prompt của tôi", CMD) == "kết quả"
    assert seen["argv"] == ["dummy"]
    assert seen["input"] == "prompt của tôi"


def test_command_failures_raise_the_documented_error(monkeypatch):
    monkeypatch.setattr(subprocess, "run",
                        lambda a, **k: subprocess.CompletedProcess(a, 1, "", "hỏng rồi"))
    with pytest.raises(llm.LLMUnavailable, match="mã lỗi 1"):
        llm.complete("x", CMD)

    monkeypatch.setattr(subprocess, "run",
                        lambda a, **k: subprocess.CompletedProcess(a, 0, "   ", ""))
    with pytest.raises(llm.LLMUnavailable, match="stdout rỗng"):
        llm.complete("x", CMD)


def test_missing_binary_is_reported_not_crashed(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError()
    monkeypatch.setattr(subprocess, "run", boom)
    with pytest.raises(llm.LLMUnavailable) as e:
        llm.complete("x", CMD)
    # Máy mới hay vấp đúng chỗ này, nên lỗi phải chỉ luôn ba cách sửa.
    assert "không tìm thấy 'dummy'" in str(e.value)
    assert "PATH" in str(e.value) and "config.json" in str(e.value)
    assert "enabled=false" in str(e.value)


def test_command_argv_not_configured():
    cfg = {"enabled": True, "provider": "command", "command": {"argv": []}}
    with pytest.raises(llm.LLMUnavailable, match="chưa cấu hình argv"):
        llm.complete("x", cfg)


def test_health_never_raises(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError()
    monkeypatch.setattr(subprocess, "run", boom)
    out = llm.health(CMD)
    assert out["ok"] is False and "không tìm thấy" in out["detail"]

    off = llm.health(OFF)
    assert off["ok"] is False and off["enabled"] is False


def test_http_provider_omits_authorization_when_no_key(monkeypatch):
    captured = {}

    class FakeResp:
        def read(self):
            return '{"choices":[{"message":{"content":"xin chào"}}]}'.encode("utf-8")
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def fake_open(req, timeout=None):
        captured["headers"] = dict(req.headers)
        captured["url"] = req.full_url
        return FakeResp()

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_open)
    cfg = {"enabled": True, "provider": "http", "timeout_sec": 5,
           "http": {"base_url": "http://localhost:11434/v1", "model": "m",
                    "api_key_env": ""}}
    assert llm.complete("chào", cfg) == "xin chào"
    assert captured["url"].endswith("/chat/completions")
    assert not any(k.lower() == "authorization" for k in captured["headers"])


def test_quota_message_is_detected_wherever_it_appears():
    real = ("You've hit your usage limit. Upgrade to Plus to continue using Codex, "
            "or try again at Aug 13th, 2026.")
    assert llm.looks_like_quota(real)
    assert llm.quota_line("dòng đầu\n" + real + "\ndòng cuối").startswith("You've hit")
    assert not llm.looks_like_quota("mọi thứ bình thường")


def test_quota_raised_even_when_exit_code_is_zero(monkeypatch):
    """Codex có thể thoát 0 mà vẫn báo cạn ví — xét quota trước mã lỗi."""
    monkeypatch.setattr(subprocess, "run", lambda a, **k: subprocess.CompletedProcess(
        a, 0, stdout="", stderr="You've hit your usage limit. Upgrade to Plus"))
    with pytest.raises(llm.LLMQuotaExhausted, match="usage limit"):
        llm.complete("x", CMD)


def test_quota_is_a_subclass_so_generic_handlers_still_catch_it():
    assert issubclass(llm.LLMQuotaExhausted, llm.LLMUnavailable)


def test_tokens_used_is_parsed_from_stderr(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda a, **k: subprocess.CompletedProcess(
        a, 0, stdout="xong", stderr="codex\nOK\ntokens used\n2,719\n"))
    text, meta = llm.complete_ex("x", CMD)
    assert text == "xong" and meta["tokens"] == 2719
    assert llm.parse_tokens("không có gì") == 0


def test_health_reports_quota_flag(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda a, **k: subprocess.CompletedProcess(
        a, 1, stdout="", stderr="You've hit your usage limit"))
    h = llm.health(CMD)
    assert h["ok"] is False and h["quota_exhausted"] is True


def test_error_message_shows_the_end_of_stderr_not_the_banner(monkeypatch):
    """Codex in tiêu đề dài trước lỗi thật — cắt 200 ký tự ĐẦU thì mù hoàn toàn."""
    banner = "OpenAI Codex v0.144.3 workdir model provider approval " + "x" * 300
    monkeypatch.setattr(subprocess, "run", lambda a, **k: subprocess.CompletedProcess(
        a, 1, stdout="", stderr=banner + " ERROR: prompt is too long"))
    with pytest.raises(llm.LLMUnavailable, match="prompt is too long"):
        llm.complete("x", CMD)


def test_tail_keeps_short_text_whole():
    assert llm.tail("ngắn thôi") == "ngắn thôi"
    assert len(llm.tail("y" * 500)) == 400


def test_capacity_error_is_retried_then_succeeds(monkeypatch):
    """Codex trả 'Selected model is at capacity' — lỗi tạm thời, phải thử lại."""
    calls = {"n": 0}

    def flaky(a, **k):
        calls["n"] += 1
        if calls["n"] < 3:
            return subprocess.CompletedProcess(
                a, 1, "", "ERROR: Selected model is at capacity. Please try a different model.")
        return subprocess.CompletedProcess(a, 0, "xong", "tokens used 100")

    monkeypatch.setattr(subprocess, "run", flaky)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm.complete("x", CMD) == "xong"
    assert calls["n"] == 3


def test_quota_is_never_retried(monkeypatch):
    """Hết quota thì thử lại vô ích — Codex Free reset theo tháng."""
    calls = {"n": 0}

    def het(a, **k):
        calls["n"] += 1
        return subprocess.CompletedProcess(a, 1, "", "You've hit your usage limit")

    monkeypatch.setattr(subprocess, "run", het)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    with pytest.raises(llm.LLMQuotaExhausted):
        llm.complete("x", CMD)
    assert calls["n"] == 1
