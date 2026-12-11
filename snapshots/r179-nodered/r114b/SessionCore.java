import java.time.Instant;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicReference;

/** SDK-independent event reducer. Commands are executed by a serialized broker adapter. */
public final class SessionCore {
    enum Phase { NEW, AUTH, FAST, VERIFY, READY, BACKOFF, HOLD, CLOSED }
    enum Op { NONE, AUTH, FAST, VERIFY, RETRY_AFTER, DISCONNECT }
    record Action(Op op, long token, long delayMs) {}
    record Account(boolean connected, boolean demo, String user, String id, String currency,
                   double balance, double baseEquity, double equity, double margin, double leverageUse) {}
    record Values(String currency, double balance, double baseEquity, double equity,
                  double margin, double leverageUse, Instant receivedAt) {}
    record Status(Phase phase, long token, Values values, boolean stale, String reason) {}
    private final String user, expectedId;
    private String boundId;
    private int failures;
    private long token;
    private final AtomicReference<Status> status = new AtomicReference<>(
        new Status(Phase.NEW, 0, null, true, "NOT_STARTED"));
    public SessionCore(String user, String expectedId) {
        if (user == null || user.isBlank() || (expectedId != null && expectedId.isBlank()))
            throw new IllegalArgumentException("invalid identity configuration");
        this.user = user; this.expectedId = expectedId;
    }
    public Status snapshot() { return status.get(); }
    private Action none() { return new Action(Op.NONE, token, 0); }
    private Action move(Phase phase, Op op, long delay, String reason) {
        token++;
        status.set(new Status(phase, token, status.get().values(), true, reason));
        return new Action(op, token, delay);
    }
    private Phase phase() { return status.get().phase(); }
    public synchronized Action start() {
        return phase() == Phase.NEW ? move(Phase.AUTH, Op.AUTH, 0, "INITIAL_LOGIN") : none();
    }
    /** The driver maps the SDK callback to the active attempt only after transport checks. */
    public synchronized Action connected(long attempt) {
        if (attempt != token || (phase() != Phase.AUTH && phase() != Phase.FAST)) return none();
        return move(Phase.VERIFY, Op.VERIFY, 0, "AWAIT_ACCOUNT");
    }
    /** Initial disconnect stales data immediately. Duplicate notifications cannot start a second request. */
    public synchronized Action disconnected(boolean fastAllowed) {
        if (phase() != Phase.READY && phase() != Phase.VERIFY) return none();
        return fastAllowed ? move(Phase.FAST, Op.FAST, 0, "TRANSPORT_LOST")
                           : move(Phase.AUTH, Op.AUTH, 0, "TRANSPORT_LOST_FULL_AUTH");
    }
    /** Only report a failure as drained if the driver can establish no prior attempt remains active. */
    public synchronized Action failed(long attempt, boolean retryable, boolean drained) {
        if (attempt != token || (phase() != Phase.AUTH && phase() != Phase.FAST && phase() != Phase.VERIFY)) return none();
        if (!retryable || !drained) return move(Phase.HOLD, Op.DISCONNECT, 0,
                !retryable ? "NON_RETRYABLE" : "UNRESOLVED_ATTEMPT");
        if (phase() == Phase.FAST) return move(Phase.AUTH, Op.AUTH, 0, "FAST_FAILED");
        long delay = Math.min(60_000L, 1_000L << Math.min(failures++, 6));
        return move(Phase.BACKOFF, Op.RETRY_AFTER, delay, "RECOVERY_BACKOFF");
    }
    /** A single outage-only timer delivers this token; there is no healthy-session timer. */
    public synchronized Action retry(long ticket) {
        return ticket == token && phase() == Phase.BACKOFF
            ? move(Phase.AUTH, Op.AUTH, 0, "RECOVERY_RETRY") : none();
    }
    public synchronized Action account(long generation, Account a, Instant receivedAt) {
        if (generation != token || (phase() != Phase.VERIFY && phase() != Phase.READY)) return none();
        if (a == null || !a.connected() || !a.demo() || !user.equals(a.user()) || a.id() == null || a.id().isBlank()
            || (expectedId != null && !expectedId.equals(a.id())) || (boundId != null && !boundId.equals(a.id()))
            || a.currency() == null || a.currency().isBlank() || receivedAt == null
            || !finite(a.balance(), a.baseEquity(), a.equity(), a.margin(), a.leverageUse()))
            return move(Phase.HOLD, Op.DISCONNECT, 0, "ACCOUNT_VERIFICATION_FAILED");
        Values prior = status.get().values();
        if (phase() == Phase.READY && prior != null && receivedAt.isBefore(prior.receivedAt())) return none();
        if (boundId == null) boundId = a.id();
        failures = 0;
        status.set(new Status(Phase.READY, token,
            new Values(a.currency(), a.balance(), a.baseEquity(), a.equity(), a.margin(), a.leverageUse(), receivedAt),
            false, "ACCOUNT_VERIFIED"));
        return none();
    }
    private static boolean finite(double... values) {
        for (double v : values) if (!Double.isFinite(v)) return false;
        return true;
    }
    public synchronized Action abort(long generation, String reason) {
        return generation == token && (phase() == Phase.AUTH || phase() == Phase.FAST || phase() == Phase.VERIFY || phase() == Phase.READY)
            ? move(Phase.HOLD, Op.DISCONNECT, 0, reason) : none();
    }
    public synchronized void suspend(long generation, String reason) {
        if (generation == token && (phase() == Phase.VERIFY || phase() == Phase.READY))
            status.set(new Status(phase(), token, status.get().values(), true, reason));
    }
    public synchronized Action halt(long generation, String reason) {
        return generation == token && (phase() == Phase.VERIFY || phase() == Phase.READY)
            ? move(Phase.HOLD, Op.DISCONNECT, 0, reason) : none();
    }
    public synchronized Action close() {
        return phase() == Phase.CLOSED ? none() : move(Phase.CLOSED, Op.DISCONNECT, 0, "SHUTDOWN");
    }
}
