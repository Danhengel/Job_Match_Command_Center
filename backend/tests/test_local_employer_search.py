from datetime import date,timedelta
from app.services.local_employer_search import rotating_batches

def test_rotation_covers_full_directory():
    records=[{"name":f"Employer {i:04d}"} for i in range(2985)]
    seen=set()
    for i in range(15):
        batches,total=rotating_batches(records,date(2026,12,8)+timedelta(days=i))
        assert total==2985
        assert len(batches)==4
        assert all(len(batch)<=50 for batch in batches)
        seen.update(name for batch in batches for name in batch)
    assert len(seen)==2985

def test_small_directory_no_duplicate_batches():
    assert rotating_batches([{"name":"A"},{"name":"A"}],date(2026,12,8))==([["A"]],1)
    assert rotating_batches([],date(2026,12,8))==([],0)
