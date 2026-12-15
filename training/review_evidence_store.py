"""Offline content-addressed reviewed evidence retention in a trusted directory.

Pins must come from an independent reviewer. A local file is not an authority,
trusted clock, signature, or rollback-proof record of the latest generation.
"""
import hashlib,json,os,re,stat
from pathlib import Path

MAX_BYTES=64*1024*1024
SCHEMAS={'TBPROTECTIONGENERATION01','TBPROTECTIONMIGRATION01',
         'TBPROTECTIONMIGRATIONREVIEW01','TBPROTECTIONSNAPSHOTREVIEW01',
         'TBREPLAYEXECREVIEW01','TBREPLAYEXECREVIEW02','TBFILLIDENTITYREVIEW02',
         'TBMULTIFILLREPLAYREVIEW01',
         'CTRADER_EXECUTION_CAPTURE01','JFOREX_EXECUTION_CAPTURE01',
         'TBBROKERWATERMARKREVIEW01','TBPROTECTIONBIND01','TBPROTECTIONBIND02'}


def need(ok,msg):
    if not ok:raise ValueError(msg)


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def pin(obj):return hashlib.sha256(canonical(obj)).hexdigest()


def check(obj,trusted,schema):
    need(type(obj) is dict and schema in SCHEMAS and obj.get('schema')==schema and pin(obj)==trusted,'review evidence schema/pin')
    return canonical(obj)+b'\n'


class Store:
    """Existing trusted local directory, no overwrite or deletion API.

    File sync precedes atomic no-clobber publication; directory sync precedes
    success. Retry with the identical independently retained pin only.
    """
    def __init__(self,root):
        self.root=Path(root);self.fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def close(self):
        if self.fd is not None:os.close(self.fd);self.fd=None
    def name(self,trusted):
        need(self.fd is not None and type(trusted) is str and re.fullmatch('[0-9a-f]{64}',trusted) is not None,'store or pin')
        return trusted+'.json'
    def _read(self,name,trusted,schema,sync=False):
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=self.fd)
        with os.fdopen(fd,'rb') as f:
            need(stat.S_ISREG(os.fstat(f.fileno()).st_mode),'evidence file type')
            raw=f.read(MAX_BYTES+1);need(len(raw)<=MAX_BYTES,'evidence size')
            obj=json.loads(raw);need(raw==check(obj,trusted,schema),'noncanonical evidence')
            if sync:os.fsync(f.fileno())
        return obj
    def load(self,trusted,schema):return self._read(self.name(trusted),trusted,schema)
    def retain(self,obj,trusted,schema):
        name=self.name(trusted);raw=check(obj,trusted,schema);need(len(raw)<=MAX_BYTES,'evidence size')
        # Directory-relative temporary creation avoids a root-path substitution.
        tmp='.review-'+os.urandom(16).hex();fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.fd)
        try:
            with os.fdopen(fd,'wb',buffering=0) as f:
                need(f.write(raw)==len(raw),'short evidence write');os.fsync(f.fileno())
            try:os.link(tmp,name,src_dir_fd=self.fd,dst_dir_fd=self.fd,follow_symlinks=False)
            except FileExistsError:
                need(self._read(name,trusted,schema,sync=True)==obj,'existing evidence mismatch')
            os.unlink(tmp,dir_fd=self.fd);tmp=None
            os.fsync(self.fd)
            return self.load(trusted,schema)
        finally:
            if tmp is not None:
                try:os.unlink(tmp,dir_fd=self.fd)
                except FileNotFoundError:pass
