import com.dukascopy.api.*;
import com.dukascopy.api.system.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
public final class TransportQuoteProbe {
    static final Set<Instrument> SYMBOLS=Set.of(Instrument.EURUSD,Instrument.XAUUSD,Instrument.XAGUSD);
    record Quote(long time,double bid,double ask){}
    record Bar(Instrument instrument,String period,long time,double open,double high,double low,double close,double volume){}
    static final class Observer implements JForexPersistent.Observer {
        volatile IContext context;
        volatile long generation;
        final AtomicLong ticks=new AtomicLong();
        final List<Bar> bars=new CopyOnWriteArrayList<>();
        public Set<Instrument> initialSubscriptions(){return SYMBOLS;}
        public void start(long g,IContext c){generation=g;context=c;c.setSubscribedInstruments(SYMBOLS,true);}
        public void tick(long g,Instrument i,ITick t){if(g==generation&&SYMBOLS.contains(i))ticks.incrementAndGet();}
        public void bar(long g,Instrument i,Period p,IBar ask,IBar bid){
            if(g==generation&&SYMBOLS.contains(i)&&p.equals(Period.TEN_SECS))
                bars.add(new Bar(i,p.toString(),bid.getTime(),bid.getOpen(),bid.getHigh(),bid.getLow(),bid.getClose(),bid.getVolume()));
        }
        public void disconnected(){context=null;}
    }
    static Map<Instrument,Quote> quotes(IContext c)throws Exception {
        return c.executeTask(()->{
            Map<Instrument,Quote> m=new TreeMap<>();
            for(Instrument i:SYMBOLS){
                ITick t=c.getHistory().getLastTick(i);
                if(t!=null)m.put(i,new Quote(t.getTime(),t.getBid(),t.getAsk()));
            }
            return m;
        }).get(20,TimeUnit.SECONDS);
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=1)throw new IllegalArgumentException();
        Path root=Files.createDirectory(Path.of(args[0]));
        String u,id;char[] pw;
        try(var in=new DataInputStream(System.in)){u=GatewayProbe.field(in);pw=GatewayProbe.field(in).toCharArray();id=GatewayProbe.field(in);}
        var client=ClientFactory.getDefaultInstance();
        var obs=new Observer();
        JForexPersistent app;
        try{app=new JForexPersistent(client,u,pw,id,60000,obs);}
        finally{Arrays.fill(pw,'\0');}
        StringBuilder report=new StringBuilder();boolean down=false,ok=false;
        try{
            TransportProbe.start();
            app.driver().start();
            SessionCore.Status s=null;
            for(;;){
                s=app.driver().awaitChange(s);
                if(s.phase()==SessionCore.Phase.READY&&!s.stale())break;
                if(s.phase()==SessionCore.Phase.HOLD||s.phase()==SessionCore.Phase.CLOSED)throw new IllegalStateException(s.reason());
            }
            report.append("AUTHENTICATED_DEMO_PASS\n");
            IContext c=obs.context;long g=s.token();
            Map<Instrument,Quote> before=quotes(c);
            report.append(TransportProbe.sockets("BEGIN"));
            TransportProbe.begin=java.time.Instant.now();
            long start=System.currentTimeMillis();
            Thread.sleep(40000);
            Map<Instrument,Quote> after=quotes(c);
            long end=System.currentTimeMillis();
            TransportProbe.end=java.time.Instant.now();
            report.append(TransportProbe.sockets("END"));
            List<Bar> bars=List.copyOf(obs.bars);
            report.append("OBSERVATION_MS ").append(end-start).append('\n');
            report.append("SYMBOL START_TICK_MS END_TICK_MS TIME_ADVANCE_MS BID_CHANGED ASK_CHANGED END_AGE_MS BARS NONFLAT_BARS POSITIVE_VOLUME_BARS DISTINCT_CLOSES\n");
            for(Instrument i:new TreeSet<>(SYMBOLS)){
                Quote a=before.get(i),b=after.get(i);
                if(a==null||b==null){report.append(i).append(" QUOTE_MISSING\n");continue;}
                var selected=bars.stream().filter(x->x.instrument.equals(i)).toList();
                report.append(i).append(' ').append(a.time).append(' ').append(b.time).append(' ').append(b.time-a.time).append(' ')
                .append(a.bid!=b.bid).append(' ').append(a.ask!=b.ask).append(' ').append(end-b.time).append(' ').append(selected.size()).append(' ')
                .append(selected.stream().filter(x->x.high>x.low).count()).append(' ')
                .append(selected.stream().filter(x->x.volume>0).count()).append(' ')
                .append(selected.stream().map(Bar::close).distinct().count()).append('\n');
            }
            report.append("RAW_TICK_CALLBACKS ").append(obs.ticks.get()).append('\n');
            report.append("RAW_TEN_SECOND_BARS ").append(bars.size()).append('\n');
            ok=app.driver().snapshot().token()==g&&!app.driver().snapshot().stale()&&obs.context==c;
        }catch(Exception e){report.append("DIAGNOSTIC_HOLD ").append(e.getClass().getSimpleName()).append('\n');}
        finally{app.driver().close();down=app.driver().awaitShutdown(5000)&&app.driver().disconnectConfirmed();app.clearCredentials();}
        if(TransportProbe.begin!=null&&TransportProbe.end!=null)try{report.append(TransportProbe.finish(root));}catch(Exception e){report.append("JFR_HOLD ").append(e.getClass().getSimpleName()).append("\n");}
        report.append("LOCAL_DISCONNECT_CONFIRMED ").append(down).append('\n');
        report.append("DIAGNOSTIC_COMPLETE ").append(ok&&down).append('\n');
        JForexPersistent.publishFile(root.resolve("quote.status"),report.toString());
        Runtime.getRuntime().halt(ok&&down?0:2);
    }
}
