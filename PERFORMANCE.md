# KARA Performance Record

**Date:** 2026-12-25  
**Command:** `.\.venv\Scripts\python.exe -m pytest tests/performance/test_dataset_benchmarks.py -s --no-cov -q`  
**Scope:** Required Phase 11 datasets. Timings are measurements from this run, not product targets.

## Environment

| Item | Value |
|---|---|
| Platform | Windows-11-10.0.26300-SP0 |
| Machine | AMD64 |
| Processor | Intel64 Family 6 Model 154 Stepping 4, GenuineIntel |
| Logical CPUs | 12 |
| Python | 3.12.10 |
| Interpreter | repository-local `.venv` |

## Contacts

Inserts used the profile-scoped repository in one transaction per dataset step. List and search returned one page of 50 rows.

| Dataset | Insert batch (s) | Count (s) | List page (s) | Search (s) |
|---|---:|---:|---:|---:|
| 1,000 | 1.3842 | 0.0064 | 0.0082 | 0.0108 |
| 10,000 | 8.1923 | 0.0019 | 0.0012 | 0.0037 |
| 50,000 | 15.9985 | 0.0042 | 0.0013 | 0.0270 |

The 10,000 and 50,000 insert times are the additional rows needed to grow the same database (9,000 then 40,000 rows). Interactive list, count, and search stayed well below 50 ms at 50,000 contacts. The measured bottleneck is per-row insert/flush during bulk creation, not interactive paging.

## Notes

| Dataset | Insert (s) | Count (s) | List page (s) | Search (s) |
|---|---:|---:|---:|---:|
| 1,000 | 0.4066 | 0.0011 | 0.0041 | 0.0021 |

## Interpretation

No interactive list/search regression required a schema or query change in this phase. Search still uses bounded `LIKE`/`contains` predicates rather than FTS5. Bulk insert cost is documented for future import optimization and is not treated as a failed quality gate.
