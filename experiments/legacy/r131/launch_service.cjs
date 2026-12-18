'use strict';
const path=require('node:path');
const {loadSecrets}=require('../r114h/productos_demo.cjs');
try{
  const args=process.argv.slice(2);
  if(!(args.length===2||(args.length===4&&args[2]==='--demo-policy')))throw Error();
  const root=path.resolve(__dirname,'..');
  const env={...process.env,...loadSecrets(path.join(root,'.env'))};
  process.execve('/usr/bin/python3',['/usr/bin/python3',path.join(__dirname,'run_service.py'),...args],env);
}catch(_){console.error('GATEWAY_SERVICE_HOLD');process.exitCode=2;}
