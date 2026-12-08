import sys as _sys, pathlib as _pl
_R = _pl.Path(__file__).resolve().parents[1]  # ROOT_FOR_LAUNCH
if str(_R) not in _sys.path: _sys.path.insert(0, str(_R))
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pytest

from newsradio import db as dbmod


@pytest.fixture
def con(tmp_path):
    c = dbmod.connect(tmp_path / "test.db")
    dbmod.migrate(c)
    yield c
    c.close()


@pytest.fixture(autouse=True)
def llm_off(request, monkeypatch):
    """Test KHÔNG được gọi LLM thật.

    write.run() có tầng viết lại bằng LLM, mà provider đang là Codex CLI với ví
    quota tính theo tháng — để test gọi thật thì mỗi lần chạy pytest là đốt quota
    và test cũng chậm hàng phút. Muốn thử LLM thật thì chạy tay, không qua pytest.
    """
    # test_llm / test_llmwrite tự giả lập subprocess để kiểm tra chính khớp nối,
    # nên phải để chúng yên.
    if request.node.fspath.purebasename in ("test_llm", "test_llmwrite"):
        return
    from newsradio import llm
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: False)

    def khong_duoc_goi(*a, **k):
        raise AssertionError("test không được gọi LLM thật")
    monkeypatch.setattr(llm, "complete_ex", khong_duoc_goi)
    monkeypatch.setattr(llm, "complete", khong_duoc_goi)
