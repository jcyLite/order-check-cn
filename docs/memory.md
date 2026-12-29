# Why two 20,000-row CSVs can have very different memory peaks

A worker processes one 20,000-row file comfortably. The next file has the same number of bytes and needs over seven times the peak traced memory. Before changing the batch size, ask how many distinct keys the worker has to keep.

Our [order checker](../order_check.py) collects amounts in a dictionary of lists. A repeated order adds an amount to an existing list. A new order also needs a retained identifier, a dictionary entry and a new list. Later, the comparison walks a sorted union of keys. That last step can produce a second peak even when the caller consumes the output one row at a time.

## Isolate key count

Run the following from the repository root with Python 3.12. Each file has the same header, 20,000 six-digit identifiers and a constant amount. We vary only the identifiers. The other side of the comparison is empty, which removes the memory cost of a second input. The final counter stores just the frequency of each status.

```python
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import gc
import tracemalloc
from order_check import read_orders, compare

def measure(path, unique, rows=20000):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(("order_id", "amount"))
        w.writerows((f"{i % unique:06d}", "10.00") for i in range(rows))
    gc.collect()
    tracemalloc.start()
    left = read_orders(path)
    after_read, _ = tracemalloc.get_traced_memory()
    tracemalloc.reset_peak()
    counts = Counter(row[1] for row in compare(left, {}))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return len(left), after_read, peak, counts

with TemporaryDirectory() as d:
    for distinct in (100, 1000, 20000):
        print(measure(Path(d) / "orders.csv", distinct))
```

## Read the two measurements separately

One run on macOS arm64 with CPython 3.12.13 produced these byte counts. Exact values depend on the interpreter and allocator.

| Distinct IDs | Live after reading | Peak during comparison, including the live input | Status counts |
| ---: | ---: | ---: | --- |
| 100 | 817,903 | 832,520 | 100 duplicate groups |
| 1,000 | 962,259 | 1,008,163 | 1,000 duplicate groups |
| 20,000 | 3,756,379 | 6,379,107 | 20,000 left-only groups |

In the last run the comparison needed about 2.50 MiB above the post-read baseline. If you sampled memory only after the loop returned, much of that increase would already be gone. Python’s [reset_peak](https://docs.python.org/3/library/tracemalloc.html#tracemalloc.reset_peak) retains the traces for the input, so the third column already includes that baseline. Adding the two columns would double-count it.

Check the last column before interpreting the memory difference. For 100 keys the reader must retain 200 amounts per key. If you accidentally overwrite repeated IDs with the latest value, every one of those keys will be reported as left-only. The faster run would have measured a different job.

## What to measure in a worker

Record input rows, distinct keys and the status counts as numeric observations. Keep order identifiers out of metric labels. A file with 20,000 distinct orders needs a single observation of 20,000, and labeling each order would create thousands of time series.

This experiment measures traced Python allocations. For a container memory limit, measure process or cgroup memory separately with representative inputs on both sides. If the sorted union dominates, try a streaming merge on inputs already sorted by the same identifier order. Make sure the merge consumes each entire group before classifying it.

*Written with AI assistance. The included experiment was run against this repository’s Python implementation using synthetic data.*
