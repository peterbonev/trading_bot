import com.dukascopy.api.*;
import com.dukascopy.api.system.ClientFactory;
import com.dukascopy.api.system.IClient;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;

/** One authenticated demo session, two metals samples, no order calls. */
public final class JForexProbe {
    static final long START = Instant.parse("2026-11-27T12:00:00Z").toEpochMilli();
    static final long END = START + 600000L;
    static final List<String> SYMBOLS = List.of("XAUUSD", "XAGUSD");
    static Map<String,Instrument> select(Collection<Instrument> available) {
        Map<String,Instrument> selected = new LinkedHashMap<>();
        for (String name : SYMBOLS) {
            List<Instrument> matches = new ArrayList<>();
            for (Instrument inst : available) if (name.equals(inst.toString().replace("/", ""))) matches.add(inst);
            if (matches.size() != 1) throw new IllegalStateException("missing or ambiguous metal symbol");
            selected.put(name, matches.get(0));
        }
        return selected;
    }
    static void reportSpecs(Map<String,Instrument> selected) {
        for (Map.Entry<String,Instrument> item : selected.entrySet()) {
            Instrument i=item.getValue();
            System.out.println("INSTRUMENT_SPEC "+item.getKey()+
                " symbol="+i.getName()+
                " base="+i.getPrimaryJFCurrency().getCurrencyCode()+
                " quote="+i.getSecondaryJFCurrency().getCurrencyCode()+
                " pipValue="+i.getPipValue()+
                " pipScale="+i.getPipScale()+
                " tickScale="+i.getTickScale()+
                " minTradeAmount="+i.getMinTradeAmount()+
                " maxTradeAmount="+i.getMaxTradeAmount()+
                " tradeAmountIncrement="+i.getTradeAmountIncrement()+
                " amountPerContract="+i.getAmountPerContract()+
                " leverageUse="+i.getLeverageUse()+
                " tradable="+i.isTradable());
        }
    }
    static void sample(IContext ctx, DemoSession session, Map<String,Instrument> selected, Path root) throws Exception {
        session.verify(ctx.getAccount(), ctx.getEngine().getType());
        System.out.println("AUTHENTICATED_DEMO_PASS");
        reportSpecs(selected);
        for (Map.Entry<String,Instrument> item : selected.entrySet()) {
            session.verify(ctx.getAccount(), ctx.getEngine().getType());
            List<ITick> ticks = ctx.getHistory().getTicks(item.getValue(), START, END-1);
            session.verify(ctx.getAccount(), ctx.getEngine().getType());
            if (ticks == null || ticks.isEmpty()) throw new IllegalStateException("empty historical sample");
            Path dir = root.resolve(item.getKey()).resolve("demo_sample_v1");
            Files.createDirectories(dir);
            DukascopyHistory.export(dir.resolve(START+"-"+END+".csv"), item.getKey(), "demo_sample_v1", START, END, ticks);
            System.out.println(item.getKey()+" SDK_RETURNED "+ticks.size());
        }
    }
    public static void main(String[] args) {
        if (args.length != 1) { System.err.println("Usage: JForexProbe NEW_PRIVATE_DIRECTORY"); System.exit(2); }
        try {
            Path root = Files.createDirectory(Paths.get(args[0]));
            IClient client = ClientFactory.getDefaultInstance();
            CompletableFuture<Void> done = new CompletableFuture<>();
            try (DemoSession session = DemoSession.open(client)) {
                Map<String,Instrument> selected = select(client.getAvailableInstruments());
                client.setSubscribedInstruments(new HashSet<>(selected.values()));
                long id = client.startStrategy(new IStrategy() {
                    public void onStart(IContext ctx) {
                        try { sample(ctx, session, selected, root); done.complete(null); }
                        catch (Exception e) { done.completeExceptionally(e); }
                    }
                    public void onTick(Instrument i, ITick t) {}
                    public void onBar(Instrument i, Period p, IBar a, IBar b) {}
                    public void onMessage(IMessage m) {}
                    public void onAccount(IAccount a) {}
                    public void onStop() { done.completeExceptionally(new IllegalStateException("strategy stopped")); }
                });
                try { done.get(180, TimeUnit.SECONDS); }
                finally { client.stopStrategy(id); }
            }
            System.out.println("BOTH_METALS_SAMPLE_PASS");
            System.exit(0);
        } catch (Exception e) {
            System.err.println("JFOREX_PROBE_BLOCKED (authentication, SDK, history or filesystem)");
            Throwable cause=e;
            while (cause.getCause()!=null && cause.getCause()!=cause) cause=cause.getCause();
            System.err.println("JFOREX_FAILURE_CLASS "+cause.getClass().getSimpleName());
            System.exit(2);
        }
    }
}
