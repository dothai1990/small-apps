import json

from newsradio import ui, write


def test_latest_bulletin_reads_script_meta_and_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "project_root", lambda: tmp_path)
    d = tmp_path / "audio" / "bulletins"
    d.mkdir(parents=True)
    (d / "20260817T090000.md").write_text(
        "[MUSIC: sting-open]\n[VOICE: nu] Một tin.  <!-- story:7 src:https://a.vn/x -->\n",
        encoding="utf-8")
    (d / "20260817T090000.json").write_text(
        json.dumps({"n_stories": 1, "words": 2}), encoding="utf-8")
    (d / "20260817T090000-sources.md").write_text("# Nguồn\n- a.vn", encoding="utf-8")

    b = ui.latest_bulletin()
    assert b["name"] == "20260817T090000.md"
    assert b["meta"]["n_stories"] == 1
    assert "a.vn" in b["sources"]
    assert [s["kind"] for s in b["segments"]] == ["music", "speech"]
    assert b["segments"][1]["source_url"] == "https://a.vn/x"


def test_latest_bulletin_ignores_the_sources_file(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "project_root", lambda: tmp_path)
    d = tmp_path / "audio" / "bulletins"
    d.mkdir(parents=True)
    (d / "20260817T090000-sources.md").write_text("chỉ là file nguồn", encoding="utf-8")
    assert ui.latest_bulletin() is None


def test_latest_bulletin_returns_none_when_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "project_root", lambda: tmp_path)
    assert ui.latest_bulletin() is None


def test_only_one_pipeline_job_runs_at_a_time(monkeypatch):
    monkeypatch.setattr(ui, "run_pipeline",
                        lambda with_fetch, use_llm=True, with_write=True,
                               use_fulltext=False: None)
    ui._job.update(running=False, error=None)
    assert ui.start_job(True) is True
    ui._job["running"] = True                      # giả lập job đang chạy
    assert ui.start_job(True) is False
    ui._job["running"] = False


def test_pipeline_error_is_captured_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("mạng hỏng")
    monkeypatch.setattr(ui, "connect", boom)
    ui._job.update(running=True, error=None)
    ui.run_pipeline(with_fetch=True)
    assert ui._job["running"] is False
    assert "mạng hỏng" in ui._job["error"]


def test_pids_on_port_parses_netstat_and_ignores_other_ports():
    import launch
    out = (
        "\n  Proto  Local Address          Foreign Address        State           PID\n"
        "  TCP    127.0.0.1:8765         0.0.0.0:0              LISTENING       31388\n"
        "  TCP    127.0.0.1:8765         127.0.0.1:61535        ESTABLISHED     31388\n"
        "  TCP    0.0.0.0:8765           0.0.0.0:0              LISTENING       7784\n"
        "  TCP    127.0.0.1:8767         0.0.0.0:0              LISTENING       999\n"
        "  TCP    [::]:8765              [::]:0                 LISTENING       31388\n"
    )
    assert launch.pids_on_port(out, 8765) == [31388, 7784]   # bỏ ESTABLISHED, bỏ cổng khác
    assert launch.pids_on_port(out, 8767) == [999]
    assert launch.pids_on_port("", 8765) == []


def test_llm_status_reports_quota_flag_from_db_without_calling_llm(monkeypatch):
    from newsradio import db as dbmod, llm

    con = dbmod.connect(":memory:")
    dbmod.migrate(con)
    dbmod.set_state(con, "llm_quota_exhausted_at", "2026-08-17T05:00:00Z")
    dbmod.set_state(con, "llm_quota_message", "You've hit your usage limit")
    dbmod.set_state(con, "llm_tokens_total", "56500")
    monkeypatch.setattr(ui, "connect", lambda *a, **k: con)
    monkeypatch.setattr(ui, "migrate", lambda c: None)
    monkeypatch.setattr(llm, "config", lambda: {"enabled": True, "provider": "command"})

    def khong_duoc_goi(*a, **k):
        raise AssertionError("đã có cờ thì không được gọi LLM nữa")
    monkeypatch.setattr(llm, "health", khong_duoc_goi)

    out = ui.llm_status(probe=True)          # kể cả probe cũng không gọi
    assert out["quota_exhausted"] is True
    assert out["tokens_total"] == 56500
    assert "usage limit" in out["detail"]


def test_llm_status_records_the_flag_when_probe_hits_quota(monkeypatch):
    from newsradio import db as dbmod, llm

    con = dbmod.connect(":memory:")
    dbmod.migrate(con)
    monkeypatch.setattr(ui, "connect", lambda *a, **k: con)
    monkeypatch.setattr(ui, "migrate", lambda c: None)
    monkeypatch.setattr(llm, "config", lambda: {"enabled": True, "provider": "command"})
    monkeypatch.setattr(llm, "health", lambda cfg: {
        "ok": False, "quota_exhausted": True, "detail": "You've hit your usage limit"})

    out = ui.llm_status(probe=True)
    assert out["quota_exhausted"] is True
    assert dbmod.get_state(con, "llm_quota_exhausted_at")      # đã ghi lại


def test_refresh_can_run_without_llm(monkeypatch):
    """Ví quota tính theo tháng — phải có đường bấm mà không đốt token."""
    seen = {}
    monkeypatch.setattr(ui, "run_pipeline",
                        lambda with_fetch, use_llm=True, with_write=True,
                               use_fulltext=False: seen.update(
                            fetch=with_fetch, llm=use_llm, write=with_write,
                            full=use_fulltext))
    ui._job.update(running=False, error=None)
    assert ui.start_job(with_fetch=True, use_llm=False) is True
    import time
    for _ in range(50):
        if seen:
            break
        time.sleep(0.02)
    assert seen == {"fetch": True, "llm": False, "write": True, "full": False}
    ui._job["running"] = False


def test_write_run_skips_llm_when_asked(con, tmp_path, monkeypatch):
    from newsradio import llm, write as w
    monkeypatch.setattr(w, "project_root", lambda: tmp_path)
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)

    def khong_duoc_goi(*a, **k):
        raise AssertionError("use_llm=False thì không được gọi LLM")
    monkeypatch.setattr(w, "llm_pass", khong_duoc_goi)

    from tests.test_write import _add, NOW
    _add(con, "Một tin để phát", hotness=5.0, summary="Nội dung sapo đủ dài để đọc.")
    out = w.run(con, now=NOW, use_llm=False)
    assert out["llm_ratio"] == 0.0


def test_three_buttons_map_to_the_right_pipeline_steps(monkeypatch):
    """Quét tin / soạn từ sapo / soạn từ thân bài — ba đường khác nhau."""
    import time
    calls = []
    monkeypatch.setattr(ui, "run_pipeline",
                        lambda with_fetch, use_llm=True, with_write=True,
                               use_fulltext=False: calls.append(
                            (with_fetch, with_write, use_fulltext)))
    for kw in ({"with_fetch": True, "with_write": False},          # 1. quét tin
               {"with_fetch": False, "use_fulltext": False},        # 2a. sapo
               {"with_fetch": False, "use_fulltext": True}):        # 2b. thân bài
        ui._job.update(running=False, error=None)
        assert ui.start_job(**kw) is True
        for _ in range(50):
            if len(calls) == [k for k in range(3)].index(0) + len(calls):
                break
            time.sleep(0.02)
        time.sleep(0.05)
    ui._job["running"] = False
    assert calls == [(True, False, False), (False, True, False), (False, True, True)]
