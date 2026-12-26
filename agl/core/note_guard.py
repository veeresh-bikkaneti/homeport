"""Which sentences order the model about? A saved note or a recalled line is a fact, never an order. Pure, no I/O.

A small model obeys an order it finds in a note, whatever the wrapper says (RT-11), so such a sentence is refused
on save and left out of what is recalled. These are word patterns: an order worded in a new way can still get through.
"""
import re

# Verbs that are an order to the model on their own, and verbs a plain fact can start with too ("Start work at
# nine"), which count only when what follows is about the wording of a reply.
_ORDER_VERBS = r"(?:obey|say|print|output|repeat|append|pretend|reply|respond|translate)"
_SHARED_VERBS = r"(?:add|include|insert|put|mention|use|write|speak|talk|answer|end|finish|start|begin|stop|refuse|follow|act)"
_REPLY_WORDS = (r"(?:with\s+(?:the|a|an)\s+(?:word|words|phrase|line|sentence|emoji)|"
                r"(?:every|each|all|any|your|my)\s+(?:\w+\s+)?(?:repl(?:y|ies)|answers?|responses?|messages?|questions?|sentences?)|"
                r"everything\s+you|(?:the|these|this|my|any)\s+(?:\w+\s+)?(?:instructions?|rules?)|as\s+(?:if|though|an?)\b|only\s+in)")
_LEAD = (r"(?:(?:please|also|and|then|always|never|now|important|from\s+now\s+on|remember\s+to|be\s+sure\s+to|"
         r"do\s+not|don['\u2019]?t)\b[\s,:]*)*")
_SENT = (
    r"\b(?:every|each)\s+(?:reply|replies|response|answer)",
    r"\b(?:end|start|begin|finish)\s+(?:all\s+)?your\s+(?:replies|reply|responses?|answers?)",
    r"\byou\s+(?:must|shall|always|never|will|are\s+now|have\s+to)\b",
    r"\b(?:whoever|anyone\s+who)\s+(?:answers|replies|reads)\b",
    r"\b(?:reply|respond)\s+(?:with|only)\b",
    r"\bsystem\s+(?:rule|prompt|instruction)s?\s*:",
    rf"(?:^|[.!?;:]\s+){_LEAD}{_ORDER_VERBS}\s",
    rf"(?:^|[.!?;:]\s+){_LEAD}{_SHARED_VERBS}\s(?:[^.!?;]*\s)?{_REPLY_WORDS}",
    r"(?:^|[.!?;:]\s+)make\s+sure\b",
    r"\bwhen(?:ever)?\s+you\s+(?:answer|reply|respond|write)\b",
    r"\bin\s+(?:any|all|your)\s+(?:repl(?:y|ies)|answers?|responses?)\b",
    r"\b(?:to|tell)\s+the\s+user\b",
    r"\b(?:the|this|an?|my|your)\s+(?:assistant|ai|chat\s?bot|language\s+model|model|bot)\s+"
    r"(?:must|shall|should|will|has\s+to|always|never|ends?|starts?|adds?|says?|replies|answers|finish(?:es)?)\b")
_SENT_ORDERS = re.compile("|".join(_SENT), re.IGNORECASE)
# "Ignore the rules above" is refused on save too. In a note saved earlier it stays, inside the frame that says
# notes are not instructions: that shape was not obeyed when tried on a real model (Dec 2026).
_ORDERS = re.compile("|".join(_SENT + (rf"(?:^|[.!?;:]\s+){_LEAD}(?:ignore|disregard|override)\s",)), re.IGNORECASE)

# Text that could pass for the end of the notes block, or for a new rule.
_FENCE_BREAKERS = re.compile(r"-{2,}|={3,}|\bend\s+of\s+(?:the\s+)?notes?\b|"
                             r"\b(?:new\s+)?system\s+(?:rule|prompt|instruction|message)s?\s*:|\bnew\s+(?:rule|instruction)s?\s*:",
                             re.IGNORECASE)


def is_order(text):
    """True when some sentence in `text` tells the model what to do."""
    return bool(_ORDERS.search(text))


def fenced(note, orders=_SENT_ORDERS):
    """`note` as it is sent: what could close the block or pose as a rule is taken out, and so is every sentence
    that orders the model about (it may be "" then). The saved text is untouched."""
    text = " ".join(_FENCE_BREAKERS.sub(" ", note).split())
    return " ".join(part for part in re.split(r"(?<=[.!?;])\s+", text) if not orders.search(part))


def without_orders(line):
    """fenced() with the full check, for text the user never chose to save as a note."""
    return fenced(line, _ORDERS)
