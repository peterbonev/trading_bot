import java.net.*;
import javax.net.ssl.SSLException;

public final class RecoveryPolicyTest {
    static int checks;
    static void eq(Object a,Object b){if(!a.equals(b))throw new AssertionError(a+" != "+b);checks++;}
    public static void main(String[] args){
        eq(RecoveryPolicy.exceptionReason(new UnknownHostException()),"NETWORK_UNREACHABLE");
        eq(RecoveryPolicy.exceptionReason(new RuntimeException(new ConnectException())),"NETWORK_UNREACHABLE");
        eq(RecoveryPolicy.exceptionReason(new NoRouteToHostException()),"NETWORK_UNREACHABLE");
        eq(RecoveryPolicy.exceptionReason(new SocketTimeoutException()),"UNCLASSIFIED_SDK_FAILURE");
        eq(RecoveryPolicy.exceptionReason(new SSLException("fixture",new ConnectException())),"SECURITY_FAILURE");
        eq(RecoveryPolicy.exceptionReason(new SecurityException(new ConnectException())),"SECURITY_FAILURE");
        eq(RecoveryPolicy.exceptionReason(new IllegalStateException()),"UNCLASSIFIED_SDK_FAILURE");
        eq(RecoveryPolicy.timeoutReason("FAST"),"FAST_TIMEOUT");
        eq(RecoveryPolicy.timeoutReason("AUTH"),"AUTH_TIMEOUT");
        eq(RecoveryPolicy.timeoutReason("VERIFY"),"VERIFY_TIMEOUT");
        eq(RecoveryPolicy.exitCode("FAST_TIMEOUT"),75);
        eq(RecoveryPolicy.exitCode("NETWORK_UNREACHABLE"),75);
        eq(RecoveryPolicy.exitCode("TRANSPORT_LOST_AFTER_STOP"),75);
        eq(RecoveryPolicy.exitCode("AUTH_REJECTED"),2);
        eq(RecoveryPolicy.exitCode("AUTH_TIMEOUT"),2);
        eq(RecoveryPolicy.exitCode("ACCOUNT_VERIFICATION_FAILED"),2);
        eq(RecoveryPolicy.exitCode("SHUTDOWN"),0);
        System.out.println("RecoveryPolicy checks PASS: "+checks);
    }
}
