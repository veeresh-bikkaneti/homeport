def clamp(value, low, high):
    return max(low, min(value, high))


def initials(name):
    return "".join(part[0].upper() for part in name.split())


def chunk(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)]


def is_palindrome(text):
    letters = [c.lower() for c in text if c.isalnum()]
    return letters == letters[::-1]


def mean(numbers):
    if not numbers:
        return 0.0
    return sum(numbers) / len(numbers)
