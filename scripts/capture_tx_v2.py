#!/usr/bin/env python3
"""
capture_tx_v2.py - read-only capture + analysis of transactions on any EVM JSON-RPC endpoint.

Adds to v1:
  * --expect-chain guard (aborts if the RPC is on a different chain)
  * named transactions:  --tx shield=0xHASH
  * address labels:      --addr account1=0x... --addr relayer=0x...
  * decoded ERC-20 style Transfer logs (who -> whom, how much, which token contract)
  * a search matrix: every --addr and --amount is looked for in EVERY transaction's
    calldata + logs (+ tx.from / tx.to), printed at the end and saved to CSV
  * every raw request/response saved under data/ (pinned to block number + hash)

Read-only: sends no transactions, needs no keys or funds. Python 3.8+, standard library only.
"""
import argparse
import csv
import datetime
import json
import pathlib
import sys
import urllib.request
from decimal import Decimal

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def rpc(url, method, params, log):
    req_obj = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    req = urllib.request.Request(
        url,
        data=json.dumps(req_obj).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "capture-tx/2.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.loads(r.read())
    log.append({"request": req_obj, "response": resp})
    if "error" in resp:
        raise RuntimeError(f"{method}: {resp['error']}")
    return resp["result"]


def clean(s):
    return s.lower().replace("0x", "")


def is_addr(s):
    s = s.strip()
    return s.lower().startswith("0x") and len(s) == 42


def short(a):
    return a[:6] + "..." + a[-4:]


def name_of(addr, labels):
    a = clean(addr)[-40:]
    return labels.get(a, short("0x" + a))


def decode_transfers(receipt, labels, decimals):
    out = []
    for i, lg in enumerate(receipt.get("logs", [])):
        topics = lg.get("topics", [])
        if topics and topics[0].lower() == TRANSFER_TOPIC and len(topics) == 3:
            data = lg.get("data", "0x")
            try:
                val = Decimal(int(data, 16)) / (Decimal(10) ** decimals)
            except Exception:
                val = None
            out.append(
                {
                    "log": i,
                    "token": lg["address"],
                    "from": "0x" + topics[1][-40:],
                    "to": "0x" + topics[2][-40:],
                    "value": val,
                }
            )
    return out


def find_needles(tx, receipt, needles):
    res = {}
    inp = clean(tx.get("input", ""))
    for label, needle in needles:
        where = []
        if len(needle) == 40:
            if clean(tx.get("from", "")) == needle:
                where.append("tx.from")
            if tx.get("to") and clean(tx["to"]) == needle:
                where.append("tx.to")
        if needle in inp:
            where.append("calldata")
        for i, lg in enumerate(receipt.get("logs", [])):
            blob = clean(lg.get("data", "")) + "".join(clean(t) for t in lg.get("topics", []))
            if needle in blob:
                where.append(f"log[{i}]")
        res[label] = where
    return res


def capture(url, name, txh, labels, needles, decimals, outdir):
    log = []
    tx = rpc(url, "eth_getTransactionByHash", [txh], log)
    if tx is None:
        print(f"\n=== {name} {txh}\n  NOT FOUND on this endpoint")
        return None
    receipt = rpc(url, "eth_getTransactionReceipt", [txh], log)
    block = rpc(url, "eth_getBlockByHash", [tx["blockHash"], False], log)

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = outdir / f"tx_{name}_{txh[2:10]}_{stamp}.json"
    path.write_text(json.dumps({"captured_utc": stamp, "rpc": url, "calls": log}, indent=2))

    ts = datetime.datetime.fromtimestamp(int(block["timestamp"], 16), datetime.timezone.utc)
    inp = tx.get("input", "0x")
    print(f"\n=== {name}  {txh}")
    print(f"  block            : {int(tx['blockNumber'], 16)}   hash {tx['blockHash']}")
    print(f"  block time (UTC) : {ts.isoformat()}")
    print(f"  status           : {receipt.get('status')}")
    print(f"  from             : {tx['from']}   [{name_of(tx['from'], labels)}]")
    print(f"  to               : {tx.get('to')}   [{name_of(tx['to'], labels) if tx.get('to') else '-'}]")
    print(f"  value (native)   : {Decimal(int(tx['value'], 16)) / (Decimal(10) ** decimals)}")
    print(f"  calldata         : {(len(inp) - 2) // 2} bytes, selector {inp[:10]}")
    print(f"  gas used         : {int(receipt['gasUsed'], 16)}")
    print(f"  logs             : {len(receipt.get('logs', []))}")
    transfers = decode_transfers(receipt, labels, decimals)
    if transfers:
        print("  decoded Transfer logs (public to any observer):")
        for t in transfers:
            print(
                f"    log[{t['log']}] token {name_of(t['token'], labels)}: "
                f"{name_of(t['from'], labels)} -> {name_of(t['to'], labels)}  amount {t['value']}"
            )
    found = find_needles(tx, receipt, needles)
    print("  search results (value looked for -> where it appears):")
    for lab, where in found.items():
        print(f"    {lab}: {', '.join(where) if where else 'not found'}")
    print(f"  saved            : {path}")
    return {"name": name, "hash": txh, "block": int(tx["blockNumber"], 16), "found": found}


def main():
    ap = argparse.ArgumentParser(description="Read-only tx capture and analysis")
    ap.add_argument("--rpc", required=True)
    ap.add_argument("--expect-chain", type=int, help="abort unless eth_chainId equals this")
    ap.add_argument("--tx", action="append", required=True, help="HASH or name=HASH")
    ap.add_argument("--addr", action="append", default=[], help="name=0xADDRESS (labels + searched everywhere)")
    ap.add_argument("--amount", action="append", default=[], help="decimal amount searched everywhere, e.g. 1.2345")
    ap.add_argument("--decimals", type=int, default=18)
    ap.add_argument("--out", default="data")
    args = ap.parse_args()

    outdir = pathlib.Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    log0 = []
    chain_id = int(rpc(args.rpc, "eth_chainId", [], log0), 16)
    print(f"RPC {args.rpc} reports chain id {chain_id}")
    if args.expect_chain is not None and chain_id != args.expect_chain:
        sys.exit(f"STOP: expected chain id {args.expect_chain}, got {chain_id}. Wrong network.")

    labels, needles = {}, []
    for a in args.addr:
        if "=" not in a:
            sys.exit(f"--addr needs name=0xADDRESS, got {a}")
        n, v = a.split("=", 1)
        if not is_addr(v):
            sys.exit(f"{v} is not a 42-character address")
        labels[clean(v)] = n
        needles.append((f"addr:{n}", clean(v)))
    for amt in args.amount:
        n = int((Decimal(amt) * (Decimal(10) ** args.decimals)).to_integral_value())
        needles.append((f"amount:{amt}", format(n, "x").zfill(64)))

    rows = []
    for t in args.tx:
        name, txh = t.split("=", 1) if "=" in t else (t[:10], t)
        try:
            r = capture(args.rpc, name, txh.strip(), labels, needles, args.decimals, outdir)
            if r:
                rows.append(r)
        except Exception as e:
            print(f"\n=== {name}: ERROR {e}", file=sys.stderr)

    if rows and needles:
        cols = [lab for lab, _ in needles]
        print("\n\n===== SEARCH MATRIX (rows = transactions, cells = where the value was found) =====")
        header = ["tx", "block"] + cols
        print(" | ".join(header))
        csv_path = outdir / "search_matrix.csv"
        with open(csv_path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            for r in rows:
                cells = [",".join(r["found"][c]) or "-" for c in cols]
                line = [r["name"], r["block"]] + cells
                w.writerow(line)
                print(" | ".join(str(x) for x in line))
        print(f"\nmatrix saved: {csv_path}")


if __name__ == "__main__":
    main()