# AUA toy Bitcoin: presentation script

## Before class

1. On a 64-bit Windows 10/11 computer, extract the entire portable ZIP. Open the extracted `blockchain` folder and double-click `START PRESENTATION.cmd`. Keep its `runtime` folder alongside the source files; it contains Python, so no installation is needed.
2. Wait for the browser to open. Leave the launcher window open. It automatically starts three real Python nodes and their wallets. No terminal commands or key copying are needed.
3. The website's top-right badge must say **Live · 3 Python nodes**. If it says **Recorded**, you are viewing the hosted companion, which shows genuine captured evidence, not a live network. Use the local website for the live demonstration.
4. If you have practiced already, click **Fresh demo**. The three balances, heights and pending counts must all be zero. This resets only the presentation nodes' in-memory ledgers, not any other project or wallet.
5. Keep the default transaction amounts, 30 and 20. If the projector crops the website, use the browser's zoom-out control once. No internet is required for the local demo.

Allow roughly 4-6 minutes. The exact mining and test durations vary. Read the short “Say this” note beside each step, or use the fuller script below. You can keep this file open on your own screen while sharing the website.

## Opening: show the empty network

**Do:** Open Demonstration. Point to Alice, Bob and Carol. Expand one **Public key & node details** disclosure.

**Say:** “This is an AI-generated toy version of Bitcoin. The assignment allows a language other than C++ and prefers Rust; I used Python to keep the code short and dependency-free. It has transactions, blocks, CPU mining, gossip, ECDSA wallets, a transaction UI and tests. These are three independent nodes starting from the same genesis block.”

**Explain if asked:** The code was produced using AI tools, as required. Your role is to read, review and understand it. Do not claim you personally typed the implementation.

## Create two spendable inputs

**Click:** **Mine Alice’s two blocks**. Wait for completion.

**Look for:** Alice = 100, Bob = 0, Carol = 0. Every node has height 2 and pending 0. The two new blocks have hashes beginning with `00`.

**Say:** “Alice mined two blocks. Each block creates a 50-coin reward, so Alice has two separate unspent transaction outputs. Mining uses one sequential CPU nonce loop. It searches for a SHA-256 block hash beginning with two zero hex digits. There is no GPU mining or mining multithreading.”

## Make a transaction with multiple inputs and outputs

**Do:** Leave **To Bob = 30** and **To Carol = 20**.

**Click:** **Sign & send transaction**.

**Look for:** **2 signed inputs**, **3 outputs**: Bob 30, Carol 20, Alice 50 change. All three nodes show pending 1; their confirmed balances remain 100, 0, 0.

**Say:** “This one transaction spends both 50-coin inputs. It creates three outputs: 30 to Bob, 20 to Carol and 50 change back to Alice. The input and output totals are equal. Every input has an ECDSA signature that covers all input references and every recipient and amount. The transaction contains no scripts.”

**Do:** Expand **Signed transaction JSON**. Point out `inputs`, `outputs`, `signature`, input `tx` and `index`.

**Say:** “All three nodes now have the pending transaction. Alice's only configured outgoing peer is Bob; Bob forwards to Carol. This is gossip over HTTP. The controller reads each node's state; it does not copy the transaction into all three nodes itself. Balances here count confirmed coins, so they have not changed yet.”

## Confirm the transaction in a mined block

**Click:** **Mine confirmation on Bob**.

**Look for:** Every node has height 3, pending 0 and the same chain tip. Alice = 50, Bob = 80, Carol = 20.

**Do:** Expand **Inspect block 3** under Blockchain. Point to its actual `hash`, `previous`, `nonce` and transaction list.

**Say:** “Bob mined the block containing the transaction. Its hash starts with 00, and the previous-hash field links it to the preceding block. Bob receives the 30-coin payment and a 50-coin mining reward, so his balance is 80. Alice has 50 change; Carol has 20. Gossip has brought all three nodes to the same chain.”

## Demonstrate signature validation and double-spend rejection

**Click:** **Check signatures & double spends**.

**Look for:** Three successful validation results, including the real node error **Missing or double-spent input**.

**Say:** “The original signature verifies. If I change the amount while keeping the signature, verification fails. I also resubmit the already confirmed transaction to the actual node over HTTP. It rejects the request because the referenced outputs have already been spent. These results come from the implementation, not prewritten success labels.”

The signature comparison directly calls the project's `crypto.verify` function. The double-spend demonstration sends an actual HTTP request to Alice. The automated tests additionally cover invalid signatures and duplicate inputs in transaction validation.

## Run tests and show source

**Click:** **Run full test suite**. Wait; usually this takes about 10-25 seconds. Then click **Tests & source** in the sidebar.

**Look for:** The unedited `python -m unittest -v` output, exit code 0 and final **OK**. Read the actual number of tests shown. Do not say tests passed if the runner reports a failure.

**Say:** “The suite checks SHA-256 known answers, ECDSA and tampering, multiple inputs and outputs, double spends, block validation, proof of work, competing chains, pending transactions, three-node gossip and synchronization after a restart.”

**Click:** **crypto.py**, then **node.py** in the source tabs.

**Say:** “SHA-256 and secp256k1 ECDSA are implemented directly with integer arithmetic. There is no cryptographic library or ready-made Bitcoin client. The node uses a sequential mining loop and a single-threaded HTTP server. The three processes are separate peers, not parallel mining workers. The presentation asks only one node to mine at a time.”

## Finish: state the scope honestly

**Click:** **How it works** if you want the requirement mapping visible.

**Say:** “The core is deliberately small. It has the required transactions, mining, blocks, gossip, ECDSA wallets, UI and tests. It has no transaction scripts, SegWit, GPU mining, mining threads, fees or difficulty adjustment. The website and launcher are presentation tools around that core.”

If asked about limitations: “The difficulty and reward are fixed. The public key itself is the recipient identifier. Chains and mempools are in memory; wallet keys are plaintext files. Peers are manually configured. The node can synchronize from a running peer at startup, but this toy gossip loop does not guarantee delivery to a peer that was offline. This is not production Bitcoin.”

## Quick reference

| Point | Alice | Bob | Carol | Height / pending at every node |
|---|---:|---:|---:|---|
| Fresh demo | 0 | 0 | 0 | 0 / 0 |
| After Alice mines twice | 100 | 0 | 0 | 2 / 0 |
| After sending | 100 | 0 | 0 | 2 / 1 |
| After Bob confirms | 50 | 80 | 20 | 3 / 0 |

- **Why change?** Inputs are spent in full. The unspent remainder becomes a new output back to Alice.
- **Why Bob has 80?** 30 received + 50 reward for mining the confirmation block.
- **Why balances do not move immediately?** The UI shows confirmed balances; pending coins are not confirmed yet.
- **What is a UTXO?** An unspent output identified by a previous transaction ID and an output index.
- **What chooses a chain?** The longer valid chain, because all mined blocks have the same difficulty. Equal-length ties retain the current chain.
- **What prevents spending someone else's coins?** The signature must verify under the public key stored in the spent output.
- **Does the SHA-256 implementation have independent checks?** The tests compare it with fixed published known-answer digests, rather than a second call to itself.
- **What is the UI wrapper?** `present.py` orchestrates the three nodes and gathers evidence. It adds no new transaction or consensus mechanism. `/pool` is a read-only inspection endpoint.
- **What is recorded mode?** The hosted page replays captured results of a genuine run; it does not execute Python in the browser. Use the launcher for live execution.

## If something goes wrong

- Wait for a mining/test action to finish. Do not click repeatedly. On slower hardware, allow several minutes. If a timeout error appears, retry the same step: completed mining and sending are detected and are not repeated.
- Click **Fresh demo** and follow the steps from the beginning. This intentionally clears the demonstration ledgers.
- If the local website is unavailable, close the launcher using Ctrl+C, then double-click it again. Reopening while it is running simply opens the existing demo.
- If another application uses port 8765, the launcher prints an error. Run `python present.py --port 8766` only in that case; it opens the alternate address itself.
- The hosted companion contains a clearly labeled recorded walkthrough, actual test transcript, source, this script and a downloadable project. If you show it, call it recorded evidence, not a live network.
- If Windows says Python was not found, use the updated portable ZIP and extract the entire archive, including `runtime/`. Do not copy only the launcher. Source-only use requires an existing Python 3.10+ installation; the launcher tries both `py -3` and `python`.

## After class

Use Ctrl+C in the launcher window. That shuts down the controller and its three owned node processes. Closing the browser alone does not stop them. The launcher and site need no internet for local execution.

This script maps the supplied requirements to demonstrable evidence. The instructor decides the grade; full points cannot be guaranteed. Read the short explanations above so you can answer questions in your own words.
