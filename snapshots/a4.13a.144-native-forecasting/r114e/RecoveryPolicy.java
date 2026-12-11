import java.net.ConnectException;
import java.net.NoRouteToHostException;
import java.net.UnknownHostException;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.Set;

/** Only explicit transport failures can authorize a clean-process retry. */
public final class RecoveryPolicy {
    private RecoveryPolicy() {}
    public static String exceptionReason(Throwable e) {
        boolean network=false;
        Set<Throwable> seen=Collections.newSetFromMap(new IdentityHashMap<>());
        for(Throwable x=e;x!=null && seen.add(x);x=x.getCause()) {
            String n=x.getClass().getName();
            if(n.equals("com.dukascopy.api.system.JFAuthenticationException"))return "AUTH_REJECTED";
            if(n.equals("com.dukascopy.api.system.JFVersionException"))return "SDK_VERSION_REJECTED";
            if(x instanceof javax.net.ssl.SSLException || x instanceof SecurityException)return "SECURITY_FAILURE";
            if(x instanceof UnknownHostException || x instanceof ConnectException || x instanceof NoRouteToHostException)network=true;
        }
        return network?"NETWORK_UNREACHABLE":"UNCLASSIFIED_SDK_FAILURE";
    }
    public static String timeoutReason(String phase) {
        return switch(phase){case "FAST" -> "FAST_TIMEOUT";case "AUTH" -> "AUTH_TIMEOUT";default -> "VERIFY_TIMEOUT";};
    }
    public static int exitCode(String reason) {
        return switch(reason){case "FAST_TIMEOUT", "NETWORK_UNREACHABLE", "TRANSPORT_LOST_AFTER_STOP" -> 75;case "SHUTDOWN" -> 0;default -> 2;};
    }
}
