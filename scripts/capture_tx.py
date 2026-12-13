#!/usr/bin/env python3
"""
capture_tx.py - read-only capture of transactions from any EVM JSON-RPC endpoint.

What it does for each tx hash:
  1. Calls eth_getTransactionByHash, eth_getTransactionReceipt, eth_getBlockByHash
     and saves every raw request + response to data/ (pinned to block number + hash).
  2. Prints what an outside observer can read: from, to, value, selector, logs.
  3. (Optional) searches calldata and logs for strings you give it
     (addresses, amounts) -> this is the "negative control" for shielded payments.
  4. (Optional) re-fetches the same tx from a second endpoint and compares.

It sends no transactions and needs no keys or funds. Python 3.8+, standard library only.

Examples (PowerShell):
  # Check A: ordinary public-chain transfer
  python capture_tx.py --rpc https://mainnet-rpc.rayls.com --label rayls_main_a `
      --tx 0xHASH1 --tx 0xHASH2

  # Check B: shielded payment on the Enygma Public testnet, with negative control
  python capture_tx.py --rpc TESTNET_RPC_URL --label enygma_pay `
      --tx 0xHASH --search 0xSENDER_ADDRESS --search 0xRECIPIENT_ADDRESS `
      --amount 1.5 --decimals 18
"""
import argparse
import datetime
import json
import pathlib
import sys
import urllib.request
from decimal import Decimal


def rpc(url, method, params, log):
    req_obj = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    body = json.dumps(req_obj).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "capture-tx/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.loads(r.read())
    log.append({"request": req_obj, "response": resp})
    if "error" in resp:
        raise RuntimeError(f"{method}: {resp['error']}")
    return resp["result"]


def clean(s):
    return s.lower().replace("0x", "")


def build_needles(args):
    needles = []
    for s in args.search or []:
        s = s.strip()
        needles.append((f"string {s}", clean(s)))
    for a in args.amount or []:
        n = int((Decimal(a) * (Decimal(10) ** args.decimals)).to_integral_value())
        needles.append((f"amount {a} (= {n} base units, 32-byte padded)", format(n, "x").zfill(64)))
    return needles


def find_needles(tx, receipt, needles):
    results = []
    inp = clean(tx.get("input", ""))
    for label, needle in needles:
        where = []
        if needle in inp:
            where.append("calldata")
        for i, lg in enumerate(receipt.get("logs", [])):
            blob = clean(lg.get("data", "")) + "".join(clean(t) for t in lg.get("topics", []))
            if needle in blob:
                where.append(f"log[{i}]")
        results.append((label, where))
    return results


def capture(url, label, txh, needles, outdir, url2):
    log = []
    tx = rpc(url, "eth_getTransactionByHash", [txh], log)
    if tx is None:
        print(f"  {txh}: not found on this endpoint")
        return
    receipt = rpc(url, "eth_getTransactionReceipt", [txh], log)
    block = rpc(url, "eth_getBlockByHash", [tx["blockHash"], False], log)
    try:
        chain_id = int(rpc(url, "eth_chainId", [], log), 16)
    except Exception:
        chain_id = None
    try:
        client = rpc(url, "web3_clientVersion", [], log)
    except Exception:
        client = None

    now = datetime.datetime.now(datetime.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    path = outdir / f"tx_{label}_{txh[2:10]}_{stamp}.json"
    path.write_text(json.dumps({"captured_utc": stamp, "rpc": url, "calls": log}, indent=2))

    ts = datetime.datetime.fromtimestamp(int(block["timestamp"], 16), datetime.timezone.utc)
    inp = tx.get("input", "0x")
    print(f"\n=== {txh}")
    print(f"  chain id        : {chain_id}   client: {client}")
    print(f"  block           : {int(tx['blockNumber'], 16)}  hash {tx['blockHash']}")
    print(f"  block time (UTC): {ts.isoformat()}")
    print(f"  status          : {receipt.get('status')}")
    print(f"  from            : {tx['from']}")
    print(f"  to              : {tx.get('to')}")
    print(f"  value (base)    : {int(tx['value'], 16)}")
    print(f"  calldata        : {(len(inp) - 2) // 2} bytes, selector {inp[:10]}")
    print(f"  gas used        : {int(receipt['gasUsed'], 16)}")
    print(f"  logs            : {len(receipt.get('logs', []))}")
    for i, lg in enumerate(receipt.get("logs", [])):
        t0 = lg["topics"][0] if lg.get("topics") else None
        print(f"    log[{i}] address {lg['address']}  topic0 {t0}  data {(len(lg['data']) - 2) // 2} bytes")

    if needles:
        print("  negative-control search (is this value readable in calldata/logs?):")
        for lab, where in find_needles(tx, receipt, needles):
            print(f"    {lab}: {'FOUND in ' + ', '.join(where) if where else 'not found'}")

    if url2:
        log2 = []
        tx2 = rpc(url2, "eth_getTransactionByHash", [txh], log2)
        if tx2 is None:
            print("  second endpoint : tx not found")
        else:
            same = all(tx.get(k) == tx2.get(k) for k in ("from", "to", "value", "input", "blockHash", "blockNumber"))
            print(f"  second endpoint : {'MATCH' if same else 'DIFFERENT'} on from/to/value/input/blockHash/blockNumber")
            (outdir / f"tx_{label}_{txh[2:10]}_{stamp}_endpoint2.json").write_text(
                json.dumps({"captured_utc": stamp, "rpc": url2, "calls": log2}, indent=2)
            )
    print(f"  saved           : {path}")


def main():
    ap = argparse.ArgumentParser(description="Read-only tx capture")
    ap.add_argument("--rpc", required=True)
    ap.add_argument("--rpc2", help="optional second endpoint for cross-check")
    ap.add_argument("--label", required=True)
    ap.add_argument("--tx", action="append", required=True)
    ap.add_argument("--search", action="append", help="address or hex string to look for")
    ap.add_argument("--amount", action="append", help="decimal amount to look for, e.g. 1.5")
    ap.add_argument("--decimals", type=int, default=18)
    ap.add_argument("--out", default="data")
    args = ap.parse_args()

    outdir = pathlib.Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    needles = build_needles(args)
    for txh in args.tx:
        try:
            capture(args.rpc, args.label, txh, needles, outdir, args.rpc2)
        except Exception as e:
            print(f"  {txh}: ERROR {e}", file=sys.stderr)


if __name__ == "__main__":
    main()