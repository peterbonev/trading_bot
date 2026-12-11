# A4.13A.169A.3a — native unattached ordinary Node dependency

HyperROOT development dependency:
- Repository: https://github.com/peterbonev/hyperroot
- Branch: dev/trading-node-lifecycle
- Pinned commit: 4d214537d3913a3badfb4fdbb0ce3253270a172f
- Base: db88f1d66dbb5bd8d9ec18179b3aa7b5db1ccfab
- Interface: include/hr_unattached_node.h
- Native implementation: src/foundation/hr_unattached_node.c
- Qualification: make test-unattached-node (registered; full checkout test still required).

The ordinary Node uses HR_DESC_NODE, HRPersistentNodeIdentity, and the existing slab-backed HRArena. It does not allocate HRShadowID or a separate trading database. The root ID defines the immutable namespace, not membership. The direct reference binds arena ID, node/root identity and descriptor offset. Allocation copies canonical payload bytes, adds no topology edge, and returns a direct handle. Node payload stays unchanged when the trade settles; the future attachment transaction must reference that same Node. No extra permanent node allocation on attachment. Duplicate matching conditions need native merge semantics. Failed trades never become attached; negative outcomes invalidate matching active evidence via append-only topology/metadata in the subsequent implementation.

Allocation component tested locally in strict optimized C11 and ASan/UBSan builds against hash-verified upstream headers and arena/identity source, and relevant descriptor/realization function excerpts. Verified all three new source/test Git blob hashes. Full upstream and trading repository regression builds have not run for this stage. No runtime binding yet, no durable recovery or actual forest lookup/attachment, no trade submission. RAM arena must not be reset while outstanding Node references exist. Root identity issuance and caller serialization are trusted inputs. Upstream main and existing dev/runtime-v1 branch untouched; new dev/trading-node-lifecycle branch used because Git ref namespace already contains dev/runtime-v1. No GitHub Actions.

Next A169A.3b: canonical versioned ratio payload and trading adapter, append-only native Node persistence and membership/settlement commit interface. Implement positive attachment and nonpositive rejection with original Node identity, direct addressing and replay/recovery; qualify before enabling any new shadow execution path. Preserve A168 registry and old 24-expert ABI only as experimental baseline. Production HOLD.
