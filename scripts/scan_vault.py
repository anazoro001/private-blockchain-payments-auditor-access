#!/usr/bin/env python3
"""
scan_vault.py - Check C: what can an outside observer link from PUBLIC shield/unshield records?

Read-only. Pulls every ERC-20 Transfer log into or out of one vault contract and classifies it:
  inflow to vault                      -> "shield"   (docs: address, token, amount are public)
  outflow to a fee sink (EnygmaRelay)  -> "fee"      (relayer fee paid from shielded balance)
  any other outflow                    -> "unshield" (docs: address, token, amount are public)

It then measures three things, using public records only:
  1. exact-amount candidates : for each unshield, how many EARLIER shields of the same token have the identical amount
  2. address reuse           : unshield recipients that also shielded earlier (a direct address link)
  3. fee-amount distribution : how many distinct fee amounts exist (can the fee fingerprint the operation?)

v2 adds completeness diagnostics: raw logs per contract, skipped logs, a balance-conservation
check (sum of inflows minus outflows must equal the vault's balance at the scan's last block),
and an --expect-tx positive control. Read those BEFORE trusting any linkability number.

These are INFERENCES from public data on a TEST network with a small sample. They are not
proof that any real person can be identified, and no attempt is made to identify anyone.

Example (PowerShell):
  python scan_vault.py --rpc https://testnet-rpc.rayls.com/ --expect-chain 7295799 `
     --vault 0x9c5ad5e5ea5b5910e7fd1e1cc7b70ce0e4bf06c2 --from-block FIRST_BLOCK
"""
import argparse
import csv
import datetime
import json
import pathlib
import sys
import urllib.request
from collections import Counter, defaultdict
from decimal import Decimal

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DEFAULT_FEE_SINK = "0x57029f958917c80db8cce0ab02d380fe9778b6c3"  # EnygmaRelay (explorer label)


def rpc(url, method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "scan-vault/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        resp = json.loads(r.read())
    if "error" in resp:
        raise RuntimeError(f"{method}: {resp['error']}")
    return resp["result"]


def pad(addr):
    return "0x" + "0" * 24 + addr.lower().replace("0x", "")


def fetch_logs(url, start, end, topics, chunk):
    out, cur = [], start
    while cur <= end:
        hi = min(cur + chunk - 1, end)
        try:
            res = rpc(url, "eth_getLogs", [{"fromBlock": hex(cur), "toBlock": hex(hi), "topics": topics}])
        except Exception as e:
            if chunk > 1000:
                chunk //= 2
                print(f"  range rejected ({str(e)[:80]}); retrying with chunk {chunk}")
                continue
            raise
        out.extend(res)
        cur = hi + 1
    return out, chunk


def build_events(inflow, outflow, fee_sinks):
    ev = {}
    for lg in inflow:
        if len(lg["topics"]) != 3:
            continue
        ev[(lg["transactionHash"], lg["logIndex"])] = dict(
            kind="shield", tx=lg["transactionHash"], block=int(lg["blockNumber"], 16),
            idx=int(lg["logIndex"], 16), token=lg["address"].lower(),
            addr="0x" + lg["topics"][1][-40:], raw=int(lg["data"], 16))
    for lg in outflow:
        if len(lg["topics"]) != 3:
            continue
        to = "0x" + lg["topics"][2][-40:]
        ev[(lg["transactionHash"], lg["logIndex"])] = dict(
            kind="fee" if to in fee_sinks else "unshield", tx=lg["transactionHash"],
            block=int(lg["blockNumber"], 16), idx=int(lg["logIndex"], 16),
            token=lg["address"].lower(), addr=to, raw=int(lg["data"], 16))
    return sorted(ev.values(), key=lambda e: (e["block"], e["idx"]))


def analyze(events):
    shields = [e for e in events if e["kind"] == "shield"]
    unshields = [e for e in events if e["kind"] == "unshield"]
    fees = [e for e in events if e["kind"] == "fee"]
    cand_counts, reuse, gaps = [], 0, []
    for u in unshields:
        earlier = [s for s in shields if s["token"] == u["token"] and (s["block"], s["idx"]) < (u["block"], u["idx"])]
        exact = [s for s in earlier if s["raw"] == u["raw"]]
        cand_counts.append(len(exact))
        same_addr = [s for s in earlier if s["addr"] == u["addr"]]
        if same_addr:
            reuse += 1
            gaps.append(u["block"] - same_addr[-1]["block"])
    dist = Counter(cand_counts)
    return {
        "shield_events": len(shields), "unshield_events": len(unshields), "fee_events": len(fees),
        "unshields_with_0_exact_earlier_shield": dist.get(0, 0),
        "unshields_with_1_exact_earlier_shield": dist.get(1, 0),
        "unshields_with_2plus_exact_earlier_shields": sum(v for k, v in dist.items() if k >= 2),
        "unshields_whose_recipient_also_shielded_earlier": reuse,
        "distinct_fee_amounts": len(set((f["token"], f["raw"]) for f in fees)),
        "fee_amount_counts_top": Counter((f["token"], f["raw"]) for f in fees).most_common(8),
        "median_blocks_between_same_address_shield_and_unshield": sorted(gaps)[len(gaps) // 2] if gaps else None,
    }


def short(a):
    return a[:6] + "..." + a[-4:]


NATIVE = "0x0000000000000000000000000000000000000400"  # native USDr transfer-log emitter


def balance_of(url, token, holder, block_hex):
    if token == NATIVE:
        return int(rpc(url, "eth_getBalance", [holder, block_hex]), 16)
    data = "0x70a08231" + "0" * 24 + holder.lower().replace("0x", "")
    return int(rpc(url, "eth_call", [{"to": token, "data": data}, block_hex]), 16)


def check_completeness(events, vault, balance_fn):
    """Net flow seen in the logs must equal the vault's actual balance, per token."""
    out = {}
    for t in sorted({e["token"] for e in events}):
        net = sum(e["raw"] if e["kind"] == "shield" else -e["raw"] for e in events if e["token"] == t)
        try:
            bal = balance_fn(t)
            out[t] = {"net_flow_from_logs": net, "balance_on_chain": bal, "match": net == bal, "diff": bal - net}
        except Exception as ex:
            out[t] = {"net_flow_from_logs": net, "balance_on_chain": None, "match": None, "error": str(ex)[:80]}
    return out


def abi_string(hexstr):
    b = bytes.fromhex(hexstr[2:])
    if len(b) >= 96:
        n = int.from_bytes(b[32:64], "big")
        return b[64:64 + n].decode(errors="replace")
    return b.rstrip(b"\x00").decode(errors="replace")


def main():
    ap = argparse.ArgumentParser(description="Read-only vault shield/unshield scan")
    ap.add_argument("--rpc", required=True)
    ap.add_argument("--expect-chain", type=int)
    ap.add_argument("--vault", required=True)
    ap.add_argument("--from-block", type=int, required=True)
    ap.add_argument("--to-block", type=int)
    ap.add_argument("--chunk", type=int, default=50000)
    ap.add_argument("--fee-sink", action="append", default=[DEFAULT_FEE_SINK])
    ap.add_argument("--out", default="data")
    ap.add_argument("--expect-tx", action="append", default=[], help="name=0xHASH of your own tx that touches the vault (positive control)")
    a = ap.parse_args()

    chain = int(rpc(a.rpc, "eth_chainId", []), 16)
    print(f"RPC reports chain id {chain}")
    if a.expect_chain and chain != a.expect_chain:
        sys.exit(f"STOP: expected {a.expect_chain}, got {chain}")
    end = a.to_block or int(rpc(a.rpc, "eth_blockNumber", []), 16)
    sinks = {s.lower() for s in a.fee_sink}
    v = pad(a.vault)
    print(f"scanning blocks {a.from_block} to {end} for transfers touching {a.vault}")
    inflow, chunk = fetch_logs(a.rpc, a.from_block, end, [TRANSFER, None, v], a.chunk)
    outflow, _ = fetch_logs(a.rpc, a.from_block, end, [TRANSFER, v], chunk)
    events = build_events(inflow, outflow, sinks)
    print(f"{len(events)} vault transfer events found ({len(inflow)} inflow logs, {len(outflow)} outflow logs)")
    raw_tokens = Counter(lg["address"].lower() for lg in inflow + outflow)
    skipped = [lg for lg in inflow + outflow if len(lg["topics"]) != 3]
    print("raw logs by emitting contract:", {short(k): v for k, v in raw_tokens.items()})
    print(f"logs skipped (not 3-topic ERC-20 transfers): {len(skipped)}")

    meta = {}
    for t in {e["token"] for e in events}:
        try:
            dec = int(rpc(a.rpc, "eth_call", [{"to": t, "data": "0x313ce567"}, "latest"]), 16)
        except Exception:
            dec = 18
        try:
            sym = abi_string(rpc(a.rpc, "eth_call", [{"to": t, "data": "0x95d89b41"}, "latest"]))
        except Exception:
            sym = "?"
        meta[t] = (dec, sym)
    ts = {}
    for b in sorted({e["block"] for e in events}):
        ts[b] = datetime.datetime.fromtimestamp(int(rpc(a.rpc, "eth_getBlockByNumber", [hex(b), False])["timestamp"], 16), datetime.timezone.utc).isoformat()

    end_hex = hex(end)
    completeness = check_completeness(events, a.vault, lambda t: balance_of(a.rpc, t, a.vault, end_hex))
    print("\n=== completeness check: net flow from logs vs vault balance at block", end)
    for t, c in completeness.items():
        d = meta[t][0]
        print(f"  {meta[t][1]} {short(t)}: logs net {Decimal(c['net_flow_from_logs']) / Decimal(10) ** d}  |  on-chain balance "
              f"{(Decimal(c['balance_on_chain']) / Decimal(10) ** d) if c['balance_on_chain'] is not None else 'unavailable'}  |  "
              f"{'MATCH' if c['match'] else ('MISMATCH' if c['match'] is False else 'not checked')}")
    pos = {}
    for spec in a.expect_tx:
        name, h = spec.split("=", 1)
        hit = [e for e in events if e["tx"].lower() == h.strip().lower()]
        pos[name] = [(e["kind"], str(Decimal(e["raw"]) / Decimal(10) ** meta[e["token"]][0])) for e in hit]
        print(f"  positive control {name}: {'FOUND ' + str(pos[name]) if hit else 'NOT FOUND in scan'}")

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cols = ["kind", "block", "time_utc", "token", "symbol", "amount", "address", "tx"]

    def row(e, full):
        d, s = meta[e["token"]]
        ad = e["addr"] if full else short(e["addr"])
        return [e["kind"], e["block"], ts[e["block"]], e["token"] if full else short(e["token"]), s, Decimal(e["raw"]) / Decimal(10) ** d, ad, e["tx"]]

    for name, full in (("vault_events_full.csv", True), ("vault_events_public.csv", False)):
        with open(out / name, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for e in events:
                w.writerow(row(e, full))
    summary = analyze(events)
    summary["completeness"] = {short(t): c for t, c in completeness.items()}
    summary["raw_logs_by_contract"] = {short(k): v for k, v in raw_tokens.items()}
    summary["skipped_non_3topic_logs"] = len(skipped)
    summary["positive_controls"] = pos
    summary["scanned_blocks"] = [a.from_block, end]
    summary["chain_id"] = chain
    summary["by_token"] = {meta[t][1] + " " + short(t): c for t, c in Counter(e["token"] for e in events).items()}
    (out / "vault_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps(summary, indent=2, default=str))
    print(f"\nsaved: {out / 'vault_events_full.csv'} (LOCAL ONLY, contains other users' test addresses)")
    print(f"       {out / 'vault_events_public.csv'} (addresses shortened)")
    print(f"       {out / 'vault_summary.json'}")


if __name__ == "__main__":
    main()