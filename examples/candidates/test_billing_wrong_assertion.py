"""Candidate: real API, one incorrect assertion.

Everything here calls the genuine API, so static validation passes it.
Executed against the real code, the second test's assertion fails —
this is the triage queue: either the generated assertion is wrong
(here it is; the real value is 500) or the code is.
"""

from billing import prorate


def test_prorate_full_cycle():
    assert prorate(1000, 30, 30) == 1000


def test_prorate_half_cycle():
    assert prorate(1000, 15, 30) == 600
