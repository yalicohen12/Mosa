# Mosa

Know what a stock is worth, and how wrong you can be before you lose money.

Self-hosted margin-of-safety stock valuation for US large and mid caps: scenario DCF, relative valuation and Monte Carlo, on free data (SEC EDGAR, Yahoo Finance, FRED). FastAPI + React.

## Run
With [Tilt](https://tilt.dev) (recommended): copy `.env.example` to `.env`, set `SEC_USER_AGENT`, then
```
tilt up        # Tilt UI :10350, API :8000, Mosa UI :5173; `tilt down` to stop
```
The Tilt UI also has manual `tests-backend` and `tests-web` buttons. Without Tilt:
```
SEC_USER_AGENT="your name you@example.com" ./dev.sh
```
Docs: [docs/README.md](docs/README.md)
