from zeus_agent_worker.tracing import Tracer, redact
from zeus_core.settings import LangfuseSettings


class Broken:
    def start_as_current_observation(self, **_):
        raise RuntimeError("langfuse down")

    def flush(self):
        raise RuntimeError("still down")


def test_broken_tracer_never_breaks_a_turn():
    t = Tracer(LangfuseSettings(langfuse_enabled=False), client=Broken())
    with t.span("turn") as span:
        span.update(output="x")  # must not raise
    t.flush()


def test_redaction():
    out = redact({"q": "Call me at (312) 555-0199 or jane.doe@example.com", "n": [1]})
    assert "555-0199" not in out["q"] and "example.com" not in out["q"]
    assert "[phone]" in out["q"] and "[email]" in out["q"] and out["n"] == [1]
