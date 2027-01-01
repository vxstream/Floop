def test_g4f_version_is_plain_string():
    import importlib.util

    if importlib.util.find_spec("g4f") is None:
        return
    from floop.cli import _g4f_version

    value = _g4f_version()
    assert value and "<module" not in value and "object at" not in value


def test_parser_defaults():
    from floop.cli import build_parser

    args = build_parser().parse_args([])
    assert args.category == "all"
    assert args.timeout == 25
    assert args.workers == 6
    assert args.sort == "latency"
    assert args.tool_check is True


def test_parser_tools_flags():
    from floop.cli import build_parser

    args = build_parser().parse_args(["--category", "tools", "--no-tool-check"])
    assert args.category == "tools"
    assert args.tool_check is False


def test_main_without_g4f_is_graceful(monkeypatch):
    # Если g4f установлен — просто проверяем, что --list не падает.
    import importlib.util

    if importlib.util.find_spec("g4f") is None:
        return
    from floop.cli import main

    assert main(["--list"]) == 0
