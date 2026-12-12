"""Data models and quota formatting logic matching LocalQuota macOS."""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from typing import Any


@dataclass
class Limit:
    pct: float
    reset: float | None = None

    def valid(self, now: float) -> bool:
        return self.reset is None or self.reset > now

    @property
    def percentage(self) -> str:
        if 0 < self.pct < 1:
            return "<1%"
        if 99 < self.pct < 100:
            return ">99%"
        rounded = int(math.floor(self.pct + 0.5)) if self.pct >= 0 else 0
        return f"{rounded}%"

    def summary(self, now: float) -> str:
        return self.percentage if self.valid(now) else "待更新"

    def detail(self, now: float) -> str:
        if self.reset is None:
            return "暂无时间"
        if self.reset <= now:
            return "待更新"
        m = max(1, int(math.ceil((self.reset - now) / 60.0)))
        if m >= 1440:
            return f"{m // 1440}天{(m % 1440) // 60}时后"
        if m >= 60:
            return f"{m // 60}时{m % 60}分后"
        return f"{m}分后"

    def tooltip(self) -> str:
        if self.reset is None:
            return "没有可用的重置时间"
        t = dt.datetime.fromtimestamp(self.reset)
        return "重置时间  " + t.strftime("%Y/%m/%d %H:%M")

    def to_dict(self) -> dict[str, Any]:
        return {"pct": self.pct, "reset": self.reset}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Limit | None:
        if not isinstance(data, dict):
            return None
        pct = data.get("pct")
        if not isinstance(pct, (int, float)):
            return None
        reset = data.get("reset")
        if reset is not None and not isinstance(reset, (int, float)):
            reset = None
        return cls(pct=float(pct), reset=float(reset) if reset is not None else None)


@dataclass
class Pair:
    short: Limit | None
    week: Limit | None
    at: float
    source: str | None = None

    def delayed(self, now: float, interval: int) -> bool:
        return self.source == "web" and interval > 0 and (now - self.at) > float(interval * 60 + 300)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "short": self.short.to_dict() if self.short else None,
            "week": self.week.to_dict() if self.week else None,
            "at": self.at,
        }
        if self.source is not None:
            out["source"] = self.source
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Pair | None:
        if not isinstance(data, dict):
            return None
        at = data.get("at")
        if not isinstance(at, (int, float)):
            return None
        return cls(
            short=Limit.from_dict(data.get("short")),
            week=Limit.from_dict(data.get("week")),
            at=float(at),
            source=data.get("source") if isinstance(data.get("source"), str) else None,
        )


@dataclass
class WebAccount:
    account: str
    label: str
    slot: int
    enabled: bool
    pair: Pair | None = None
    issue: str | None = None
    issue_at: float = 0.0


def card_titles(accounts: list[WebAccount]) -> dict[str, str]:
    cards = {"codex": "Codex", "antigravity": "Antigravity"}
    if not accounts:
        cards["gemini"] = "Gemini App"
    for row in accounts:
        if row.enabled:
            cards["web:" + row.account] = "Gemini · " + row.label
    cards["claude"] = "Claude"
    return cards


def reconcile_cards(cards: dict[str, str], selection: object) -> set[str]:
    """Keep stable account IDs. A previously empty Gemini slot follows the first binding."""
    if not isinstance(selection, (set, list, tuple)):
        return set()
    ids = {key for key in selection if isinstance(key, str)}
    kept = ids.intersection(cards)
    if "gemini" in ids:
        first = next((k for k in cards if k.startswith("web:")), None)
        if first:
            kept.add(first)
    elif "gemini" in cards and any(k.startswith("web:") for k in ids):
        kept.add("gemini")
    return kept


def visible_cards(cards: dict[str, str], selection: object) -> set[str]:
    if selection == ["*"]:
        return set(cards)
    return reconcile_cards(cards, selection) or (set(cards) - {"claude"})
