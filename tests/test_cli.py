from atlas_copilot import __version__
from atlas_copilot.cli import build_parser, main


def test_parser_reports_project_version(capsys) -> None:
    parser = build_parser()

    try:
        parser.parse_args(["--version"])
    except SystemExit as exc:
        assert exc.code == 0

    assert capsys.readouterr().out.strip() == f"atlas {__version__}"


def test_main_accepts_no_arguments(monkeypatch) -> None:
    monkeypatch.setattr("sys.argv", ["atlas"])

    main()
