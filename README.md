# How can a company let auditors see its on-chain payments but hide them from competitors?

Author: Anzoro                 
Research snapshot: December 13, 2026                          
Methods: Comparative documentation review and empirical on-chain analysis                               
**Networks:** Rayls Public Chain mainnet baseline and Enygma Public testnet pilot.
>
> **Disclosure.** Independent community research by a participant in the Rayls ambassador program. Not financial or legal advice, and no product here is endorsed. Claims marked *tested* are drawn from the read-only RPC captures described below; claims marked *documented* are taken from the linked project documentation. These checks are limited to the transactions and encodings specified.

## Short answer

A company can do this by using a network or protocol with **selective disclosure**: outsiders cannot read the payment details, and an authorised auditor holds a key or permission that can. Some systems hide amounts but show counterparties; others also hide who paid whom. Auditor access may cover an entire deployment or only selected records. The choice depends on those boundaries, the trusted parties and whether the system is available for production.

**The situation.** A company pays suppliers in stablecoins on a transparent chain. A competitor can analyze public wallet addresses, values and timestamps to infer payment patterns. Selective disclosure aims to make some of those details private to outsiders while maintaining authorized audit access.

**Bottom line for enterprise buyers:** First decide whether you must hide *amounts*, *counterparties*, or both. Then ask whether auditor access is *deployment-wide* or *scoped*. Finally check the exact product’s deployment status—not just whether its underlying blockchain has a mainnet.

**Contents**
1. [What a competitor can read on a public chain (tested)](#1-what-a-competitor-can-read-on-a-public-chain-tested)
2. [The options side by side (documented)](#2-the-options-side-by-side-documented)
3. [Rayls in detail: documented and tested](#3-rayls-in-detail-documented-and-tested)
4. [Can public shielding and unshielding be linked? (Check C)](#4-can-public-shielding-and-unshielding-be-linked-check-c-inconclusive)
5. [How to choose](#5-how-to-choose)
6. [What this does not establish](#6-what-this-does-not-establish)
7. [Frequently asked questions](#7-frequently-asked-questions)
8. [Reproduce the tests](#8-reproduce-the-tests)
9. [Primary sources](#9-primary-sources)

---

## 1. What a competitor can read on a public chain (tested)

This is the baseline every privacy option has to beat. I took two ordinary transfers on the Rayls Public Chain mainnet (chain ID 72957, as reported by the RPC `https://mainnet-rpc.rayls.com`) and pulled the raw transaction, receipt and block over JSON-RPC (`scripts/capture_tx.py`).

| | Transfer 1 | Transfer 2 |
|---|---|---|
| Tx hash | `0xaf0ab476ca67dd383f8e2dde286c7e05ebfb374f4f578e955aa7e9e7cc7065ba` | `0x400b9ab64f60ca8caf05331a46208f4b6d4a161b234c3b8a1c765ee6589b93a1` |
| Block / block hash | 16197058 / `0xfe28e374…2178c` | 16124828 / `0x45cf23b0…2d91b` |
| Time (UTC) | 2026-12-10 19:34:42 | 2026-12-09 17:45:17 |
| From → To | `0xe936…d950` → `0xe37f…88b5` | `0x37eb…a3c4` → `0x904d…b899` |
| Amount | 201.499627090809710802 USDr | 2 USDr |
| Calldata / gas used | 0 bytes / 21,000 | 0 bytes / 21,000 |

- Both receipts contain one standard ERC-20-style `Transfer` log emitted by `0x…0400`, which the explorer labels as the USD Rayls (USDr) token contract.
- `eth_getCode` at the `latest` block in December 2026 returned `0x` for all four addresses, indicating no deployed contract code at that height (not a historical proof of account type).
- The same transaction identifiers can be inspected on the [Rayls Public Chain explorer](https://explorer.rayls.com/). Explorer screenshots, where available, are supplementary to the hashes and RPC method.

**Result (tested).** For these two sampled transfers, an observer can read **who paid, whom, how much, in which token, and when**. That is the exposure the rest of this document tries to remove, while keeping an auditor in the loop.

---

## 2. The options side by side (documented)

What matters is *which* of three things an option hides (amounts, counterparties, timing) and *how* an auditor gets in. Cells come from each project's own documentation; I did not test these networks myself, except Rayls in section 3.

| Option | Amounts hidden | Counterparties hidden | How an auditor sees | Status stated by the source |
|---|---|---|---|---|
| **Solana Confidential Transfers** | Yes (amounts and balances) | **No**: token account addresses stay public | Optional auditor key set per token mint by the issuer; decrypts transfer amounts for that mint, not users' full balances; cannot move funds | Mainnet (Token-2022 extension) |
| **Avalanche eERC** (encrypted ERC-20) | Yes (amounts and balances) | **No**: sender, recipient and timing visible | One rotatable auditor key for the deployment, set via the `AuditorManager` contract; decrypts all amounts and balances | Deployable on C-Chain and compatible EVM chains; I did not verify a live production token |
| **Zama** (ERC-7984 confidential tokens) | Yes (FHE-encrypted) | **No** for standard confidential tokens | Programmable: developers define access control lists and decryption permissions per encrypted value | Live on Ethereum mainnet |
| **Aleo** | Yes | Yes for private-to-private transfers; public↔private conversions expose information | Account, record and transition view keys; a single record can be disclosed without the rest | Mainnet since September 2024 |
| **Aztec** | Private notes, client-side proofs | See Aztec's "what leaks" page; third-party map describes optional shielding of amounts and counterparties | Viewing keys (incoming and outgoing) the user can share | "Alpha" mainnet, which Aztec describes as early, unaudited software |
| **Canton** (Daml) | Yes, for non-stakeholders | Non-stakeholders learn nothing, including who the parties were | "Auditor-as-observer": the auditor is added to a contract, sees it and its lifecycle, cannot act on it | See Canton docs |
| **ZKsync Prividium** | Yes (state held off-chain by the operator) | Yes, from outside observers | Role-based permissions; auditors can be given scoped access through a private explorer | Features-page publication date not verified |
| **Rayls Enygma Public** | Yes, for shielded payments | Sender and recipient of shielded payments hidden; registration, shield and unshield events are public | One deployment-wide auditor key; currently Rayls on testnet; no scoped keys | **Testnet pilot** |
| **Rayls Enygma Sovereign** | Yes | Conditional on network size (section 3.4) | Network-wide Auditor View for the Private Network operator | Per Rayls materials |

**Documentation for the comparison:** [Solana](https://solana.com/developers/docs/tokens/extensions/confidential-transfer) · [Avalanche eERC](https://build.avax.network/integrations/encrypted-erc) · [Zama](https://docs.zama.org/protocol) · [Aleo](https://docs.aleo.org/learn/core-concepts/public-and-private-state/) · [Aztec](https://docs.aztec.network/participate/alpha) · [Canton](https://docs.canton.network/overview/learn/privacy-model) · [Prividium](https://docs.zksync.io/zk-stack/prividium/features) · [Rayls](https://docs.rayls.com/docs/enygma-public-who-sees-what). The deployment-status column describes the documented product, not an independent uptime or security audit.

Three patterns worth noticing:
- **Amount-only privacy is common.** Solana Confidential Transfers, eERC and standard Zama tokens hide amounts but not who pays whom. A competitor can still map a company's supplier network.
- **Audit scope differs a lot.** Some designs give the auditor one key that opens everything in a deployment (eERC, Rayls); others allow narrower disclosure (Aleo records, Zama per-value permissions, Prividium scoped roles, Canton observers).
- **Maturity differs.** Rayls' Enygma Public is a testnet pilot; Aztec describes its mainnet as alpha; others list mainnet availability.

---

## 3. Rayls in detail: documented and tested

Rayls describes itself as a public-permissioned hybrid for financial institutions. It has two privacy products, and the answer to this question is different for each.

### 3.1 Enygma Public (testnet pilot)

**Documented.** Enygma Public is live on **testnet only**; the Rayls Public Chain mainnet and the Enygma Public testnet are separate things. Shielded payments conceal sender, recipient and amount from public observers, and privacy is *shielded from the public, not from the auditor*. Private Network membership is not required.

What the documentation says is **public** versus **hidden**:

| Information | Public? |
|---|---|
| Registered account address, username, public spend and view keys, registration time | Yes |
| Shielding: address, token, amount | Yes |
| Unshielding: address, token, amount | Yes |
| That a shielded payment happened, and when | Yes |
| Relayer address, gas fee | Yes |
| Nullifiers and commitments | Yes |
| Shielded payment sender | No |
| Shielded payment recipient | No |
| Shielded payment amount | No |
| Shielded payment token | Hidden when using the shared vault |
| Which notes were spent | No |

**Auditor model (documented).** User view keys are encrypted to the auditor key at **account registration**, so access is granted once per account, not per transaction. On the current testnet the auditor is Rayls, and companies cannot appoint their own; existing auditors add new ones. Auditors cannot spend, freeze or transfer funds with view keys. Scoped view keys are not supported. Enygma account registration is **not** identity verification or KYC.

### 3.2 What I observed on the testnet (tested)

Setup: the Enygma Public testnet (chain ID 7295799, confirmed from the RPC `https://testnet-rpc.rayls.com/`), two test accounts I created, test tokens only. Every transaction below was captured with `scripts/capture_tx_v2.py`, which stores the raw JSON-RPC responses and searches each transaction's calldata and logs for both accounts' addresses and the amounts I entered.

- Account 1: `0x4614a06c604d85F2938C5D1F72dCAb6F1750F5C5`
- Account 2: `0x556A93C9D60C77Bc8C05933cBe02304330694E9a`
- Relayer (sender of every transaction below): `0xa5f0C684EB49866a9f62f901Cd85f98a19DA0Ac8`

| Step | Tx hash | Block | Time (UTC) | Calldata | Gas used |
|---|---|---|---|---|---|
| Register account 1 | `0x028dc7100986bd5c9ce88e03f13c8a095a03f3cc0b665012870e96a78dc7ca6a` | 28026122 | 2026-12-11 16:09:43 | 3652 B | 2,167,775 |
| Register account 2 | `0x33f032b38e47d3ecf116d5142ecba713dcf136fe64b5b9cf2d07483619202b9c` | 28045046 | 2026-12-11 19:02:10 | 3652 B | 2,167,811 |
| Shield 3.3333 RLS (account 1) | `0x2979585e594da5b49f0ee31aca9a09f992ff7baaaff45eb7aeec0021cf1e7035` | 28153686 | 2026-12-12 11:32:50 | 5476 B | 1,886,881 |
| Shielded send 1.2345 RLS (account 1 → 2) | `0x78d305bd05cdde80875edde569270a6495058f1c9683b96c249bebc5a9f1625e` | 28154008 | 2026-12-12 11:35:47 | 4324 B | 1,191,937 |
| Unshield 0.5432 RLS (account 2) | `0xb9b7d9c71739e8d9e73bed06d23fc0f59b081a1725c4ab564ea4a117e05132f3` | 28154276 | 2026-12-12 11:38:13 | 2084 B | 1,217,154 |

**Observed versus documented** (search = I looked for each value as raw hex in the transaction's calldata and event logs):

| Field | Documentation | Observed | Matches |
|---|---|---|---|
| Registered address (both accounts) | Public | Each account's address appears in its own registration calldata and logs | Yes |
| Shield: address and amount | Public | Account 1 and 3.3333 found in calldata and in the token Transfer logs | Yes |
| **Shielded send: sender, recipient, amount** | Not public | Neither account address nor the 1.2345 amount was found by the stated raw-hex searches of calldata and logs | Consistent within search scope |
| Unshield: address and amount | Public | Account 2 and 0.5432 found in calldata and logs | Yes |
| Relayer address | Public | The relayer is the transaction sender (`from`) in all five | Yes |
| Gas fee | Public | Fee flows are decoded Transfer logs (see below) | Yes |
| Timing | Public | Block timestamps | Yes |
| Nullifiers / commitments | Public | Not yet matched to decoded event names | Pending |
| Token of a shielded payment | Hidden in shared vault | Not tested | Not tested |

**Shielded send, in one sentence:** the public record shows the relayer, the fee flows and the time; my specified raw-hex searches did not find either test account address or the 1.2345 payment amount. This does not rule out inference from other data (section 6).

**Fee flows (decoded from public Transfer logs).** All fees were paid in RLS.

| Step | Fee paid | To relayer | To `0x71af…8b95` | Refunded to payer |
|---|---|---|---|---|
| Register (account 1) | 160.08 | 101.778432 | 15.2667648 | 43.0348032 |
| Register (account 2) | 160.08 | 101.778432 | 15.2667648 | 43.0348032 |
| Shield | 154.56 (from the vault) | 134.4 | 20.16 | none shown |
| Send | 82.8 (from the vault) | 72 | 10.8 | none shown |
| Unshield | 70.0254504 (from account 2) | 57.932112 | 8.6898168 | 3.4035216 |

- In every row the amount to `0x71af…8b95` equals exactly 15% of the amount to the relayer. This is an observed arithmetic ratio, **not proof of the recipient’s identity or purpose**; I did not verify who controls `0x71af…8b95`.
- For the shield and the send, the fee was paid out of the shared vault (shielded RLS), and the **fee amounts are public**. For the unshield and registrations, the fee was paid from the user's public balance through the gas forwarder.
- In this small sample the fee differed by operation and was identical for the two registrations. Whether that lets an observer classify unknown transactions was not tested here.

**Contracts involved** (names and creators as shown on the testnet explorer):

| Address | Explorer name | Notes |
|---|---|---|
| `0x57029f958917C80Db8cce0ab02d380fE9778B6c3` | EnygmaRelay | Verified source; `to` of every transaction above |
| `0xEb3AA5e1E20E29c73148909D8582A41A32D68046` | RlsGasForwarder | Verified source |
| `0x9C5Ad5e5Ea5b5910E7fD1E1CC7b70ce0e4bF06c2` | SharedVaultProxy (implementation: SharedVault) | Verified; holds 28 tokens per the explorer |
| `0x07E17E17E17E17E17E17E17E17E17E17E17E17EA` | Rayls (RLS) token proxy | Verified |
| `0x6769A5A6f405861f4493ec8dFfedd13ad1a56f3A` | SignedRlsRate | Verified; first log of the shield and send transactions |

Observation (explorer data, no interpretation): the creator of each of these contracts is the same address, `0xa5…0Ac8`, which is also the sender of every transaction in this study.

**Event logs, undecoded.** The shield and send each emit additional vault events whose full semantics were not decoded here. The raw-hex search cannot establish that no indirect relationship can be inferred.

### 3.3 Enygma Sovereign (documented, not independently tested)

An institution runs its own permissioned Rayls Sovereign chain, and chains connect through a shared hub in a Private Network. The Private Network operator (for example a central bank, clearing house, financial market infrastructure provider or banking-group parent) supervises through **Auditor View** and the **Auditor Explorer**. Institutions share encrypted view keys at network registration. Audit access is **network-wide**, scoped view keys are not supported, and auditors cannot spend or freeze funds. Transactions that never cross the hub are outside the network auditor's view.

### 3.4 Privacy depends on network size (documented)

| Network participants | Counterparty privacy per the docs |
|---|---|
| 2 | Counterparty is identifiable |
| 3 | Limited; participants can infer counterparties |
| 4 to 6 | Stronger among participants |
| More than 6 | Each transaction includes six participants |

Network members and hub validators can see which institutions take part in a transaction, the token type, the time, and commitments, nullifiers and encrypted messages. The docs recommend at least four participants when institutions must conceal activity from one another.

### 3.5 Limits Rayls documents itself
- The zero-knowledge proofs (Groth16 over BN254), passkeys and signatures are **not post-quantum**. Only note and view-key encryption uses ML-KEM-768 (NIST FIPS 203). Enygma should not be described as entirely quantum-resistant.
- The testnet's Groth16 keys come from a **single-party trusted setup**; production would require a multi-party ceremony.
- The Rayls Public Chain is permissionless and protocol-level KYC is not required; applications and Sovereign institutions set their own rules.
- Enygma Public is not production-ready.

---

## 4. Can public shielding and unshielding be linked? (Check C): inconclusive

**Answer:** Public shielding and unshielding expose token, amount and address information, so correlation is a legitimate question. **This study cannot quantify linkability across the vault’s full history** because the historical dataset failed a positive coverage check.

I ran a read-only scan of ERC-20 `Transfer` logs involving the Enygma Public SharedVault using the testnet JSON-RPC endpoint. The attempted block range was **21,567,375–28,304,506**; the script retrieved **33 candidate vault-related transfers**. Direction-based classifications (incoming shield candidates, outgoing unshield candidates and fee candidates) were provisional, not independently decoded operation types.

A historical transaction within that range was present in the RPC's block record and in the testnet explorer's indexed transaction logs, including a standard token transfer into SharedVault, yet the tested RPC receipt and block-log requests returned no corresponding event. Therefore the 33 retrieved records **must not** be described as the full vault history. The technical discrepancy's root cause, prevalence and remediation were not established; details can be shared through the appropriate private reporting channel before any public infrastructure assessment.

**Result:** I do not publish vault-wide exact-amount matches, counterparty overlap rates or inferred anonymity statistics from this incomplete sample. That limitation does **not** negate the narrower controlled-transaction observations in Section 3, and it does **not** prove that shielded payments are unlinkable.

---

## 5. How to choose

- **If you only need to hide amounts**, amount-only tools (Solana Confidential Transfers, eERC, standard Zama tokens) may be enough, but your supplier network stays visible.
- **If you must also hide who you pay**, look at designs that hide counterparties: Aleo private transfers, Canton, Prividium, Aztec, or Rayls Enygma.
- **If the auditor should see only some payments**, compare scoped mechanisms (Prividium roles, Aleo record keys, Zama per-value permissions, Canton observers) with the all-or-nothing keys in eERC and Rayls.
- **If you need production today**, check each project's own status. Rayls Enygma Public is a testnet pilot, and Aztec calls its mainnet alpha.
- **If several institutions must hide activity from each other**, a Rayls Private Network needs at least four participants for stronger counterparty privacy per its docs.

---

## 6. What this does not establish

- Privacy observations for Enygma Public come from **one testnet and one controlled run in December 2026**, with two test accounts. Mainnet examples are a separate public-chain baseline. None of these checks is a security audit or guarantee.
- "Not found in calldata or logs" means a raw-hex search found nothing. It does **not** prove that a value cannot be recovered by other means, for example through registry data, off-chain data, or cryptographic weaknesses.
- The competitor comparison is **documentation only**. I did not test those networks, and documentation can change; Section 2 links each project to a primary documentation source.
- I did not verify a live production deployment for eERC, nor the publication date of ZKsync's Prividium features page.
- Nothing here is legal, regulatory or investment advice. A compliance review of any option should use the vendor's current documentation and a qualified adviser.

---

## 7. Frequently asked questions

### Can auditors see private blockchain transactions?

**Sometimes, yes.** A privacy system can keep payment details from public viewers while granting an authorized auditor access through a viewing key, observer role or access-control policy. The scope varies by implementation; an auditor is not automatically granted access on every privacy chain.

### Can a company hide supplier payments from competitors on a public blockchain?

**It depends on the protocol.** Hiding only amounts leaves counterparties and timing visible, which can still reveal supplier relationships. Systems that conceal counterparties can reduce that visibility, but public on/off-ramp activity and metadata may still enable inference.

### What is selective disclosure in blockchain payments?

**Selective disclosure means authorized viewers can see information that general observers cannot.** It might use encryption keys, viewing keys, permissions, or application-level roles. Always distinguish *who* grants access, *which* records can be disclosed, and *whether* a recipient can later revoke it.

### Does Rayls Enygma Public hide amounts and addresses?

**For shielded payments, Rayls documents that the sender, recipient and amount are hidden from public observers.** The same documentation states that shield and unshield operations expose public address, token and amount data. In this study, the specified raw-hex search of one shielded send did not find the test accounts' addresses or the entered amount, consistent with that narrower claim.

### Who can audit Rayls Enygma Public today?

**According to the consulted testnet documentation, Rayls is the auditor of the current Enygma Public pilot.** Account view-key material is made available to the authorized auditor at registration. This is not the same as an institution independently appointing a private auditor or giving a third party narrowly scoped access to a single payment.

### Is Rayls Enygma Public on mainnet?

**Not as of this research snapshot (December 13, 2026).** Rayls describes Enygma Public as a **testnet pilot**. Do not confuse the existing Rayls Public Chain mainnet with Enygma Public production availability.

### Does an auditor's viewing key allow spending or freezing funds?

**No, not by itself in the documented Rayls model.** Seeing confidential transaction information and authorizing movement of funds are distinct capabilities. Other application roles or contracts may introduce separate control powers.

### Does this research prove that private transfers cannot be linked?

**No.** It reports transaction-specific public-data checks, not a complete cryptographic or network-traffic audit. An attempted vault-wide correlation analysis was inconclusive because historical event coverage could not be validated.

---

## 8. Reproduce the tests

```
scripts/capture_tx.py      read-only capture of any transaction (used for section 1)
scripts/capture_tx_v2.py   capture + decoded Transfer logs + address/amount search matrix (section 3.2)
scripts/list_logs.py       lists every log's emitting contract and topic0 from saved captures
scripts/scan_vault.py      optional historical scan; output known to be incomplete
data/                      optionally committed redacted captures or aggregate outputs
evidence/                  optional screenshots (only if actually added)
```

The scripts listed above are the **intended project structure**. Only files actually uploaded to the repository are available to readers; remove any unavailable entries before publishing. The capture and scanning utilities are designed for read-only RPC queries, not wallet transactions. Python 3.8+ is sufficient for the described standard-library scripts.

```powershell
# section 1
python scripts/capture_tx.py --rpc https://mainnet-rpc.rayls.com --label rayls_main_a --tx 0xaf0ab476ca67dd383f8e2dde286c7e05ebfb374f4f578e955aa7e9e7cc7065ba --tx 0x400b9ab64f60ca8caf05331a46208f4b6d4a161b234c3b8a1c765ee6589b93a1

# section 3.2 (testnet)
python scripts/capture_tx_v2.py --rpc https://testnet-rpc.rayls.com/ --expect-chain 7295799 --tx shield=0x2979585e594da5b49f0ee31aca9a09f992ff7baaaff45eb7aeec0021cf1e7035 --tx send=0x78d305bd05cdde80875edde569270a6495058f1c9683b96c249bebc5a9f1625e --addr account1=0x4614a06c604d85F2938C5D1F72dCAb6F1750F5C5 --addr account2=0x556A93C9D60C77Bc8C05933cBe02304330694E9a --amount 3.3333 --amount 1.2345 --amount 0.5432
```

---

## 9. Primary sources

Sources consulted December 9–13, 2026. Technical documentation and deployment status can change after this research snapshot.

**Rayls**
- Enygma Public: https://docs.rayls.com/docs/enygma-public
- How Enygma Public works: https://docs.rayls.com/docs/how-enygma-public-works
- Who sees what: https://docs.rayls.com/docs/enygma-public-who-sees-what
- Privacy and auditing: https://docs.rayls.com/docs/enygma-privacy-and-auditing
- Private Network roles: https://docs.rayls.com/docs/private-network-roles
- Auditor Explorer: https://docs.rayls.com/docs/private-network-auditor-explorer
- Architecture: https://docs.rayls.com/docs/rayls-high-level-architecture
- Try Enygma Public on testnet: https://docs.rayls.com/docs/try-enygma-public-on-testnet
- Public Chain and KYC: https://www.rayls.com/products/public-chain
- What is Rayls: https://www.rayls.com/what-is-rayls
- Enygma repository: https://github.com/raylsnetwork/Enygma
- Explorers: https://explorer.rayls.com and https://testnet-explorer.rayls.com

**Others**
- Solana confidential transfer: https://solana.com/developers/docs/tokens/extensions/confidential-transfer
- Solana privacy and transfer controls: https://solana.com/developers/docs/tokenization/compliance/privacy-and-transfer-controls
- Zama protocol: https://docs.zama.org/protocol and https://www.zama.org/confidential-tokens
- Aleo: https://docs.aleo.org/learn/core-concepts/public-and-private-state/ and https://aleo.org/post/aleo-mainnet-faq/
- Avalanche eERC: https://build.avax.network/integrations/encrypted-erc and https://github.com/ava-labs/EncryptedERC
- ZKsync Prividium: https://docs.zksync.io/zk-stack/prividium/features
- Canton privacy model: https://docs.canton.network/overview/learn/privacy-model and https://docs.canton.network/appdev/deep-dives/privacy-model
- Aztec Alpha: https://docs.aztec.network/participate/alpha and wallets/keys: https://docs.aztec.network/participate/basics/wallets
- Ethereum Foundation IPTF map (third-party summary of Aztec): https://www.mintlify.com/ethereum/iptf-map/vendors/aztec
