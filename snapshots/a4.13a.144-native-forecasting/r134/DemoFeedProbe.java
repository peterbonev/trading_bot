import com.dukascopy.api.*;
import com.dukascopy.api.system.*;
import com.dukascopy.api.feed.*;
import com.dukascopy.api.feed.util.*;
import com.dukascopy.api.instrument.IFinancialInstrument;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
/** Read-only separate diagnostic: count raw callbacks before admission filtering. */
public final class DemoFeedProbe {
    static final Set<Instrument> SYMBOLS=Set.of(Instrument.EURUSD);
    static final class Observer implements JForexPersistent.Observer {
        final IClient client;
        Observer(IClient client){this.client=client;}
        final AtomicLong legacy=new AtomicLong(),financial=new AtomicLong(),descriptor=new AtomicLong(),info=new AtomicLong();
        volatile boolean skipBefore,skipAfter;
        volatile IContext context;
        volatile long generation;
        final AtomicLong ticks=new AtomicLong(),bars=new AtomicLong();
        final CountDownLatch tickSeen=new CountDownLatch(1);
        public Set<Instrument> initialSubscriptions(){return SYMBOLS;}
        public void start(long g,IContext c){
            generation=g;context=c;
            var prefs=client.getPreferences();
            skipBefore=prefs.platform().platformSettings().isSkipTicks();
            prefs.platform().platformSettings().skipTicks(false);
            client.setPreferences(prefs);
            skipAfter=client.getPreferences().platform().platformSettings().isSkipTicks();
            c.setSubscribedInstruments(SYMBOLS,true);
            IFinancialInstrument fi=c.getFinancialInstrumentProvider().getFinancialInstrument(Instrument.EURUSD);
            c.setSubscribedFinancialInstruments(Set.of(fi),true);
            c.subscribeToTicksFeed(Instrument.EURUSD,(ITickFeedListener)(i,t)->legacy.incrementAndGet());
            c.subscribeToTicksFeed(fi,(IFinancialTickFeedListener)(i,t)->financial.incrementAndGet());
            c.subscribeToFeed(new TicksFeedDescriptor(Instrument.EURUSD),(IFeedListener)(d,t)->{if(t instanceof ITick)descriptor.incrementAndGet();});
            c.subscribeToFeed(new TicksFeedInfo(fi),(IFinancialFeedListener)(d,t)->{if(t instanceof ITick)info.incrementAndGet();});
        }
        public void tick(long g,Instrument i,ITick t){if(g==generation&&SYMBOLS.contains(i)){ticks.incrementAndGet();tickSeen.countDown();}}
        public void bar(long g,Instrument i,Period p,IBar ask,IBar bid){if(g==generation&&SYMBOLS.contains(i))bars.incrementAndGet();}
        public void disconnected(){context=null;}
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=1)throw new IllegalArgumentException();
        Path root=Files.createDirectory(Path.of(args[0]));
        String u,id;char[] pw;
        try(var in=new DataInputStream(System.in)){u=GatewayProbe.field(in);pw=GatewayProbe.field(in).toCharArray();id=GatewayProbe.field(in);}
        var client=ClientFactory.getDefaultInstance();
        var observer=new Observer(client);
        JForexPersistent app;
        try{app=new JForexPersistent(client,u,pw,id,60000,observer);}
        finally{Arrays.fill(pw,'\0');}
        StringBuilder report=new StringBuilder();boolean down=false,ok=false;
        try{
            app.driver().start();
            SessionCore.Status s=null;
            for(;;){
                s=app.driver().awaitChange(s);
                if(s.phase()==SessionCore.Phase.READY&&!s.stale())break;
                if(s.phase()==SessionCore.Phase.HOLD||s.phase()==SessionCore.Phase.CLOSED)throw new IllegalStateException(s.reason());
            }
            report.append("AUTHENTICATED_DEMO_PASS\n");
            IContext ctx=observer.context;
            long generation=s.token();
            report.append("CLIENT_SUBSCRIPTIONS_MATCH ").append(client.getSubscribedInstruments().containsAll(SYMBOLS)).append('\n');
            // No repeated quote requests; a single cached-quote diagnostic per symbol.
            String cached=ctx.executeTask(()->{
                StringBuilder out=new StringBuilder();
                for(Instrument i:SYMBOLS){
                    try{
                        ITick q=ctx.getHistory().getLastTick(i);
                        long age=q==null?-1:System.currentTimeMillis()-q.getTime();
                        out.append(i).append(" LAST_TICK ").append(q==null?"NULL":age>=0&&age<=10000?"RECENT":"STALE_OR_CLOCK_MISMATCH").append(" age_ms=").append(age).append('\n');
                    }catch(Exception e){out.append(i).append(" LAST_TICK_HOLD ").append(e.getClass().getSimpleName()).append('\n');}
                }
                return out.toString();
            }).get(20,TimeUnit.SECONDS);
            report.append(cached);
            Thread.sleep(30000);
            report.append("SKIP_TICKS_BEFORE ").append(observer.skipBefore).append("\nSKIP_TICKS_AFTER ").append(observer.skipAfter).append("\n");
            report.append("LEGACY_FEED ").append(observer.legacy.get()).append("\nFINANCIAL_TICK_FEED ").append(observer.financial.get()).append("\nDESCRIPTOR_FEED ").append(observer.descriptor.get()).append("\nFINANCIAL_INFO_FEED ").append(observer.info.get()).append("\n");
            report.append("RAW_TICK_CALLBACKS ").append(observer.ticks.get()).append('\n');
            report.append("RAW_BAR_CALLBACKS ").append(observer.bars.get()).append('\n');
            ok=app.driver().snapshot().token()==generation&&!app.driver().snapshot().stale();
        }catch(Exception e){report.append("DIAGNOSTIC_HOLD ").append(e.getClass().getSimpleName()).append('\n');}
        finally{app.driver().close();down=app.driver().awaitShutdown(5000)&&app.driver().disconnectConfirmed();app.clearCredentials();}
        report.append("LOCAL_DISCONNECT_CONFIRMED ").append(down).append('\n');
        report.append("FEED_GATE ").append(ok&&down&&(observer.ticks.get()+observer.legacy.get()+observer.financial.get()+observer.descriptor.get()+observer.info.get())>0?"OBSERVED":"HOLD").append('\n');
        JForexPersistent.publishFile(root.resolve("feed.status"),report.toString());
        Runtime.getRuntime().halt(ok&&down?0:2);
    }
}
