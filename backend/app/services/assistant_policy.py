"""Conservative triage; a match is not a verified application."""
import re

def salary_status(value: str, minimum: int) -> str:
    text = (value or "").strip().lower().replace("–", "-").replace("—", "-")
    if not minimum:
        return "no_floor_set"
    if not text or re.search(r"hour|/hr|weekly|monthly|commission|bonus|ote|total comp|equity|eur|gbp|cad|aud", text):
        return "verify_salary"
    # Require an explicitly annual or base-salary USD amount.
    if not re.search(r"annual|per year|/yr|/year|yearly|base salary|base pay", text):
        return "verify_salary"
    amounts = []
    for match in re.finditer(r"\$\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\b", text):
        number = float(match.group(1).replace(",", ""))
        if match.group(2):
            number *= 1000
        if number < 10000 or number > 2000000:
            return "verify_salary"
        amounts.append(number)
    if not amounts or len(amounts) > 2 or re.search(r"up to|starting at|from |at least|\+|estimated", text):
        return "verify_salary"
    if max(amounts) < minimum:
        return "below_floor"
    if min(amounts) < minimum:
        return "verify_salary"
    return "meets_floor"

def queue_state(*, active: bool, freshness: str, existing_status: str | None,
                salary: str, minimum: int, score: int, score_floor: int) -> str:
    if existing_status:
        return "tracked"
    if not active or freshness in {"closed", "invalid_url", "expired", "stale"}:
        return "closed"
    if score < score_floor:
        return "low_match"
    pay = salary_status(salary, minimum)
    if pay == "below_floor":
        return "below_floor"
    if pay != "meets_floor":
        return "verify_salary"
    return "review_location_and_opening"
