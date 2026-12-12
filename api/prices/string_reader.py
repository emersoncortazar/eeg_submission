"""Reads the Wikipedia data center GPU table through String (docs.usestring.ai).

NOT BUILT YET: String's documentation could not be reached from the machine this was written on, so the call is
not written. Until it is, a refresh reports that specs could not be read and keeps whatever was there before.
Put the key in .env as STRING_API_KEY; never commit it.
"""
from . import feeds


def read_specs(url: str):
    if not feeds.string_key():
        raise feeds.ReadFailed("String is not set up: STRING_API_KEY is missing from .env.")
    raise feeds.ReadFailed("Reading specs through String is not built yet.")
