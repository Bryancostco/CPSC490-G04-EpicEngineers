"""Tests for database.records: extract rows become Trade and Resolution records (#179)."""
from datetime import datetime, timezone  # times for the rows
from decimal import Decimal  # exact numbers

import pytest  # test helpers

from database.records import (  # the module under test
    RecordConversionError,  # raised for rows that cannot be converted safely
    row_to_resolution,  # one resolution row to a record
    row_to_trade,  # one trade row to a record
    rows_to_resolutions,  # many resolution rows
    rows_to_trades,  # many trade rows
)

block_time = datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc)  # an aware block time used across tests


def trade_row(**overrides) -> dict:
    """Return one trade row shaped like extract.fetch_trades output, with optional changes."""
    row = {  # upper case keys, as the extract returns them
        "WALLET": "W1",  # proxy wallet
        "MARKET": "M1",  # market id
        "OUTCOME_TOKEN": "M1_YES",  # outcome token
        "SIDE": "BUY",  # upper case, as a warehouse may store it
        "SHARES": Decimal("100"),  # NUMBER columns arrive as Decimal
        "PRICE": Decimal("0.40"),  # exact price
        "BLOCK_NUMBER": 10,  # chain order
        "LOG_INDEX": 2,  # position in block
        "BLOCK_TIME": block_time,  # aware time
    }  # end of the row
    row.update(overrides)  # apply the test's changes
    return row  # the finished row


def resolution_row(**overrides) -> dict:
    """Return one resolution row shaped like extract.fetch_resolutions output, with optional changes."""
    row = {  # upper case keys, as the extract returns them
        "MARKET": "M1",  # market id
        "RESOLVED_AT": datetime(2026, 3, 1, tzinfo=timezone.utc),  # aware resolution time
        "PAYOUT_PER_SHARE": {"M1_YES": Decimal("1.00"), "M1_NO": Decimal("0.00")},  # payout per token
    }  # end of the row
    row.update(overrides)  # apply the test's changes
    return row  # the finished row


def test_trade_row_becomes_a_trade_with_exact_numbers_and_lower_case_side():
    trade = row_to_trade(trade_row())  # convert the default row
    assert trade.side == "buy"  # BUY normalized for positions.py
    assert trade.shares == Decimal("100") and isinstance(trade.shares, Decimal)  # exact shares
    assert trade.price == Decimal("0.40") and isinstance(trade.price, Decimal)  # exact price
    assert trade.chain_order() == (10, 2)  # chain order kept


@pytest.mark.parametrize("raw, expected", [("0.40", Decimal("0.40")), (0.4, Decimal("0.4")), (3, Decimal("3"))])
def test_numbers_from_text_float_or_int_stay_exact(raw, expected):
    trade = row_to_trade(trade_row(PRICE=raw))  # price arrives in another type
    assert trade.price == expected and isinstance(trade.price, Decimal)  # still an exact Decimal


def test_iso_text_block_time_is_parsed():
    trade = row_to_trade(trade_row(BLOCK_TIME="2026-01-05T12:00:00+00:00"))  # time as text
    assert trade.block_time == block_time  # same moment as the aware datetime


@pytest.mark.parametrize(
    "overrides",
    [
        {"SIDE": "transfer"},  # not a trade direction
        {"BLOCK_TIME": datetime(2026, 1, 5, 12, 0)},  # naive time
        {"SHARES": "lots"},  # not a number
        {"SHARES": None},  # missing value
        {"PRICE": True},  # boolean is not an amount
    ],
)
def test_unsafe_trade_rows_are_refused(overrides):
    with pytest.raises(RecordConversionError):  # nothing is guessed
        row_to_trade(trade_row(**overrides))  # convert the bad row


def test_missing_trade_column_names_the_column():
    row = trade_row()  # a valid row
    del row["PRICE"]  # drop a needed column
    with pytest.raises(RecordConversionError, match="PRICE"):  # the error says which column
        row_to_trade(row)  # convert the incomplete row


def test_resolution_row_with_a_mapping_becomes_a_resolution():
    resolution = row_to_resolution(resolution_row())  # payout already a dict
    assert resolution.payout_per_share == {"M1_YES": Decimal("1.00"), "M1_NO": Decimal("0.00")}  # both tokens


def test_resolution_payout_from_json_text_stays_exact():
    text = '{"M1_YES": 1.00, "M1_NO": 0.00}'  # how the connector returns an OBJECT column
    resolution = row_to_resolution(resolution_row(PAYOUT_PER_SHARE=text))  # convert it
    assert resolution.payout_per_share["M1_YES"] == Decimal("1.00")  # exact, not a float
    assert all(isinstance(value, Decimal) for value in resolution.payout_per_share.values())  # every payout exact


@pytest.mark.parametrize("payout", [None, {}, "not json", '["M1_YES"]'])
def test_resolution_without_a_usable_payout_map_is_refused(payout):
    with pytest.raises(RecordConversionError):  # never assume who won
        row_to_resolution(resolution_row(PAYOUT_PER_SHARE=payout))  # convert the bad row


def test_worked_example_rows_convert_to_the_same_records_as_the_fixtures(
    worked_example, worked_example_trades, worked_example_resolutions
):
    trade_rows = [{key.upper(): value for key, value in row.items()} for row in worked_example["trades"]]  # fixture as extract rows
    resolution_rows = [{key.upper(): value for key, value in row.items()} for row in worked_example["resolutions"]]  # same for resolutions
    assert rows_to_trades(trade_rows) == worked_example_trades  # identical Trade records
    assert rows_to_resolutions(resolution_rows) == worked_example_resolutions  # identical Resolution records
