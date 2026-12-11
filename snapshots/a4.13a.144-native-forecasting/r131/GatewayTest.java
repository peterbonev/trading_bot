import com.dukascopy.api.*;
import java.lang.reflect.Proxy;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;

/** Real API interface proxies; no broker connections or orders. */
public final class GatewayTest {
    static int checks;
    static void check(boolean b){if(!b)throw new AssertionError("check "+(checks+1));checks++;}
    interface Handler { Object call(String method,Object[] args)throws Throwable; }
    @SuppressWarnings("unchecked")
    static <T>T mock(Class<T> c,Handler h){return (T)Proxy.newProxyInstance(c.getClassLoader(),new Class<?>[]{c},(p,m,a)->h.call(m.getName(),a==null?new Object[0]:a));}
    static void rejects(Callable<?> c)throws Exception{
        try{Object x=c.call();if(x instanceof Future<?> f)f.get();throw new AssertionError("expected rejection");}
        catch(IllegalArgumentException|IllegalStateException|ExecutionException expected){checks++;}
    }
    static SessionCore.Status ready(long g){return new SessionCore.Status(SessionCore.Phase.READY,g,new SessionCore.Values("USD",100,100,100,0,0,Instant.now()),false,"ACCOUNT_VERIFIED");}
    static class Order {
        String id,label;Instrument instrument;IOrder.State state;double amount;
        int closes,changes; double sl=1.09,tp=1.12;
        IOrder api;
        Order(String id,String label,Instrument instrument,IOrder.State state,double amount){
            this.id=id;this.label=label;this.instrument=instrument;this.state=state;this.amount=amount;
            api=mock(IOrder.class,(m,a)->switch(m){
                case "getId"->id;case "getLabel"->label;case "getInstrument"->instrument;case "getState"->this.state;
                case "getAmount","getRequestedAmount"->this.amount;
                case "isLong"->true;case "getOrderCommand"->IEngine.OrderCommand.BUY;case "getFillTime"->1L;case "getOpenPrice"->1.1;
                case "getStopLossPrice"->sl;case "getTakeProfitPrice"->tp;
                case "getProfitLossInAccountCurrency","getProfitLossInUSD","getCommission"->0.0;
                case "setStopLossPrice","setTakeProfitPrice"->{changes++;yield null;}
                case "close"->{closes++;yield null;}
                default->throw new UnsupportedOperationException(m);
            });
        }
        IMessage message(IMessage.Type t,IMessage.Reason... reasons){return mock(IMessage.class,(m,a)->switch(m){
            case "getOrder"->api;case "getType"->t;case "getCreationTime"->1L;case "getReasons"->Set.of(reasons);
            default->throw new UnsupportedOperationException(m);
        });}
    }
    static class Fixture {
        List<Order> orders=new ArrayList<>();int submits;boolean failSubmit;
        Set<Instrument> subscribed=new HashSet<>();
        AtomicReference<SessionCore.Status> state=new AtomicReference<>(ready(7));
        IAccount account=mock(IAccount.class,(m,a)->switch(m){
            case "isConnected"->true;case "getUserName"->"demo";case "getAccountId"->"id";
            default->throw new UnsupportedOperationException(m);});
        IEngine engine=mock(IEngine.class,(m,a)->switch(m){
            case "getType"->IEngine.Type.DEMO;
            case "getOrders"->orders.stream().map(o->o.api).toList();
            case "getOrder"->orders.stream().filter(o->o.label.equals(a[0])).map(o->o.api).findFirst().orElse(null);
            case "isTradable"->true;
            case "submitOrder"->{submits++;if(failSubmit)throw new JFException("fixture");
                var o=new Order("B"+submits,(String)a[0],(Instrument)a[1],IOrder.State.CREATED,(double)a[3]);orders.add(o);yield o.api;}
            default->throw new UnsupportedOperationException(m);
        });
        IContext ctx=mock(IContext.class,(m,a)->switch(m){
            case "getEngine"->engine;case "getAccount"->account;
            case "getHistory"->mock(IHistory.class,(method,args)->switch(method){
                case "getLastTick"->tick();
                case "getOrdersHistory"->orders.stream().map(o->o.api).toList();
                default->throw new UnsupportedOperationException(method);
            });
            case "getSubscribedInstruments"->Set.copyOf(subscribed);
            case "setSubscribedInstruments"->{subscribed.addAll((Set<Instrument>)a[0]);yield null;}
            case "executeTask"->{var f=new CompletableFuture<>();try{f.complete(((Callable<?>)a[0]).call());}catch(Throwable t){f.completeExceptionally(t);}yield f;}
            default->throw new UnsupportedOperationException(m);
        });
        NativeGateway gateway(Path root,NativeGateway.Permit permit)throws Exception{
            var g=new NativeGateway(root,"demo","id",Set.of(Instrument.EURUSD),permit);g.bind(state::get);g.start(7,ctx);g.refresh().get();return g;
        }
        ITick tick(){long time=System.currentTimeMillis();return mock(ITick.class,(m,a)->switch(m){
            case "getTime"->time;case "getBid"->1.1;case "getAsk"->1.1001;case "getBidVolume","getAskVolume"->1.0;default->throw new UnsupportedOperationException(m);
        });}
    }
    static NativeGateway.Submit request(String id,String label,double amount){
        return new NativeGateway.Submit(id,label,Instrument.EURUSD,IEngine.OrderCommand.BUY,amount,0,1,1.09,1.12);
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("gateway-fixture");
        var permit=new NativeGateway.Permit(Map.of(Instrument.EURUSD,.004),5,2,60000,100,200);
        NativeGateway.validateAmount(Instrument.EURUSD,.001,.004);checks++;
        NativeGateway.validateAmount(Instrument.XAUUSD,.000001,.001);checks++;
        rejects(()->{NativeGateway.validateAmount(Instrument.XAGUSD,.000001,.001);return null;});
        rejects(()->{NativeGateway.validateAmount(Instrument.EURUSD,.0010001,.004);return null;});
        Fixture f=new Fixture();f.orders.add(new Order("manual","external",Instrument.XAUUSD,IOrder.State.FILLED,.000001));
        var ro=f.gateway(root.resolve("ro"),null);
        check(ro.snapshot().orders().size()==1);check(ro.orderHistory(Instrument.EURUSD,1,1000).get().size()==1);check(f.subscribed.contains(Instrument.XAUUSD));check(ro.executionBlocked());
        ro.tick(7,Instrument.EURUSD,f.tick());
        rejects(()->ro.submit(request("x","Test",.002)));check(f.submits==0);
        ro.disconnected();check(ro.snapshot().stale());rejects(ro::refresh);
        Fixture g=new Fixture();var live=g.gateway(root.resolve("demo"),permit);
        check(!live.executionBlocked());
        check(live.cachedQuote(Instrument.EURUSD).get().bid()==1.1);
        rejects(()->live.submit(request("cached","CachedOnly",.002)));check(g.submits==0);
        live.tick(7,Instrument.EURUSD,g.tick());
        rejects(()->live.submit(request("bad","Bad",.0001)));
        check(live.submit(request("a","TestA",.002)).get().equals("B1"));check(live.executionBlocked());
        rejects(()->live.submit(request("b","TestB",.002)));check(g.submits==1);
        Order o=g.orders.get(0);
        live.message(7,o.message(IMessage.Type.ORDER_SUBMIT_OK));check(live.executionBlocked());
        o.state=IOrder.State.FILLED;o.amount=.001;live.message(7,o.message(IMessage.Type.ORDER_FILL_OK));check(live.executionBlocked());
        o.amount=.002;live.message(7,o.message(IMessage.Type.ORDER_FILL_OK));check(!live.executionBlocked());
        check(Files.isRegularFile(root.resolve("demo/commands/a.done")));
        check(live.snapshot().orders().size()==1);
        rejects(()->live.submit(request("new","TestA",.002)));check(g.submits==1);
        rejects(()->live.amend("widen","B1",true,1.08));
        rejects(()->live.amend("cross","B1",true,1.101));
        live.amend("sl","B1",true,1.095).get();check(o.changes==1&&live.executionBlocked());
        live.message(7,o.message(IMessage.Type.ORDER_CHANGED_OK,IMessage.Reason.ORDER_CHANGED_SL));check(live.executionBlocked());
        o.sl=1.095;live.message(7,o.message(IMessage.Type.ORDER_CHANGED_OK,IMessage.Reason.ORDER_CHANGED_TP));check(live.executionBlocked());
        live.message(7,o.message(IMessage.Type.ORDER_CHANGED_OK,IMessage.Reason.ORDER_CHANGED_SL));check(!live.executionBlocked());
        check(live.commandStatus("sl").startsWith("ORDER_CHANGED_OK FILLED"));check(live.unresolvedCommands().isEmpty());
        live.amend("tp","B1",false,1.125).get();check(o.changes==2&&live.executionBlocked());
        o.tp=1.125;live.message(7,o.message(IMessage.Type.ORDER_CHANGED_OK,IMessage.Reason.ORDER_CHANGED_TP));check(!live.executionBlocked());
        live.close("partial","B1",.001).get();check(o.closes==1&&live.executionBlocked());
        live.message(7,o.message(IMessage.Type.ORDER_CLOSE_OK));check(live.executionBlocked());
        o.amount=.001;live.message(7,o.message(IMessage.Type.ORDER_CLOSE_OK));check(!live.executionBlocked());
        live.close("full","B1",null).get();check(o.closes==2);
        o.state=IOrder.State.CLOSED;live.message(7,o.message(IMessage.Type.ORDER_CLOSE_OK));
        check(live.snapshot().orders().isEmpty()&&!live.executionBlocked());
        live.submit(request("second","TestB",.002)).get();live.disconnected();check(live.executionBlocked());
        Fixture h=new Fixture();var restarted=h.gateway(root.resolve("demo"),permit);check(restarted.executionBlocked());
        check(h.submits==0);check(restarted.unresolvedCommands().equals(List.of("second")));
        Fixture z=new Fixture();var bad=z.gateway(root.resolve("ambiguous"),permit);bad.tick(7,Instrument.EURUSD,z.tick());z.failSubmit=true;
        rejects(()->bad.submit(request("uncertain","TestZ",.002)));check(bad.executionBlocked());check(z.submits==1);
        rejects(()->bad.submit(request("retry","TestR",.002)));check(z.submits==1);
        Fixture q=new Fixture();var pending=q.gateway(root.resolve("pending"),permit);
        pending.tick(7,Instrument.EURUSD,q.tick());
        var limit=new NativeGateway.Submit("limit","LimitA",Instrument.EURUSD,IEngine.OrderCommand.BUYLIMIT,.002,1.099,1,1.09,1.12);
        pending.submit(limit).get();check(pending.executionBlocked());
        Order conditional=q.orders.get(0);conditional.state=IOrder.State.OPENED;
        pending.message(7,conditional.message(IMessage.Type.ORDER_SUBMIT_OK));check(!pending.executionBlocked());
        pending.close("cancel",conditional.id,null).get();check(pending.executionBlocked());
        conditional.state=IOrder.State.CANCELED;pending.message(7,conditional.message(IMessage.Type.ORDER_CLOSE_OK));
        check(pending.snapshot().orders().isEmpty()&&!pending.executionBlocked());
        Fixture r=new Fixture();var risk=r.gateway(root.resolve("risk"),new NativeGateway.Permit(Map.of(Instrument.EURUSD,.004),5,2,60000,1,2));
        risk.tick(7,Instrument.EURUSD,r.tick());rejects(()->risk.submit(request("risk","RiskA",.002)));check(r.submits==0);
        Fixture w=new Fixture();var local=w.gateway(root.resolve("socket"),null);
        try(LocalGateway server=new LocalGateway(root.resolve("socket/gateway.sock"),local,w.state::get)){
            Thread thread=new Thread(()->{try{server.serve();}catch(Exception ignored){}});thread.setDaemon(true);thread.start();
            Path sock=root.resolve("socket/gateway.sock");
            check(GatewayProbe.request(sock,"ACCOUNT").startsWith("OK\tREADY\t"));
            check(GatewayProbe.request(sock,"POSITIONS").startsWith("OK\t7\tfalse"));
            check(GatewayProbe.request(sock,"COMMAND\tmissing").equals("OK\tUNKNOWN_COMMAND\n"));check(GatewayProbe.request(sock,"UNRESOLVED").equals("OK\t\n"));check(GatewayProbe.request(sock,"QUOTE\tEUR/USD").startsWith("OK\tSDK_CACHED_NOT_EXECUTION\t"));
            check(GatewayProbe.request(sock,"SUBMIT\tx\tTest\tEUR/USD\tBUY\t0.002\t0\t1\t1.09\t1.12").startsWith("HOLD\t"));
            check(w.submits==0);
        }
        System.out.println("GATEWAY_FIXTURE_PASS "+checks);
    }
}
