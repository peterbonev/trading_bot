import java.time.Instant;
import java.net.*;
import java.util.concurrent.*;

public final class RecoveryDriverTest {
    static int checks;
    static void check(boolean b){if(!b)throw new AssertionError("check "+(checks+1));checks++;}
    static void await(CountDownLatch l)throws Exception{check(l.await(3,TimeUnit.SECONDS));}
    static SessionCore.Status phase(SessionDriver d,SessionCore.Phase p)throws Exception{
        ExecutorService w=Executors.newSingleThreadExecutor();
        try{return w.submit(()->{var s=d.snapshot();while(s.phase()!=p)s=d.awaitChange(s);return s;}).get(3,TimeUnit.SECONDS);}
        finally{w.shutdownNow();}
    }
    static final class Port implements SessionDriver.Port {
        SessionDriver d;
        volatile boolean online;
        Exception loginError;
        int auths,fasts;
        final CountDownLatch auth=new CountDownLatch(1), fast=new CountDownLatch(1), verify=new CountDownLatch(1);
        public boolean connected(){return online;}
        public boolean fastAllowed(){return true;}
        public void authenticate()throws Exception{auths++;auth.countDown();if(loginError!=null)throw loginError;}
        public void reconnect(){fasts++;fast.countDown();}
        public void replaceAccountStrategy(long g){d.account(g,account(),Instant.now());verify.countDown();}
        public void disconnect(){online=false;}
        static SessionCore.Account account(){return new SessionCore.Account(true,true,"u","id","USD",100,100,100,0,0);}
    }
    static SessionDriver create(Port p){return p.d=new SessionDriver(new SessionCore("u","id"),p,500);}
    public static void main(String[] args)throws Exception{
        Port p=new Port();p.loginError=new ConnectException();try(var d=create(p)){
            d.start();await(p.auth);var s=phase(d,SessionCore.Phase.HOLD);check(s.reason().equals("NETWORK_UNREACHABLE"));check(RecoveryPolicy.exitCode(s.reason())==75);check(p.auths==1);
        }
        p=new Port();p.loginError=new IllegalArgumentException();try(var d=create(p)){
            d.start();var s=phase(d,SessionCore.Phase.HOLD);check(RecoveryPolicy.exitCode(s.reason())==2);check(p.auths==1);
        }
        p=new Port();try(var d=create(p)){
            d.start();await(p.auth);var s=phase(d,SessionCore.Phase.HOLD);check(s.reason().equals("AUTH_TIMEOUT"));check(RecoveryPolicy.exitCode(s.reason())==2);
        }
        p=new Port();try(var d=create(p)){
            d.start();await(p.auth);p.online=true;d.connected();d.connected();await(p.verify);
            long g=phase(d,SessionCore.Phase.READY).token();p.online=false;d.strategyStopped(g);
            check(d.snapshot().stale());d.account(g,Port.account(),Instant.now());check(d.snapshot().stale());await(p.fast);
            d.disconnected();check(p.fasts==1);var s=phase(d,SessionCore.Phase.HOLD);check(s.reason().equals("FAST_TIMEOUT"));check(RecoveryPolicy.exitCode(s.reason())==75);check(p.auths==1);
        }
        System.out.println("RecoveryDriver checks PASS: "+checks);
    }
}
