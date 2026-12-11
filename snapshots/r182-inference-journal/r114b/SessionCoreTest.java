import java.time.Instant;

public final class SessionCoreTest {
    static int checks;
    static final Instant T = Instant.parse("2026-11-29T00:00:00Z");
    static SessionCore.Account a(String id, boolean demo, double balance) {
        return new SessionCore.Account(true,demo,"user",id,"USD",balance,balance,balance,0,0);
    }
    static void check(boolean yes) { if (!yes) throw new AssertionError("check "+(checks+1)); checks++; }
    static SessionCore ready() {
        SessionCore c=new SessionCore("user","id");
        var first=c.start(); check(first.op()==SessionCore.Op.AUTH);
        var v=c.connected(first.token()); check(v.op()==SessionCore.Op.VERIFY);
        c.account(v.token(),a("id",true,100),T); check(c.snapshot().phase()==SessionCore.Phase.READY);
        return c;
    }
    public static void main(String[] args) {
        var c=ready(); long g=c.snapshot().token();
        c.account(g,a("id",true,101),T.plusSeconds(1)); check(c.snapshot().values().balance()==101);
        c.account(g,a("id",true,99),T); check(c.snapshot().values().balance()==101);
        var fast=c.disconnected(true); check(fast.op()==SessionCore.Op.FAST && fast.delayMs()==0);
        check(c.snapshot().stale() && c.snapshot().values().balance()==101);
        check(c.disconnected(true).op()==SessionCore.Op.NONE);
        c.account(g,a("id",true,999),T.plusSeconds(2)); check(c.snapshot().values().balance()==101);
        var auth=c.failed(fast.token(),true,true); check(auth.op()==SessionCore.Op.AUTH);
        check(c.connected(fast.token()).op()==SessionCore.Op.NONE);
        var v=c.connected(auth.token()); check(c.snapshot().stale());
        c.account(v.token(),a("id",true,102),T.plusSeconds(3)); check(!c.snapshot().stale());
        check(c.snapshot().values().balance()==102);
        var full=c.disconnected(false); check(full.op()==SessionCore.Op.AUTH);
        var wait=c.failed(full.token(),true,true); check(wait.op()==SessionCore.Op.RETRY_AFTER && wait.delayMs()==1000);
        check(c.retry(wait.token()-1).op()==SessionCore.Op.NONE);
        var again=c.retry(wait.token()); check(again.op()==SessionCore.Op.AUTH);
        var wait2=c.failed(again.token(),true,true); check(wait2.delayMs()==2000);
        check(c.close().op()==SessionCore.Op.DISCONNECT);
        check(c.retry(wait2.token()).op()==SessionCore.Op.NONE);
        check(c.disconnected(true).op()==SessionCore.Op.NONE);
        check(c.close().op()==SessionCore.Op.NONE);
        c=ready(); fast=c.disconnected(true);
        check(c.failed(fast.token(),true,false).op()==SessionCore.Op.DISCONNECT && c.snapshot().phase()==SessionCore.Phase.HOLD);
        c=new SessionCore("user",null); auth=c.start(); v=c.connected(auth.token());
        check(c.account(v.token(),a("id",false,100),T).op()==SessionCore.Op.DISCONNECT);
        c=new SessionCore("user",null); auth=c.start(); v=c.connected(auth.token()); c.account(v.token(),a("id",true,100),T);
        fast=c.disconnected(true); v=c.connected(fast.token());
        check(c.account(v.token(),a("changed",true,100),T).op()==SessionCore.Op.DISCONNECT);
        c=new SessionCore("user","id"); auth=c.start();
        check(c.failed(auth.token(),false,true).op()==SessionCore.Op.DISCONNECT && c.snapshot().phase()==SessionCore.Phase.HOLD);
        c=ready(); fast=c.disconnected(true); v=c.connected(fast.token());
        check(c.snapshot().stale()); c.account(v.token(),a("id",true,105),T.plusSeconds(1));
        check(c.snapshot().phase()==SessionCore.Phase.READY && c.snapshot().values().balance()==105);
        System.out.println("SessionCore checks PASS: "+checks);
    }
}
