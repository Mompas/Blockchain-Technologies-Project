# Blockchain Technologies Project

Minimal AI-generated toy Bitcoin for the AUA Blockchain Technologies course.

## Run the complete presentation on Windows

1. Download [blockchain-windows-fixed.zip](blockchain-windows-fixed.zip?raw=true).
2. Right-click the ZIP and choose **Extract All**.
3. Open the extracted `blockchain` folder and double-click **START PRESENTATION.cmd**.
4. Follow the website's guided buttons and presenter notes. Leave the launcher window open.

The ZIP contains the complete project, presentation website, tests, and official portable Python runtime for Windows 10/11 x64. No Python installation is needed. Stop any older running copy with Ctrl+C before launching this version.

[Read the presentation script](PRESENTATION.md).

## Implementation

The readable Python files here implement custom SHA-256, secp256k1 ECDSA wallets, multiple-input/multiple-output UTXO transactions, linked blocks, single-threaded CPU proof of work, HTTP gossip, and validation tests. No cryptographic packages or Bitcoin clients are used. The complete website assets and runtime are inside the ZIP; extract it for execution.

The latest fixes allow slower laptop requests, retry peer delivery, bypass local proxy settings, and resume interrupted presentation steps without duplicating mining or payments. Eight tests passed, including a regression that deliberately loses successful mining and payment replies.

Chains and mempools are in memory. Wallets persist locally in plaintext. This educational implementation has fixed difficulty/rewards and no scripts, SegWit, transaction fees, GPU mining or mining threads.

## Tests

Inside the extracted `blockchain` directory:

```powershell
.\runtime\python.exe -m unittest -v
```

The Python runtime license is included inside the ZIP at `blockchain/runtime/LICENSE.txt`. Private wallets, logs, and temporary files are excluded.
