"""Bounded, rotating registry-name queries for the local saved search."""
import math

BATCH_SIZE=50
BATCHES_PER_DAY=4

def rotating_batches(entities,day):
    # Include every distinct registry name, ordered predictably; rotate by
    # calendar date so repeated runs on the same day use the same cache keys.
    names=sorted({str(x.get("name") or "").strip() for x in entities if str(x.get("name") or "").strip()},key=lambda x:(x.casefold(),x))
    batches=[names[i:i+BATCH_SIZE] for i in range(0,len(names),BATCH_SIZE)]
    if not batches:
        return [],0
    size=min(BATCHES_PER_DAY,len(batches))
    start=(day.toordinal()*BATCHES_PER_DAY)%len(batches)
    return [batches[(start+i)%len(batches)] for i in range(size)],len(names)
