"""Step 5, trading behavior: average entry price and market categories traded.

Implements FR-14 and FR-15 of docs/specs/trader-ranking.md (#119). It reads
only step 4's output (realized and unrealized PNL per position) plus the
trades behind it, as the spec requires, and keeps the positions behind every
figure (NFR-3).

- FR-14: average entry price = Σ (shares × price) ÷ Σ shares over every buy,
  ignoring sells.
- FR-15: per category, the share of the wallet's total amount spent and the
  total PNL, plus the primary category (largest share of amount spent). A
  market with no category is `Uncategorized`.
- FR-18: with no buys there is nothing to divide, so the average entry price,
  the category shares and the primary category are None, never zero.

Where a market's category comes from is open question Q3 (#115). Until it is
answered, callers pass a market to category mapping in, and tests use fixture
values. FR-15 assumes one category per market, as Q3 notes.

The spec does not say how to break a tie for the primary category; this
module picks the category that comes first alphabetically, so reruns match
(NFR-1). All PNL is before fees: open question Q2 (#107) is still open.
"""
from __future__ import annotations  # allow modern type hints

from collections.abc import Mapping  # results from earlier steps
from dataclasses import dataclass  # plain records
from decimal import Decimal  # exact prices, amounts and ratios (NFR-2)

from services.positions import Position, PositionKey, buy_side, zero  # positions built in #108
from services.realized_pnl import RealizedPnl  # realized PNL from #110
from services.unrealized_pnl import UnrealizedPnl  # unrealized PNL from #111

# The label FR-15 gives a market with no category.
uncategorized = "Uncategorized"


@dataclass(frozen=True)  # a category row describes one moment T
class CategoryMetrics:
    """One category a wallet traded (FR-15), with the positions behind it (NFR-3)."""

    category: str  # category label, or Uncategorized
    amount_spent: Decimal  # Σ shares × price over the wallet's buys in this category
    share_of_amount_spent: Decimal | None  # amount spent here ÷ the wallet's total amount spent; None if that is zero (FR-18)
    total_pnl: Decimal  # realized + unrealized PNL over the wallet's positions in this category
    positions: tuple[PositionKey, ...]  # the positions in this category, sorted


@dataclass(frozen=True)  # metrics describe one moment T
class WalletEntryAndCategories:
    """One proxy wallet's average entry price (FR-14) and market categories (FR-15) as of T."""

    wallet: str  # proxy wallet address
    shares_bought: Decimal  # Σ shares over every buy
    amount_spent: Decimal  # Σ shares × price over every buy (the spec's total amount spent)
    categories: tuple[CategoryMetrics, ...]  # one row per category traded, sorted by category

    @property
    def average_entry_price(self) -> Decimal | None:
        """FR-14: Σ (shares × price) ÷ Σ shares over every buy; None when there are no buys (FR-18)."""
        if self.shares_bought == zero:  # FR-18: nothing to divide
            return None  # empty, never zero
        return self.amount_spent / self.shares_bought  # exact ratio, rounded only for display (NFR-2)

    @property
    def primary_category(self) -> str | None:
        """FR-15: the category with the largest share of amount spent; None when nothing was spent (FR-18)."""
        if self.amount_spent == zero:  # FR-18: no shares to compare
            return None  # empty
        ranked = sorted(self.categories, key=lambda row: (-row.amount_spent, row.category))  # largest spend first, alphabetical on ties
        return ranked[0].category  # the primary category


def buy_totals(position: Position) -> tuple[Decimal, Decimal]:
    """Return (Σ shares, Σ shares × price) over the position's buys, ignoring sells (FR-14)."""
    shares = zero  # shares bought
    spent = zero  # amount spent
    for trade in position.trades:  # trades applied at T, in chain order
        if trade.side == buy_side:  # FR-14: buys only
            shares += trade.shares  # shares
            spent += trade.shares * trade.price  # shares × price per share
    return shares, spent  # both sums


def category_of(market: str, market_categories: Mapping[str, str]) -> str:
    """FR-15: return the market's category, or Uncategorized when it has none."""
    category = market_categories.get(market)  # from the data (Q3), or a fixture until then
    return category if category else uncategorized  # missing or blank is Uncategorized


def wallet_entry_and_categories(
    wallet: str,  # proxy wallet address
    keys: list[PositionKey],  # the wallet's positions, sorted
    positions: Mapping[PositionKey, Position],  # positions from build_positions at T
    realized: Mapping[PositionKey, RealizedPnl],  # realized PNL at the same T
    unrealized: Mapping[PositionKey, UnrealizedPnl],  # unrealized PNL at the same T
    market_categories: Mapping[str, str],  # market id to category (Q3)
) -> WalletEntryAndCategories:
    """Return one wallet's average entry price and categories as of T."""
    shares_bought = zero  # wallet total for FR-14
    amount_spent = zero  # wallet total for FR-14 and FR-15
    by_category: dict[str, dict] = {}  # category to its running sums and positions
    for key in keys:  # every position of the wallet
        shares, spent = buy_totals(positions[key])  # this position's buys
        shares_bought += shares  # FR-14 denominator
        amount_spent += spent  # FR-14 numerator and FR-15 total
        row = by_category.setdefault(  # start the category the first time it is seen
            category_of(positions[key].market, market_categories), {"spent": zero, "pnl": zero, "keys": []}  # empty sums
        )  # end of the lookup
        row["spent"] += spent  # FR-15: amount spent in the category
        row["pnl"] += realized[key].total + unrealized[key].total  # FR-15: total PNL in the category
        row["keys"].append(key)  # for tracing (NFR-3)
    categories = tuple(  # one row per category, sorted so reruns match (NFR-1)
        CategoryMetrics(
            category=category,  # label
            amount_spent=row["spent"],  # amount spent here
            share_of_amount_spent=row["spent"] / amount_spent if amount_spent > zero else None,  # FR-15 share; FR-18 when nothing spent
            total_pnl=row["pnl"],  # PNL here
            positions=tuple(row["keys"]),  # positions here
        )  # end of the row
        for category, row in sorted(by_category.items())  # alphabetical
    )  # end of the rows
    return WalletEntryAndCategories(wallet=wallet, shares_bought=shares_bought, amount_spent=amount_spent, categories=categories)  # the record


def compute_entry_and_categories(
    positions: Mapping[PositionKey, Position],  # positions from build_positions at T
    realized: Mapping[PositionKey, RealizedPnl],  # from compute_realized_pnl at the same T
    unrealized: Mapping[PositionKey, UnrealizedPnl],  # from compute_unrealized_pnl at the same T
    market_categories: Mapping[str, str],  # market id to category, a fixture until Q3 (#115)
) -> dict[str, WalletEntryAndCategories]:
    """Return every wallet's average entry price and market categories as of T, keyed by wallet."""
    missing = (set(positions) - set(realized)) | (set(positions) - set(unrealized))  # every position needs both results
    if missing:  # a position without its step 4 results cannot be totalled
        raise ValueError(f"positions without realized and unrealized PNL: {sorted(missing)}")  # bad call, stop
    keys_by_wallet: dict[str, list[PositionKey]] = {}  # wallet to its positions
    for key, position in positions.items():  # group positions by wallet
        keys_by_wallet.setdefault(position.wallet, []).append(key)  # all of the wallet's positions
    return {  # one record per wallet, positions sorted so reruns match (NFR-1)
        wallet: wallet_entry_and_categories(wallet, sorted(keys), positions, realized, unrealized, market_categories)  # the wallet
        for wallet, keys in keys_by_wallet.items()  # every wallet
    }  # end of the results
