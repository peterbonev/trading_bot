import com.dukascopy.api.*;
import java.nio.file.*;
import java.nio.channels.FileChannel;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.security.MessageDigest;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Supplier;

/** Native demo gateway. No signal generation, no automatic order retry. */
public final class NativeGateway implements JForexPersistent.Observer {
    public record Position(String id,String label,String symbol,String state,boolean isLong,
        double amountMillions,double requestedMillions,double openPrice,double stop,double target,
        double pnlAccount,double pnlUSD,double commission,long fillMs, String command, long quoteMs, Double bid, Double ask) {}
    public record Quote(long timeMs,double bid,double ask,double bidVolume,double askVolume) {}
    public record Inventory(long generation,boolean stale,long updatedMs,List<Position> orders) {
        public Inventory {orders=List.copyOf(orders);}
    }
    public record Submit(String commandId,String label,Instrument instrument,IEngine.OrderCommand kind,
        double amountMillions,double price,double slippagePips,double stop,double target) {}
    /** Explicit demo operator caps, not proof of margin/risk qualification. Null policy = read-only. */
    public record Permit(Map<Instrument,Double> caps,int maxActive,double maxSlippagePips,long quoteAgeMs,double maxStopRiskUsd,double maxAggregateRiskUsd) {
        public Permit{
            caps=Map.copyOf(caps);
            if(caps.isEmpty()||caps.values().stream().anyMatch(x->!positive(x))||maxActive<1||
               !positive(maxSlippagePips)||quoteAgeMs<1||!positive(maxStopRiskUsd)||!positive(maxAggregateRiskUsd)||maxStopRiskUsd>maxAggregateRiskUsd)throw new IllegalArgumentException("invalid permit");
        }
    }
    record Binding(long generation,IContext ctx){}
    private final Set<Instrument> requested;
    private final Permit permit;
    private final Path root, journal;
    private final String username, accountId;
    private final AtomicReference<Binding> binding=new AtomicReference<>();
    private final AtomicReference<Inventory> inventory=new AtomicReference<>(new Inventory(-1,true,0,List.of()));
    private final Map<Instrument,Quote> quotes=new HashMap<>();
    private final Map<String,IOrder> active=new LinkedHashMap<>();
    private Set<Instrument> subscriptions=Set.of();
    private volatile Supplier<SessionCore.Status> session;
    private volatile boolean uncertain;
    private Pending pending;
    private final String runId=UUID.randomUUID().toString();
    record Pending(String id,long generation,String label,String orderId,boolean market,Double remainder) {}
    record Amendment(String id,long generation,String orderId,boolean stop,double price) {}
    private Amendment amendment;
    public NativeGateway(Path root,String username,String accountId,Set<Instrument> instruments,Permit permit)throws Exception{
        if(username==null||username.isBlank()||accountId==null||accountId.isBlank())throw new IllegalArgumentException("identity");
        this.root=root.toAbsolutePath();this.username=username;this.accountId=accountId;this.requested=Set.copyOf(instruments);this.permit=permit;
        Files.createDirectories(this.root,PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
        if(Files.isSymbolicLink(this.root)||!Files.getPosixFilePermissions(this.root).equals(PosixFilePermissions.fromString("rwx------")))throw new IllegalArgumentException("private root required");
        this.journal=this.root.resolve("commands");Files.createDirectories(journal,PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
        if(Files.isSymbolicLink(journal)||!Files.getPosixFilePermissions(journal).equals(PosixFilePermissions.fromString("rwx------")))throw new IllegalArgumentException("private journal required");
        String identity=digest((username+"\0"+accountId).getBytes(StandardCharsets.UTF_8));
        Path identityFile=journal.resolve("account.binding");
        if(Files.exists(identityFile,LinkOption.NOFOLLOW_LINKS)){
            if(!Files.isRegularFile(identityFile,LinkOption.NOFOLLOW_LINKS)||!Files.readString(identityFile).equals(identity+"\n"))throw new IllegalStateException("JOURNAL_ACCOUNT_MISMATCH");
        }else immutable(identityFile,identity+"\n");
        try(var files=Files.list(journal)){uncertain=files.anyMatch(p->p.getFileName().toString().endsWith(".intent")&&!validReceipt(p));}
    }
    @Override public Set<Instrument> initialSubscriptions(){return requested;}
    public void bind(Supplier<SessionCore.Status> supplier){if(session!=null)throw new IllegalStateException();session=Objects.requireNonNull(supplier);}
    static boolean positive(double v){return Double.isFinite(v)&&v>0;}
    private static boolean active(IOrder.State state){return state==IOrder.State.CREATED||state==IOrder.State.OPENED||state==IOrder.State.FILLED;}
    private boolean ready(Binding b){
        var s=session==null?null:session.get();
        return b!=null && binding.get()==b && s!=null && s.phase()==SessionCore.Phase.READY && !s.stale() && s.token()==b.generation;
    }
    public Inventory snapshot(){
        Inventory v=inventory.get();Binding b=binding.get();
        return ready(b)&&v.generation==b.generation&&!v.stale?v:new Inventory(v.generation,true,v.updatedMs,v.orders);
    }
    @Override public synchronized void start(long g,IContext ctx)throws Exception{
        SessionCore.Status s=session==null?null:session.get();
        if(s==null||s.token()!=g||(s.phase()!=SessionCore.Phase.VERIFY&&s.phase()!=SessionCore.Phase.READY))return;
        binding.set(new Binding(g,ctx));quotes.clear();active.clear();subscriptions=Set.of();
        inventory.set(new Inventory(g,true,System.currentTimeMillis(),inventory.get().orders));
    }
    @Override public void disconnected(){binding.set(null);inventory.updateAndGet(v->new Inventory(v.generation,true,v.updatedMs,v.orders));}
    @Override public void stop(long g){
        Binding b=binding.get();if(b!=null&&b.generation==g&&binding.compareAndSet(b,null))
            inventory.updateAndGet(v->new Inventory(v.generation,true,v.updatedMs,v.orders));
    }
    private Binding checked(long g){Binding b=binding.get();return b!=null&&b.generation==g&&ready(b)?b:null;}
    private void identity(Binding b){
        if(!ready(b))throw new IllegalStateException("SESSION_STALE");
        IAccount a=b.ctx.getAccount();
        if(a==null||!a.isConnected()||b.ctx.getEngine().getType()!=IEngine.Type.DEMO||
           !username.equals(a.getUserName())||!accountId.equals(a.getAccountId()))throw new IllegalStateException("DEMO_IDENTITY_REQUIRED");
    }
    private Position row(IOrder o){
        Quote q=quotes.get(o.getInstrument());
        return new Position(o.getId(),o.getLabel(),o.getInstrument()==null?String.valueOf(o.getFinancialInstrument()):o.getInstrument().toString(),
          o.getState().name(),o.isLong(),o.getAmount(),o.getRequestedAmount(),o.getOpenPrice(),o.getStopLossPrice(),
          o.getTakeProfitPrice(),o.getProfitLossInAccountCurrency(),o.getProfitLossInUSD(),o.getCommission(),o.getFillTime(),o.getOrderCommand().name(),q==null?0:q.timeMs,q==null?null:q.bid,q==null?null:q.ask);
    }
    private void publish(Binding b)throws Exception{
        if(!ready(b))return;
        List<Position> rows=active.values().stream().filter(o->active(o.getState())).map(this::row).toList();
        Inventory v=new Inventory(b.generation,false,System.currentTimeMillis(),rows);
        inventory.set(v);
        // Private local snapshot; in-process snapshot() is the freshness authority.
        StringBuilder text=new StringBuilder("run\t"+runId+"\ngeneration\t"+v.generation+"\t"+v.updatedMs+"\n");
        for(Position r:rows)text.append(r).append('\n');
        JForexPersistent.publishFile(root.resolve("positions.status"),text.toString());
    }
    private void reconcile(Binding b)throws Exception{
        identity(b);Map<String,IOrder> next=new LinkedHashMap<>();
        Set<Instrument> wanted=new HashSet<>(requested);
        for(IOrder o:b.ctx.getEngine().getOrders()){
            if(!active(o.getState()))continue;
            if(o.getId()==null||o.getId().isBlank()||next.put(o.getId(),o)!=null)throw new IllegalStateException("ORDER_IDENTITY");
            if(o.getInstrument()!=null)wanted.add(o.getInstrument());
        }
        active.clear();active.putAll(next);
        if(!subscriptions.equals(wanted)){
            Set<Instrument> all=new HashSet<>(b.ctx.getSubscribedInstruments());all.addAll(wanted);
            b.ctx.setSubscribedInstruments(all,true);subscriptions=Set.copyOf(wanted);
        }
        publish(b);
    }
    @Override public synchronized void account(long g,IAccount a)throws Exception{
        Binding b=checked(g);if(b!=null)reconcile(b);
    }
    @Override public synchronized void message(long g,IMessage m)throws Exception{
        Binding b=checked(g);if(b==null)return;
        IOrder o=m.getOrder();
        if(o!=null)append(root.resolve("order-events.tsv"),runId+"\t"+g+"\t"+m.getCreationTime()+"\t"+m.getType()+"\t"+safe(o.getId())+"\t"+o.getState()+"\n");
        reconcile(b);
        acknowledge(b,m);
    }
    private static String safe(String s){return s==null?"":s.replaceAll("[\\r\\n\\t]","_");}
    @Override public synchronized void tick(long g,Instrument i,ITick t)throws Exception{
        Binding b=checked(g);if(b==null)return;
        Quote q=new Quote(t.getTime(),t.getBid(),t.getAsk(),t.getBidVolume(),t.getAskVolume());
        if(!positive(q.bid)||!positive(q.ask)||q.ask<q.bid||!Double.isFinite(q.bidVolume)||!Double.isFinite(q.askVolume)||q.bidVolume<0||q.askVolume<0)throw new IllegalStateException("BAD_QUOTE");
        Quote previous=quotes.get(i);if(previous!=null&&q.timeMs<previous.timeMs)throw new IllegalStateException("OUT_OF_ORDER");
        quotes.put(i,q);
        append(root.resolve("ticks-"+runId+"-"+g+".tsv"),safe(i.toString())+"\t"+q.timeMs+"\t"+q.bid+"\t"+q.ask+"\t"+q.bidVolume+"\t"+q.askVolume+"\n");
        if(active.values().stream().anyMatch(o->i.equals(o.getInstrument())))publish(b);
    }
    @Override public synchronized void bar(long g,Instrument i,Period p,IBar ask,IBar bid)throws Exception{
        Binding b=checked(g);if(b==null)return;
        append(root.resolve("bars-"+runId+"-"+g+".tsv"),safe(i.toString())+"\t"+safe(p.toString())+"\t"+bid.getTime()+"\t"+bid.getOpen()+"\t"+bid.getHigh()+"\t"+bid.getLow()+"\t"+bid.getClose()+"\t"+ask.getOpen()+"\t"+ask.getHigh()+"\t"+ask.getLow()+"\t"+ask.getClose()+"\n");
    }
    static void append(Path p,String data)throws Exception{
        try(FileChannel f=FileChannel.open(p,StandardOpenOption.CREATE,StandardOpenOption.WRITE,StandardOpenOption.APPEND,LinkOption.NOFOLLOW_LINKS)){
            ByteBuffer b=StandardCharsets.UTF_8.encode(data);while(b.hasRemaining())f.write(b);f.force(false);
        }
    }
    static void validateAmount(Instrument i,double amount,double cap){
        // submitOrder takes millions of units; Instrument metadata is in contracts.
        if(!Set.of(Instrument.EURUSD,Instrument.XAUUSD,Instrument.XAGUSD).contains(i))
            throw new IllegalArgumentException("CONTRACT_NOT_QUALIFIED");
        double units=amount*1_000_000.0, per=i.getAmountPerContract();
        double floor=i.equals(Instrument.EURUSD)?1000:i.equals(Instrument.XAGUSD)?50:1;
        double minimum=Math.max(floor,i.getMinTradeAmount()*per), maximum=i.getMaxTradeAmount()*per;
        double step=i.getTradeAmountIncrement()*per;
        if(!positive(amount)||!positive(per)||!positive(minimum)||!positive(maximum)||!positive(step)||
            amount>cap||units<minimum-1e-8||units>maximum+1e-8)throw new IllegalArgumentException("AMOUNT_LIMIT");
        if(Math.abs(units/step-Math.rint(units/step))>1e-7)throw new IllegalArgumentException("AMOUNT_INCREMENT");
    }
    static boolean priceAligned(Instrument i,double price){
        if(!positive(price)||i.getTickScale()<0||i.getTickScale()>9)return false;
        return java.math.BigDecimal.valueOf(price).stripTrailingZeros().scale()<=i.getTickScale();
    }
    private double existingRiskUsd(){
        double sum=0;
        for(IOrder o:active.values()){
            Instrument i=o.getInstrument();
            if(i==null||!Set.of(Instrument.EURUSD,Instrument.XAUUSD,Instrument.XAGUSD).contains(i))
                throw new IllegalStateException("UNQUALIFIED_EXISTING_EXPOSURE");
            double entry=o.getOpenPrice(),stop=o.getStopLossPrice(),amount=Math.max(o.getAmount(),o.getRequestedAmount());
            if(!positive(entry)||!positive(stop)||!positive(amount))throw new IllegalStateException("UNPROTECTED_EXISTING_EXPOSURE");
            sum+=Math.max(0,o.isLong()?entry-stop:stop-entry)*amount*1_000_000;
        }
        if(!Double.isFinite(sum))throw new IllegalStateException("INVALID_EXPOSURE");
        return sum;
    }
    private void allow(Binding b){identity(b);if(permit==null||uncertain)throw new IllegalStateException("EXECUTION_DISABLED_OR_UNRESOLVED");}
    static String digest(byte[] raw)throws Exception{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(raw));}
    static void immutable(Path path,String content)throws Exception{
        Path tmp=Files.createTempFile(path.toAbsolutePath().getParent(),".pending-",".tmp",
            PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
        try{
            try(FileChannel f=FileChannel.open(tmp,StandardOpenOption.WRITE)){
                ByteBuffer b=StandardCharsets.UTF_8.encode(content);while(b.hasRemaining())f.write(b);f.force(true);
            }
            Files.createLink(path,tmp);
            try(FileChannel d=FileChannel.open(path.toAbsolutePath().getParent(),StandardOpenOption.READ)){d.force(true);}
        }finally{Files.deleteIfExists(tmp);}
    }
    private static boolean validReceipt(Path intent){
        try{
            Path done=intent.resolveSibling(intent.getFileName().toString().replace(".intent",".done"));
            if(!Files.isRegularFile(intent,LinkOption.NOFOLLOW_LINKS)||!Files.isRegularFile(done,LinkOption.NOFOLLOW_LINKS))return false;
            String[] lines=Files.readString(done).split("\n");
            return lines.length==2&&lines[0].equals("R131DONE1 "+digest(Files.readAllBytes(intent)))&&lines[1].matches("(ORDER_FILL_OK|ORDER_SUBMIT_OK|ORDER_SUBMIT_REJECTED|ORDER_FILL_REJECTED|ORDER_CLOSE_OK|ORDER_CHANGED_OK) (CREATED|OPENED|FILLED|CLOSED|CANCELED) [^\\r\\n\\t ]+");
        }catch(Exception e){return false;}
    }
    public String commandStatus(String id)throws Exception{
        if(id==null||!id.matches("[A-Za-z0-9_-]{1,80}"))throw new IllegalArgumentException("command id");
        Path p=journal.resolve(id+".intent");
        if(!Files.exists(p,LinkOption.NOFOLLOW_LINKS))return "UNKNOWN_COMMAND";
        if(!validReceipt(p))return "UNRESOLVED";
        return Files.readString(p.resolveSibling(id+".done")).split("\n")[1];
    }
    public List<String> unresolvedCommands()throws Exception{
        List<String> out=new ArrayList<>();
        try(var files=Files.list(journal)){
            for(Path p:files.sorted().toList()){
                String name=p.getFileName().toString();
                if(name.endsWith(".intent")&&!validReceipt(p))out.add(name.substring(0,name.length()-7));
            }
        }
        return List.copyOf(out);
    }
    /** One-shot SDK cached quote, explicitly not a live tick callback or admission quote. */
    public Future<Quote> cachedQuote(Instrument i){
        return task(()->{
            if(!requested.contains(i))throw new IllegalArgumentException("INSTRUMENT");
            Binding b=binding.get();
            ITick t=b.ctx.getHistory().getLastTick(i);identity(b);
            if(t==null)throw new IllegalStateException("NO_CACHED_QUOTE");
            Quote q=new Quote(t.getTime(),t.getBid(),t.getAsk(),t.getBidVolume(),t.getAskVolume());
            if(!positive(q.bid)||!positive(q.ask)||q.ask<q.bid||!Double.isFinite(q.bidVolume)||!Double.isFinite(q.askVolume)||q.bidVolume<0||q.askVolume<0)
                throw new IllegalStateException("INVALID_CACHED_QUOTE");
            return q;
        });
    }
    /** Explicit reconciliation evidence, not a command confirmation or automatic unlock. */
    public Future<List<Position>> orderHistory(Instrument i,long start,long end){
        return task(()->{
            if(permit!=null||!requested.contains(i)||start<0||end<=start||end-start>7*86400000L||end>System.currentTimeMillis())
                throw new IllegalArgumentException("ORDER_HISTORY_READONLY_POLICY");
            Binding b=binding.get();
            List<IOrder> orders=b.ctx.getHistory().getOrdersHistory(i,start,end-1);
            identity(b);
            if(orders==null)throw new IllegalStateException("NULL_ORDER_HISTORY");
            return orders.stream().map(this::row).toList();
        });
    }
    private void claim(String id,String detail)throws Exception{
        if(id==null||!id.matches("[A-Za-z0-9_-]{1,80}"))throw new IllegalArgumentException("command id");
        Path p=journal.resolve(id+".intent");
        if(Files.exists(p,LinkOption.NOFOLLOW_LINKS))throw new IllegalArgumentException("COMMAND_ID_USED");
        uncertain=true;
        immutable(p,detail+"\n");
    }
    private void acknowledge(Binding b,IMessage m)throws Exception{
        IOrder o=m.getOrder();
        Amendment a=amendment;
        if(a!=null){
            if(o==null||a.generation!=b.generation||!ready(b)||!a.orderId.equals(o.getId()))return;
            var expected=a.stop?IMessage.Reason.ORDER_CHANGED_SL:IMessage.Reason.ORDER_CHANGED_TP;
            if(m.getType()!=IMessage.Type.ORDER_CHANGED_OK||m.getReasons()==null||!m.getReasons().contains(expected)
              ||!active(o.getState())||Double.compare(a.stop?o.getStopLossPrice():o.getTakeProfitPrice(),a.price)!=0)return;
            confirm(a.id,m,o);amendment=null;return;
        }
        Pending p=pending;
        if(p==null||o==null||p.generation!=b.generation||!ready(b))return;
        boolean submitting=p.orderId==null;
        if(submitting?!Objects.equals(p.label,o.getLabel()):!Objects.equals(p.orderId,o.getId()))return;
        var type=m.getType();var state=o.getState();
        boolean terminal=false;
        if(submitting){
            terminal=(type==IMessage.Type.ORDER_FILL_OK&&state==IOrder.State.FILLED&&p.remainder!=null&&Math.abs(o.getAmount()-p.remainder)<1e-10)
                ||(!p.market&&type==IMessage.Type.ORDER_SUBMIT_OK&&(state==IOrder.State.OPENED||state==IOrder.State.FILLED))
                ||((type==IMessage.Type.ORDER_SUBMIT_REJECTED||type==IMessage.Type.ORDER_FILL_REJECTED)&&!active(state));
        }else{
            terminal=(type==IMessage.Type.ORDER_CLOSE_OK&&(state==IOrder.State.CLOSED||state==IOrder.State.CANCELED
                ||(p.remainder!=null&&state==IOrder.State.FILLED&&Math.abs(o.getAmount()-p.remainder)<1e-10)))
                ; // close rejection is ambiguous without request ID; hold for review
        }
        if(!terminal)return;
        // The native event and state must match; durable receipt before reopening admission.
        confirm(p.id,m,o);pending=null;
    }
    private void confirm(String id,IMessage m,IOrder o)throws Exception{
        Path done=journal.resolve(id+".done");
        immutable(done,"R131DONE1 "+digest(Files.readAllBytes(journal.resolve(id+".intent")))+"\n"+m.getType()+" "+o.getState()+" "+safe(o.getId())+"\n");
        uncertain=false;
    }
    public boolean executionBlocked(){return permit==null||uncertain||snapshot().stale;}
    public Future<Void> refresh(){return task(()->{reconcile(binding.get());return null;});}
    private <T> Future<T> task(Callable<T> work){return task(work,false);}
    private <T> Future<T> task(Callable<T> work,boolean mutation){
        Binding b=binding.get();if(!ready(b))throw new IllegalStateException("SESSION_STALE");
        long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(5);
        return b.ctx.executeTask(()->{synchronized(this){
            identity(b);
            if(mutation&&System.nanoTime()-deadline>=0)throw new IllegalStateException("COMMAND_EXPIRED_BEFORE_EXECUTION");
            return work.call();
        }});
    }
    /** One command at a time; receipt means SDK request returned, not a fill. */
    public Future<String> submit(Submit r){
        return task(()->{
            Binding b=binding.get();allow(b);reconcile(b);
            Instrument i=r.instrument;IEngine e=b.ctx.getEngine();
            if(r.label==null||!r.label.matches("[A-Za-z][A-Za-z0-9_]{0,31}")||!permit.caps.containsKey(i)||!e.isTradable(i)||active.size()>=permit.maxActive||e.getOrder(r.label)!=null)throw new IllegalArgumentException("ORDER_ADMISSION");
            validateAmount(i,r.amountMillions,permit.caps.get(i));
            if(!Set.of(IEngine.OrderCommand.BUY,IEngine.OrderCommand.SELL,IEngine.OrderCommand.BUYLIMIT,IEngine.OrderCommand.SELLLIMIT,IEngine.OrderCommand.BUYSTOP,IEngine.OrderCommand.SELLSTOP).contains(r.kind))throw new IllegalArgumentException("ORDER_TYPE");
            Quote q=quotes.get(i);long age=q==null?Long.MAX_VALUE:System.currentTimeMillis()-q.timeMs;
            if(q==null||age<0||age>permit.quoteAgeMs||!positive(r.stop)||!positive(r.target)||!Double.isFinite(r.slippagePips)||r.slippagePips<0||r.slippagePips>permit.maxSlippagePips)throw new IllegalArgumentException("QUOTE_OR_PROTECTION");
            boolean market=r.kind==IEngine.OrderCommand.BUY||r.kind==IEngine.OrderCommand.SELL;
            double entry=market?(r.kind.isLong()?q.ask:q.bid):r.price;
            if(!positive(entry)||!priceAligned(i,r.stop)||!priceAligned(i,r.target)||(!market&&!priceAligned(i,r.price))||(market&&r.price!=0)||!(r.kind.isLong()?r.stop<entry&&entry<r.target:r.target<entry&&entry<r.stop))throw new IllegalArgumentException("ORDER_GEOMETRY");
            if(market && (r.kind.isLong()?r.stop>=q.bid:r.stop<=q.ask))throw new IllegalArgumentException("STOP_ALREADY_CROSSED");
            if(!market && switch(r.kind){case BUYLIMIT->entry>=q.ask;case SELLLIMIT->entry<=q.bid;case BUYSTOP->entry<=q.ask;case SELLSTOP->entry>=q.bid;default->true;})throw new IllegalArgumentException("ENTRY_GEOMETRY");
            double planned=(Math.abs(entry-r.stop)+r.slippagePips*i.getPipValue())*r.amountMillions*1_000_000;
            if(!Double.isFinite(planned)||planned>permit.maxStopRiskUsd||existingRiskUsd()+planned>permit.maxAggregateRiskUsd)
                throw new IllegalArgumentException("PLANNED_STOP_RISK");
            // Labels are never reused in this gateway, even after the broker drops closed orders.
            if(Files.exists(journal.resolve("label-"+r.label+".used")))throw new IllegalArgumentException("LABEL_USED");
            claim(r.commandId,"SUBMIT "+r.label+" "+i+" "+r.kind+" "+r.amountMillions+" "+r.price+" "+r.slippagePips+" "+r.stop+" "+r.target);
            immutable(journal.resolve("label-"+r.label+".used"),r.commandId+"\n");
            pending=new Pending(r.commandId,b.generation,r.label,null,market,r.amountMillions);
            identity(b);
            IOrder o=e.submitOrder(r.label,i,r.kind,r.amountMillions,r.price,r.slippagePips,r.stop,r.target);
            if(o==null)throw new IllegalStateException("UNKNOWN_SUBMISSION");
            return o.getId(); // never clear ambiguity or auto-retry from synchronous return
        },true);
    }
    public Future<Void> close(String commandId,String orderId,Double partialMillions){
        return task(()->{
            Binding b=binding.get();allow(b);reconcile(b);
            IOrder o=active.get(orderId);if(o==null||!orderId.equals(o.getId()))throw new IllegalArgumentException("ORDER_NOT_ACTIVE");
            if(o.getState()!=IOrder.State.FILLED&&o.getState()!=IOrder.State.OPENED)throw new IllegalArgumentException("STATE");
            if(partialMillions!=null){
                if(o.getState()!=IOrder.State.FILLED||o.getInstrument()==null||partialMillions>=o.getAmount())throw new IllegalArgumentException("PARTIAL_CLOSE");
                validateAmount(o.getInstrument(),partialMillions,o.getAmount());
                validateAmount(o.getInstrument(),o.getAmount()-partialMillions,o.getAmount());
            }
            claim(commandId,"CLOSE "+safe(orderId)+" "+(partialMillions==null?"FULL":partialMillions));
            pending=new Pending(commandId,b.generation,null,orderId,false,partialMillions==null?null:o.getAmount()-partialMillions);
            identity(b);
            if(partialMillions==null)o.close();else o.close(partialMillions);
            return null;
        },true);
    }
    /** A single protective amendment; no removal, widening stop, or automatic retry. */
    public Future<Void> amend(String commandId,String orderId,boolean stop,double price){
        return task(()->{
            Binding b=binding.get();allow(b);reconcile(b);
            IOrder o=active.get(orderId);
            if(o==null||o.getState()!=IOrder.State.FILLED||!orderId.equals(o.getId()))throw new IllegalArgumentException("FILLED_ORDER_REQUIRED");
            Instrument i=o.getInstrument();
            if(i==null||!permit.caps.containsKey(i)||!priceAligned(i,price))throw new IllegalArgumentException("AMEND_PRICE_OR_SYMBOL");
            Quote q=quotes.get(i);long age=q==null?Long.MAX_VALUE:System.currentTimeMillis()-q.timeMs;
            if(q==null||age<0||age>permit.quoteAgeMs)throw new IllegalArgumentException("QUOTE_REQUIRED");
            double old=stop?o.getStopLossPrice():o.getTakeProfitPrice();
            if(Double.compare(old,price)==0)throw new IllegalArgumentException("UNCHANGED");
            if(stop){
                if(!positive(old)||(o.isLong()?price<=old||price>=q.bid:price>=old||price<=q.ask))
                    throw new IllegalArgumentException("TIGHTEN_ONLY");
            }else if(o.isLong()?price<=q.bid:price>=q.ask)throw new IllegalArgumentException("TARGET_GEOMETRY");
            claim(commandId,"AMEND "+safe(orderId)+" "+(stop?"SL":"TP")+" "+price);
            amendment=new Amendment(commandId,b.generation,orderId,stop,price);
            identity(b);
            if(stop)o.setStopLossPrice(price,o.isLong()?OfferSide.BID:OfferSide.ASK);
            else o.setTakeProfitPrice(price);
            return null;
        },true);
    }
    /** Read-only bounded historical page. Do not mix blocking history with enabled execution. */
    public Future<Integer> history(Instrument i,long start,long end,String dataset){
        return task(()->{
            if(permit!=null||!requested.contains(i)||start<0||end<=start||end-start>3600000||end>System.currentTimeMillis()||!dataset.matches("[A-Za-z0-9_-]{1,80}"))throw new IllegalArgumentException("HISTORY_POLICY");
            Binding b=binding.get();String symbol=i.toString().replace("/","");
            List<ITick> ticks=b.ctx.getHistory().getTicks(i,start,end-1);identity(b);
            if(ticks==null)throw new IllegalStateException("NULL_HISTORY"); // empty page is evidence of SDK return, never proof of market closure
            Path dir=root.resolve("history").resolve(symbol).resolve(dataset);Files.createDirectories(dir);
            DukascopyHistory.export(dir.resolve(start+"-"+end+".csv"),symbol,dataset,start,end,ticks);return ticks.size();
        });
    }
}
