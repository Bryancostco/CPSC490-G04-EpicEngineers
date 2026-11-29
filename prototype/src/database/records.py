"""Turn the extract's rows into the records the PNL pipeline uses (#179).

`database.extract` returns plain dicts keyed by upper case column names
(WALLET, MARKET, ...). The PNL steps (#108 to #111) take `Trade` and
`Resolution` records. This module is the bridge between them: it keeps every
number an exact `Decimal` (pnl-calculation NFR-2) and stops on any row it
cannot convert safely instead of guessing.
"""
from __future__ import annotations  # allow modern type hints

import json  # payout maps can arrive as JSON text from OBJECT or VARIANT columns
from collections.abc import Iterable, Mapping  # input row types
from datetime import datetime  # block and resolution times
from decimal import Decimal, InvalidOperation  # exact numbers and their parse error

from services.positions import Trade  # the trade record built in #108
from services.resolutions import Resolution  # the resolution record built in #109

trade_sides = {"buy": "buy", "sell": "sell"}  # accepted side values after lower casing


class RecordConversionError(ValueError):
    """A row from the extract could not be turned into a record without guessing."""


def to_decimal(value: object, column: str) -> Decimal:
    """Return value as an exact Decimal, refusing anything that is not a number."""
    if isinstance(value, bool):  # bool is an int subclass but never a valid amount
        raise RecordConversionError(f"{column} is a boolean, not a number")  # stop loudly
    if isinstance(value, Decimal):  # the connector returns NUMBER columns as Decimal
        return value  # already exact
    if isinstance(value, int):  # whole numbers are exact
        return Decimal(value)  # widen to Decimal
    if isinstance(value, float):  # FLOAT columns come back as Python floats
        return Decimal(repr(value))  # repr is the shortest exact round trip, the value Snowflake displays
    if isinstance(value, str):  # numbers stored or cast as text
        try:  # text may not be a number at all
            return Decimal(value.strip())  # parse the text exactly
        except InvalidOperation as error:  # not a number
            raise RecordConversionError(f"{column} is not a number: {value!r}") from error  # stop loudly
    raise RecordConversionError(f"{column} has unsupported type {type(value).__name__}")  # None or anything else


def to_aware_datetime(value: object, column: str) -> datetime:
    """Return value as a timezone aware datetime, refusing naive times."""
    if isinstance(value, str):  # ISO text, as in the fixtures
        value = datetime.fromisoformat(value)  # parse it
    if not isinstance(value, datetime):  # anything else is unusable
        raise RecordConversionError(f"{column} is not a time: {value!r}")  # stop loudly
    if value.tzinfo is None:  # comparing naive and aware times would be wrong
        raise RecordConversionError(f"{column} has no time zone: {value!r}")  # stop loudly
    return value  # safe to compare with the as of time


def to_side(value: object) -> str:
    """Return the trade side as 'buy' or 'sell', accepting any letter case."""
    side = str(value).strip().lower()  # BUY, Buy and buy all mean the same
    if side not in trade_sides:  # never guess the direction of a trade
        raise RecordConversionError(f"SIDE must be buy or sell, got {value!r}")  # stop loudly
    return trade_sides[side]  # the value positions.py expects


def to_payout_map(value: object) -> dict[str, Decimal]:
    """Return the payout per outcome token, from a mapping or from JSON text."""
    if isinstance(value, str):  # OBJECT and VARIANT columns arrive as JSON text
        try:  # the text may not be valid JSON
            value = json.loads(value, parse_float=Decimal, parse_int=Decimal)  # keep numbers exact while parsing
        except json.JSONDecodeError as error:  # unreadable payout text
            raise RecordConversionError(f"PAYOUT_PER_SHARE is not valid JSON: {value!r}") from error  # stop loudly
    if not isinstance(value, Mapping) or not value:  # a payout must name at least one token
        raise RecordConversionError(f"PAYOUT_PER_SHARE must map outcome tokens to payouts, got {value!r}")  # stop loudly
    return {str(token): to_decimal(payout, f"PAYOUT_PER_SHARE[{token}]") for token, payout in value.items()}  # exact payouts


def row_to_trade(row: Mapping[str, object]) -> Trade:
    """Turn one extract row into a Trade record."""
    try:  # a missing column is a conversion error, not a crash
        return Trade(  # build the record #108 defines
            wallet=str(row["WALLET"]),  # proxy wallet address
            market=str(row["MARKET"]),  # market id
            outcome_token=str(row["OUTCOME_TOKEN"]),  # YES or NO token id
            side=to_side(row["SIDE"]),  # buy or sell
            shares=to_decimal(row["SHARES"], "SHARES"),  # exact shares
            price=to_decimal(row["PRICE"], "PRICE"),  # exact price per share
            block_number=int(row["BLOCK_NUMBER"]),  # chain order, first key
            log_index=int(row["LOG_INDEX"]),  # chain order within the block
            block_time=to_aware_datetime(row["BLOCK_TIME"], "BLOCK_TIME"),  # when the block was mined
        )  # end of the record
    except KeyError as error:  # the extract did not return a needed column
        raise RecordConversionError(f"trade row is missing column {error.args[0]}") from error  # stop loudly


def row_to_resolution(row: Mapping[str, object]) -> Resolution:
    """Turn one extract row into a Resolution record."""
    try:  # a missing column is a conversion error, not a crash
        return Resolution(  # build the record #109 defines
            market=str(row["MARKET"]),  # market id
            resolved_at=to_aware_datetime(row["RESOLVED_AT"], "RESOLVED_AT"),  # when the market resolved
            payout_per_share=to_payout_map(row["PAYOUT_PER_SHARE"]),  # payout for each outcome token
        )  # end of the record
    except KeyError as error:  # the extract did not return a needed column
        raise RecordConversionError(f"resolution row is missing column {error.args[0]}") from error  # stop loudly


def rows_to_trades(rows: Iterable[Mapping[str, object]]) -> list[Trade]:
    """Turn every extract trade row into a Trade record, in the order given."""
    return [row_to_trade(row) for row in rows]  # convert each row


def rows_to_resolutions(rows: Iterable[Mapping[str, object]]) -> list[Resolution]:
    """Turn every extract resolution row into a Resolution record, in the order given."""
    return [row_to_resolution(row) for row in rows]  # convert each row
