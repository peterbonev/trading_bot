import com.dukascopy.api.IAccount;
import com.dukascopy.api.IEngine;
import com.dukascopy.api.system.IClient;
import com.dukascopy.api.system.ISystemListener;
import java.io.Console;
import java.util.Arrays;
import java.util.concurrent.*;

/** SDK authentication only. Fixed demo host, no order interface. */
public final class DemoSession implements AutoCloseable {
    static final String DEMO = "https://platform.dukascopy.com/demo_3/jforex_3.jnlp";
    private final IClient client;
    private final String username, expectedId;
    private volatile boolean ready, lost;
    private DemoSession(IClient client, String username, String expectedId) {
        this.client=client; this.username=username; this.expectedId=expectedId;
    }
    public static DemoSession open(IClient client) throws Exception {
        Console console=System.console();
        String user=System.getenv("DUKASCOPY_DEMO_USERNAME");
        String env=System.getenv("DUKASCOPY_DEMO_PASSWORD");
        if(user==null && console!=null) user=console.readLine("JForex demo login: ");
        char[] pw=env!=null?env.toCharArray():console!=null?console.readPassword("Demo password: "):null;
        if(user==null || user.isBlank() || pw==null || pw.length==0) throw new IllegalStateException("demo credentials unavailable");
        return connect(client,user,pw,System.getenv("DUKASCOPY_DEMO_ACCOUNT_ID"),60);
    }
    static DemoSession connect(IClient client,String user,char[] pw,String expectedId,int timeoutSeconds) throws Exception {
        DemoSession session=new DemoSession(client,user,expectedId);
        ExecutorService worker=Executors.newSingleThreadExecutor(r->{Thread t=new Thread(r,"jforex-login");t.setDaemon(true);return t;});
        try {
            client.setSystemListener(new ISystemListener(){
                public void onStart(long id) {}
                public void onStop(long id) {}
                public void onConnect() {}
                public void onDisconnect() {if(session.ready)session.lost=true;}
            });
            String secret=new String(pw);
            Future<?> f=worker.submit(()->{
                client.connect(DEMO,user,secret);
                while(!client.isConnected()) Thread.sleep(100);
                return null;
            });
            f.get(timeoutSeconds,TimeUnit.SECONDS);
            session.ready=true;
            session.requireConnected();
            return session;
        } catch(Exception e) {
            session.close();
            throw new IllegalStateException("JForex demo authentication failed or timed out", e);
        } finally {Arrays.fill(pw,'\0');worker.shutdownNow();}
    }
    public void requireConnected() {
        if(!ready || lost || !client.isConnected()) throw new IllegalStateException("JForex session lost; restart acquisition from committed pages");
    }
    public void verify(IAccount account, IEngine.Type engineType) {
        requireConnected();
        if(engineType!=IEngine.Type.DEMO || account==null || !account.isConnected() || !username.equals(account.getUserName()) || account.getAccountId()==null || account.getAccountId().isBlank() || (expectedId!=null && !expectedId.equals(account.getAccountId())))
            throw new IllegalStateException("JForex account identity not confirmed");
    }
    public void close() {
        ready=false;
        try {client.disconnect();} catch(Exception ignored) {}
    }
}
