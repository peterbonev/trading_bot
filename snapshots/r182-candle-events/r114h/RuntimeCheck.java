import com.dukascopy.api.system.ClientFactory;
import com.dukascopy.api.system.IClient;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;

/** Native SDK construction and private publication only; no login or order calls. */
public final class RuntimeCheck {
    public static void main(String[] args) throws Exception {
        IClient client=ClientFactory.getDefaultInstance();
        if(client==null || client.isConnected() || !client.getStartedStrategies().isEmpty())
            throw new IllegalStateException("unexpected initial state");
        Path status=Path.of("fixture.status");
        JForexPersistent.publishFile(status,"first");
        JForexPersistent.publishFile(status,"second");
        if(!Files.readString(status).equals("second") ||
           !Files.getPosixFilePermissions(status).equals(PosixFilePermissions.fromString("rw-------")))
            throw new IllegalStateException("private status publication failed");
        Files.delete(status);
        System.out.println("NATIVE_SDK_CLIENT_INIT_PASS "+client.getClass().getName());
        System.out.println("ATOMIC_PRIVATE_STATUS_PASS");
        System.out.println("AUTH_NOT_ATTEMPTED");
        System.exit(0);
    }
}
