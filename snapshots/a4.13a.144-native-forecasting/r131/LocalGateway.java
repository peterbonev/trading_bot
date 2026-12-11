import com.dukascopy.api.*;
import java.net.*;
import java.nio.*;
import java.nio.channels.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.concurrent.*;
import java.util.function.Supplier;

/** A private Unix-domain command endpoint. One bounded request per connection. */
public final class LocalGateway implements AutoCloseable {
    private final ServerSocketChannel server;
    private final NativeGateway gateway;
    private final Supplier<SessionCore.Status> account;
    private final Path socket;
    private final ExecutorService clients=Executors.newFixedThreadPool(2,r->{Thread t=new Thread(r,"gateway-local");t.setDaemon(true);return t;});
    private final Semaphore slots=new Semaphore(2);
    public LocalGateway(Path socket,NativeGateway gateway,Supplier<SessionCore.Status> account)throws Exception{
        this.socket=socket.toAbsolutePath();this.gateway=gateway;this.account=account;
        if(Files.exists(this.socket,LinkOption.NOFOLLOW_LINKS)||Files.isSymbolicLink(this.socket.getParent())||
          !Files.getPosixFilePermissions(this.socket.getParent()).equals(PosixFilePermissions.fromString("rwx------")))throw new IllegalStateException("PRIVATE_SOCKET_REQUIRED");
        server=ServerSocketChannel.open(StandardProtocolFamily.UNIX);
        try{server.bind(UnixDomainSocketAddress.of(this.socket));Files.setPosixFilePermissions(this.socket,PosixFilePermissions.fromString("rw-------"));}
        catch(Exception e){server.close();throw e;}
    }
    public void serve()throws Exception{
        while(server.isOpen()){
            SocketChannel channel=server.accept();
            if(!slots.tryAcquire()){channel.close();continue;}
            clients.execute(()->{try(channel){handle(channel);}catch(Exception ignored){}finally{slots.release();}});
        }
    }
    static String readRequest(SocketChannel channel)throws Exception{
        channel.configureBlocking(false);
        try(Selector selector=Selector.open()){
            channel.register(selector,SelectionKey.OP_READ);
            ByteBuffer b=ByteBuffer.allocate(4096);
            long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(5);
            for(;;){
                int n=channel.read(b);
                if(n<0)throw new IllegalArgumentException("INCOMPLETE");
                for(int i=0;i<b.position();i++)if(b.get(i)=='\n'){
                    if(i!=b.position()-1)throw new IllegalArgumentException("ONE_REQUEST");
                    return StandardCharsets.UTF_8.decode((ByteBuffer)b.flip()).toString().stripTrailing();
                }
                if(!b.hasRemaining()||System.nanoTime()>=deadline)throw new IllegalArgumentException("REQUEST_LIMIT");
                selector.select(Math.max(1,TimeUnit.NANOSECONDS.toMillis(deadline-System.nanoTime())));selector.selectedKeys().clear();
            }
        }
    }
    static void send(SocketChannel channel,String response)throws Exception{
        ByteBuffer b=StandardCharsets.UTF_8.encode(response+"\n");
        try(Selector selector=Selector.open()){
            channel.register(selector,SelectionKey.OP_WRITE);
            long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(5);
            while(b.hasRemaining()){
                channel.write(b);if(!b.hasRemaining())break;
                if(System.nanoTime()>=deadline)throw new IllegalStateException("WRITE_TIMEOUT");
                selector.select(Math.max(1,TimeUnit.NANOSECONDS.toMillis(deadline-System.nanoTime())));selector.selectedKeys().clear();
            }
        }
    }
    private void handle(SocketChannel channel)throws Exception{
        String answer;
        try{answer=dispatch(readRequest(channel));}
        catch(TimeoutException e){answer="HOLD\tOUTCOME_UNKNOWN_DO_NOT_RETRY";}
        catch(Exception e){answer="HOLD\t"+e.getClass().getSimpleName();}
        send(channel,answer);
    }
    private static Instrument instrument(String text){
        Instrument i=Instrument.fromString(text);
        if(i==null)throw new IllegalArgumentException("INSTRUMENT");
        return i;
    }
    static String clean(String s){return s==null?"":s.replace("\t","_").replace("\n","_").replace("\r","_");}
    String dispatch(String request)throws Exception{
        String[] x=request.split("\t",-1);
        switch(x[0]){
            case "ACCOUNT":
                if(x.length!=1)break;
                var a=account.get();var v=a.values();
                return "OK\t"+a.phase()+"\t"+a.token()+"\t"+a.stale()+"\t"+(v==null?"UNKNOWN":clean(v.currency())+"\t"+v.balance()+"\t"+v.equity()+"\t"+v.margin()+"\t"+v.leverageUse()+"\t"+v.receivedAt());
            case "POSITIONS":
                if(x.length!=1)break;
                var inv=gateway.snapshot();
                StringBuilder out=new StringBuilder("OK\t"+inv.generation()+"\t"+inv.stale()+"\t"+inv.updatedMs()+"\t"+inv.orders().size()+"\t"+gateway.executionBlocked());
                for(var p:inv.orders())out.append("\n").append(clean(p.id())).append('\t').append(clean(p.label())).append('\t').append(clean(p.symbol())).append('\t').append(p.state()).append('\t').append(p.isLong()).append('\t').append(p.amountMillions()).append('\t').append(p.requestedMillions()).append('\t').append(p.openPrice()).append('\t').append(p.stop()).append('\t').append(p.target()).append('\t').append(p.pnlAccount()).append('\t').append(p.pnlUSD()).append('\t').append(p.commission()).append('\t').append(p.fillMs()).append('\t').append(p.command()).append('\t').append(p.quoteMs()).append('\t').append(p.bid()).append('\t').append(p.ask());
                return out.toString();
            case "COMMAND":
                if(x.length==2)return "OK\t"+gateway.commandStatus(x[1]);
                break;
            case "UNRESOLVED":
                if(x.length==1)return "OK\t"+String.join("\t",gateway.unresolvedCommands());
                break;
            case "QUOTE":
                if(x.length==2){
                    var q=gateway.cachedQuote(instrument(x[1])).get(15,TimeUnit.SECONDS);
                    return "OK\tSDK_CACHED_NOT_EXECUTION\t"+q.timeMs()+"\t"+q.bid()+"\t"+q.ask()+"\t"+q.bidVolume()+"\t"+q.askVolume();
                }
                break;
            case "ORDER_HISTORY":
                if(x.length==4){
                    var rows=gateway.orderHistory(instrument(x[1]),Long.parseLong(x[2]),Long.parseLong(x[3])).get(90,TimeUnit.SECONDS);
                    StringBuilder hist=new StringBuilder("OK\t"+rows.size());
                    for(var p:rows)hist.append("\n").append(clean(p.id())).append('\t').append(clean(p.label())).append('\t').append(p.state()).append('\t').append(p.amountMillions()).append('\t').append(p.openPrice()).append('\t').append(p.stop()).append('\t').append(p.target());
                    return hist.toString();
                }
                break;
            case "HISTORY":
                if(x.length==5)return "OK\t"+gateway.history(instrument(x[1]),Long.parseLong(x[2]),Long.parseLong(x[3]),x[4]).get(90,TimeUnit.SECONDS);
                break;
            case "SUBMIT":
                if(x.length==10){
                    var r=new NativeGateway.Submit(x[1],x[2],instrument(x[3]),IEngine.OrderCommand.valueOf(x[4]),Double.parseDouble(x[5]),Double.parseDouble(x[6]),Double.parseDouble(x[7]),Double.parseDouble(x[8]),Double.parseDouble(x[9]));
                    return "REQUEST_RETURNED_NOT_FILL\t"+clean(gateway.submit(r).get(15,TimeUnit.SECONDS));
                }
                break;
            case "AMEND":
                if(x.length==5&&(x[3].equals("SL")||x[3].equals("TP"))){
                    gateway.amend(x[1],x[2],x[3].equals("SL"),Double.parseDouble(x[4])).get(15,TimeUnit.SECONDS);
                    return "REQUEST_RETURNED_NOT_AMENDED";
                }
                break;
            case "CLOSE":
                if(x.length==4){
                    gateway.close(x[1],x[2],x[3].equals("FULL")?null:Double.valueOf(x[3])).get(15,TimeUnit.SECONDS);
                    return "REQUEST_RETURNED_NOT_CLOSE";
                }
                break;
        }
        throw new IllegalArgumentException("REQUEST");
    }
    @Override public void close()throws Exception{
        server.close();clients.shutdownNow();Files.deleteIfExists(socket);
    }
}
