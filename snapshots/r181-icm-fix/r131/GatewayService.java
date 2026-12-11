import com.dukascopy.api.*;
import com.dukascopy.api.system.ClientFactory;
import java.io.*;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Persistent demo gateway. Default read-only; no autonomous trading strategy. */
public final class GatewayService {
    static NativeGateway.Permit policy(Path p)throws Exception{
        if(!Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS)||!Files.getPosixFilePermissions(p).equals(PosixFilePermissions.fromString("rw-------")))
            throw new IllegalArgumentException("PRIVATE_DEMO_POLICY_REQUIRED");
        Properties v=new Properties();
        try(var in=Files.newInputStream(p)){v.load(in);}
        if(!"DEMO_ONLY_EXPLICIT".equals(v.getProperty("mode")))throw new IllegalArgumentException("DEMO_ONLY");
        Set<String> allowed=Set.of("mode","maxActive","maxSlippagePips","quoteAgeMs","maxStopRiskUsd","maxAggregateRiskUsd","EURUSD","XAUUSD","XAGUSD");
        if(!allowed.containsAll(v.stringPropertyNames()))throw new IllegalArgumentException("POLICY_KEY");
        Map<Instrument,Double> caps=new HashMap<>();
        for(Instrument i:List.of(Instrument.EURUSD,Instrument.XAUUSD,Instrument.XAGUSD))
            if(v.containsKey(i.name()))caps.put(i,Double.parseDouble(v.getProperty(i.name())));
        return new NativeGateway.Permit(caps,Integer.parseInt(v.getProperty("maxActive")),
            Double.parseDouble(v.getProperty("maxSlippagePips")),Long.parseLong(v.getProperty("quoteAgeMs")),Double.parseDouble(v.getProperty("maxStopRiskUsd")),Double.parseDouble(v.getProperty("maxAggregateRiskUsd")));
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=1&&args.length!=3)throw new IllegalArgumentException("root [--demo-policy file]");
        NativeGateway.Permit permit=null;
        if(args.length==3){
            if(!args[1].equals("--demo-policy"))throw new IllegalArgumentException("DEMO_POLICY");
            permit=policy(Path.of(args[2]));
        }
        String user,id;char[] pw;
        try(var in=new DataInputStream(System.in)){user=GatewayProbe.field(in);pw=GatewayProbe.field(in).toCharArray();id=GatewayProbe.field(in);}
        Path root=Path.of(args[0]).toAbsolutePath();
        NativeGateway g=new NativeGateway(root,user,id,Set.of(Instrument.EURUSD,Instrument.XAUUSD,Instrument.XAGUSD),permit);
        JForexPersistent app;
        try{app=new JForexPersistent(ClientFactory.getDefaultInstance(),user,pw,id,60000,g);}
        finally{Arrays.fill(pw,'\0');}
        g.bind(app.driver()::snapshot);
        LocalGateway endpoint=new LocalGateway(root.resolve("gateway.sock"),g,app.driver()::snapshot);
        AtomicBoolean stopping=new AtomicBoolean();
        Thread socketThread=new Thread(()->{
            try{endpoint.serve();}catch(Exception e){if(!stopping.get())app.driver().close();}
        },"private-sdk-command");
        socketThread.setDaemon(true);
        Runnable cleanup=()->{
            if(!stopping.compareAndSet(false,true))return;
            try{endpoint.close();}catch(Exception ignored){}
            g.disconnected();app.driver().close();
            try{app.driver().awaitShutdown(5000);}catch(InterruptedException e){Thread.currentThread().interrupt();}
            app.clearCredentials();
        };
        Runtime.getRuntime().addShutdownHook(new Thread(cleanup));
        int code=2;
        try{
            socketThread.start();app.driver().start();
            SessionCore.Status previous=null;long reconciled=-1;
            for(;;){
                var s=app.driver().awaitChange(previous);previous=s;
                if(s.phase()==SessionCore.Phase.HOLD||s.phase()==SessionCore.Phase.CLOSED){code=RecoveryPolicy.exitCode(s.reason());break;}
                if(s.phase()==SessionCore.Phase.READY&&!s.stale()&&s.token()!=reconciled){
                    g.refresh().get(15,TimeUnit.SECONDS);
                    if(g.snapshot().stale())throw new IllegalStateException("INVENTORY_STALE");
                    reconciled=s.token();
                }
            }
        }finally{cleanup.run();}
        Runtime.getRuntime().halt(code);
    }
}
