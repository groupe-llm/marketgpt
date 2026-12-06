"""Financial-news sentiment scoring with FinBERT."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from .models import NewsItem, ScoredNews, SentimentScore

DEFAULT_MODEL = "ProsusAI/finbert"


class SentimentAnalysisError(RuntimeError):
    """FinBERT could not score a headline safely."""


@lru_cache(maxsize=2)
def _load_pipeline(model_name: str, device: int) -> Any:
    """Load and cache the Hugging Face pipeline on first use."""
    try:
        from transformers import pipeline
    except ImportError as exc:
        raise SentimentAnalysisError(
            "FinBERT requires 'transformers' and a PyTorch installation"
        ) from exc
    try:
        return pipeline(
            task="text-classification",
            model=model_name,
            tokenizer=model_name,
            top_k=None,
            device=device,
        )
    except Exception as exc:
        raise SentimentAnalysisError(
            f"Unable to load FinBERT model {model_name!r}"
        ) from exc


class FinBERTSentimentAnalyzer:
    """Score financial headlines with ``ProsusAI/finbert``."""

    def __init__(
            self, model_name: str = DEFAULT_MODEL, *, device: int = -1, max_characters: int = 2_000
    ) -> None:
        if not model_name.strip():
            raise ValueError("model_name must not be empty")
        if max_characters < 1:
            raise ValueError("max_characters must be positive")
        self.model_name = model_name
        self.device = device
        self.max_characters = max_characters

    def score(self, item: NewsItem) -> SentimentScore:
        """Return normalized FinBERT probabilities for one news item."""
        text = item.headline + (f". {item.summary}" if item.summary else "")
        try:
            output = _load_pipeline(self.model_name, self.device)(
                text[: self.max_characters]
            )
        except SentimentAnalysisError:
            raise
        except Exception as exc:
            raise SentimentAnalysisError("FinBERT failed to score the news item") from exc

        predictions = output[0] if output and isinstance(output[0], list) else output
        probabilities = {"positive": 0.0, "neutral": 0.0, "negative": 0.0}
        for prediction in predictions if isinstance(predictions, list) else []:
            if not isinstance(prediction, dict):
                continue
            label = str(prediction.get("label", "")).lower()
            score = prediction.get("score")
            if label in probabilities and isinstance(score, (int, float)):
                probabilities[label] = float(score)

        total = sum(probabilities.values())
        if total <= 0.0:
            raise SentimentAnalysisError("FinBERT returned no usable sentiment labels")
        return SentimentScore(
            positive=probabilities["positive"] / total,
            neutral=probabilities["neutral"] / total,
            negative=probabilities["negative"] / total,
            model_version=self.model_name,
        )

    def score_news(self, item: NewsItem) -> ScoredNews:
        """Return the article together with its FinBERT sentiment."""
        return ScoredNews(item=item, sentiment=self.score(item))

