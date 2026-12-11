'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {loadSecrets, KEYS} = require('./productos_demo.cjs');

const content = KEYS[0]+'="fixture user"\n'+KEYS[1]+'="fixture# password"\n'+KEYS[2]+'=123\nOTHER_VAR=ignored\n';
function fixture(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(),'secret-fixture-'));
  t.after(() => fs.rmSync(dir,{recursive:true,force:true}));
  const file = path.join(dir,'.env');
  fs.writeFileSync(file,content,{mode:0o600});
  return file;
}
test('parse only selected keys; no shell execution',t=>{
  const result=loadSecrets(fixture(t));
  assert.deepEqual(Object.keys(result),KEYS);
  assert.equal(result[KEYS[1]],'fixture# password');
});
test('reject insecure file mode',t=>{
  const file=fixture(t); fs.chmodSync(file,0o644);
  assert.throws(()=>loadSecrets(file));
});
test('reject missing key',t=>{
  const file=fixture(t);fs.writeFileSync(file,KEYS[0]+'=fixture\n');
  assert.throws(()=>loadSecrets(file));
});
test('reject symlink',t=>{
  const file=fixture(t), link=file+'.link';fs.symlinkSync(file,link);
  assert.throws(()=>loadSecrets(link));
});
test('reject hard link',t=>{
  const file=fixture(t);fs.linkSync(file,file+'.hard');
  assert.throws(()=>loadSecrets(file));
});
