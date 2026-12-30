"""Extra edge probes executed against the exact checked-out private source."""
from ma_engine.news_intelligence_v1 import _phrase_match_count

def check(condition, message):
    if not condition:
        raise AssertionError(message)

# Combining marks are part of a Unicode word and must not create a false boundary.
check(_phrase_match_count("approval\u0301", "approval", limit=1) == 0,
      "combining mark after a cue was treated as a word boundary")
check(_phrase_match_count("\u0301approval", "approval", limit=1) == 0,
      "combining mark before a cue was treated as a word boundary")
# Count is deliberately bounded to avoid unbounded evidence amplification.
check(_phrase_match_count("approval, approval; approval. approval", "approval") == 3,
      "phrase count limit must cap matches at three")
# Punctuation remains a valid separator.
check(_phrase_match_count("approval, then approval", "approval") == 2,
      "punctuation-separated complete cues must still match")
print("UNICODE_BOUNDARY_AND_COUNT_CAP_OK")
