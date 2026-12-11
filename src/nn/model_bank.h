#ifndef TB_MODEL_BANK_H
#define TB_MODEL_BANK_H
#include "model_gate.h"
#define TB_MB_MANIFEST_BYTES (24u+32u*A4N_EXPERTS)
typedef struct tb_mb tb_mb;
typedef struct {const unsigned char *data;size_t size;} tb_mb_blob;
/* Caller pins public key and independently retained minimum generation.
 * No disk publication or persistent watermark is implemented here. */
tb_mb *tb_mb_create(const unsigned char pub[32],uint64_t min_generation);
/* Close only after all callers have joined. */
void tb_mb_destroy(tb_mb *b);
/* Canonical signed bytes: magic, generation, common qualification cutoff,
 * 24 SHA256 digests in expert-ID order. */
int tb_mb_manifest(uint64_t generation,uint64_t qualified_end,const unsigned char digests[A4N_EXPERTS][32],unsigned char out[TB_MB_MANIFEST_BYTES]);
/* Immutable input buffers for duration of synchronous call. All experts are
 * verified before the writer lock; failed publication leaves old bank intact. */
int tb_mb_publish(tb_mb *b,const unsigned char manifest[TB_MB_MANIFEST_BYTES],const unsigned char signature[64],const tb_mb_blob blobs[A4N_EXPERTS],uint64_t origin);
/* Callback sees one immutable generation under a reference lease. Do not retain
 * pointers after callback or destroy the bank; return 1 for success. */
typedef int (*tb_mb_visit)(void *ctx,uint64_t generation,const a4g_model models[A4N_EXPERTS]);
int tb_mb_read(tb_mb *b,uint64_t origin,tb_mb_visit visit,void *ctx);
#endif
