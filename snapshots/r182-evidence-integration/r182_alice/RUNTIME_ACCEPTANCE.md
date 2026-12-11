# R182-ALICE-B — actual R180 runtime bridge

Parent: a4e66831da5f565d04cfc2bd8711de3aa6dcde99.
No changes to R178/R180 trading logic. No paid inference, ProductOS, GitHub Actions,
broker access or HyperROOT work.

## Reproduce
From repository root, with Node.js >=24 and Python 3.10+:
```sh
cd r182_alice
python3 -m unittest -v test_export_status.py test_workspace_runtime.py
cd ..
```
The compatibility run used Node 22.16.0 and Python 3.13.5, 13/13 tests
(seven previous bridge tests plus six real R180 process tests). Eight imported
source files matched their Git blob hashes. Full Node-RED / FIX / OAuth
regressions were not rerun. Node 24 qualification remains required.
All test children terminate; synthetic orders never reach a broker.

## Workspace acceptance (operator, local machine only)

1. Install OpenAlice using reviewed official installation instructions:
   https://www.openalice.ai/docs/getting-started/installation
2. Start a Chat Workspace; choose Codex or the shell agent. Keep broker packs,
   AI push authority and schedules disabled. Do not inherit broker or internal
   credentials. Use separate Linux identities and a reviewed report copy.
3. In the operator shell, follow README.md for one-shot R180 status export.
   Copy only the fresh status.json and read_workspace_status.py to the
   actual Workspace directory shown in OpenAlice. Do not copy tokens or .env.
4. In the Workspace terminal run:
   python3 read_workspace_status.py status.json
   Expect DISABLED_UNQUALIFIED for a fresh disabled R180 report. After its
   30-second validity expires, expect STALE (exit 2). A failed export is HOLD
   (exit 2). Do not extend timestamps or schedule refresh jobs.
5. Ask the workspace agent to explain the classification without invoking
   external tools, changing files, trading or scheduling. Report only
   simulated equity and explicit virtual-position presence.
6. Record OpenAlice version, Node version, workspace command output and
   whether the agent correctly reports both fresh and stale evidence.

The reader checks schema and expiry, not cryptographic authenticity. File
ownership and OS isolation remain operator responsibilities. A disabled
fixture may still contain a virtual position after kill-switch; the reader
preserves that field. No actual OpenAlice installation/agent session occurred
in this test environment; local acceptance remains HOLD. IC Markets auth
and real Sol qualification remain HOLD. HyperROOT final pass only.
