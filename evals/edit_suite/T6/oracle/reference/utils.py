def clamp(value: float, low: float, high: float) -> float:
    """Keep value between low and high."""
    return max(low, min(value, high))


def initials(name: str) -> str:
    """Upper-case first letters of each word."""
    return "".join(part[0].upper() for part in name.split())


def chunk(items: list, size: int) -> list:
    """Split items into lists of size."""
    return [items[i:i + size] for i in range(0, len(items), size)]


def is_palindrome(text: str) -> bool:
    """True when text reads the same backwards."""
    letters = [c.lower() for c in text if c.isalnum()]
    return letters == letters[::-1]


def mean(numbers: list) -> float:
    """Average of numbers, 0.0 when empty."""
    if not numbers:
        return 0.0
    return sum(numbers) / len(numbers)
