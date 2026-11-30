"""Make the synthetic demo dataset in tests/fixtures/demo_dataset.json (#196).

Until SonarX data is mapped (#103), the dashboard needs enough made up
wallets to fill a top 100 and to measure page load "on our demo data"
(docs/specs/dashboard.md NFR-1, OQ-6). Every figure here is invented. The
dataset is NOT a sample of Polymarket and must never be cited as one.

Run from prototype/:
    python tests/fixtures/make_demo_dataset.py           # rewrite the fixture
    python tests/fixtures/make_demo_dataset.py --check   # exit 1 if the fixture is out of date

What it makes, sized against spec_config in src/app/run_pipeline.py
(10 distinct markets, 30 trades, 1,000 USD spent, top 100):
- 40 markets in 6 categories: 30 resolved during the year, 10 still open at T.
- 152 wallets: 120 that pass every ROI threshold (4 large winners, 4 large
  losers, 2 with a sale of shares bought before the window, so incomplete
  under FR-5, and 110 ordinary), 30 small wallets that each fail exactly one
  threshold (10 per threshold), plus wallet W from the position spec's worked
  example, re-addressed to the dashboard demo's 0x2222... address.
- About 6,000 trades between T minus 365 days and T, so the 7, 30, 90 day
  and all time windows hold different trades.

A fixed seed and drawing each wallet again until it fits its profile make the
file the same on every run. Prices and amounts are written as text so they
stay exact Decimals (pnl-calculation NFR-2).
"""
from __future__ import annotations  # allow modern type hints

import argparse  # --check
import json  # read the worked example, write the fixture
import random  # seeded draws
import sys  # exit codes
from dataclasses import dataclass  # plain records
from datetime import datetime, timedelta, timezone  # trade and resolution times
from decimal import ROUND_HALF_UP, Decimal  # exact prices and amounts
from pathlib import Path  # files next to this script

fixtures_dir = Path(__file__).resolve().parent  # prototype/tests/fixtures
output_path = fixtures_dir / "demo_dataset.json"  # the fixture this script writes
worked_example_path = fixtures_dir / "pnl_worked_example.json"  # source of wallet W

seed = 196  # this issue's number, fixed so the file never changes between runs
as_of = datetime(2026, 11, 28, tzinfo=timezone.utc)  # T for the demo
window_start = as_of - timedelta(days=365)  # the 12 month window (project-context.md)
w_address = "0x" + "2" * 40  # wallet W's address in src/app/demo_data.py
categories = ("Politics", "Sports", "Crypto", "Economics", "Culture", "Science")  # made up labels
market_count = 40  # markets in the dataset
open_market_count = 10  # of those, still open at T

# The ROI thresholds the profiles are built around; keep in step with spec_config.
min_markets = 10  # distinct markets
min_trades = 30  # trades
min_spent = Decimal("1000")  # total amount spent

# Polygon makes a block about every 2 seconds; block numbers follow block time.
first_block = 64_000_000  # block number at window_start, made up
seconds_per_block = 2  # Polygon's approximate block time

cent = Decimal("0.01")  # price precision


@dataclass(frozen=True)
class Market:
    """One made up market and how its YES price moves."""

    market_id: str  # D01 to D40
    category: str  # one of the labels above
    opened_at: datetime  # first time a trade can happen
    resolved_at: datetime | None  # None when still open at T
    yes_start: float  # YES price when the market opens
    yes_end: float  # YES price it drifts to: near 1 or 0 if resolved, the price at T if open

    @property
    def closes_at(self) -> datetime:
        """Last time a trade can happen: the resolution, or T for an open market."""
        return self.resolved_at or as_of

    @property
    def yes_wins(self) -> bool:
        """True when YES is (or, for an open market, is drifting to be) the valuable side."""
        return self.yes_end > self.yes_start if self.resolved_at is None else self.yes_end > 0.5

    def yes_price(self, when: datetime, rng: random.Random) -> float:
        """YES price at a time: a curve from the start price to the end price, with noise."""
        span = (self.closes_at - self.opened_at).total_seconds()  # how long the market trades
        progress = min(max((when - self.opened_at).total_seconds() / span, 0.0), 1.0)  # 0 at open, 1 at close
        price = self.yes_start + (self.yes_end - self.yes_start) * progress ** 1.5  # slow then faster drift
        return price + rng.uniform(-0.04, 0.04)  # trade to trade noise

    def token(self, yes: bool) -> str:
        """Return the outcome token id for one side."""
        return f"{self.market_id}_{'YES' if yes else 'NO'}"


@dataclass(frozen=True)
class Profile:
    """How one kind of wallet trades."""

    name: str  # label written to the fixture
    markets: tuple[int, int]  # distinct markets, inclusive range
    trades: tuple[int, int]  # trades, inclusive range
    shares: tuple[int, int]  # shares per buy, inclusive range
    skill: tuple[float, float]  # chance of buying the side that wins
    passes: bool  # True when the wallet must pass every ROI threshold
    fails: str | None = None  # the one threshold a failing wallet misses: markets, trades or spent


profiles = (  # count, profile
    (110, Profile("ordinary", (11, 16), (32, 60), (40, 200), (0.35, 0.65), passes=True)),
    (4, Profile("large_winner", (11, 16), (40, 60), (300, 900), (0.85, 0.92), passes=True)),
    (4, Profile("large_loser", (11, 16), (40, 60), (300, 900), (0.08, 0.15), passes=True)),
    (2, Profile("incomplete", (11, 14), (32, 45), (40, 200), (0.35, 0.65), passes=True)),
    (10, Profile("fails_markets", (4, 8), (32, 45), (60, 250), (0.3, 0.7), passes=False, fails="markets")),
    (10, Profile("fails_trades", (10, 12), (12, 24), (200, 500), (0.3, 0.7), passes=False, fails="trades")),
    (10, Profile("fails_spent", (11, 14), (32, 40), (2, 8), (0.3, 0.7), passes=False, fails="spent")),
)


def price_text(value: float) -> str:
    """Clamp a price to 0.02 to 0.98 and write it to the cent."""
    clamped = min(max(value, 0.02), 0.98)  # never a free or a certain share
    return str(Decimal(repr(clamped)).quantize(cent, rounding=ROUND_HALF_UP))  # exact text


def random_time(rng: random.Random, start: datetime, end: datetime) -> datetime:
    """Return a whole second between start and end."""
    return start + timedelta(seconds=rng.randrange(int((end - start).total_seconds())))


def make_markets(rng: random.Random) -> list[Market]:
    """Make 40 markets: 30 that resolve inside the window, 10 still open at T."""
    markets = []
    for index in range(market_count):
        market_id = f"D{index + 1:02d}"  # D01 to D40, apart from the worked example's M1 and M2
        category = categories[index % len(categories)]  # every category gets several markets
        yes_start = rng.uniform(0.25, 0.75)  # opening YES price
        if index < market_count - open_market_count:  # resolved during the year
            opened_at = random_time(rng, window_start, as_of - timedelta(days=60))  # open early enough to trade
            resolved_at = min(opened_at + timedelta(days=rng.randint(20, 120)), as_of - timedelta(days=2))  # before T
            yes_end = 0.97 if rng.random() < 0.5 else 0.03  # drifts toward the winning side
        else:  # still open at T, so its positions carry unrealized PNL
            opened_at = random_time(rng, as_of - timedelta(days=120), as_of - timedelta(days=20))  # recent markets
            resolved_at = None
            yes_end = rng.uniform(0.15, 0.85)  # where the price stands at T
        markets.append(Market(market_id, category, opened_at, resolved_at, yes_start, yes_end))
    return markets


def wallet_trades(rng: random.Random, wallet: str, profile: Profile, markets: list[Market]) -> list[dict]:
    """Draw one wallet's trades for its profile; may not fit, so the caller checks."""
    chosen = rng.sample(markets, rng.randint(*profile.markets))  # distinct markets this wallet trades
    total = max(rng.randint(*profile.trades), len(chosen))  # at least one trade per market
    per_market = [1] * len(chosen)  # one trade each, then spread the rest
    for _ in range(total - len(chosen)):
        per_market[rng.randrange(len(chosen))] += 1
    skill = rng.uniform(*profile.skill)  # this wallet's chance of picking the winning side
    rows = []
    for position_index, (market, count) in enumerate(zip(chosen, per_market)):
        yes = market.yes_wins if rng.random() < skill else not market.yes_wins  # which side it buys
        token = market.token(yes)
        times = sorted(random_time(rng, market.opened_at, market.closes_at) for _ in range(count))  # in time order
        held = 0  # shares held in this position
        sells_first = profile.name == "incomplete" and position_index == 0  # FR-5: sold shares bought before the window
        for trade_index, when in enumerate(times):
            yes_price = market.yes_price(when, rng)
            price = price_text(yes_price if yes else 1 - yes_price)  # the side's price
            if sells_first and trade_index == 0:  # no lot to match, so the position is incomplete
                side, shares = "sell", rng.randint(*profile.shares)
            elif held > 0 and trade_index > 0 and rng.random() < 0.3:  # take some profit or cut losses
                side, shares = "sell", max(1, int(held * rng.uniform(0.3, 1.0)))
            else:
                side, shares = "buy", rng.randint(*profile.shares)
            held = held + shares if side == "buy" else max(held - shares, 0)  # never below zero (FR-5)
            rows.append({
                "wallet": wallet, "market": market.market_id, "outcome_token": token, "side": side,
                "shares": str(shares), "price": price, "block_time": when,
            })
    return rows


def thresholds(rows: list[dict]) -> dict[str, bool]:
    """Return which ROI thresholds a wallet's trades pass, counted as pnl_ranking.build_wallet_summaries counts them."""
    spent = sum((Decimal(r["shares"]) * Decimal(r["price"]) for r in rows if r["side"] == "buy"), Decimal("0"))
    return {
        "markets": len({r["market"] for r in rows}) >= min_markets,
        "trades": len(rows) >= min_trades,
        "spent": spent >= min_spent,
    }


def fits(rows: list[dict], profile: Profile) -> bool:
    """True when the drawn trades match the profile: all thresholds pass, or exactly the named one fails."""
    passed = thresholds(rows)
    if profile.passes:
        return all(passed.values())
    return not passed[profile.fails] and all(ok for name, ok in passed.items() if name != profile.fails)


def worked_example_w() -> tuple[list[dict], list[dict]]:
    """Return wallet W's trades and its markets' resolutions from the worked example, re-addressed."""
    data = json.loads(worked_example_path.read_text(encoding="utf-8"))
    trades = [{**row, "wallet": w_address, "block_time": datetime.fromisoformat(row["block_time"])} for row in data["trades"]]
    return trades, data["resolutions"]


def build() -> dict:
    """Return the whole dataset as a dict ready to write."""
    rng = random.Random(seed)  # the only source of randomness
    markets = make_markets(rng)
    trades, wallet_profiles = [], {}
    for count, profile in profiles:
        for _ in range(count):
            wallet = f"0x{rng.getrandbits(160):040x}"  # a valid looking proxy wallet address
            while True:  # draw again until the wallet fits its profile; deterministic under the seed
                rows = wallet_trades(rng, wallet, profile, markets)
                if fits(rows, profile):
                    break
            trades.extend(rows)
            wallet_profiles[wallet] = profile.name
    w_trades, w_resolutions = worked_example_w()
    trades.extend(w_trades)
    wallet_profiles[w_address] = "worked_example_w"

    trades.sort(key=lambda row: (row["block_time"], row["wallet"], row["market"]))  # stable: W keeps its own order
    last_block, log_index = None, 0
    for row in trades:  # block number from block time; log index counts trades in the same block
        block = first_block + int((row["block_time"] - window_start).total_seconds()) // seconds_per_block
        log_index = log_index + 1 if block == last_block else 0
        last_block = block
        row["block_number"], row["log_index"] = block, log_index
        row["block_time"] = row["block_time"].isoformat()

    resolutions = [
        {
            "market": m.market_id,
            "resolved_at": m.resolved_at.isoformat(),
            "payout_per_share": {m.token(True): "1.00" if m.yes_wins else "0.00", m.token(False): "0.00" if m.yes_wins else "1.00"},
        }
        for m in markets if m.resolved_at is not None
    ] + w_resolutions
    latest_prices = {}
    for m in markets:
        if m.resolved_at is None:  # open markets need a mark for their positions (FR-12)
            yes = Decimal(price_text(m.yes_end))
            latest_prices[m.token(True)], latest_prices[m.token(False)] = str(yes), str(Decimal("1.00") - yes)
    market_categories = {m.market_id: m.category for m in markets} | {"M1": "Politics", "M2": "Crypto"}

    column_order = ("wallet", "market", "outcome_token", "side", "shares", "price", "block_number", "log_index", "block_time")
    return {
        "_source": "Synthetic demo data made by tests/fixtures/make_demo_dataset.py (#196, seed 196). Every wallet, market, "
                   "price and trade is invented; it is not Polymarket or SonarX data. Wallet W's trades are the position "
                   "spec's worked example, re-addressed to the dashboard demo's 0x2222... address.",
        "as_of": as_of.isoformat(),
        "window_start": window_start.isoformat(),
        "_latest_prices_source": "The made up YES price at T for each open market, and 1 minus it for NO; a stand in "
                                 "until open question Q3 (#107) says where latest prices come from.",
        "latest_prices": latest_prices,
        "market_categories": market_categories,
        "wallet_profiles": wallet_profiles,
        "resolutions": resolutions,
        "trades": [{key: row[key] for key in column_order} for row in trades],
    }


def render(data: dict) -> str:
    """Write the dataset as JSON with one trade or resolution per line, so diffs stay readable."""
    lines = ["{"]
    items = list(data.items())
    for position, (key, value) in enumerate(items):
        comma = "," if position < len(items) - 1 else ""
        if isinstance(value, list):
            body = ",\n".join("    " + json.dumps(element, separators=(", ", ": ")) for element in value)
            lines.append(f"  {json.dumps(key)}: [\n{body}\n  ]{comma}")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value, indent=None, separators=(', ', ': '))}{comma}")
    lines.append("}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write the fixture, or with --check report whether it is up to date."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if demo_dataset.json differs from what this script makes")
    args = parser.parse_args(argv)
    text = render(build())
    if args.check:
        current = output_path.read_text(encoding="utf-8") if output_path.exists() else ""
        if current != text:
            print(f"{output_path.name} is out of date: run python tests/fixtures/make_demo_dataset.py", file=sys.stderr)
            return 1
        print(f"{output_path.name} is current")
        return 0
    output_path.write_text(text, encoding="utf-8")
    data = json.loads(text)
    print(f"wrote {output_path.name}: {len(data['wallet_profiles'])} wallets, {len(data['market_categories'])} markets, "
          f"{len(data['trades'])} trades, {len(data['latest_prices']) // 2} open markets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
