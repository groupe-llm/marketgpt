import json
from datetime import date

from marketgpt_contracts import Action, Decision, MessageReply
from marketgpt_llm import Step, answer, parse_query, reply, reply_events
from marketgpt_market_data import get_market_data
from marketgpt_news import get_news


class HoldLLM:
    """Doublure de test : répond toujours « hold » sans appeler Ollama."""

    def complete(self, messages):
        return json.dumps({"action": "hold", "confidence": 0.5, "justification": "test"})


def test_parse_query_iso_and_fr_dates():
    assert parse_query("SPY au 2025-03-14 ?").as_of == date(2025, 3, 14)
    assert parse_query("SPY le 14/03/2025 ?").as_of == date(2025, 3, 14)


def test_parse_query_horizon():
    assert parse_query("et demain ?", today=date(2025, 1, 2)).horizon_days == 1


def test_end_to_end_with_collected_files():
    d = answer("SPY au 2025-03-14, j'achète ou je vends ?", llm=HoldLLM())
    assert d.ticker == "SPY"
    assert d.as_of == date(2025, 3, 14)
    assert d.action in set(Action)


QUESTION = "SPY au 2025-03-14, j'achète ou je vends ?"


def test_a_market_question_announces_each_step_before_running_it():
    log = []

    class LoggingLLM:
        def complete(self, messages):
            log.append("appel du LLM")
            return HoldLLM().complete(messages)

    def market_fn(ticker, as_of):
        log.append("lecture des cours")
        return get_market_data(ticker, as_of)

    def news_fn(ticker, as_of):
        log.append("lecture des actualités")
        return get_news(ticker, as_of)

    for event in reply_events(QUESTION, llm=LoggingLLM(), market_fn=market_fn, news_fn=news_fn):
        log.append(event if isinstance(event, Step) else type(event).__name__)

    assert log == [
        Step.MARKET, "lecture des cours",
        Step.NEWS, "lecture des actualités",
        Step.MODEL, "appel du LLM",
        "DecisionReply",
    ]  # fmt: skip


def test_an_off_topic_question_has_no_step():
    class Greeting:
        def complete_json(self, messages, schema):
            return json.dumps({"intention": "hors_sujet", "ticker": "SPY", "as_of": ""})

        def complete(self, messages):
            raise AssertionError("pas de décision pour un message hors sujet")

    events = list(reply_events("Hello", llm=Greeting()))
    assert len(events) == 1 and isinstance(events[0], MessageReply)


def test_reply_is_the_last_event():
    events = list(reply_events(QUESTION, llm=HoldLLM()))
    assert events[:-1] == [Step.MARKET, Step.NEWS, Step.MODEL]
    assert events[-1] == reply(QUESTION, llm=HoldLLM())


def test_a_decider_replaces_the_decision_step():
    seen = []

    def decider(query):
        seen.append(query.as_of)
        yield Step.MARKET
        yield Step.MODEL
        yield Decision(
            ticker=query.ticker, as_of=query.as_of, horizon_days=1, action="sell",
            justification="décideur de test", model="test",
        )  # fmt: skip

    class NoDecision(HoldLLM):
        def complete(self, messages):
            raise AssertionError("le client ne doit servir qu'à comprendre la question")

    events = list(reply_events(QUESTION, llm=NoDecision(), decider=decider))
    assert events[:-1] == [Step.MARKET, Step.MODEL]
    assert events[-1].decision.action == Action.SELL and events[-1].decision.model == "test"
    assert seen == [date(2025, 3, 14)]
    assert reply(QUESTION, llm=NoDecision(), decider=decider) == events[-1]


def test_off_topic_questions_never_reach_the_decider():
    class Greeting:
        def complete_json(self, messages, schema):
            return json.dumps({"intention": "hors_sujet", "ticker": "SPY", "as_of": ""})

    def decider(query):
        raise AssertionError("pas de décision pour un message hors sujet")

    events = list(reply_events("Hello", llm=Greeting(), decider=decider))
    assert len(events) == 1 and isinstance(events[0], MessageReply)
