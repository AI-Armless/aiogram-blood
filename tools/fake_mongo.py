"""A small MongoDB server for tests: enough of the wire protocol for aiogram's storages.

It keeps collections in memory, applies `$set`/`$unset` the way mongod does for the updates those
storages make, checks SCRAM-SHA-256 and records every message it gets. It is NOT mongod: it shows
that two clients send the same requests and understand the same answers, nothing about a real server.

usage: fake_mongo.py PORT [user:password]     or as a module: FakeMongo(...).start()
"""
import base64, hashlib, hmac, os, socket, struct, sys, threading
import bson
from bson.raw_bson import RawBSONDocument

OP_QUERY, OP_MSG, OP_REPLY = 2004, 2013, 1


class Failure(Exception):
    def __init__(self, code, name, message): self.doc = {"ok": 0.0, "errmsg": message, "code": code, "codeName": name}


class Partial(Failure):
    """An answer with `ok: 1` that still reports an error."""
    def __init__(self, **fields): self.doc = {"n": 0, "nModified": 0, **fields, "ok": 1.0}


class FakeMongo:
    def __init__(self, user=None, password=None, hello=None, mechanisms=("SCRAM-SHA-256",), iterations=4096, tls=None, skip_empty=False):
        self.tls, self.skip_empty = tls, skip_empty  # servers since 4.4 skip the last, empty message when asked to
        self.user, self.password, self.extra, self.mechanisms, self.iterations = user, password, hello or {}, mechanisms, iterations
        self.data, self.log, self.fail_next, self.drop_next = {}, [], [], 0
        self.lock = threading.RLock(); self.connections = 0
        self.listener = socket.create_server(("127.0.0.1", 0)); self.port = self.listener.getsockname()[1]

    def start(self, port=None):
        threading.Thread(target=self.accept, daemon=True).start(); return self

    def accept(self):
        while True:
            try: s, _ = self.listener.accept()
            except OSError: return
            self.connections += 1
            if self.tls:
                try: s = self.tls.wrap_socket(s, server_side=True)
                except OSError: continue
            threading.Thread(target=self.serve, args=(s,), daemon=True).start()

    def stop(self): self.listener.close()

    def serve(self, s):
        state = {"authorized": self.user is None}
        def read(n):
            b = b""
            while len(b) < n:
                c = s.recv(n - len(b))
                if not c: raise EOFError
                b += c
            return b
        try:
            while True:
                head = read(16); size, rid, _, op = struct.unpack("<iiii", head); body = read(size - 16)
                if op == OP_QUERY:
                    end = body.index(b"\0", 4); cmd = bson.decode(body[end + 9:]); doc = bson.encode(self.run(cmd, state))
                    s.sendall(struct.pack("<iiiiiqii", 36 + len(doc), 1, rid, OP_REPLY, 8, 0, 0, 1) + doc); continue
                assert op == OP_MSG, op
                flags, at, cmd = struct.unpack("<I", body[:4])[0], 4, {}
                assert flags == 0, flags
                while at < len(body):
                    kind = body[at]; at += 1; n = struct.unpack("<i", body[at:at + 4])[0]
                    if kind == 0: cmd = bson.decode(body[at:at + n]) | cmd
                    else:
                        end = body.index(b"\0", at + 4); name = body[at + 4:end].decode()
                        cmd = cmd | {name: list(bson.decode_all(body[end + 1:at + n]))}
                    at += n
                first = next(iter(cmd))
                if first.lower() not in ("hello", "ismaster", "saslstart", "saslcontinue", "endsessions", "ping"): self.log.append(body)
                with self.lock:
                    if self.drop_next and first in ("find", "update", "findAndModify", "delete"): self.drop_next -= 1; s.close(); return
                try: answer = self.run(cmd, state)
                except Failure as e: answer = e.doc
                doc = bson.encode(answer)
                s.sendall(struct.pack("<iiiiIB", 21 + len(doc), 1, rid, OP_MSG, 0, 0) + doc)
        except (EOFError, OSError): s.close()

    def run(self, cmd, state):
        name = next(iter(cmd)); low = name.lower()
        if low in ("hello", "ismaster"):
            out = {"helloOk": True, "ismaster": True, "isWritablePrimary": True, "maxBsonObjectSize": 16777216, "maxMessageSizeBytes": 48000000, "maxWriteBatchSize": 100000,
                   "minWireVersion": 0, "maxWireVersion": 21, "readOnly": False, "ok": 1.0}
            if cmd.get("saslSupportedMechs"): out["saslSupportedMechs"] = list(self.mechanisms)
            return out | (self.extra() if callable(self.extra) else self.extra)
        if low == "saslstart": return self.sasl_start(cmd, state)
        if low == "saslcontinue": return self.sasl_continue(cmd, state)
        if low in ("ping", "endsessions"): return {"ok": 1.0}
        if not state["authorized"]: raise Failure(13, "Unauthorized", f"command {name} requires authentication")
        with self.lock:
            if self.fail_next: raise self.fail_next.pop(0)
            col = self.data.setdefault((cmd["$db"], cmd[name]), {})
            if name == "find":
                d = col.get(cmd["filter"]["_id"])
                return {"cursor": {"firstBatch": [] if d is None else [d], "id": bson.Int64(0), "ns": f"{cmd['$db']}.{cmd[name]}"}, "ok": 1.0}
            if name == "update":
                u, = cmd["updates"]; before, after, inserted = self.update(col, u["q"], u["u"], u.get("upsert", False))
                out = {"n": int(after is not None), "nModified": int(before is not None and before != after), "ok": 1.0}
                if inserted: out["upserted"] = [{"index": 0, "_id": after["_id"]}]
                return out
            if name == "findAndModify":
                before, after, inserted = self.update(col, cmd["query"], cmd["update"], cmd.get("upsert", False))
                value = after if cmd.get("new") else before
                if value is not None and cmd.get("fields") == {"_id": 0}: value = {k: v for k, v in value.items() if k != "_id"}
                return {"lastErrorObject": {"n": int(after is not None), "updatedExisting": before is not None}, "value": value, "ok": 1.0}
            if name == "delete":
                q, = cmd["deletes"]; return {"n": int(col.pop(q["q"]["_id"], None) is not None), "ok": 1.0}
        raise Failure(59, "CommandNotFound", f"no such command: '{name}'")

    def update(self, col, q, u, upsert):
        import copy
        before = col.get(q["_id"])
        if before is None and not upsert: return None, None, False
        doc = copy.deepcopy(before) if before is not None else {"_id": q["_id"]}
        taken = []
        for path, value in u.get("$set", {}).items():
            parts = path.split(".")
            if "" in parts: raise Failure(56, "EmptyFieldName", f"The update path '{path}' contains an empty field name, which is not allowed.")
            if any(p.startswith("$") for p in parts): raise Failure(52, "DollarPrefixedFieldName", f"The dollar ($) prefixed field '{parts[-1]}' in '{path}' is not valid for storage.")
            for other in taken:
                n = min(len(other), len(parts))
                if other[:n] == parts[:n]: raise Failure(40, "ConflictingUpdateOperators", f"Updating the path '{path}' would create a conflict at '{'.'.join(parts[:n])}'")
            taken.append(parts); at = doc
            for i, p in enumerate(parts[:-1]):
                if isinstance(at, dict): at = at.setdefault(p, {})
                if not isinstance(at, dict): raise Failure(28, "PathNotViable", f"Cannot create field '{parts[i + 1]}' in element {{{p}: {at!r}}}")
            at[parts[-1]] = value
        for path in u.get("$unset", {}): doc.pop(path, None)
        col[q["_id"]] = doc
        return before, doc, before is None

    def sasl_start(self, cmd, state):
        if cmd["mechanism"] != "SCRAM-SHA-256": raise Failure(334, "MechanismUnavailable", f"Received authentication for mechanism {cmd['mechanism']} which is not enabled")
        first = cmd["payload"].decode(); assert first.startswith("n,,"), first
        bare = first[3:]; user, nonce = bare[2:].split(",r=")
        salt = os.urandom(28); full = nonce + base64.b64encode(os.urandom(18)).decode()
        server_first = f"r={full},s={base64.b64encode(salt).decode()},i={self.iterations}"
        state["sasl"] = dict(user=user.replace("=2C", ",").replace("=3D", "="), salt=salt, bare=bare, server_first=server_first, nonce=full, db=cmd["$db"], skip=self.skip_empty and cmd.get("options", {}).get("skipEmptyExchange", False))
        return {"conversationId": 1, "done": False, "payload": server_first.encode(), "ok": 1.0}

    def sasl_continue(self, cmd, state):
        from pymongo.saslprep import saslprep
        sasl = state["sasl"]
        if not cmd["payload"]: state["authorized"] = True; return {"conversationId": 1, "done": True, "payload": b"", "ok": 1.0}
        wo, proof = cmd["payload"].decode().rsplit(",p=", 1)
        assert wo == f"c=biws,r={sasl['nonce']}", wo
        mac = lambda k, m: hmac.new(k, m, hashlib.sha256).digest()
        salted = hashlib.pbkdf2_hmac("sha256", saslprep(self.password or "").encode(), sasl["salt"], self.iterations)
        message = ",".join([sasl["bare"], sasl["server_first"], wo]).encode(); key = mac(salted, b"Client Key")
        want = bytes(a ^ b for a, b in zip(key, mac(hashlib.sha256(key).digest(), message)))
        if sasl["user"] != self.user or base64.b64decode(proof) != want: raise Failure(18, "AuthenticationFailed", "Authentication failed.")
        state["db"] = sasl["db"]; self.auth_db = sasl["db"]
        if sasl["skip"]: state["authorized"] = True
        return {"conversationId": 1, "done": sasl["skip"], "payload": b"v=" + base64.b64encode(mac(mac(salted, b"Server Key"), message)), "ok": 1.0}


if __name__ == "__main__":
    user, _, password = (sys.argv[1] if len(sys.argv) > 1 else "").partition(":")
    f = FakeMongo(user or None, password).start(); print(f.port, flush=True); threading.Event().wait()
