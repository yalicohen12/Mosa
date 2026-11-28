"""Build or refresh the company universe from SEC frames (ADR 016).

    python -m app.jobs.universe                 # last 15 complete years; skips jobs fetched in the last 7 days
    python -m app.jobs.universe --years 3 --force
    python -m app.jobs.universe --sic 500       # also fill SIC codes for up to 500 companies

Needs SEC_USER_AGENT. 25 requests per year at <= 8 requests/second through the shared EDGAR limiter.
"""
import argparse
import logging

from app.universe import service
from app.universe.repository import UniverseRepository
from app.universe.sources.sec_frames import MARKET, SecFramesSource


def _sic(entity_id: str) -> int | None:
    from app.data import edgar
    s = edgar.fetch_submissions(int(entity_id)).get("sic")
    return int(s) if s else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.jobs.universe", description="Build or refresh the company universe from SEC frames.")
    ap.add_argument("--years", type=int, default=15, help="number of complete calendar years (default 15)")
    ap.add_argument("--force", action="store_true", help="refetch jobs even if fetched in the last 7 days")
    ap.add_argument("--sic", type=int, default=0, metavar="N", help="also fill SIC codes for up to N companies")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    repo = UniverseRepository()
    rep = service.refresh(SecFramesSource(), repo, service.default_years(args.years), force=args.force)
    print(f"jobs fetched={rep.fetched} skipped={rep.skipped} failed={rep.failed} rows={rep.rows}")
    if args.sic:
        print(f"SIC filled for {service.enrich_sic(repo, MARKET, _sic, args.sic)} companies")
    print(repo.counts(MARKET))
    return 1 if rep.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
