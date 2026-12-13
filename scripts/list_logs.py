#!/usr/bin/env python3
"""
list_logs.py - read saved capture files (data/tx_*.json) and list every log in each receipt:
full emitting address, topic0, number of topics, data size. Offline; makes no network calls.

Usage (PowerShell):
  python list_logs.py data\\tx_send_78d305bd_*.json data\\tx_shield_2979585e_*.json
"""
import glob
import json
import sys


def main():
    paths = []
    for pat in sys.argv[1:]:
        paths.extend(glob.glob(pat))
    if not paths:
        sys.exit("give one or more data/tx_*.json files")
    for p in sorted(paths):
        d = json.load(open(p))
        receipt = tx = None
        for c in d["calls"]:
            r = c["response"].get("result")
            if c["request"]["method"] == "eth_getTransactionReceipt":
                receipt = r
            if c["request"]["method"] == "eth_getTransactionByHash":
                tx = r
        print(f"\n=== {p}")
        print(f"  tx.to   : {tx['to']}")
        print(f"  tx.from : {tx['from']}")
        addrs = {}
        for i, lg in enumerate(receipt["logs"]):
            t = lg["topics"]
            print(f"  log[{i}] {lg['address']}  topic0 {t[0] if t else '-'}  topics {len(t)}  data {(len(lg['data']) - 2) // 2} bytes")
            addrs[lg["address"].lower()] = addrs.get(lg["address"].lower(), 0) + 1
        print("  emitting contracts (full addresses):")
        for a, n in addrs.items():
            print(f"    {a}  x{n}")


if __name__ == "__main__":
    main()