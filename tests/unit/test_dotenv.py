import os

from certcascade.config.dotenv import load_dotenv


def test_loads_without_overriding(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text('# comment\nCASCADE_T1="abc def"\nexport CASCADE_T2=xyz\nCASCADE_T3=\nbad line\n')
    monkeypatch.delenv("CASCADE_T1", raising=False)
    monkeypatch.setenv("CASCADE_T2", "already")
    names = load_dotenv(p)
    assert names == ["CASCADE_T1"]
    assert os.environ["CASCADE_T1"] == "abc def" and os.environ["CASCADE_T2"] == "already"
    assert "CASCADE_T3" not in os.environ


def test_missing_file_is_noop(tmp_path):
    assert load_dotenv(tmp_path / "nope.env") == []
