import com.dukascopy.api.*;
import com.dukascopy.api.system.ClientFactory;
import com.dukascopy.api.system.IClient;
import java.io.*;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

/** Read-only demo exporter. Run against the official JForex SDK, not a live endpoint. */
public final class DukascopyHistory {
    static final String DEMO = "https://platform.dukascopy.com/demo_3/jforex_3.jnlp";
    static void export(Path path, String symbol, String dataset, long a, long b, List<ITick> ticks) throws Exception {
        if (ticks.size() > 2000000) throw new IOException("reduce page span");
        Path tmp = Files.createTempFile(path.getParent(), ".pending-", ".csv");
        try {
            try (BufferedWriter w = Files.newBufferedWriter(tmp, StandardCharsets.US_ASCII)) {
                w.write("R94JFOREX1,dukascopy_demo,"+symbol+","+dataset+","+a+","+b+",SDK_RETURNED\n");
                w.write("epoch_ms,bid,ask,bid_volume,ask_volume\n");
                long prev = a;
                for (ITick tick : ticks) {
                    long t=tick.getTime(); double bid=tick.getBid(), ask=tick.getAsk();
                    double bv=tick.getBidVolume(), av=tick.getAskVolume();
                    if (t<prev || t>=b || !Double.isFinite(bid) || !Double.isFinite(ask) || bid<=0 || ask<bid ||
                        !Double.isFinite(bv) || !Double.isFinite(av) || bv<0 || av<0) throw new IOException("invalid quote");
                    w.write(t+","+bid+","+ask+","+bv+","+av+"\n"); prev=t;
                }
                w.write("END,"+ticks.size()+"\n");
            }
            try (FileChannel f=FileChannel.open(tmp,StandardOpenOption.WRITE)) { f.force(true); }
            Files.createLink(path,tmp); // POSIX, no overwrite
            try (FileChannel d=FileChannel.open(path.getParent(),StandardOpenOption.READ)) { d.force(true); }
        } finally { Files.deleteIfExists(tmp); }
    }
    public static void main(String[] args) throws Exception {
        if(args.length!=6) throw new IllegalArgumentException("output symbol dataset start_ms end_ms span_ms");
        String symbol=args[1], dataset=args[2];
        if(!symbol.matches("[A-Z0-9_-]{1,80}") || !dataset.matches("[A-Za-z0-9_-]{1,80}")) throw new IllegalArgumentException("invalid identity");
        long start=Long.parseLong(args[3]), end=Long.parseLong(args[4]), span=Long.parseLong(args[5]);
        if(start<0 || start>=end || end>System.currentTimeMillis() || span<1 || span>86400000L) throw new IllegalArgumentException("invalid historical interval");
        Path root=Paths.get(args[0],symbol,dataset); Files.createDirectories(root);
        IClient client=ClientFactory.getDefaultInstance(); CompletableFuture<Void> done=new CompletableFuture<>();
        try (DemoSession session=DemoSession.open(client)) {
            List<Instrument> matches=new ArrayList<>();
            for(Instrument inst:client.getAvailableInstruments()) if(inst.toString().replace("/","").equals(symbol)) matches.add(inst);
            if(matches.size()!=1) throw new IOException("symbol unavailable or ambiguous");
            Instrument inst=matches.get(0); client.setSubscribedInstruments(Collections.singleton(inst));
            client.startStrategy(new IStrategy() {
                public void onStart(IContext ctx) {
                    try {
                        session.verify(ctx.getAccount(),ctx.getEngine().getType());
                        for(long a=start;a<end;) {
                            long b=Math.min(a+span,end); Path path=root.resolve(a+"-"+b+".csv");
                            if(Files.exists(path)) System.out.println("EXISTS_UNVERIFIED "+path.getFileName());
                            else {
                                session.verify(ctx.getAccount(),ctx.getEngine().getType());
                                List<ITick> ticks=ctx.getHistory().getTicks(inst,a,b-1);
                                session.verify(ctx.getAccount(),ctx.getEngine().getType());
                                export(path,symbol,dataset,a,b,ticks);
                                System.out.println("SDK_RETURNED "+a+" "+b+" "+ticks.size());
                            }
                            a=b;
                        }
                        done.complete(null);
                    } catch(Exception e) { done.completeExceptionally(e); }
                }
                public void onTick(Instrument i,ITick t) {}
                public void onBar(Instrument i,Period p,IBar ask,IBar bid) {}
                public void onMessage(IMessage m) {}
                public void onAccount(IAccount a) {}
                public void onStop() {}
            });
            long timeout=Long.parseLong(System.getenv().getOrDefault("DUKASCOPY_EXPORT_TIMEOUT_SECONDS","21600"));
            done.get(timeout,TimeUnit.SECONDS);
        } catch(Exception e) { System.err.println("JFOREX_EXPORT_BLOCKED"); System.exit(2); }
    }
}
