"""Local demo/view-only JSON history and live data client. No execution commands."""
import json
import os
import ssl
import time
from pathlib import Path

from ctrader_historical_sides import need, pos, pin, requests, subdivide, decode, audit
from ctrader_protocol import (
    COMMON_ERROR, HEARTBEAT, MAX_EVENT_QUEUE, MAX_MESSAGE_BYTES, MAX_PENDING_REQUESTS,
    MAX_SEEN_RESPONSES, MODE_DATA_ONLY, MODE_DEMO, MODE_LIVE, MODE_SHADOW,
    OA_ERROR, READ_ONLY_MODES, RESPONSE_TO_REQUEST, SPOT_EVENT, TRENDBAR_PERIODS,
    TYPES, ProtocolError, RateLimitError, ResponseError, TransportError,
    decode_spot_payload, decode_trendbar_list, price_string,
)
from ctrader_router import ProtocolRouter

ENDPOINT = "wss://demo.ctraderapi.com:5036"


class Client:
    def __init__(self, wire, factory=None, mode=MODE_DATA_ONLY, clock=None):
        if mode in (MODE_DEMO, MODE_LIVE):
            raise ValueError("order-capable cTrader modes are disabled in data-only module")
        need(mode in READ_ONLY_MODES, "read-only authority mode required")
        self.wire = wire
        self.factory = factory
        self.mode = mode
        self.clock = clock or time.monotonic
        self.router = ProtocolRouter(wire, clock=self.clock)
        self.ready = False
        self.dead = False
        self.account = None
        self.identity = None
        self.metadata = None
        self.last_history = None
        self.spot_subscribed = False
        self.live_periods = set()

    @property
    def last_activity(self):
        return self.router.last_activity

    @last_activity.setter
    def last_activity(self, value):
        self.router.last_activity = value

    def close(self):
        self.dead = True
        self.ready = False
        self.router.close()

    def begin_request(self, kind, payload, timeout=8.0):
        need(not self.dead and kind in TYPES, "read-only command gate")
        try:
            return self.router.begin(kind, payload, timeout)
        except RateLimitError:
            raise
        except TransportError:
            self.dead = True
            self.ready = False
            raise
        except ProtocolError:
            self.dead = True
            self.ready = False
            raise

    def await_response(self, msg_id, timeout=None):
        try:
            return self.router.wait(msg_id, timeout)
        except RateLimitError:
            raise
        except TransportError:
            self.dead = True
            self.ready = False
            raise
        except ProtocolError:
            self.dead = True
            self.ready = False
            raise

    def _call(self, kind, payload):
        need(not self.dead and kind in TYPES, "read-only command gate")
        try:
            return self.router.request(kind, payload, 8)
        except RateLimitError:
            raise
        except (ProtocolError, TransportError):
            self.dead = True
            self.ready = False
            self.router.close()
            raise RuntimeError("cTrader request failed; session closed") from None

    def authenticate(self, identity, account, client_id, client_secret,
                     token, broker_title, wire_symbol):
        need(not self.ready and not self.dead and identity["environment"] == "demo" and pos(account) and
             all(type(x) is str and x.strip() for x in
                 (client_id, client_secret, token, broker_title, wire_symbol)),
             "demo credentials/scope")
        try:
            self._call(2100, dict(clientId=client_id, clientSecret=client_secret))
            a = self._call(2149, dict(accessToken=token))["payload"]
            need((type(a.get("permissionScope")) is int and a["permissionScope"] == 0) or
                 a.get("permissionScope") == "SCOPE_VIEW", "view-only token required")
            found = [x for x in a["ctidTraderAccount"] if x["ctidTraderAccountId"] == account]
            need(len(found) == 1 and found[0].get("isLive") is False and
                 found[0].get("brokerTitleShort") == broker_title,
                 "account/broker/environment mismatch")
            b = self._call(2102, dict(ctidTraderAccountId=account, accessToken=token))["payload"]
            need(b["ctidTraderAccountId"] == account, "account auth mismatch")
            light = self._call(2114, dict(ctidTraderAccountId=account))["payload"]
            full = self._call(2116, dict(ctidTraderAccountId=account,
                                         symbolId=[identity["symbol_id"]]))["payload"]
            need(light["ctidTraderAccountId"] == full["ctidTraderAccountId"] == account,
                 "symbol account mismatch")
            ls = [x for x in light["symbol"] if x["symbolId"] == identity["symbol_id"]]
            fs = [x for x in full["symbol"] if x["symbolId"] == identity["symbol_id"]]
            need(len(ls) == len(fs) == 1 and ls[0].get("symbolName") == wire_symbol and
                 ls[0].get("enabled") is True and fs[0]["digits"] == identity["digits"],
                 "symbol metadata mismatch")
            self.account = account
            self.identity = dict(identity)
            self.router.set_session(account, [identity["symbol_id"]])
            self.metadata = dict(broker_title=broker_title, wire_symbol=wire_symbol,
                                 light=ls[0], full=fs[0])
            self.ready = True
        except Exception:
            self.close()
            raise RuntimeError("cTrader authorization or metadata HOLD") from None

    def _pace_history(self):
        if self.last_history is not None:
            time.sleep(max(0, .25 - (time.monotonic() - self.last_history)))
        self.last_history = time.monotonic()

    def _tick_payload(self, req):
        need(self.ready and not self.dead and
             req["identity_sha256"] == pin(self.identity) and
             req["symbolId"] == self.identity["symbol_id"] and
             req["type"] in ("BID", "ASK"), "historical scope")
        a, b = req["fromTimestamp"], req["toTimestamp"]
        need(pos(a) and pos(b) and a <= b and b - a < 604800000 and
             b <= 2147483646000, "historical bounds")
        return dict(ctidTraderAccountId=self.account, symbolId=req["symbolId"],
                    type={"BID": 1, "ASK": 2}[req["type"]],
                    fromTimestamp=a, toTimestamp=b)

    def begin_page(self, req, timeout=8.0):
        payload = self._tick_payload(req)
        self._pace_history()
        return self.begin_request(2145, payload, timeout)

    def page(self, req):
        try:
            msg_id = self.begin_page(req)
            return self.await_response(msg_id)
        except RateLimitError:
            raise
        except ProtocolError:
            self.dead = True
            self.ready = False
            raise RuntimeError("cTrader request failed; session closed") from None

    def _trendbar_payload(self, req):
        need(self.ready and not self.dead and
             req["identity_sha256"] == pin(self.identity) and
             req["symbolId"] == self.identity["symbol_id"] and
             req["period"] in TRENDBAR_PERIODS, "trendbar scope")
        a, b = req["fromTimestamp"], req["toTimestamp"]
        need(type(a) is int and type(b) is int and 0 <= a <= b <= 2147483646000,
             "trendbar bounds")
        count = req.get("count")
        need(count is None or type(count) is int and 0 < count <= 10000, "trendbar count")
        payload = dict(ctidTraderAccountId=self.account, symbolId=req["symbolId"],
                       period=TRENDBAR_PERIODS[req["period"]],
                       fromTimestamp=a, toTimestamp=b)
        if count is not None:
            payload["count"] = count
        return payload

    def begin_trendbars(self, req, timeout=8.0):
        payload = self._trendbar_payload(req)
        self._pace_history()
        return self.begin_request(2137, payload, timeout)

    def get_trendbars(self, req):
        try:
            msg_id = self.begin_trendbars(req)
            return self.await_response(msg_id)
        except RateLimitError:
            raise
        except ProtocolError:
            self.dead = True
            self.ready = False
            raise RuntimeError("cTrader request failed; session closed") from None

    def subscribe_spots(self, symbol_ids):
        need(self.ready and not self.dead and not self.spot_subscribed,
             "spot subscription state")
        need(type(symbol_ids) is list and
             symbol_ids == [self.identity["symbol_id"]],
             "single-symbol subscription scope")
        msg = self._call(2127, dict(ctidTraderAccountId=self.account,
                                    symbolId=list(symbol_ids),
                                    subscribeToSpotTimestamp=True))
        self.spot_subscribed = True
        return msg

    def subscribe_live_trendbar(self, period):
        need(self.ready and self.spot_subscribed and period in TRENDBAR_PERIODS,
             "spot subscription must precede live trendbars")
        msg = self._call(2135, dict(ctidTraderAccountId=self.account,
                                    symbolId=self.identity["symbol_id"],
                                    period=TRENDBAR_PERIODS[period]))
        self.live_periods.add(period)
        return msg

    def subscribe_live(self, periods):
        need(self.ready and periods and all(p in TRENDBAR_PERIODS for p in periods),
             "live period scope")
        if not self.spot_subscribed:
            self.subscribe_spots([self.identity["symbol_id"]])
        for period in periods:
            if period not in self.live_periods:
                self.subscribe_live_trendbar(period)
        return dict(spots=True, periods=sorted(self.live_periods))

    def heartbeat(self, now=None):
        need(self.ready and not self.dead, "active session required")
        current = self.clock() if now is None else now
        if current - self.last_activity >= 10:
            self.router.send_heartbeat()
            return True
        return False

    def decode_spot_event(self, msg):
        need(self.ready and type(msg) is dict and msg.get("payloadType") == SPOT_EVENT,
             "spot event required")
        payload = msg.get("payload")
        event = decode_spot_payload(payload, self.account, self.identity["symbol_id"],
                                    self.identity["digits"], time.time_ns())
        event["symbol"] = self.identity["symbol"]
        return event

    def decode_live_trendbar(self, event):
        need(self.ready and type(event) is dict and event.get("payloadType") == SPOT_EVENT,
             "spot event required")
        values = decode_trendbar_list(event.get("payload"), self.account,
                                      self.identity["symbol_id"], self.identity["digits"])
        for item in values:
            item["symbol"] = self.identity["symbol"]
        return values

    def receive_live(self, max_messages=1, timeout=8, now=None):
        need(self.ready and not self.dead and self.spot_subscribed,
             "live subscription required")
        out = []
        end = time.monotonic() + timeout
        while len(out) < max_messages and time.monotonic() < end:
            self.heartbeat(now)
            events = self.router.take_events()
            if events:
                for index, event in enumerate(events):
                    if len(out) >= max_messages:
                        self.router.seed_events(events[index:])
                        break
                    need(event.get("payloadType") == SPOT_EVENT,
                         "unexpected queued live event")
                    try:
                        out.append(dict(spot=self.decode_spot_event(event),
                                        trendbars=self.decode_live_trendbar(event)))
                    except Exception:
                        self.close()
                        raise
                continue
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            try:
                self.router.pump_once(min(1.0, remaining))
            except ProtocolError:
                self.dead = True
                self.ready = False
                raise
        return out

    def reconnect(self, identity, account, client_id, client_secret,
                  token, broker_title, wire_symbol):
        need(self.factory is not None, "reconnect transport factory unavailable")
        periods = set(self.live_periods)
        spots = self.spot_subscribed
        state = self.router.export_reconnect_state()
        for item in state["pending"]:
            if item["request_type"] == 2127:
                spots = True
            elif item["request_type"] == 2135:
                code = item["payload"].get("period")
                for name, value in TRENDBAR_PERIODS.items():
                    if value == code:
                        periods.add(name)
        self.close()
        self.wire = self.factory()
        self.router = ProtocolRouter(self.wire, clock=self.clock)
        self.dead = False
        self.ready = False
        self.spot_subscribed = False
        self.live_periods = set()
        self.account = None
        self.identity = None
        self.metadata = None
        self.last_history = None
        self.router.import_reconnect_state(dict(
            completed=state["completed"], errors=state["errors"], events=state["events"]))
        self.authenticate(identity, account, client_id, client_secret,
                          token, broker_title, wire_symbol)
        if spots:
            self.subscribe_live(sorted(periods))
        remapped = {}
        for item in state["pending"]:
            if item["request_type"] in (2137, 2145):
                remapped[item["msg_id"]] = self.router.begin(
                    item["request_type"], item["payload"],
                    min(600.0, max(.1, item["remaining"])))
            elif item["request_type"] not in (2127, 2135):
                self.close()
                raise RuntimeError("unsupported pending request across reconnect")
        return dict(ready=self.ready, resubscribed=spots,
                    periods=sorted(self.live_periods), remapped_requests=remapped)


def connect_demo():
    import websocket
    factory = lambda: websocket.create_connection(
        ENDPOINT, timeout=8,
        sslopt={"cert_reqs": ssl.CERT_REQUIRED, "check_hostname": True})
    return Client(factory(), factory=factory, mode=MODE_DATA_ONLY)


def save(root, name, obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    fd = os.open(root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())


def save_once(root, name, obj, compare=()):
    path = Path(root) / name
    if path.exists():
        try:
            prior = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            raise ValueError("corrupt resumed artifact") from None
        same = all(prior.get(k) == obj.get(k) for k in compare) if compare else canonical(prior) == canonical(obj)
        need(same, "conflicting resumed artifact")
        return prior
    save(root, name, obj)
    return obj


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def atomic_save(root, name, obj):
    import tempfile
    raw = canonical(obj) + b"\n"
    fd, temp = tempfile.mkstemp(prefix="." + name + ".", dir=root)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, Path(root) / name)
        d = os.open(str(root), os.O_RDONLY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    finally:
        Path(temp).unlink(missing_ok=True)


def collect(client, calendar, start, end, budget, root, resume=False):
    """Explicit local acquisition; optional resume uses durable pending state."""
    need(client.ready and type(budget) is int and 0 < budget <= 20000, "collector policy")
    identity = client.identity
    root = Path(root)
    need(end <= time.time_ns() // 1000000, "future window")
    initial = list(requests(identity, start, end))
    need(len(initial) <= budget, "request budget")
    if resume and root.exists():
        scope = json.loads((root / "scope.json").read_text(encoding="utf-8"))
        need(scope.get("identity") == identity and scope.get("calendar") == calendar and
             scope.get("start") == start and scope.get("end") == end and
             scope.get("budget") == budget, "resume scope mismatch")
        if (root / "result.json").is_file() and not (root / "state.json").is_file():
            finished = json.loads((root / "result.json").read_text(encoding="utf-8"))
            need(finished.get("training_qualified") is False, "completed capture scope")
            return finished["report"]
        need((root / "state.json").is_file(), "resume state unavailable")
        state = json.loads((root / "state.json").read_text(encoding="utf-8"))
        pending = list(state["pending"])
        attempts = state["attempts"]
        active = state.get("active")
        accepted = []
        accepted_state = list(state["accepted"])
        for item in accepted_state:
            page = json.loads((root / item["page"]).read_text(encoding="utf-8"))
            need(page["request"] == item["request"] and
                 page["response"]["payload"]["hasMore"] is False,
                 "resumed accepted page mismatch")
            decode(identity, item["request"], page["response"]["payload"], client.account)
            accepted.append((item["request"], page["response"]["payload"]))
    else:
        root.mkdir(mode=0o700, exist_ok=False)
        save(root, "scope.json", dict(identity=identity, metadata=client.metadata,
                                     calendar=calendar, start=start, end=end, budget=budget))
        pending = list(initial)
        accepted = []
        accepted_state = []
        attempts = 0
        active = None
        atomic_save(root, "state.json",
                    dict(pending=pending, accepted=[], attempts=attempts, active=active))
    try:
        while pending:
            req = pending[0]
            request_id = pin(req)
            if active is not None and active != request_id:
                raise ValueError("resumed active request mismatch")
            if active is None:
                need(attempts < budget, "request budget exhausted")
                attempts += 1
                active = request_id
                atomic_save(root, "state.json",
                            dict(pending=pending, accepted=accepted_state,
                                 attempts=attempts, active=active))
            page_name = f"page-{attempts:06d}.json"
            page_path = root / page_name
            if page_path.exists():
                page = json.loads(page_path.read_text(encoding="utf-8"))
                need(page["request"] == req, "resumed pending page mismatch")
                msg = page["response"]
                res = msg["payload"]
            else:
                sent = time.time_ns()
                msg = client.page(req)
                received = time.time_ns()
                res = msg["payload"]
                need(res["ctidTraderAccountId"] == client.account and
                     type(res["hasMore"]) is bool, "response identity")
                save_once(root, page_name,
                          dict(request=req, response=msg, sent_ns=sent, received_ns=received),
                          compare=("request", "response"))
            pending.pop(0)
            if res["hasMore"]:
                pending[0:0] = subdivide(req)
            else:
                decode(identity, req, res, client.account)
                accepted.append((req, res))
                accepted_state.append({"request": req, "page": page_name})
            active = None
            atomic_save(root, "state.json",
                        dict(pending=pending, accepted=accepted_state,
                             attempts=attempts, active=active))
        report = audit(identity, accepted, calendar, start, end, client.account)
        save_once(root, "result.json",
                  dict(report=report, attempts=attempts,
                       accepted=len(accepted), training_qualified=False))
        (root / "state.json").unlink(missing_ok=True)
        return report
    finally:
        client.close()
