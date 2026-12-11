import com.dukascopy.api.*;
import com.dukascopy.api.system.ClientFactory;
import com.dukascopy.api.system.IClient;
import java.io.Console;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;

/** Demo-only, data-only standalone SDK probe. No order APIs are called. */
public final class DemoProbe {
    private static final String DEMO = "https://platform.dukascopy.com/demo_3/jforex_3.jnlp";
    public static void main(String[] args) throws Exception {
        Console c = System.console();
        if (c == null) throw new IllegalStateException("Run from an interactive terminal with a console");
        String login = c.readLine("JForex demo login: ");
        if (login == null || !login.startsWith("DEMO")) throw new IllegalArgumentException("Demo login required");
        char[] chars = c.readPassword("Demo password: ");
        if (chars == null || chars.length == 0) throw new IllegalArgumentException("Password required");
        IClient client = ClientFactory.getDefaultInstance();
        CompletableFuture<Void> done = new CompletableFuture<>();
        try {
            try { client.connect(DEMO, login, new String(chars)); }
            finally { Arrays.fill(chars, '\0'); }
            for (int i=0; i<60 && !client.isConnected(); i++) Thread.sleep(1000);
            if (!client.isConnected()) throw new IllegalStateException("Demo authentication/connect timeout");
            System.out.println("DEMO_CONNECTED");
            Set<Instrument> available = client.getAvailableInstruments();
            List<String> names = new ArrayList<>();
            for (Instrument inst : available) names.add(inst.toString());
            Collections.sort(names);
            Files.write(Paths.get("dukascopy-instruments.txt"), names);
            System.out.println("INSTRUMENTS=" + names.size());
            Set<Instrument> wanted = new HashSet<>();
            for (Instrument inst : available) {
                String n = inst.toString().replace("/", "");
                if (n.equals("XAUUSD") || n.equals("XAGUSD")) wanted.add(inst);
            }
            if (wanted.isEmpty()) throw new IllegalStateException("No gold/silver symbols in instrument inventory");
            client.setSubscribedInstruments(wanted);
            long from = Instant.parse("2026-11-27T12:00:00Z").toEpochMilli();
            long to = from + 600000L;
            client.startStrategy(new IStrategy() {
                public void onStart(IContext context) {
                    try {
                        IHistory history = context.getHistory();
                        for (Instrument inst : wanted) {
                            List<ITick> ticks = history.getTicks(inst, from, to-1);
                            long previous = Long.MIN_VALUE;
                            int valid = 0, invalid = 0;
                            List<String> rows = new ArrayList<>();
                            rows.add("epoch_ms,bid,ask,bid_volume,ask_volume");
                            for (ITick tick : ticks) {
                                long ts = tick.getTime();
                                double bid = tick.getBid(), ask = tick.getAsk();
                                if (ts < previous || ts < from || ts >= to || !Double.isFinite(bid) || !Double.isFinite(ask) || bid <= 0 || ask < bid) { invalid++; continue; }
                                previous = ts; valid++;
                                rows.add(ts+","+bid+","+ask+","+tick.getBidVolume()+","+tick.getAskVolume());
                            }
                            String symbol=inst.toString().replace("/", "");
                            Files.write(Paths.get(symbol+"-probe.csv"), rows);
                            System.out.println(symbol+" ticks="+valid+" invalid="+invalid);
                            if (valid==0 || invalid!=0) throw new IllegalStateException("Tick validation failed for "+symbol);
                        }
                        if (wanted.size()!=2) throw new IllegalStateException("Both precious metals required");
                        done.complete(null);
                    } catch (Exception e) { done.completeExceptionally(e); }
                }
                public void onTick(Instrument instrument, ITick tick) {}
                public void onBar(Instrument instrument, Period period, IBar askBar, IBar bidBar) {}
                public void onMessage(IMessage message) {}
                public void onAccount(IAccount account) {}
                public void onStop() {}
            });
            done.get(180, TimeUnit.SECONDS);
            System.out.println("DEMO_HISTORY_PROBE_PASS");
        } finally { Arrays.fill(chars, '\0'); client.disconnect(); }
    }
}
