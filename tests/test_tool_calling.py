"""Full tool-calling probe: фейковый клиент g4f, без сети."""

from types import SimpleNamespace as NS

from floop.checker import _parse_text_tool_call, probe_tool_calling


def _resp(content="", tool_calls=None):
    msg = NS(content=content, tool_calls=tool_calls)
    return NS(choices=[NS(message=msg)])


def _tc(name="get_weather", arguments='{"city": "Paris"}', cid="call_1"):
    return NS(id=cid, function=NS(name=name, arguments=arguments))


class FakeClient:
    """chat.completions.create с заданным сценарием поведения."""

    def __init__(self, stage1, followup_text="In Paris it is sunny, 21°C.", forced_error=False):
        self.stage1 = stage1          # callable(kwargs) -> response
        self.followup_text = followup_text
        self.forced_error = forced_error
        self.calls = []
        outer = self

        def create(messages=None, model=None, max_tokens=None, **kwargs):
            outer.calls.append({"messages": messages, "kwargs": kwargs})
            is_followup = any(m.get("role") == "tool" for m in messages) or \
                (messages and "tool returned" in str(messages[-1].get("content", "")))
            if is_followup:
                return _resp(content=outer.followup_text)
            if outer.forced_error and isinstance(kwargs.get("tool_choice"), dict):
                raise RuntimeError("forced tool_choice not supported")
            return outer.stage1(kwargs)

        self.chat = NS(completions=NS(create=create))


def _probe(client):
    return probe_tool_calling("some-model", client_factory=lambda: client)


def test_full_native_roundtrip():
    client = FakeClient(lambda kw: _resp(tool_calls=[_tc()]))
    tc = _probe(client)
    assert tc["level"] == "full"
    assert tc["supported"] is True and tc["mode"] == "native"
    assert tc["tool_name_ok"] and tc["arguments_ok"] and tc["followup_ok"] is True
    assert tc["called_tool"] == "get_weather"
    assert tc["latency_s"] is not None and tc["followup_latency_s"] is not None
    # второй запрос был именно с tool-result
    follow_messages = client.calls[1]["messages"]
    assert any(m.get("role") == "tool" for m in follow_messages)


def test_partial_when_arguments_wrong():
    client = FakeClient(lambda kw: _resp(tool_calls=[_tc(arguments='{"city": "London"}')]))
    tc = _probe(client)
    assert tc["level"] == "partial" and tc["supported"] is True
    assert tc["arguments_ok"] is False and tc["tool_name_ok"] is True
    assert "Paris" in tc["error"]


def test_partial_when_followup_ignores_result():
    client = FakeClient(lambda kw: _resp(tool_calls=[_tc()]), followup_text="I don't know.")
    tc = _probe(client)
    assert tc["level"] == "partial"
    assert tc["followup_ok"] is False


def test_text_only_tool_call():
    text = '[Tool call: get_weather]\nArguments: {"city": "Paris"}'
    client = FakeClient(lambda kw: _resp(content=text))
    tc = _probe(client)
    assert tc["level"] == "text_only" and tc["mode"] == "text"
    assert tc["supported"] is False  # native tool_calls нет
    assert tc["arguments_ok"] is True
    assert tc["followup_ok"] is True


def test_none_when_model_just_answers():
    client = FakeClient(lambda kw: _resp(content="It is warm and sunny in Paris today."))
    tc = _probe(client)
    assert tc["level"] == "none" and tc["supported"] is False
    assert len(client.calls) == 1  # follow-up не гоняли — звать нечего было


def test_forced_fails_then_auto_works():
    client = FakeClient(lambda kw: _resp(tool_calls=[_tc()]), forced_error=True)
    tc = _probe(client)
    assert tc["level"] == "full"
    assert len(client.calls) == 3  # forced(fail) + auto + followup


def test_all_attempts_fail_is_none_not_exception():
    def boom(kw):
        raise ConnectionError("provider down")

    tc = _probe(FakeClient(boom))
    assert tc["level"] == "none"
    assert "provider down" in tc["error"]


def test_bad_client_factory_is_none_not_exception():
    def bad_factory():
        raise RuntimeError("no g4f")

    tc = probe_tool_calling("m", client_factory=bad_factory)
    assert tc["level"] == "unknown"
    assert "no g4f" in tc["error"]


def test_parse_text_tool_call_variants():
    assert _parse_text_tool_call('```json\n{"name": "get_weather", "arguments": {"city": "Paris"}}\n```')["name"] == "get_weather"
    parsed = _parse_text_tool_call('I will call get_weather("Paris") now.')
    assert parsed["name"] == "get_weather" and parsed["arguments"] == {"city": "Paris"}
    assert _parse_text_tool_call("Just a normal answer about Paris weather.") is None
