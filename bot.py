"""Quiet Carry Perps: tiny-slice relative-strength + trend + funding carry.

Runs outside the sandbox against predicted.gg paper perps. Prices come from
Coinbase Exchange public daily/hourly candles (GET, no key); funding is read
from Hyperliquid's public meta endpoint when reachable and treated as zero
otherwise. Every race order is tagged mf1.<commit8>.<n>.

Sizing is deliberately gamma-10 sized: gross cap 3.6% of equity, per-asset
cap 1.4%, deadband rebalancing, hard flatten stops. See STRATEGY.md.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API = os.environ.get("PREDICTED_API_URL", "https://predicted.gg").rstrip("/")
ASSETS = ["BTC", "ETH", "SOL"]
QTY_DECIMALS = {"BTC": 5, "ETH": 4, "SOL": 2}  # venue qty increments
PER_ASSET_CAP = 0.014
GROSS_CAP = 0.036
DEADBAND = 0.003
CLIP = 0.006          # max equity fraction traded per asset per tick
MIN_NOTIONAL = 120.0  # dollars; below this a slice is not worth a fill
DEADLINE = datetime(2027, 1, 2, 23, 48, tzinfo=timezone.utc)
FLATTEN_BEFORE_SEC = 6 * 3600
DD_STOP = 0.004       # flatten + halt if equity drawdown from peak > 0.4%
DAY_STOP = 0.0025     # flatten if today's loss > 0.25%


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def target_weights(ret7: dict[str, float], funding8h: dict[str, float]) -> dict[str, float]:
    """Relative strength (market-neutral) + trend tilt + funding carry."""
    mean = sum(ret7.values()) / len(ret7)
    w: dict[str, float] = {}
    for a, r in ret7.items():
        rel = clamp((r - mean) * 0.25, -PER_ASSET_CAP, PER_ASSET_CAP)
        carry = 0.0
        f = funding8h.get(a, 0.0)
        if abs(f) > 0.00005:
            carry = -clamp(f / 0.0003, -1.0, 1.0) * 0.003
        w[a] = clamp(0.7 * rel + r * 0.05 + carry, -PER_ASSET_CAP, PER_ASSET_CAP)
    gross = sum(abs(x) for x in w.values())
    if gross > GROSS_CAP:
        w = {k: v * GROSS_CAP / gross for k, v in w.items()}
    elif 0 < gross < 0.009:
        # Minimum-gross floor: a flat signal week must still put on a book
        # (and clear the 10-fill gate) without leaving gamma-10 sizing.
        scale = min(0.009 / gross,
                    max(PER_ASSET_CAP / max(abs(x) for x in w.values()), 1.0))
        w = {k: v * scale for k, v in w.items()}
    return w


def http_json(url: str, key: str | None = None, payload: dict | None = None) -> dict:
    # curl subprocess: urllib reads to this host drop connections here.
    cmd = ["curl", "-sS", "-m", "30", "-H", "Accept: application/json",
           "-H", "User-Agent: quiet-carry-perps/1.0", "-w", "\n%{http_code}"]
    if key:
        cmd += ["-H", f"Authorization: Bearer {key}"]
    if payload is not None:
        cmd += ["-X", "POST", "-H", "Content-Type: application/json",
                "-d", json.dumps(payload)]
    cmd.append(url)
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
    body, _, code = out.stdout.rpartition("\n")
    if code not in ("200", "201", "202"):
        raise RuntimeError(f"{code} {body[:400]} {out.stderr[:200]}")
    return json.loads(body)


def fetch_prices() -> tuple[dict[str, float], dict[str, float]]:
    """Latest price and 7-day return per asset from Coinbase daily candles."""
    prices, ret7 = {}, {}
    for a in ASSETS:
        rows = http_json(
            f"https://api.exchange.coinbase.com/products/{a}-USD/candles?granularity=86400")
        rows = sorted(rows)  # [ts, low, high, open, close, volume]
        closes = [float(r[4]) for r in rows]
        prices[a] = closes[-1]
        ret7[a] = closes[-1] / closes[-8] - 1.0
    return prices, ret7


def fetch_funding() -> dict[str, float]:
    """8h-equivalent funding from Hyperliquid meta; zeros if unreachable."""
    try:
        req = urllib.request.Request(
            "https://api.hyperliquid.xyz/info",
            data=json.dumps({"type": "metaAndAssetCtxs"}).encode(),
            headers={"Content-Type": "application/json",
                     "User-Agent": "quiet-carry-perps/1.0"}, method="POST")
        with urllib.request.urlopen(req, timeout=20) as resp:
            meta, ctxs = json.loads(resp.read().decode())
        out = {}
        for asset, ctx in zip(meta["universe"], ctxs):
            if asset["name"] in ASSETS:
                out[asset["name"]] = float(ctx.get("funding", 0.0)) * 8.0
        return out
    except Exception:
        return {}


class Bot:
    def __init__(self) -> None:
        self.key = os.environ["CT_API_KEY"]
        self.commit8 = os.environ["RACE_COMMIT8"]
        self.state_path = os.environ.get("BOT_STATE", "bot-state.json")
        self.state = self._load()
        self.dry = "--dry-run" in sys.argv

    def _load(self) -> dict:
        try:
            return json.load(open(self.state_path))
        except Exception:
            return {"seq": 0, "peak_equity": None, "day": None,
                    "day_start_equity": None, "halted_until": 0, "fills": 0}

    def _save(self) -> None:
        json.dump(self.state, open(self.state_path, "w"), indent=2)

    def account(self) -> dict:
        return http_json(f"{API}/v1/account", self.key)

    def positions(self) -> dict[str, float]:
        raw = http_json(f"{API}/v1/positions", self.key)
        rows = raw.get("items", raw.get("positions", [])) if isinstance(raw, dict) else raw
        out: dict[str, float] = {}
        for p in rows or []:
            sym = str(p.get("symbol", ""))
            if sym.endswith("-PERP.HYPERLIQUID"):
                out[sym.split("-")[0]] = float(p.get("qty", 0) or 0)
        return out

    def order(self, asset: str, side: str, qty: float) -> dict:
        self.state["seq"] += 1
        tag = f"mf1.{self.commit8}.{self.state['seq']}"
        payload = {
            "client_order_id": tag,
            "symbol": f"{asset}-PERP.HYPERLIQUID",
            "asset_class": "crypto",
            "side": side,
            "type": "market",
            "qty": f"{round(qty, QTY_DECIMALS[asset]):.{QTY_DECIMALS[asset]}f}".rstrip("0").rstrip("."),
            "time_in_force": "gtc",
        }
        if self.dry:
            print("DRY", payload)
            return {"dry": True}
        resp = http_json(f"{API}/v1/orders", self.key, payload)
        self._save()
        return resp

    def tick(self) -> None:
        now = datetime.now(timezone.utc)
        acct = self.account()
        equity = float(acct.get("equity", acct.get("cash", 100000)))
        st = self.state
        st["peak_equity"] = max(st["peak_equity"] or equity, equity)
        today = now.strftime("%Y-%m-%d")
        if st["day"] != today:
            st["day"], st["day_start_equity"] = today, equity
        prices, ret7 = fetch_prices()
        funding = fetch_funding()
        pos = self.positions()
        cur = {a: pos.get(a, 0.0) * prices[a] / equity for a in ASSETS}

        flatten = (
            (DEADLINE - now).total_seconds() < FLATTEN_BEFORE_SEC
            or equity < st["peak_equity"] * (1 - DD_STOP)
            or equity < st["day_start_equity"] * (1 - DAY_STOP)
            or time.time() < st["halted_until"]
        )
        if equity < st["peak_equity"] * (1 - DD_STOP):
            st["halted_until"] = time.time() + 24 * 3600
        target = {a: 0.0 for a in ASSETS} if flatten else target_weights(ret7, funding)
        print(f"{now.isoformat()} equity={equity:.2f} ret7="
              f"{ {k: round(v, 4) for k, v in ret7.items()} } "
              f"funding={ {k: round(v, 6) for k, v in funding.items()} } "
              f"cur={ {k: round(v, 4) for k, v in cur.items()} } "
              f"target={ {k: round(v, 4) for k, v in target.items()} } flatten={flatten}")
        for a in ASSETS:
            delta = target[a] - cur[a]
            if abs(delta) < DEADBAND and not flatten:
                continue
            step = clamp(delta, -CLIP, CLIP)
            notional = abs(step) * equity
            if notional < MIN_NOTIONAL:
                continue
            qty = notional / prices[a]
            side = "buy" if step > 0 else "sell"
            resp = self.order(a, side, qty)
            print(" order", a, side, round(qty, 8), json.dumps(resp)[:300])
        self._save()


def main() -> None:
    bot = Bot()
    if "status" in sys.argv:
        print(json.dumps(bot.account(), indent=2)[:2000])
        print("positions", bot.positions())
        return
    if "run" in sys.argv:  # tick every 6 hours until deadline + 1h
        while datetime.now(timezone.utc) < DEADLINE:
            try:
                bot.tick()
            except Exception as exc:  # keep the loop alive; next tick retries
                print("tick error", repr(exc), flush=True)
            time.sleep(6 * 3600)
        bot.tick()  # final flatten check
        return
    bot.tick()


if __name__ == "__main__":
    main()
