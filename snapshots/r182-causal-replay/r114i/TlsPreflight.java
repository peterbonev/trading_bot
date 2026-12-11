import javax.net.ssl.*;
import java.net.*;
import java.util.List;

/** Certificate- and hostname-verified TLS only. No auth request or credentials. */
public final class TlsPreflight {
    public static void main(String[] args) {
        boolean ok=true;
        for(String host:List.of("platform.dukascopy.com","login.dukascopy.com","login.online-trading-solutions.com")){
            try(SSLSocket s=(SSLSocket)SSLSocketFactory.getDefault().createSocket()){
                SSLParameters p=s.getSSLParameters();
                p.setEndpointIdentificationAlgorithm("HTTPS");
                p.setServerNames(List.of(new SNIHostName(host)));
                s.setSSLParameters(p);
                s.connect(new InetSocketAddress(host,443),5000);
                s.setSoTimeout(5000);
                s.startHandshake();
                System.out.println(host+" TLS_PASS "+s.getSession().getProtocol()+" "+s.getInetAddress().getClass().getSimpleName());
            }catch(Exception e){
                ok=false;
                System.out.println(host+" TLS_FAIL "+e.getClass().getSimpleName());
            }
        }
        System.exit(ok?0:2);
    }
}
