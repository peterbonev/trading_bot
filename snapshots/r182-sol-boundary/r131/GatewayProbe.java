import com.dukascopy.api.*;
import com.dukascopy.api.system.ClientFactory;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.net.*;
import java.nio.channels.*;
import java.nio.ByteBuffer;

public final class GatewayProbe {
    static String field(DataInputStream in)throws Exception{
        int n=in.readInt();if(n<1||n>4096)throw new IllegalArgumentException();
        byte[] raw=in.readNBytes(n);
        try{if(raw.length!=n)throw new EOFException();return new String(raw,StandardCharsets.UTF_8);}
        finally{Arrays.fill(raw,(byte)0);}
    }
    static String request(Path socket,String request)throws Exception{
        try(SocketChannel c=SocketChannel.open(StandardProtocolFamily.UNIX)){
            c.connect(UnixDomainSocketAddress.of(socket));
            var b=StandardCharsets.UTF_8.encode(request+"\n");while(b.hasRemaining())c.write(b);
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            ByteBuffer data=ByteBuffer.allocate(4096);
            while(c.read(data)>=0){data.flip();byte[] part=new byte[data.remaining()];data.get(part);out.write(part);data.clear();if(out.size()>1_000_000)throw new IOException();}
            return out.toString(StandardCharsets.UTF_8);
        }
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=1)throw new IllegalArgumentException();
        String u,id;char[] pw;
        try(var in=new DataInputStream(System.in)){u=field(in);pw=field(in).toCharArray();id=field(in);}
        Path root=Files.createDirectory(Path.of(args[0]));
        NativeGateway gateway=new NativeGateway(root,u,id,Set.of(Instrument.XAUUSD,Instrument.XAGUSD,Instrument.EURUSD),null);
        JForexPersistent app;
        try{app=new JForexPersistent(ClientFactory.getDefaultInstance(),u,pw,id,60000,gateway);}
        finally{Arrays.fill(pw,'\0');}
        gateway.bind(app.driver()::snapshot);
        boolean success=false,down=false;
        String reason="AUTH_PENDING";
        try{
            app.driver().start();
            SessionCore.Status s=null;
            for(;;){
                s=app.driver().awaitChange(s);
                if(s.phase()==SessionCore.Phase.READY&&!s.stale())break;
                if(s.phase()==SessionCore.Phase.HOLD||s.phase()==SessionCore.Phase.CLOSED){reason=s.reason();throw new IllegalStateException();}
            }
            reason="RECONCILE_PENDING";
            gateway.refresh().get(15,TimeUnit.SECONDS);
            var positions=gateway.snapshot();
            if(positions.stale()||!gateway.executionBlocked())throw new IllegalStateException();
            long filled=positions.orders().stream().filter(o->o.state().equals("FILLED")).count();
            JForexPersistent.publishFile(root.resolve("probe.status"),"AUTHENTICATED_DEMO_PASS\nINVENTORY_PASS active="+positions.orders().size()+" filled="+filled+"\nEXECUTION_DISABLED\n");
            // Real private socket with the same service implementation used by Python.
            reason="SOCKET_PENDING";
            try(var local=new LocalGateway(root.resolve("gateway.sock"),gateway,app.driver()::snapshot)){
                Thread listener=new Thread(()->{try{local.serve();}catch(Exception ignored){}});listener.setDaemon(true);listener.start();
                String account=request(root.resolve("gateway.sock"),"ACCOUNT");
                String orderList=request(root.resolve("gateway.sock"),"POSITIONS");
                if(!account.startsWith("OK\tREADY\t")||!orderList.startsWith("OK\t")||!request(root.resolve("gateway.sock"),"COMMAND\tfixture").equals("OK\tUNKNOWN_COMMAND\n"))throw new IllegalStateException();
                JForexPersistent.publishFile(root.resolve("socket.status"),"PRIVATE_SOCKET_READONLY_PASS\n");
                reason="CACHED_QUOTE_PENDING";
                int quoteCount=0;
                for(String symbol:List.of("EUR/USD","XAU/USD","XAG/USD")){
                    String q=request(root.resolve("gateway.sock"),"QUOTE\t"+symbol);
                    if(q.startsWith("OK\tSDK_CACHED_NOT_EXECUTION\t"))quoteCount++;
                }
                JForexPersistent.publishFile(root.resolve("quote.status"),"CACHED_QUOTE_SYMBOLS "+quoteCount+"\n");
                reason="ORDER_HISTORY_PENDING";
                long end=System.currentTimeMillis(),start=end-86400000L;
                String h=request(root.resolve("gateway.sock"),"ORDER_HISTORY\tEUR/USD\t"+start+"\t"+end);
                if(!h.startsWith("OK\t"))throw new IllegalStateException();
                String count=h.split("\n",2)[0].split("\t")[1];
                JForexPersistent.publishFile(root.resolve("order-history.status"),"ORDER_HISTORY_READONLY_PASS rows="+Integer.parseInt(count)+"\n");
                if(!request(root.resolve("gateway.sock"),"UNRESOLVED").equals("OK\t\n"))throw new IllegalStateException();
                Thread.sleep(10000); // one-shot observation, no monitoring loop
                if(quoteCount!=3)throw new IllegalStateException();
            }
            if(gateway.snapshot().stale())throw new IllegalStateException();
            success=true;reason="INVENTORY_SOCKET_RECONCILIATION_VERIFIED";
        }catch(Exception e){reason=reason+"_"+e.getClass().getSimpleName();}
        finally{
            app.driver().close();down=app.driver().awaitShutdown(5000)&&app.driver().disconnectConfirmed();
            gateway.disconnected();app.clearCredentials();
        }
        boolean ok=success&&down;
        JForexPersistent.publishFile(root.resolve("result.status"),(ok?"GATEWAY_READONLY_PASS":"GATEWAY_HOLD")+" "+reason+" shutdown="+down+"\n");
        Runtime.getRuntime().halt(ok?0:2);
    }
}
