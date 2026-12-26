"""Moving averages."""


def moving_average(values, window):
    """Return the average of each run of `window` consecutive values.

    The result has len(values) - window + 1 numbers. Raises ValueError when
    window is below 1 or longer than values.
    """
    if window < 1 or window > len(values):
        raise ValueError("window must be between 1 and len(values)")
    out = []
    for i in range(len(values) - window + 1):
        chunk = values[i:i + window]
        out.append(sum(chunk) / window)
    return out
