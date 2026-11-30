import com.dukascopy.api.*;
import com.dukascopy.api.system.*;
import java.io.Console;
import java.io.DataInputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.Instant;
import java.util.Arrays;
import java.util.Map;

/** Dedicated demo-only process; no subscriptions, orders or application heartbeat. */
public final class JForexPersistent implements SessionDriver.Port {
    private final IClient client;
    private final String username;
    private final char[] password;
    private final SessionDriver driver;
    public interface Observer {
        default java.util.Set<Instrument> initialSubscriptions(){return java.util.Set.of();}
        default void start(long g,IContext c) throws Exception {}
        default void account(long g,IAccount a) throws Exception {}
        default void tick(long g,Instrument i,ITick t) throws Exception {}
        default void bar(long g,Instrument i,Period p,IBar ask,IBar bid) throws Exception {}
        default void message(long g,IMessage m) throws Exception {}
        default void stop(long g) {}
        default void disconnected() {}
    }
    private final Observer observer;
    private static final String DEMO="https://platform.dukascopy.com/demo_3/jforex_3.jnlp";
    public JForexPersistent(IClient client,String username,char[] password,String expectedId,long deadlineMs) {
        this(client,username,password,expectedId,deadlineMs,new Observer(){});
    }
    public JForexPersistent(IClient client,String username,char[] password,String expectedId,long deadlineMs,Observer observer) {
        this.observer=java.util.Objects.requireNonNull(observer);
        this.client=client;this.username=username;this.password=password.clone();
        driver=new SessionDriver(new SessionCore(username,expectedId),this,deadlineMs);
        client.setSystemListener(new ISystemListener(){
            public void onStart(long id){}
            public void onStop(long id){}
            public void onConnect(){driver.connected();}
            public void onDisconnect(){driver.disconnected();observer.disconnected();}
        });
    }
    public SessionDriver driver(){return driver;}
    public boolean connected(){return client.isConnected();}
    public boolean fastAllowed(){return client.isReconnectAllowed();}
    public void authenticate() throws Exception {client.connect(DEMO,username,new String(password));}
    public void reconnect(){client.reconnect();}
    public void disconnect(){client.disconnect();}
    public void replaceAccountStrategy(long generation) {
        // Exclusive process; refuse foreign strategies rather than stopping them.
        Map<Long,IStrategy> prior=Map.copyOf(client.getStartedStrategies());
        for(IStrategy strategy:prior.values())
            if(!(strategy instanceof AccountOnly))throw new IllegalStateException("foreign strategy");
        for(long id:prior.keySet())client.stopStrategy(id);
        if(!client.getStartedStrategies().isEmpty())throw new IllegalStateException("prior strategy not stopped");
        var initial=observer.initialSubscriptions();
        if(!initial.isEmpty()){
            var all=new java.util.HashSet<>(client.getSubscribedInstruments());
            all.addAll(initial);client.setSubscribedInstruments(all);
        }
        client.startStrategy(new AccountOnly(generation));
    }
    private final class AccountOnly implements IStrategy {
        private final long generation;
        private volatile IContext context;
        AccountOnly(long generation){this.generation=generation;}
        public void onStart(IContext ctx){context=ctx;try{observer.start(generation,ctx);}catch(Exception e){driver.strategyStopped(generation);}}
        public void onAccount(IAccount a){
            try {
                if(a==null || context==null || !a.isConnected()){driver.strategyStopped(generation);return;}
                driver.account(generation,new SessionCore.Account(a.isConnected(),
                    context.getEngine().getType()==IEngine.Type.DEMO,a.getUserName(),a.getAccountId(),
                    a.getAccountCurrency().getCurrencyCode(),a.getBalance(),a.getBaseEquity(),a.getEquity(),
                    a.getUsedMargin(),a.getUseOfLeverage()),Instant.now());
                observer.account(generation,a);
            }catch(Exception e){driver.strategyStopped(generation);}
        }
        public void onStop(){driver.strategyStopped(generation);observer.stop(generation);}
        public void onTick(Instrument i,ITick t){try{observer.tick(generation,i,t);}catch(Exception e){driver.strategyStopped(generation);}}
        public void onBar(Instrument i,Period p,IBar a,IBar b){try{observer.bar(generation,i,p,a,b);}catch(Exception e){driver.strategyStopped(generation);}}
        public void onMessage(IMessage m){try{observer.message(generation,m);}catch(Exception e){driver.strategyStopped(generation);}}
    }
    public void clearCredentials(){Arrays.fill(password,'\0');}
    private static String readField(DataInputStream in) throws Exception {
        int n=in.readInt();
        if(n<1 || n>4096)throw new IllegalArgumentException("invalid credential length");
        byte[] raw=in.readNBytes(n);
        try {
            if(raw.length!=n)throw new IllegalArgumentException("incomplete credential");
            String value=new String(raw,StandardCharsets.UTF_8);
            if(value.indexOf(0)>=0)throw new IllegalArgumentException("invalid credential");
            return value;
        } finally {Arrays.fill(raw,(byte)0);}
    }
    static void publishFile(Path path,String content) throws Exception {
        Path tmp=Files.createTempFile(path.toAbsolutePath().getParent(),".status-",".tmp",
            PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
        try {
            Files.writeString(tmp,content,StandardCharsets.UTF_8);
            Files.move(tmp,path.toAbsolutePath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
        } finally {Files.deleteIfExists(tmp);}
    }
    public static void main(String[] args) throws Exception {
        boolean qualify=args.length==1 && args[0].equals("--qualify-auth");
        boolean privateStatus=qualify || (args.length==1 && args[0].equals("--private-stdin-status-file"));
        boolean supervised=privateStatus || (args.length==1 && args[0].equals("--private-stdin"));
        String user, expectedId; char[] pw;
        if(supervised){
            try(DataInputStream in=new DataInputStream(System.in)){
                user=readField(in);pw=readField(in).toCharArray();expectedId=readField(in);
            }
            if(expectedId.isBlank())throw new IllegalArgumentException("account ID required");
        }else{
            Console c=System.console();
            if(c==null || args.length!=0)throw new IllegalStateException("private interactive terminal required");
            user=c.readLine("JForex demo login: ");pw=c.readPassword("Demo password: ");
            expectedId=System.getenv("DUKASCOPY_DEMO_ACCOUNT_ID");
        }
        if(user==null || user.isBlank() || pw==null || pw.length==0)throw new IllegalStateException("credentials unavailable");
        JForexPersistent app;
        try{app=new JForexPersistent(ClientFactory.getDefaultInstance(),user,pw,expectedId,60_000);}
        finally{Arrays.fill(pw,'\0');}
        Runtime.getRuntime().addShutdownHook(new Thread(()->{
            app.driver.close();
            try{app.driver.awaitShutdown(3000);}catch(InterruptedException e){Thread.currentThread().interrupt();}
            app.clearCredentials();
        }));
        int code=2;
        boolean verified=false, shutdown=false;
        try {
            app.driver.start();
            SessionCore.Status last=null;
            for(;;){
                last=app.driver.awaitChange(last);
                if(privateStatus){
                    publishFile(Path.of("account.status"),last.toString()+"\n");
                    publishFile(Path.of("session.status"),"phase="+last.phase()+" stale="+last.stale()+" reason="+last.reason()+"\n");
                }else System.out.println("ACCOUNT_STATUS "+last);
                if(qualify && last.phase()==SessionCore.Phase.READY && !last.stale() && last.values()!=null){
                    verified=true;
                    break;
                }
                if(last.phase()==SessionCore.Phase.HOLD || last.phase()==SessionCore.Phase.CLOSED)break;
            }
            code=verified?0:RecoveryPolicy.exitCode(last.reason());
        } catch(Exception failure){
            if(privateStatus){
                try{publishFile(Path.of("session.status"),"phase=HOLD stale=true reason=STATUS_OR_DRIVER_FAILURE\n");}
                catch(Exception ignored){}
            }
        } finally {
            app.driver.close();
            try{shutdown=app.driver.awaitShutdown(3000) && app.driver.disconnectConfirmed();}
            catch(InterruptedException e){Thread.currentThread().interrupt();}
            app.clearCredentials();
        }
        if(qualify){
            code=verified && shutdown?0:2;
            try{publishFile(Path.of("qualification.status"),code==0?"AUTHENTICATED_DEMO_PASS\n":"AUTH_QUALIFICATION_HOLD\n");}
            catch(Exception e){code=2;}
        }
        System.out.flush();
        // Dedicated account-only JVM. Bound cleanup already attempted; no unknown SDK shutdown hook may stall recovery.
        if(supervised)Runtime.getRuntime().halt(code);
        System.exit(code);
    }
}
