import pytest

from satlint import __version__
from satlint.cli import main


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"satlint {__version__}"


def test_no_command_prints_help(capsys):
    assert main([]) == 0
    assert "usage: satlint" in capsys.readouterr().out
