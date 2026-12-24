"""Simulated manual baseline: what "by hand" would cost, so time saved is always a simulated number.

The inputs are anecdotes from the research document (about 45 minutes per client reconciliation, about 25 unmatched bills in 800).
They are an Unverified lead, not a measurement.
"""
BASELINE = {
    "simulated": True,
    "state": "Unverified lead",
    "source": "Anecdotal figures in the research document: about 45 minutes per client and about 25 unmatched bills in 800",
    "minutes_per_client": 45,
    "unmatched_per_client": 25,
    "minutes_per_exception": 45 / 25,
}


def simulated_minutes(exceptions: int) -> float:
    return exceptions * BASELINE["minutes_per_exception"]


def label(exceptions: int) -> str:
    return (f"Simulated: about {simulated_minutes(exceptions):.0f} minutes by hand, assuming {BASELINE['minutes_per_exception']:.1f} minutes per "
            "exception taken from anecdotes. Not measured.")
