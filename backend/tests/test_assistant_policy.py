from app.services.assistant_policy import salary_status, queue_state

def test_salary_floor():
    assert salary_status("$130,000 - $160,000 per year", 120000) == "meets_floor"
    assert salary_status("$90,000 - $110,000 annual", 120000) == "below_floor"
    assert salary_status("$100k - $150k annual", 120000) == "verify_salary"
    assert salary_status("$150,000", 120000) == "verify_salary"
    assert salary_status("$150k OTE annual", 120000) == "verify_salary"
    assert salary_status("$70/hour", 120000) == "verify_salary"
    assert salary_status("", 120000) == "verify_salary"

def test_queue_never_claims_submission():
    args = dict(active=True, freshness="open", existing_status=None,
                salary="$130k annual", minimum=120000, score=90, score_floor=70)
    assert queue_state(**args) == "review_location_and_opening"
    assert queue_state(**{**args, "existing_status":"applied"}) == "tracked"
    assert queue_state(**{**args, "active":False}) == "closed"
    assert queue_state(**{**args, "score":50}) == "low_match"
