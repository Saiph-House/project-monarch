# Project Monarch

Bare-metal PostgreSQL `pgmq` task queue, asynchronous worker core, row-level security policies, and monitoring templates operated by Saiph House LLC.

## Status

Early baseline under active reconciliation. Files are tracked here for versioned custody prior to container and live database verification.

## Structure

* `sql/` — PostgreSQL + `pgmq` queue migrations, RLS policies, and trigger tests.
* `workers/` — Track 02 sanitizer worker (`shem_worker_daemon_v2.py`) and Track 03 synthesis/CAD worker (`synth_worker_daemon_v2.py`).
* `scripts/` — Service installation helper and `precheck.sh` validation gate.
* `monitoring/` — Prometheus dashboard configuration for `pgmq` queues.
* `config/` — Tool broker and static audit configuration files.
* `tests/` — Verification harnesses and reporting utilities.
* `archive/v1/` — Superseded v1 worker scripts retained strictly for provenance.

## License

All Rights Reserved — Copyright (c) 2026 Saiph House LLC. See `LICENSE` for terms.
