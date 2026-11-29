import java.time.Instant;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public final class SessionDriverTest {
    static int checks;
    static void check(boolean b){if(!b)throw new AssertionError("check "+(checks+1));checks++;}
    static SessionCore.Account account(double balance){return new SessionCore.Account(true,true,"user","id","USD",balance,balance,balance,0,0);}
    static final class Fake implements SessionDriver.Port {
        final AtomicInteger auth=new AtomicInteger(),fast=new AtomicInteger(),verify=new AtomicInteger(),disc=new AtomicInteger();
        final BlockingQueue<String> calls=new LinkedBlockingQueue<>();
        volatile boolean online,allowed=true,autoAccount=true,blockAuth,keepConnectedOnStop;
        final CountDownLatch release=new CountDownLatch(1);
        SessionDriver d;
        public boolean connected(){return online;}
        public boolean fastAllowed(){return allowed;}
        public void authenticate() throws Exception {auth.incrementAndGet();calls.add("AUTH");if(blockAuth)release.await();}
        public void reconnect(){fast.incrementAndGet();calls.add("FAST");}
        public void replaceAccountStrategy(long g){verify.incrementAndGet();if(autoAccount)d.account(g,account(100+verify.get()),Instant.now());calls.add("VERIFY");}
        public void disconnect(){disc.incrementAndGet();if(!keepConnectedOnStop)online=false;calls.add("DISCONNECT");}
        void expect(String s)throws Exception{check(s.equals(calls.poll(3,TimeUnit.SECONDS)));}
        void up(){online=true;d.connected();}
        void down(){online=false;d.disconnected();}
    }
    static SessionDriver create(Fake f,long deadline){return f.d=new SessionDriver(new SessionCore("user","id"),f,deadline);}
    static SessionCore.Status phase(SessionDriver d,SessionCore.Phase p)throws Exception{
        ExecutorService waiter=Executors.newSingleThreadExecutor();
        try{return waiter.submit(()->{var s=d.snapshot();while(s.phase()!=p)s=d.awaitChange(s);return s;}).get(3,TimeUnit.SECONDS);}
        finally{waiter.shutdownNow();}
    }
    static void ready(Fake f,SessionDriver d)throws Exception{d.start();f.expect("AUTH");f.up();f.expect("VERIFY");check(phase(d,SessionCore.Phase.READY).values().balance()==101);}
    public static void main(String[] args)throws Exception{
        Fake f=new Fake();try(var d=create(f,1000)){
            ready(f,d);long old=d.snapshot().token();
            d.account(old,account(111),Instant.now());check(d.snapshot().values().balance()==111);
            f.down();check(d.snapshot().stale());check(d.snapshot().values().balance()==111);f.expect("FAST");
            f.down();check(f.fast.get()==1);d.account(old,account(999),Instant.now());check(d.snapshot().values().balance()==111);
            f.up();f.expect("VERIFY");check(phase(d,SessionCore.Phase.READY).values().balance()==102);
            f.allowed=false;f.down();f.expect("AUTH");check(f.fast.get()==1);f.up();f.expect("VERIFY");
            check(phase(d,SessionCore.Phase.READY).values().balance()==103);
            d.strategyStopped(old);check(d.snapshot().phase()==SessionCore.Phase.READY);
            d.strategyStopped(d.snapshot().token());check(phase(d,SessionCore.Phase.HOLD).phase()==SessionCore.Phase.HOLD);f.expect("DISCONNECT");
            check(d.snapshot().stale());
        }check(f.d.awaitShutdown(1000));check(f.disc.get()==1);
        f=new Fake();try(var d=create(f,150)){
            ready(f,d);f.down();f.expect("FAST");f.down();
            check(phase(d,SessionCore.Phase.HOLD).reason().equals("FAST_TIMEOUT"));f.expect("DISCONNECT");
            check(f.auth.get()==1);f.up();check(d.snapshot().phase()==SessionCore.Phase.HOLD);
        }
        f=new Fake();f.blockAuth=true;try(var d=create(f,100)){
            d.start();f.expect("AUTH");check(phase(d,SessionCore.Phase.HOLD).stale());
            check(f.disc.get()==0);f.release.countDown();f.expect("DISCONNECT");check(f.auth.get()==1);
        }
        f=new Fake();f.autoAccount=false;try(var d=create(f,150)){
            d.start();f.expect("AUTH");f.up();f.expect("VERIFY");check(d.snapshot().stale());
            check(phase(d,SessionCore.Phase.HOLD).stale());f.expect("DISCONNECT");
        }
        f=new Fake();try(var d=create(f,100)){
            ready(f,d);Thread.sleep(250);check(d.snapshot().phase()==SessionCore.Phase.READY);
            check(f.auth.get()==1 && f.verify.get()==1 && f.fast.get()==0 && f.disc.get()==0);
        }check(f.d.awaitShutdown(1000));check(f.disc.get()==1);
        check(f.d.disconnectConfirmed());
        f=new Fake();f.keepConnectedOnStop=true;try(var d=create(f,1000)){
            ready(f,d);
        }
        check(f.d.awaitShutdown(1000));check(!f.d.disconnectConfirmed());
        System.out.println("SessionDriver checks PASS: "+checks);
    }
}
