import com.dukascopy.api.*;
import com.dukascopy.api.system.ClientFactory;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

public final class GatewayProbe {
    static String field(DataInputStream in)throws Exception{
        int n=in.readInt();if(n<1||n>4096)throw new IllegalArgumentException();
        byte[] raw=in.readNBytes(n);
        try{if(raw.length!=n)throw new EOFException();return new String(raw,StandardCharsets.UTF_8);}
        finally{Arrays.fill(raw,(byte)0);}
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
            // Wait a bounded interval for SDK market callbacks, not a balance polling loop.
            Thread.sleep(8000);
            if(gateway.snapshot().stale())throw new IllegalStateException();
            success=true;reason="INVENTORY_VERIFIED";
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
