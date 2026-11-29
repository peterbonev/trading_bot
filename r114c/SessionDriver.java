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
    private long installed = -1, connectQueued = -1, stoppedGeneration = -1;
    private SessionCore.Account pending;
    private Instant pendingAt;
    private boolean pendingPresent;
    private boolean closed, disconnectQueued;
    private volatile boolean disconnectConfirmed;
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
        cancelTimer(); installed=-1;connectQueued=-1;stoppedGeneration=-1;pending=null;pendingAt=null;pendingPresent=false;
        long t=a.token();
        if(a.op()==SessionCore.Op.DISCONNECT) {
            if(!disconnectQueued){disconnectQueued=true;worker.execute(()->{try{port.disconnect();disconnectConfirmed=!port.connected();}catch(Exception ignored){}});}
            terminal.countDown(); return;
        }
        if(a.op()==SessionCore.Op.RETRY_AFTER) {
            timer=clock.schedule(()->{synchronized(this){if(current(t))dispatch(core.retry(t));}},a.delayMs(),TimeUnit.MILLISECONDS);
            return;
        }
        timer=clock.schedule(()->timeout(t),deadlineMs,TimeUnit.MILLISECONDS);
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
                    if(!port.connected()){abort(t,"TRANSPORT_LOST_AFTER_STOP");return;}
                    synchronized(this){if(!current(t) || stoppedGeneration==t)return;}
                    port.replaceAccountStrategy(t);
                    synchronized(this){if(current(t) && stoppedGeneration!=t){installed=t;if(pendingPresent)publish(t,pending,pendingAt);}}
                }
                default -> throw new IllegalStateException("unexpected command");
            }
        } catch(Exception e) { abort(t,RecoveryPolicy.exceptionReason(e)); }
    }
    /** Unknown termination/drain status must never cause a competing SDK login. */
    private synchronized void abort(long t,String reason) {
        if(current(t))dispatch(core.abort(t,reason));
    }
    private synchronized void timeout(long t) {
        if(!current(t))return;
        var phase=snapshot().phase();
        if(phase==SessionCore.Phase.AUTH || phase==SessionCore.Phase.FAST || phase==SessionCore.Phase.VERIFY)
            dispatch(core.abort(t,RecoveryPolicy.timeoutReason(phase.name())));
    }
    public synchronized void connected() {
        var s=snapshot();
        if(closed || (s.phase()!=SessionCore.Phase.AUTH && s.phase()!=SessionCore.Phase.FAST))return;
        long t=s.token();
        if(connectQueued==t)return;
        connectQueued=t;
        worker.execute(()->{
            synchronized(this){if(!current(t))return;}
            try {
                boolean online=port.connected();
                synchronized(this){if(current(t)){connectQueued=-1;if(online)dispatch(core.connected(t));}}
            }catch(Exception e){abort(t,RecoveryPolicy.exceptionReason(e));}
        });
    }
    /** Immediately invalidate the last balance on the callback thread; no SDK call here. */
    public synchronized void disconnected() { if(!closed)dispatch(core.disconnected(true)); }
    public synchronized void account(long generation,SessionCore.Account a,Instant at) {
        if(!current(generation) || stoppedGeneration==generation)return;
        if(installed!=generation){
            if(!pendingPresent || at==null || pendingAt==null || !at.isBefore(pendingAt)){
                pending=a;pendingAt=at;pendingPresent=true;
            }
            return;
        }
        publish(generation,a,at);
    }
    private void publish(long t,SessionCore.Account a,Instant at) {
        dispatch(core.account(t,a,at));
        if(snapshot().phase()==SessionCore.Phase.READY)cancelTimer();
    }
    /** Invalidate first; check transport once outside the callback, not in a polling cycle. */
    public synchronized void strategyStopped(long generation) {
        if(!current(generation) || stoppedGeneration==generation)return;
        var phase=snapshot().phase();
        if(phase!=SessionCore.Phase.VERIFY && phase!=SessionCore.Phase.READY)return;
        stoppedGeneration=generation;
        core.suspend(generation,"ACCOUNT_STRATEGY_STOP_PENDING");
        notifyAll();
        cancelTimer();
        timer=clock.schedule(()->abort(generation,"ACCOUNT_STRATEGY_STOPPED"),deadlineMs,TimeUnit.MILLISECONDS);
        worker.execute(()->{
            synchronized(this){if(!current(generation))return;}
            try{
                boolean online=port.connected();
                synchronized(this){
                    if(!current(generation))return;
                    if(online)dispatch(core.halt(generation,"ACCOUNT_STRATEGY_STOPPED"));
                    else dispatch(core.disconnected(true));
                }
            }catch(Exception e){abort(generation,RecoveryPolicy.exceptionReason(e));}
        });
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
    public boolean disconnectConfirmed() { return disconnectConfirmed; }
    public boolean awaitShutdown(long ms) throws InterruptedException { return worker.awaitTermination(ms,TimeUnit.MILLISECONDS); }
}
