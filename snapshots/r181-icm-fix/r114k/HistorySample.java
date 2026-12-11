import com.dukascopy.api.*;
import com.dukascopy.api.system.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

/** Bounded, read-only SDK sample; requires pinned demo identity and fresh account event. */
public final class HistorySample {
    static String field(DataInputStream in)throws Exception{
        int n=in.readInt();
        if(n<1||n>4096)throw new IllegalArgumentException();
        byte[] b=in.readNBytes(n);
        try{if(b.length!=n)throw new EOFException();return new String(b,StandardCharsets.UTF_8);}
        finally{Arrays.fill(b,(byte)0);}
    }
    static void verify(JForexPersistent app,IContext ctx,String user,String id,long generation){
        var s=app.driver().snapshot();
        IAccount a=ctx.getAccount();
        if(s.phase()!=SessionCore.Phase.READY||s.stale()||s.token()!=generation||!app.connected()
          ||a==null||!a.isConnected()||ctx.getEngine().getType()!=IEngine.Type.DEMO
          ||!user.equals(a.getUserName())||!id.equals(a.getAccountId()))
            throw new IllegalStateException("SESSION_CHANGED");
    }
    public static void main(String[] args)throws Exception{
        if(args.length<1||args.length>2||(args.length==2&&!JForexProbe.SYMBOLS.contains(args[1])))throw new IllegalArgumentException();
        Path out=Files.createDirectory(Path.of(args[0]));
        String user,id;char[] pw;
        try(var in=new DataInputStream(System.in)){user=field(in);pw=field(in).toCharArray();id=field(in);}
        if(user.isBlank()||id.isBlank()||pw.length==0)throw new IllegalArgumentException();
        IClient client=ClientFactory.getDefaultInstance();
        JForexPersistent app;
        try{app=new JForexPersistent(client,user,pw,id,60000);}
        finally{Arrays.fill(pw,'\0');}
        boolean success=false,shutdown=false;
        String reason="AUTH_PENDING";
        try{
            app.driver().start();
            SessionCore.Status s=null;
            for(;;){
                s=app.driver().awaitChange(s);
                if(s.phase()==SessionCore.Phase.READY&&!s.stale())break;
                if(s.phase()==SessionCore.Phase.HOLD||s.phase()==SessionCore.Phase.CLOSED)
                    throw new IllegalStateException(s.reason());
            }
            final long generation=s.token();
            reason="HISTORY_PENDING";
            JForexPersistent.publishFile(out.resolve("auth.status"),"AUTHENTICATED_DEMO_PASS\n");
            Map<String,Instrument> instruments=JForexProbe.select(client.getAvailableInstruments());
            if(args.length==2)instruments.keySet().removeIf(k->!k.equals(args[1]));
            client.setSubscribedInstruments(new HashSet<>(instruments.values()));
            CompletableFuture<String> done=new CompletableFuture<>();
            client.startStrategy(new IStrategy(){
                public void onStart(IContext ctx){
                    try{
                        StringBuilder evidence=new StringBuilder();
                        for(var entry:instruments.entrySet()){
                            verify(app,ctx,user,id,generation);
                            var i=entry.getValue();
                            JForexPersistent.publishFile(out.resolve("current.status"),entry.getKey()+" REQUEST_STARTED\n");
                            var ticks=ctx.getHistory().getTicks(i,JForexProbe.START,JForexProbe.END-1);
                            verify(app,ctx,user,id,generation);
                            if(ticks==null||ticks.isEmpty())throw new IOException("EMPTY_SAMPLE");
                            JForexPersistent.publishFile(out.resolve("current.status"),entry.getKey()+" SDK_RETURNED "+ticks.size()+"\n");
                            Path dir=out.resolve(entry.getKey()).resolve("demo_sample_v1");
                            Files.createDirectories(dir);
                            DukascopyHistory.export(dir.resolve(JForexProbe.START+"-"+JForexProbe.END+".csv"),entry.getKey(),"demo_sample_v1",JForexProbe.START,JForexProbe.END,ticks);
                            JForexPersistent.publishFile(out.resolve("current.status"),entry.getKey()+" EXPORT_PASS\n");
                            evidence.append(entry.getKey()).append(" ticks=").append(ticks.size()).append("\n");
                        }
                        done.complete(evidence.toString());
                    }catch(Exception e){done.completeExceptionally(e);}
                }
                public void onTick(Instrument i,ITick t){}
                public void onBar(Instrument i,Period p,IBar a,IBar b){}
                public void onMessage(IMessage m){}
                public void onAccount(IAccount a){}
                public void onStop(){done.completeExceptionally(new IllegalStateException("STRATEGY_STOPPED"));}
            });
            String evidence=done.get(120,TimeUnit.SECONDS);
            var end=app.driver().snapshot();
            if(end.token()!=generation||end.stale()||end.phase()!=SessionCore.Phase.READY)throw new IllegalStateException();
            JForexPersistent.publishFile(out.resolve("counts.status"),evidence);
            success=true;reason="SAMPLES_RETURNED";
        }catch(Exception e){
            Throwable cause=e;
            while(cause.getCause()!=null&&cause.getCause()!=cause)cause=cause.getCause();
            String msg=cause.getMessage();
            String known=Set.of("EMPTY_SAMPLE","invalid quote","reduce page span","SESSION_CHANGED","STRATEGY_STOPPED").contains(msg==null?"":msg)?msg:"UNCLASSIFIED";
            reason=reason+"_"+cause.getClass().getSimpleName()+"_"+known.replace(' ','_');
        }finally{
            app.driver().close();
            shutdown=app.driver().awaitShutdown(5000)&&app.driver().disconnectConfirmed();
            app.clearCredentials();
        }
        boolean ok=success&&shutdown;
        JForexPersistent.publishFile(out.resolve("result.status"),(ok?(args.length==2?"ONE_METAL_SAMPLE_PASS":"BOTH_METALS_SAMPLE_PASS"):"HISTORY_HOLD")+" "+reason+" shutdown="+shutdown+"\n");
        Runtime.getRuntime().halt(ok?0:2);
    }
}
