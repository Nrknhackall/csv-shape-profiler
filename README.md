# csv-shape-profiler

Summarize a CSV or TSV file's row and column shape, blank cells, exact or bounded distinct counts, and simple type frequencies. It never prints cell values. It uses Python's standard `csv` reader and streams rows instead of loading the entire file.

```powershell
py .\csv_shape_profiler.py C:\data\export.csv
py .\csv_shape_profiler.py C:\data\export.tsv --format json
py .\csv_shape_profiler.py C:\data\headerless.csv --no-header --delimiter comma
```

Delimiter and UTF-8/UTF-16/UTF-32 BOM are detected automatically when possible. Set `--delimiter` or `--encoding` when detection is ambiguous. Distinct-value tracking is bounded by both `--distinct-limit` and `--distinct-memory-limit` (64 MiB per column by default). When either limit is exceeded, the reported count is a lower bound and `distinct_exact` is false. Type labels are heuristics. Rows with too few/many fields are counted, extra fields get generated column labels, and parse errors return a partial report with `complete=false` (exit code `1`). Invalid input: exit code `2`.

Requires Python 3.10 or newer. No third-party dependencies.

Test with:

```powershell
py -m unittest discover -s tests -v
```

MIT License. See [LICENSE](LICENSE).
