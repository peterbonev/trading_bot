import com.dukascopy.api.*;
import com.dukascopy.api.system.*;
import java.io.Console;
import java.time.Instant;
import java.util.Arrays;
import java.util.Map;

/** Dedicated demo-only process; no subscriptions, orders or application heartbeat. */
public final class JForexPersistent implements SessionDriver.Port {
    private final IClient client;
    private final String username;
    private final char[] password;
    private final SessionDriver driver;
    private static final String DEMO="https://platform.dukascopy.com/demo_3/jforex_3.jnlp";
    public JForexPersistent(IClient client,String username,char[] password,String expectedId,long deadlineMs) {
        this.client=client;this.username=username;this.password=password.clone();
        driver=new SessionDriver(new SessionCore(username,expectedId),this,deadlineMs);
        client.setSystemListener(new ISystemListener(){
            public void onStart(long id){}
            public void onStop(long id){}
            public void onConnect(){driver.connected();}
            public void onDisconnect(){driver.disconnected();}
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
        for(Map.Entry<Long,IStrategy> e:client.getStartedStrategies().entrySet()) {
            if(!(e.getValue() instanceof AccountOnly))throw new IllegalStateException("foreign strategy");
            client.stopStrategy(e.getKey());
        }
        if(!client.getStartedStrategies().isEmpty())throw new IllegalStateException("prior strategy not stopped");
        client.startStrategy(new AccountOnly(generation));
    }
    private final class AccountOnly implements IStrategy {
        private final long generation;
        private IContext context;
        AccountOnly(long generation){this.generation=generation;}
        public void onStart(IContext ctx){context=ctx;onAccount(ctx.getAccount());}
        public void onAccount(IAccount a){
            try {
                if(a==null || context==null){driver.strategyStopped(generation);return;}
                driver.account(generation,new SessionCore.Account(a.isConnected(),
                    context.getEngine().getType()==IEngine.Type.DEMO,a.getUserName(),a.getAccountId(),
                    a.getAccountCurrency().getCurrencyCode(),a.getBalance(),a.getBaseEquity(),a.getEquity(),
                    a.getUsedMargin(),a.getUseOfLeverage()),Instant.now());
            }catch(RuntimeException e){driver.strategyStopped(generation);}
        }
        public void onStop(){driver.strategyStopped(generation);}
        public void onTick(Instrument i,ITick t){}
        public void onBar(Instrument i,Period p,IBar a,IBar b){}
        public void onMessage(IMessage m){}
    }
    public void clearCredentials(){Arrays.fill(password,'\0');}
    public static void main(String[] args) throws Exception {
        Console c=System.console();
        if(c==null || args.length!=0)throw new IllegalStateException("private interactive terminal required");
        String user=c.readLine("JForex demo login: ");char[] pw=c.readPassword("Demo password: ");
        if(user==null || user.isBlank() || pw==null || pw.length==0)throw new IllegalStateException("credentials unavailable");
        JForexPersistent app;
        try{app=new JForexPersistent(ClientFactory.getDefaultInstance(),user,pw,System.getenv("DUKASCOPY_DEMO_ACCOUNT_ID"),60_000);}
        finally{Arrays.fill(pw,'\0');}
        Runtime.getRuntime().addShutdownHook(new Thread(()->{
            app.driver.close();
            try{app.driver.awaitShutdown(3000);}catch(InterruptedException e){Thread.currentThread().interrupt();}
            app.clearCredentials();
        }));
        app.driver.start();
        SessionCore.Status last=null;
        for(;;){
            last=app.driver.awaitChange(last);
            System.out.println("ACCOUNT_STATUS "+last); // no username or account ID in Status
            if(last.phase()==SessionCore.Phase.HOLD || last.phase()==SessionCore.Phase.CLOSED)break;
        }
        app.driver.close();app.driver.awaitShutdown(3000);app.clearCredentials();
        // Explicit exit isolates an unresolved asynchronous SDK attempt from any later process.
        System.exit(2);
    }
}
