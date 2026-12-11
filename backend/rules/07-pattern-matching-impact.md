# R07 — Pattern matching needs an impact analysis

Pattern matching is **not banned**. Every use must be analysed for what it can affect, and the result written next to the code. If the analysis shows no business impact, the code is fine.

"Pattern matching" means:

- regex (`re`, `regex`)
- `fnmatch`
- fuzzy or similarity matching (`difflib` / `SequenceMatcher`, `rapidfuzz`, `thefuzz`, `jellyfish`, `Levenshtein`)
- keyword lists, `"word" in text`, and `startswith` / `endswith` on user or document text

## The analysis: four questions

1. **What does the result decide?** Is it only a format or display, or does it pick a value, a route, a status or a person?
2. **What if it misses or over-matches?** Think of a phrasing nobody tested, an OCR error, or another language.
3. **Does it change stored data, a name or identity, who or what is included or excluded, or a workflow outcome?**
4. **Does a structured field already exist, or could one exist?** Examples are an enum, a status column, or a role field.

## Classify, then tag the line

| Class | When | What is required | Tag |
|---|---|---|---|
| **Technical** | Parsing or formatting with no business effect: HTML stripping, whitespace, splitting a document layout, format detection, display formatting. Guards that check generated LLM output (for example "no number in the narrative that is not in the source") also count. | Nothing more. | `# R07: technical - <what it does>` |
| **Restricted** | It changes a name or identity, decides who or what is included or excluded, decides entity type or ownership, or changes business data or a workflow outcome. | Deterministic, never the LLM. Lists such as suffixes, titles or locations come from a DB table (R11), not code. Thresholds are named in `default.py` with the reason for the value. The change is approved by the business owner. | `# R07: restricted - <approval ref / ticket>` |
| **Forbidden** | A business decision taken from free text when a structured field exists or could exist. Examples: `"no risk" in description` instead of the status enum, or `\bdirector\b` on a job title instead of a role field. | Redesign: use the field. No tag makes it pass. | — |

Put the tag on the line of the call or the line above it. Tag a compiled pattern once, where `re.compile` is called.

```python
# R07: technical - collapse whitespace in SQL before logging it
return re.sub(DB.SQL_WHITESPACE_PATTERN, DB.SQL_WHITESPACE_REPLACEMENT, sql)

# R07: restricted - CMP-142 approved by the business owner; threshold reason in default.py
same = SequenceMatcher(None, left, right).ratio() >= MATCHING.OWNERSHIP_NAME_RATIO
```

## Better tools, when they fit

| Need | Use |
|---|---|
| Route by a fixed choice the client sends | An `Enum` / `Literal` field, validated by Pydantic |
| Validate input format | Pydantic types and constraints (`EmailStr`, `Field(pattern=...)`) |
| Understand free text where a person reviews the result (intent, summary, first-level review) | The LLM with structured output |
| Lists or thresholds that change | A database table (R11), not code |

Never use the LLM to decide names or identity. Such decisions must give the same result every time and be explainable to an auditor.

**Checked by:** `rules/check_rules.py` (R07: every regex / fnmatch / fuzzy call in `src/` has a `technical` or `restricted` tag with a reason). Reviewers check that the class is right, and they check keyword lists and `in` tests, which the checker cannot see.
