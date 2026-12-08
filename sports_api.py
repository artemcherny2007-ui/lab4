"""Календарь UTC. Приводим ответы двух спортивных API к одному формату."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from time import monotonic

import httpx

from settings import FOOTBALL_TOKEN

OTHER_SPORTS = {"Баскетбол": "Basketball", "Хоккей": "Ice Hockey",
                "Теннис": "Tennis", "Бейсбол": "Baseball"}
SPORTS = ["Футбол", *OTHER_SPORTS]
STATUS = {"TIMED": "по расписанию", "SCHEDULED": "по расписанию",
          "IN_PLAY": "идёт игра", "PAUSED": "перерыв", "FINISHED": "завершён",
          "POSTPONED": "перенесён", "SUSPENDED": "приостановлен",
          "CANCELLED": "отменён", "AWARDED": "технический результат"}
CACHE = {}


class SourceError(Exception):
    """Сообщение об ошибке источника, которое можно показать пользователю."""


@dataclass(frozen=True)
class Event:
    time: str
    sport: str
    league: str
    name: str
    score: str
    status: str

    def describe(self):
        details = " · ".join(filter(None, [self.score, self.status]))
        line = f"{self.time or 'Время уточняется'} · {self.sport} · {self.league}"
        return f"{line}\n{self.name}" + (f" — {details}" if details else "")


def score(home, away):
    # Нулевая ничья — полноценный счёт. Пустые значения означают «нет данных».
    if home in (None, "") or away in (None, ""):
        return ""
    return f"{home}:{away}"


async def football(client, day):
    if not FOOTBALL_TOKEN:
        raise SourceError("заполни FOOTBALL_DATA_TOKEN в .env и перезапусти бота")
    response = await client.get(
        "https://api.football-data.org/v4/matches",
        headers={"X-Auth-Token": FOOTBALL_TOKEN},
        params={"dateFrom": day.isoformat(),
                "dateTo": (day + timedelta(days=1)).isoformat()},
    )
    response.raise_for_status()
    games = []
    for match in response.json()["matches"]:
        start = datetime.fromisoformat(match["utcDate"]).astimezone(timezone.utc)
        if start.date() != day:
            continue
        home = match["homeTeam"].get("name") or "Хозяева уточняются"
        away = match["awayTeam"].get("name") or "Гости уточняются"
        result = match["score"].get("fullTime") or {}
        games.append(Event(start.strftime("%H:%M"), "Футбол",
                           match["competition"]["name"], f"{home} — {away}",
                           score(result.get("home"), result.get("away")),
                           STATUS.get(match["status"], match["status"])))
    return games


async def other_events(client, sport, day):
    response = await client.get(
        "https://www.thesportsdb.com/api/v1/json/123/eventsday.php",
        params={"d": day.isoformat(), "s": OTHER_SPORTS[sport]},
    )
    response.raise_for_status()
    games = []
    for item in response.json()["events"] or []:
        clock = (item.get("strTime") or "").split(":")
        time = f"{clock[0].zfill(2)}:{clock[1][:2]}" if len(clock) >= 2 else ""
        games.append(Event(time, sport, item.get("strLeague") or "Турнир",
                           item.get("strEvent") or "Событие",
                           score(item.get("intHomeScore"),
                                 item.get("intAwayScore")),
                           item.get("strStatus") or ""))
    return games


async def fetch(client, sport, day):
    # Повторный просмотр одним или несколькими пользователями экономит квоту.
    key = sport, day
    if key in CACHE and monotonic() < CACHE[key][0]:
        return CACHE[key][1]
    try:
        if sport == "Футбол":
            games = await football(client, day)
        else:
            games = await other_events(client, sport, day)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 429:
            raise SourceError("лимит запросов, попробуй через минуту") from None
        if sport == "Футбол" and status in (401, 403):
            raise SourceError("проверь ключ football-data.org и доступ "
                              "тарифа к этой дате") from None
        raise SourceError(f"сервис вернул ошибку HTTP {status}") from None
    except (httpx.RequestError, ValueError, KeyError, TypeError, AttributeError):
        raise SourceError("сервис не ответил или прислал неполные данные") from None
    if len(CACHE) >= 128:
        CACHE.clear()
    CACHE[key] = monotonic() + 60, games
    return games


async def events_for(day, selection):
    sports = SPORTS if selection == "Все виды" else [selection]
    async with httpx.AsyncClient(timeout=12) as client:
        results = await asyncio.gather(*(fetch(client, s, day) for s in sports),
                                       return_exceptions=True)
    games, errors = [], []
    for sport, result in zip(sports, results):
        if isinstance(result, SourceError):
            errors.append(f"{sport}: {result}.")
        elif isinstance(result, BaseException):
            raise result
        else:
            games.extend(result)
    games.sort(key=lambda g: (g.time or "99:99", g.sport, g.league, g.name))
    return games, errors
