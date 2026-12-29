# Keep incomplete CSV reports out of a watched directory’s final filename

A downstream job starts reading as soon as it sees `daily.csv`. Our [command-line checker](../order_check.py) opens that path in exclusive creation mode. That protects yesterday’s file from an accidental overwrite. It also makes today’s filename visible while the writer is still producing rows. A disk error after the header can leave a plausible but incomplete report that blocks a retry.

A useful contract for a local batch job has two parts. The first reader of the final filename should get a complete file. A second writer should fail if a report already exists.

## Publish a closed file with a hard link

Create a private temporary directory inside the destination directory. Let the existing writer finish there. Once the output stream has closed, use [os.link](https://docs.python.org/3/library/os.html#os.link) to create the final directory entry. Both paths now refer to the same file. Cleaning up the temporary entry leaves the final one intact.

Run this from the repository root on a local filesystem that supports hard links. It uses the bundled synthetic inputs and writes only inside a temporary directory.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
import os
from order_check import run

def publish(left, right, final, build=run):
    with TemporaryDirectory(dir=final.parent) as work:
        draft = Path(work) / "report.csv"
        counts = build(left, right, draft)
        os.link(draft, final)
        return counts

def fail_after_header(left, right, path):
    path.write_bytes(b"header only\n")
    raise OSError("simulated write failure")

with TemporaryDirectory() as root:
    final = Path(root) / "daily.csv"
    args = (Path("shop.csv"), Path("payout.csv"), final)
    try:
        publish(*args, build=fail_after_header)
    except OSError as exc:
        assert str(exc) == "simulated write failure"
    else:
        raise AssertionError("expected the simulated failure")
    assert not final.exists()
    counts = publish(*args)
    assert sum(counts.values()) == 6
    original = final.read_bytes()
    assert original == Path("example.csv").read_bytes()
    try:
        publish(*args)
    except FileExistsError:
        pass
    else:
        raise AssertionError("a retry must not replace the result")
    assert final.read_bytes() == original
    print("failure hidden, six orders published, retry refused")
```

## Which failure does each check catch?

1. **The writer stops halfway through.** The simulated writer actually puts bytes on disk. The subsequent check verifies that the final filename remains absent.
2. **A retry succeeds.** The real checker produces six order groups. Comparing the bytes also catches changes in the header, quoting, byte order mark and line endings. Use the original CRLF version of [example.csv](../example.csv) for this check.
3. **Another writer arrives late.** The second attempt must raise `FileExistsError`. Checking the bytes alone would miss a replacement with identical data, so the test requires both the exception and unchanged content.

Run two writers concurrently and the directory operation determines which one gets the final name. A separate existence check followed by a replacing rename would leave a race between those two operations.

## Decide whether the contract fits

The reader must watch the exact final path and ignore the temporary subdirectory. Use a trusted destination directory and never modify the file through either link after publication. For a new business day, choose a new name.

A hard link requires both paths to be on the same filesystem. Network shares and object stores can have different semantics. Treat an unsupported link operation as an error. Falling back to a copy into the final pathname would reintroduce partial visibility.

This test ran on macOS arm64 with Python 3.12.13. It checks visibility during normal operation and handled exceptions. A power-loss durability guarantee would require additional synchronization of data and directory metadata, plus filesystem-specific testing.

*Written with AI assistance. All three checks were run locally on synthetic data.*
