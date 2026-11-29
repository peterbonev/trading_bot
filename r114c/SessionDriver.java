import java.time.Instant;
import java.util.concurrent.*;

/** Serial SDK commands; callbacks only publish events. No periodic task. */
public final class SessionDriver implements AutoCloseable {
    interface Port {
        boolean connected();
        boolean fastAllowed();
        void authenticate() throws Exception;
        void reconnect() throws Exception;
        void replaceAccountStrategy(long generation) throws Exception;
        void disconnect() throws Exception;
    }
    private final SessionCore core;
    private final Port port;
    private final long deadlineMs;
    private final ExecutorService worker = Executors.newSingleThreadExecutor(r -> daemon(r,"jforex-command"));
    private final ScheduledThreadPoolExecutor clock = new ScheduledThreadPoolExecutor(1,r -> daemon(r,"jforex-deadline"));
    private ScheduledFuture<?> timer;
    private long installed = -1;
    private SessionCore.Account pending;
    private Instant pendingAt;
    private boolean closed, disconnectQueued;
    private final CountDownLatch terminal = new CountDownLatch(1);
    private static Thread daemon(Runnable r,String name) { Thread t=new Thread(r,name); t.setDaemon(true); return t; }
    public SessionDriver(SessionCore core, Port port, long deadlineMs) {
        if(deadlineMs<=0) throw new IllegalArgumentException("deadline");
        this.core=core; this.port=port; this.deadlineMs=deadlineMs;
        clock.setRemoveOnCancelPolicy(true);
    }
    public SessionCore.Status snapshot() { return core.snapshot(); }
    public synchronized void start() { if(!closed) dispatch(core.start()); }
    private boolean current(long t) { return !closed && snapshot().token()==t; }
    private void cancelTimer() { if(timer!=null){timer.cancel(false);timer=null;} }
    private void dispatch(SessionCore.Action a) {
        notifyAll();
        if(a.op()==SessionCore.Op.NONE) return;
        cancelTimer(); installed=-1;pending=null;pendingAt=null;
        long t=a.token();
        if(a.op()==SessionCore.Op.DISCONNECT) {
            if(!disconnectQueued){disconnectQueued=true;worker.execute(()->{try{port.disconnect();}catch(Exception ignored){}});}
            terminal.countDown(); return;
        }
        if(a.op()==SessionCore.Op.RETRY_AFTER) {
            timer=clock.schedule(()->{synchronized(this){if(current(t))dispatch(core.retry(t));}},a.delayMs(),TimeUnit.MILLISECONDS);
            return;
        }
        timer=clock.schedule(()->failure(t),deadlineMs,TimeUnit.MILLISECONDS);
        worker.execute(()->command(a));
    }
    private void command(SessionCore.Action a) {
        long t=a.token();
        synchronized(this){if(!current(t))return;}
        try {
            switch(a.op()) {
                case AUTH -> port.authenticate();
                case FAST -> {
                    if(!port.fastAllowed()) {
                        synchronized(this){if(current(t))dispatch(core.failed(t,true,true));}
                        return;
                    }
                    synchronized(this){if(!current(t))return;}
                    port.reconnect();
                }
                case VERIFY -> {
                    if(!port.connected()){failure(t);return;}
                    port.replaceAccountStrategy(t);
                    synchronized(this){if(current(t)){installed=t;if(pending!=null)publish(t,pending,pendingAt);}}
                }
                default -> throw new IllegalStateException("unexpected command");
            }
        } catch(Exception e) { failure(t); }
    }
    /** Unknown termination/drain status must never cause a competing SDK login. */
    private synchronized void failure(long t) {
        if(current(t))dispatch(core.failed(t,true,false));
    }
    public synchronized void connected() {
        var s=snapshot();
        if(closed || (s.phase()!=SessionCore.Phase.AUTH && s.phase()!=SessionCore.Phase.FAST))return;
        long t=s.token();
        worker.execute(()->{
            synchronized(this){if(!current(t))return;}
            try {
                if(port.connected())synchronized(this){if(current(t))dispatch(core.connected(t));}
            }catch(Exception e){failure(t);}
        });
    }
    /** Immediately invalidate the last balance on the callback thread; no SDK call here. */
    public synchronized void disconnected() { if(!closed)dispatch(core.disconnected(true)); }
    public synchronized void account(long generation,SessionCore.Account a,Instant at) {
        if(!current(generation))return;
        if(installed!=generation){pending=a;pendingAt=at;return;}
        publish(generation,a,at);
    }
    private void publish(long t,SessionCore.Account a,Instant at) {
        dispatch(core.account(t,a,at));
        if(snapshot().phase()==SessionCore.Phase.READY)cancelTimer();
    }
    /** Unexpected active strategy stop: invalidate account data, no speculative login. */
    public synchronized void strategyStopped(long generation) {
        if(!current(generation))return;
        dispatch(core.halt(generation,"ACCOUNT_STRATEGY_STOPPED"));
    }
    public void awaitTerminal() throws InterruptedException { terminal.await(); }
    /** Blocking event delivery, not polling. Slow readers coalesce to the latest snapshot. */
    public synchronized SessionCore.Status awaitChange(SessionCore.Status prior) throws InterruptedException {
        while(snapshot()==prior && !closed)wait();
        return snapshot();
    }
    @Override public synchronized void close() {
        if(closed)return;
        dispatch(core.close());closed=true;cancelTimer();clock.shutdownNow();worker.shutdown();
    }
    public boolean awaitShutdown(long ms) throws InterruptedException { return worker.awaitTermination(ms,TimeUnit.MILLISECONDS); }
}
