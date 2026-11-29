'use strict';
// ProductOS Secret Manager synchronizes .env. Parse without shell evaluation.
const fs = require('node:fs');
const path = require('node:path');
const {parseEnv} = require('node:util');
const KEYS = ['DUKASCOPY_DEMO_USERNAME', 'DUKASCOPY_DEMO_PASSWORD', 'DUKASCOPY_DEMO_ACCOUNT_ID'];

function loadSecrets(file) {
  const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    const st = fs.fstatSync(fd);
    if (!st.isFile() || st.uid !== process.getuid() || (st.mode & 0o077) || st.nlink !== 1 || st.size > 65536)
      throw new Error('insecure secret file');
    const parsed = parseEnv(fs.readFileSync(fd, 'utf8'));
    if (!KEYS.every(k => typeof parsed[k] === 'string' && parsed[k].length > 0))
      throw new Error('incomplete demo credentials');
    return Object.fromEntries(KEYS.map(k => [k, parsed[k]]));
  } finally { fs.closeSync(fd); }
}
function main() {
  const args = process.argv.slice(2);
  if (!(args.length === 2 || (args.length === 3 && args[2] === '--qualify-auth')) || !['--sdk','--deps'].includes(args[0])) throw new Error('expected SDK or dependency directory');
  const root = path.resolve(__dirname, '..');
  const secrets = loadSecrets(path.join(root,'.env'));
  const env = {...process.env, ...secrets};
  process.execve('/usr/bin/python3', ['/usr/bin/python3',path.join(root,'r114e/supervise.py'),...args,'--prefer-ipv6','--credentials-env'],env);
}
module.exports = {loadSecrets, KEYS};
if (require.main === module) {
  try { main(); }
  catch (_) { console.error('R114H_SECRET_OR_LAUNCH_BLOCKED'); process.exitCode = 2; }
}
