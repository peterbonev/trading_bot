import com.dukascopy.api.IAccount;
import com.dukascopy.api.IEngine;
import com.dukascopy.api.system.*;
import java.lang.reflect.Proxy;
import java.util.Arrays;

/** Run against official SDK interfaces or local minimal signature stubs. No network. */
public final class TestDemoSession {
    static final class Fake {
        boolean connected, fail; String endpoint; ISystemListener listener;
        IClient client=(IClient)Proxy.newProxyInstance(IClient.class.getClassLoader(),new Class<?>[]{IClient.class},(p,m,a)->{
            switch(m.getName()) {
                case "setSystemListener":listener=(ISystemListener)a[0];return null;
                case "connect":endpoint=(String)a[0];if(fail)throw new IllegalStateException("secret");connected=true;return null;
                case "isConnected":return connected;
                case "disconnect":connected=false;return null;
                default:throw new UnsupportedOperationException(m.getName());
            }
        });
    }
    static IAccount account(String user,String id,boolean connected) {
        return (IAccount)Proxy.newProxyInstance(IAccount.class.getClassLoader(),new Class<?>[]{IAccount.class},(p,m,a)->{
            switch(m.getName()) {case "getUserName":return user;case "getAccountId":return id;case "isConnected":return connected;default:throw new UnsupportedOperationException();}
        });
    }
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    static void reject(Runnable r){try{r.run();throw new AssertionError("accepted invalid state");}catch(IllegalStateException expected){}}
    public static void main(String[] args)throws Exception {
        Fake f=new Fake();char[] pw={'x'};
        try(DemoSession s=DemoSession.connect(f.client,"demo",pw,"1",2)){
            check(f.endpoint.equals(DemoSession.DEMO));check(Arrays.equals(pw,new char[]{'\0'}));s.verify(account("demo","1",true),IEngine.Type.DEMO);
            reject(()->s.verify(account("other","1",true),IEngine.Type.DEMO));reject(()->s.verify(account("demo","2",true),IEngine.Type.DEMO));reject(()->s.verify(account("demo","1",false),IEngine.Type.DEMO));
            reject(()->s.verify(account("demo","1",true),IEngine.Type.LIVE));reject(()->s.verify(account("demo","1",true),IEngine.Type.TEST));
            f.listener.onDisconnect();reject(s::requireConnected);
        }
        check(!f.connected);Fake bad=new Fake();bad.fail=true;char[] secret={'z'};
        try{DemoSession.connect(bad.client,"demo",secret,null,2);throw new AssertionError();}catch(IllegalStateException e){check(!e.getMessage().contains("secret"));check(secret[0]=='\0');}
        System.out.println("JFOREX_MOCK_SESSION_PASS");
    }
}
