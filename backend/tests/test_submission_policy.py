from app.services.submission_policy import digest, safe_employer_link, review_blocker

def test_links():
    assert safe_employer_link("https://jobs.example.com/123")
    for url in ["javascript:alert(1)","https://localhost","https://127.0.0.1/a","https://x@y.example.com","https://job.example.com:8000/","http://jobs.example.com"]:
        assert not safe_employer_link(url)

def test_review_gate():
    args=dict(status="wishlist",active=True,freshness="open",floor=120000,salary=130000,approved=True,url="https://jobs.example.com/123")
    assert review_blocker(**args)==""
    for changed in [{"salary":119999},{"approved":False},{"status":"applied"},{"active":False},{"floor":0}]:
        assert review_blocker(**{**args,**changed})

def test_review_digest_changes():
    assert digest("a","b")!=digest("b","a")
    assert digest("a","b")==digest("a","b")
