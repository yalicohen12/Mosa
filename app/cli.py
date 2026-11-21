"""`mosa` command line (#111, ADR 025): the MCP tool service from a shell, for scripting and batch valuations.

    python -m app.cli value AAPL                       # human summary
    python -m app.cli value AAPL --set ebit_margin_target=0.30 --json   # full engine result (POST /valuation shape)
    python -m app.cli mc MSFT --n 10000 --json
    python -m app.cli stress KO --template gfc_2008    # 2008-style shock: own history + market shocks
    python -m app.cli export KO --out ko.json          # assumptions, result and data version in one file
    python -m app.cli refresh AAPL                     # re-check SEC and prices

Exit codes: 0 ok, 2 bad input, 3 data unavailable or company not supported, 4 rate limited."""
import argparse
import json
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from app.core.errors import CompanyUnsupported, DomainError, RateLimited
from app.data.errors import DataError
from app.services.tools import Json, Scenario, ToolService

OK, BAD_INPUT, UNAVAILABLE, RATE_LIMITED = 0, 2, 3, 4


def _pairs(items: Sequence[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for it in items:
        k, sep, v = it.partition("=")
        if not sep or not k:
            raise ValueError(f"--set expects field=value, got {it!r}")
        try:
            out[k.strip()] = float(v.rstrip("%")) / (100 if v.endswith("%") else 1)
        except ValueError as e:
            raise ValueError(f"--set {k}: {v!r} is not a number") from e
    return out


def _fmt(v: object) -> str:
    if isinstance(v, float):
        return f"{v:,.4f}".rstrip("0").rstrip(".") if abs(v) < 10 else f"{v:,.2f}"
    return str(v)


def _print(d: object, indent: int = 0) -> None:
    pad = "  " * indent
    if isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, (dict, list)) and v:
                print(f"{pad}{k}:")
                _print(v, indent + 1)
            else:
                print(f"{pad}{k}: {_fmt(v)}")
    elif isinstance(d, list):
        for v in d:
            if isinstance(v, dict):
                print(f"{pad}-")
                _print(v, indent + 1)
            else:
                print(f"{pad}- {_fmt(v)}")
    else:
        print(f"{pad}{_fmt(d)}")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mosa", description="Mosa valuation from the command line (not investment advice).")
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name: str, help_: str, scenario: bool = True) -> argparse.ArgumentParser:
        s = sub.add_parser(name, help=help_)
        s.add_argument("ticker")
        s.add_argument("--json", action="store_true", help="machine-readable output")
        if scenario:
            s.add_argument("--scenario", choices=("bear", "base", "bull"), default="base")
            s.add_argument("--set", dest="sets", action="append", default=[], metavar="FIELD=VALUE",
                           help="override an assumption (decimal, or percent with %%), repeatable")
        return s

    s = sub.add_parser("search", help="find tickers")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--json", action="store_true")
    cmd("company", "company summary and default values", scenario=False)
    cmd("value", "value per share; --json prints the full engine result")
    cmd("reverse", "what the current price implies")
    s = cmd("sensitivity", "value over a grid of two assumptions")
    s.add_argument("--x", default="wacc")
    s.add_argument("--y", default="terminal_growth")
    s.add_argument("--n", type=int, default=5)
    s = cmd("mc", "Monte Carlo distribution of value")
    s.add_argument("--n", type=int, default=5000)
    s.add_argument("--seed", type=int, default=42)
    s = cmd("relative", "peer multiples and the DCF/multiples blend", scenario=False)
    s.add_argument("--dcf-weight", type=float, default=0.5)
    cmd("baserates", "industry and size base rates", scenario=False)
    s = cmd("stress", "value under historical stress episodes (2008, 2022 rates, 2020)")
    s.add_argument("--template", dest="templates", action="append", choices=("gfc_2008", "rates_2022", "covid_2020"),
                   help="one episode; repeatable (default: all)")
    cmd("refresh", "re-check SEC filings and prices for one company", scenario=False)
    s = cmd("export", "write assumptions, result and data version to a JSON file")
    s.add_argument("--out", type=Path, help="file to write (default: stdout)")
    return p


def run(args: argparse.Namespace, tools: ToolService) -> object:
    t = getattr(args, "ticker", "")
    sets = _pairs(getattr(args, "sets", []))
    sc = getattr(args, "scenario", "base")
    handlers: dict[str, Callable[[], object]] = {
        "search": lambda: tools.search(args.query, args.limit),
        "company": lambda: tools.company(t),
        "value": lambda: (tools.full_value(t, sc, sets)[1].model_dump(mode="json") if args.json else tools.value(t, sc, sets)),
        "reverse": lambda: tools.reverse(t, sc, sets),
        "sensitivity": lambda: tools.sensitivity(t, args.x, args.y, n=args.n, scenario=sc),
        "mc": lambda: tools.montecarlo(t, args.n, args.seed, sc, sets),
        "relative": lambda: tools.relative(t, args.dcf_weight),
        "baserates": lambda: tools.baserates(t),
        "stress": lambda: tools.stress(t, args.templates, sc, sets),
        "refresh": lambda: tools.refresh(t),
        "export": lambda: _export(tools, t, sc, sets),
    }
    return handlers[args.cmd]()


def _export(tools: ToolService, ticker: str, scenario: Scenario, sets: dict[str, float]) -> Json:
    a, res = tools.full_value(ticker, scenario, sets)
    head = tools.company(ticker)
    return {"mosa_export": 1, "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "ticker": ticker.upper(), "scenario": scenario, "overrides": sets, "as_of": head.get("as_of"),
            "data_version": head.get("data_version"), "assumptions": a.model_dump(mode="json"),
            "result": res.model_dump(mode="json"), "note": "Model output for research, not investment advice."}


def main(argv: Sequence[str] | None = None, tools: ToolService | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if tools is None:
            from app.mcp_server.server import default_tools  # wiring lives with the other front end
            tools = default_tools()
        out = run(args, tools)
    except RateLimited as e:
        print(f"rate limited: {e.message}", file=sys.stderr)
        return RATE_LIMITED
    except (CompanyUnsupported, DataError) as e:
        print(f"data unavailable: {getattr(e, 'message', e)}", file=sys.stderr)
        return UNAVAILABLE
    except (DomainError, ValidationError, ValueError) as e:
        msg = e.message if isinstance(e, DomainError) else str(e)
        print(f"bad input: {msg}", file=sys.stderr)
        return BAD_INPUT
    if args.cmd == "export" and args.out:
        args.out.write_text(json.dumps(out, indent=2) + "\n")
        print(f"wrote {args.out}")
    elif args.json or args.cmd == "export":
        print(json.dumps(out, indent=2))
    else:
        _print(out)
    return OK


if __name__ == "__main__":
    sys.exit(main())
