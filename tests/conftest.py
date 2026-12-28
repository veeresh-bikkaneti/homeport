"""pytest loads this first, so a single-file run is guarded too. unittest gets it by import."""

import pytest

import data_home  # noqa: F401
import no_internet
import real_tool  # noqa: F401


@pytest.fixture(autouse=True)
def _no_internet_offences():
    seen = len(no_internet.offences)
    yield
    message = no_internet.check_since(seen)
    if message:
        pytest.fail(message)
