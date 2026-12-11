import com.dukascopy.api.*;
import com.dukascopy.api.system.*;
import java.io.*;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
/** Counts unfiltered SDK events for every available Forex currency pair. No execution. */
public final class ForexProbe {
    static final class Counts {
        final LongAdder ticks=new LongAdder(),bars=new LongAdder();
        final AtomicLong last=new AtomicLong();
    }
    static final class Observer implements JForexPersistent.Observer {
        final IClient client;
        volatile Set<Instrument> symbols=Set.of();
        volatile IContext context;
        volatile long generation;
        final ConcurrentMap<Instrument,Counts> counts=new ConcurrentHashMap<>();
        Observer(IClient client){this.client=client;}
        public Set<Instrument> initialSubscriptions(){
            Set<Instrument> fx=new TreeSet<>();
            for(Instrument i:client.getAvailableInstruments())
                if(i.getGroup()!=null&&i.getGroup().isForex())fx.add(i);
            if(fx.isEmpty())throw new IllegalStateException("EMPTY_FOREX_UNIVERSE");
            symbols=Set.copyOf(fx);return symbols;
        }
        public void start(long g,IContext c){
            generation=g;context=c;counts.clear();
            for(Instrument i:symbols)counts.put(i,new Counts());
            c.setSubscribedInstruments(symbols,true);
        }
        public void tick(long g,Instrument i,ITick t){
            Counts n=counts.get(i);if(g==generation&&n!=null){n.ticks.increment();n.last.accumulateAndGet(t.getTime(),Math::max);}
        }
        public void bar(long g,Instrument i,Period p,IBar ask,IBar bid){
            Counts n=counts.get(i);if(g==generation&&n!=null)n.bars.increment();
        }
        public void disconnected(){context=null;}
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=1)throw new IllegalArgumentException();
        Path root=Files.createDirectory(Path.of(args[0]));
        String u,id;char[] pw;
        try(var in=new DataInputStream(System.in)){u=GatewayProbe.field(in);pw=GatewayProbe.field(in).toCharArray();id=GatewayProbe.field(in);}
        var client=ClientFactory.getDefaultInstance();
        var obs=new Observer(client);
        JForexPersistent app;
        try{app=new JForexPersistent(client,u,pw,id,60000,obs);}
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
            var ctx=obs.context;long g=s.token();
            Set<Instrument> symbols=new TreeSet<>(obs.symbols);
            Set<Instrument> subscribed=client.getSubscribedInstruments();
            report.append("FOREX_AVAILABLE ").append(symbols.size()).append('\n');
            report.append("FOREX_SUBSCRIBED ").append(symbols.stream().filter(subscribed::contains).count()).append('\n');
            JForexPersistent.publishFile(root.resolve("progress.status"),report.toString());
            // Fixed observation, no monitoring or polling loop.
            Instant begin=Instant.now();Thread.sleep(45000);Instant end=Instant.now();
            Map<Instrument,long[]> observed=new TreeMap<>();
            for(Instrument i:symbols){Counts n=obs.counts.get(i);observed.put(i,new long[]{n.ticks.sum(),n.bars.sum(),n.last.get()});}
            report.append("OBSERVATION_UTC ").append(begin).append(" ").append(end).append('\n');
            long positive=observed.values().stream().filter(n->n[0]>0).count();
            long bars=observed.values().stream().filter(n->n[1]>0).count();
            report.append("PAIRS_WITH_TICKS ").append(positive).append('\n');
            report.append("TOTAL_TICKS ").append(observed.values().stream().mapToLong(n->n[0]).sum()).append('\n');
            report.append("PAIRS_WITH_BARS ").append(bars).append('\n');
            report.append("TOTAL_BARS ").append(observed.values().stream().mapToLong(n->n[1]).sum()).append('\n');
            report.append("PAIR TICKS BARS LAST_CALLBACK_EPOCH_MS\n");
            for(var e:observed.entrySet())report.append(e.getKey()).append(' ').append(e.getValue()[0]).append(' ').append(e.getValue()[1]).append(' ').append(e.getValue()[2]).append('\n');
            JForexPersistent.publishFile(root.resolve("progress.status"),report.toString());
            ok=app.driver().snapshot().token()==g&&!app.driver().snapshot().stale()&&obs.context==ctx&&subscribed.containsAll(symbols);
        }catch(Exception e){report.append("DIAGNOSTIC_HOLD ").append(e.getClass().getSimpleName()).append('\n');}
        finally{app.driver().close();down=app.driver().awaitShutdown(5000)&&app.driver().disconnectConfirmed();app.clearCredentials();}
        report.append("LOCAL_DISCONNECT_CONFIRMED ").append(down).append('\n');
        report.append("DIAGNOSTIC_COMPLETE ").append(ok&&down).append('\n');
        JForexPersistent.publishFile(root.resolve("forex.status"),report.toString());
        Runtime.getRuntime().halt(ok&&down?0:2);
    }
}
