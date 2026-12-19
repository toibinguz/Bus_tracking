"""Date boundaries shared by baseline fitting, label extraction and ML validation."""
from datetime import date
from itertools import groupby


def split_at_dates(pings, cutoffs):
    cutoffs=sorted(set(cutoffs))
    for cutoff in cutoffs: date.fromisoformat(cutoff)
    def window(ping):
        day=ping[0]
        date.fromisoformat(day)
        return sum(day>cutoff for cutoff in cutoffs)
    return [list(group) for _,group in groupby(pings,key=window)]
