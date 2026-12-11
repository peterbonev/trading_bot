import com.dukascopy.api.*;
import com.dukascopy.api.system.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
/** Direct public SDK diagnostic. No R114 session driver, no execution, no polling. */
public final class DirectProbe {
    static final String DEMO="https://platform.dukascopy.com/demo_3/jforex_3.jnlp";
    static final Instrument SYMBOL=Instrument.EURUSD;
    static String field(DataInputStream in)throws Exception{
        int n=in.readInt();if(n<1||n>4096)throw new IllegalArgumentException();
        byte[] raw=in.readNBytes(n);
        try{if(raw.length!=n)throw new EOFException();return new String(raw,StandardCharsets.UTF_8);}
        finally{Arrays.fill(raw,(byte)0);}
    }
    record Quote(long time,double bid,double ask){}
    static Quote quote(IContext c)throws Exception{
        return c.executeTask(()->{ITick t=c.getHistory().getLastTick(SYMBOL);return t==null?null:new Quote(t.getTime(),t.getBid(),t.getAsk());}).get(15,TimeUnit.SECONDS);
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=1)throw new IllegalArgumentException();
        Path root=Files.createDirectory(Path.of(args[0]));
        String user,id,password;
        try(var in=new DataInputStream(System.in)){user=field(in);password=field(in);id=field(in);}
        if(user.isBlank()||id.isBlank()||password.isBlank())throw new IllegalArgumentException();
        var client=ClientFactory.getDefaultInstance();
        var connected=new CountDownLatch(1);
        var account=new CountDownLatch(1);
        var verified=new AtomicBoolean();
        var lost=new AtomicBoolean();
        var ctx=new AtomicReference<IContext>();
        var ticks=new LongAdder();var bars=new LongAdder();var moving=new LongAdder();var volume=new LongAdder();
        client.setSystemListener(new ISystemListener(){
            public void onStart(long n){}
            public void onStop(long n){}
            public void onConnect(){connected.countDown();}
            public void onDisconnect(){lost.set(true);connected.countDown();account.countDown();}
        });
        StringBuilder report=new StringBuilder();boolean ok=false,down=false;
        try{
            client.connect(DEMO,user,password);password=null;
            if(!connected.await(45,TimeUnit.SECONDS)||!client.isConnected()||lost.get())throw new IllegalStateException("CONNECT_HOLD");
            client.setSubscribedInstruments(Set.of(SYMBOL));
            client.startStrategy(new IStrategy(){
                public void onStart(IContext c){ctx.set(c);}
                public void onAccount(IAccount a){
                    IContext c=ctx.get();
                    boolean valid=c!=null&&c.getEngine().getType()==IEngine.Type.DEMO&&a.isConnected()&&user.equals(a.getUserName())&&id.equals(a.getAccountId());
                    verified.set(valid);account.countDown();
                }
                public void onTick(Instrument i,ITick t){if(verified.get()&&SYMBOL.equals(i))ticks.increment();}
                public void onBar(Instrument i,Period p,IBar ask,IBar bid){
                    if(verified.get()&&SYMBOL.equals(i)&&Period.TEN_SECS.equals(p)){bars.increment();if(bid.getHigh()>bid.getLow())moving.increment();if(bid.getVolume()>0)volume.increment();}
                }
                public void onMessage(IMessage m){}
                public void onStop(){}
            });
            if(!account.await(45,TimeUnit.SECONDS)||!verified.get()||lost.get())throw new IllegalStateException("IDENTITY_HOLD");
            report.append("DIRECT_DEMO_AUTH_PASS\n");
            report.append("DIRECT_SUBSCRIPTION ").append(client.getSubscribedInstruments().contains(SYMBOL)).append('\n');
            IContext c=ctx.get();Quote first=quote(c);
            long start=System.currentTimeMillis();Thread.sleep(40000);
            Quote last=quote(c);long end=System.currentTimeMillis();
            report.append("OBSERVATION_MS ").append(end-start).append('\n');
            if(first!=null&&last!=null){
                report.append("QUOTE_TIME_ADVANCE_MS ").append(last.time-first.time).append('\n');
                report.append("BID_CHANGED ").append(first.bid!=last.bid).append('\n');
                report.append("ASK_CHANGED ").append(first.ask!=last.ask).append('\n');
                report.append("END_QUOTE_AGE_MS ").append(end-last.time).append('\n');
            }else report.append("QUOTE_MISSING\n");
            report.append("DIRECT_TICKS ").append(ticks.sum()).append('\n');
            report.append("DIRECT_BARS ").append(bars.sum()).append('\n');
            report.append("DIRECT_NONFLAT_BARS ").append(moving.sum()).append('\n');
            report.append("DIRECT_POSITIVE_VOLUME_BARS ").append(volume.sum()).append('\n');
            ok=verified.get()&&!lost.get()&&client.isConnected()&&first!=null&&last!=null;
        }catch(Exception e){report.append("DIRECT_HOLD ").append(e.getClass().getSimpleName()).append('\n');}
        finally{client.disconnect();down=!client.isConnected();}
        report.append("DIRECT_DISCONNECT_CONFIRMED ").append(down).append('\n');
        report.append("DIRECT_DIAGNOSTIC_COMPLETE ").append(ok&&down).append('\n');
        Files.writeString(root.resolve("quote.status"),report.toString(),StandardOpenOption.CREATE_NEW);
        Runtime.getRuntime().halt(ok&&down?0:2);
    }
}
