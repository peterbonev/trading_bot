'use strict';
const path=require('node:path');
const {loadSecrets}=require('../r114h/productos_demo.cjs');
try{
  const args=process.argv.slice(2);
  if(!(args.length===1||(args.length===2&&["XAUUSD","XAGUSD"].includes(args[1]))))throw Error();
  const root=path.resolve(__dirname,'..');
  const env={...process.env,...loadSecrets(path.join(root,'.env'))};
  process.execve('/usr/bin/python3',['/usr/bin/python3',path.join(__dirname,'sample.py'),...args],env);
}catch(_){console.error('HISTORY_LAUNCH_BLOCKED');process.exitCode=2;}
