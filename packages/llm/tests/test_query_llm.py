"""Compréhension de la question par le LLM, avec repli sur les règles simples."""

import json
from datetime import date

from marketgpt_contracts import Action, DecisionReply, MessageReply
from marketgpt_decision import DECISION_SCHEMA
from marketgpt_llm import Intent, LLMUnavailableError, answer, parse_query, reply, understand
from marketgpt_llm.query_parser import MAX_REACTION_CHARS, QUERY_SCHEMA

TODAY = date(2026, 12, 4)  # un vendredi
OFF_TOPIC = {"intention": "hors_sujet", "ticker": "SPY", "as_of": "", "horizon_days": 0}


class StructuredLLM:
    """Faux client « à la Ollama » : réponse fixe pour la question, décision fixe ensuite."""

    def __init__(self, fields, decision=None):
        self.fields = fields
        self.decision = decision or {
            "action": "buy",
            "confidence": 0.6,
            "justification": "Tendance haussière.",
            "key_factors": ["return_20d"],
        }
        self.prompts = []
        self.decisions = 0

    def complete_json(self, messages, schema):
        if schema == DECISION_SCHEMA:
            return self.complete(messages)
        assert schema == QUERY_SCHEMA
        self.prompts.append(messages[0]["content"])
        return self.fields if isinstance(self.fields, str) else json.dumps(self.fields)

    def complete(self, messages):
        self.decisions += 1
        return json.dumps(self.decision)


def test_relative_date_and_horizon_from_the_llm():
    llm = StructuredLLM({"ticker": "SPY", "as_of": "2026-12-03", "horizon_days": 1})
    q = parse_query("Le S&P 500 hier, j'achète pour demain ?", TODAY, llm=llm)
    assert (q.ticker, q.as_of, q.horizon_days) == ("SPY", date(2026, 12, 3), 1)
    assert "2026-12-04 (vendredi)" in llm.prompts[0]


def test_explicit_date_wins_over_the_llm():
    llm = StructuredLLM({"ticker": "SPY", "as_of": "2026-01-01", "horizon_days": 5})
    assert parse_query("SPY au 2025-06-12 ?", TODAY, llm=llm).as_of == date(2025, 6, 12)
    assert parse_query("SPY le 12/06/2025 ?", TODAY, llm=llm).as_of == date(2025, 6, 12)


def test_empty_fields_fall_back_to_rules():
    llm = StructuredLLM({"ticker": "SPY", "as_of": "", "horizon_days": 0})
    q = parse_query("Et sur un mois ?", TODAY, llm=llm)
    assert (q.as_of, q.horizon_days) == (TODAY, 20)


def test_unusable_answers_fall_back_to_rules():
    for fields in (
        "pas du json",
        "[1, 2]",
        {"ticker": "AAPL", "as_of": "hier", "horizon_days": 99},
        {"ticker": "SPY", "as_of": "2026-13-40", "horizon_days": True},
    ):
        q = parse_query("Que faire demain ?", TODAY, llm=StructuredLLM(fields))
        assert (q.ticker, q.as_of, q.horizon_days) == ("SPY", TODAY, 1)


def test_future_dates_are_brought_back_to_today():
    llm = StructuredLLM({"ticker": "SPY", "as_of": "2026-12-07", "horizon_days": 5})
    assert parse_query("SPY lundi prochain ?", TODAY, llm=llm).as_of == TODAY
    assert parse_query("SPY au 2027-01-15 ?", TODAY).as_of == TODAY


def test_impossible_explicit_date_is_ignored():
    assert parse_query("SPY au 2025-02-30 ?", TODAY).as_of == TODAY


def test_answer_uses_one_client_for_both_steps():
    llm = StructuredLLM({"ticker": "SPY", "as_of": "2026-11-27", "horizon_days": 5})
    decision = answer("Le S&P vendredi dernier ?", today=TODAY, llm=llm)
    assert decision.as_of == date(2026, 11, 27) and decision.action == Action.BUY
    assert len(llm.prompts) == 1


def test_intent_comes_first_in_the_schema():
    assert next(iter(QUERY_SCHEMA["properties"])) == "intention"
    assert QUERY_SCHEMA["properties"]["intention"]["enum"] == [
        "decision",
        "hors_perimetre",
        "hors_sujet",
    ]


def test_greeting_gets_a_message_and_no_decision():
    llm = StructuredLLM(OFF_TOPIC)
    out = reply("Hello", today=TODAY, llm=llm)
    assert isinstance(out, MessageReply) and "S&P 500" in out.text and "SPY au" in out.text
    assert llm.decisions == 0


def test_other_asset_gets_the_scope_message():
    llm = StructuredLLM(
        {"intention": "hors_perimetre", "ticker": "SPY", "as_of": "", "horizon_days": 5}
    )
    out = reply("Et Apple, j'achète ?", today=TODAY, llm=llm)
    assert isinstance(out, MessageReply) and "uniquement" in out.text
    assert llm.decisions == 0


def test_market_question_gets_a_decision():
    llm = StructuredLLM({"intention": "decision", "ticker": "SPY", "as_of": "", "horizon_days": 1})
    out = reply("On fait quoi pour demain ?", today=TODAY, llm=llm)
    assert isinstance(out, DecisionReply) and out.decision.horizon_days == 1
    assert llm.decisions == 1


def test_missing_or_unknown_intent_means_decision():
    for intention in (None, "salut", 3):
        fields = {"intention": intention, "ticker": "SPY", "as_of": "", "horizon_days": 0}
        assert understand("SPY ?", TODAY, llm=StructuredLLM(fields)).intent is Intent.DECISION


class PlainLLM:
    """Client sans `complete_json` : il ne sait pas classer l'intention."""

    def complete(self, messages):
        return json.dumps({"action": "hold", "confidence": 0.5, "justification": "test"})


def test_without_structured_llm_everything_is_a_decision():
    assert understand("Hello", TODAY, llm=PlainLLM()).intent is Intent.DECISION
    assert isinstance(reply("Hello", today=TODAY, llm=PlainLLM()), DecisionReply)


def test_the_llm_sentence_opens_the_message():
    llm = StructuredLLM({**OFF_TOPIC, "reponse": "Je ne peux pas te renseigner sur la météo"})
    out = reply("Quel temps fait-il ?", today=TODAY, llm=llm)
    assert out.text.startswith("Je ne peux pas te renseigner sur la météo. Je suis un assistant")
    assert "SPY au" in out.text


def test_unusable_sentences_fall_back_to_the_fixed_text():
    fixed = reply("Hello", today=TODAY, llm=StructuredLLM(OFF_TOPIC)).text
    assert fixed.startswith("Bonjour ! Je suis")
    for sentence in ("", "   ", 42, None, "x" * (MAX_REACTION_CHARS + 1)):
        llm = StructuredLLM({**OFF_TOPIC, "reponse": sentence})
        assert reply("Hello", today=TODAY, llm=llm).text == fixed


def test_sentence_is_kept_on_one_line():
    llm = StructuredLLM({**OFF_TOPIC, "reponse": "Avec plaisir !\n\n  Bonne soirée"})
    assert understand("Merci !", TODAY, llm=llm).reaction == "Avec plaisir ! Bonne soirée."


def test_sentence_is_ignored_for_market_questions():
    fields = {"intention": "decision", "ticker": "SPY", "as_of": "", "horizon_days": 1}
    out = reply("Et demain ?", today=TODAY, llm=StructuredLLM({**fields, "reponse": "Salut"}))
    assert isinstance(out, DecisionReply)


def test_answer_still_always_decides():
    llm = StructuredLLM(OFF_TOPIC)
    assert answer("Hello", today=TODAY, llm=llm).ticker == "SPY"


def test_explicit_index_decision_skips_the_extraction_call():
    llm = StructuredLLM(OFF_TOPIC)  # would classify as off-topic if it were asked
    out = reply("SPY au 2025-06-03, j'achète ou je vends ?", today=TODAY, llm=llm)
    assert isinstance(out, DecisionReply) and out.decision.as_of == date(2025, 6, 3)
    assert llm.prompts == [] and llm.decisions == 1


def test_other_asset_with_a_date_still_asks_the_llm():
    llm = StructuredLLM(
        {"intention": "hors_perimetre", "ticker": "SPY", "as_of": "", "horizon_days": 5}
    )
    out = reply("Tesla au 2025-06-03, je vends ?", today=TODAY, llm=llm)
    assert isinstance(out, MessageReply) and len(llm.prompts) == 1 and llm.decisions == 0


def test_an_unreachable_llm_falls_back_to_rules():
    class Down:
        def complete_json(self, messages, schema):
            raise LLMUnavailableError("Ollama injoignable")

    understood = understand("SPY au 12/06/2025 ?", TODAY, llm=Down())
    assert understood.intent is Intent.DECISION
    assert understood.query.as_of == date(2025, 6, 12)
