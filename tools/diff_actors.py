"""Differential test of the actors: random lives in which users act, a small bot answers from inside its
handlers, the test changes the world and time passes go through Python's BotTestEnvironment and through the
port. After every act the answer (or the exact refusal), the updates the bot saw, the calls it made, the
routes and the whole world are compared.

usage: diff_actors.py [LIVES] [SEED] [ACTS]       ACTS: acts in one life (default 60)
  ONLY=a,b   only these actor methods     SHOW=n  show n differences     TABLE=1  print the reach of every method
  BREAK=1    spoil one answer of the port, to prove that it is noticed
  KINDS=file write every refusal met with its count     WIDE=n  how much of each to show     DIFF_ACTORS=exe  another build
The port's side is `diff_modeling.actors` (blood build diff_modeling.actors.main -o target/diff_actors).
"""
import gc, os, sys
H = os.path.dirname(os.path.abspath(__file__)); ARGS = sys.argv[1:]; sys.argv = ["diff_modeling.py", "0", "1", "1"]
# The random worlds, the arguments of calls and the dump of the world are those of diff_modeling.py.
exec(compile(open(os.path.join(H, "diff_modeling.py")).read().split("# --- lives ---")[0], "diff_modeling.py", "exec"))
LIVES, SEED, ACTS = [int(a) for a in ARGS[:3]] + [300, 1, 60][len(ARGS):]
R.seed(f"actors{SEED}")
from aiogram import F, Router
from aiogram.dispatcher.event.bases import UNHANDLED, CancelHandler, SkipHandler
from aiogram.filters import ExceptionTypeFilter
from aiogram.fsm.strategy import FSMStrategy
from aiogram.methods import SendMessage
from aiogram.exceptions import TelegramForbiddenError
from aiogram.test import actors as AC
from aiogram.test.errors import WaitTimeoutError

# --- the bot ------------------------------------------------------------------------------------------------
SEEN = []
async def run_script(bot, state, script):
    for do in script or []:
        k = do["kind"]
        if k == "call":
            try: await bot(do["method"])
            except TelegramAPIError:
                if not do.get("catch_it"): raise
        elif k == "state":
            if state is not None: await state.set_state(do["text"])
        elif k == "put":
            if state is not None: await state.update_data(n=do["value"])
        elif k == "fail": raise {"ValueError": ValueError, "RuntimeError": RuntimeError}[do["name"]](do["text"])
        elif k == "skip": raise SkipHandler()
        elif k == "cancel": raise CancelHandler()
        else: return do["value"]
    return None
def handler(name):
    async def run(event, bot, state=None, script=None): return await run_script(bot, state, script)
    run.__name__ = run.__qualname__ = name; return run
async def on_error(event): return None
on_error.__qualname__ = "on_error"
async def mw_update(handler, event, data):
    SEEN.append(dump(event))
    return None if data.get("lost") else await handler(event, data)
def swallows(words):
    async def mw(handler, event, data): return None if words in (event.text or "") else await handler(event, data)
    return mw
ON_EVENTS = """edited_message channel_post inline_query chosen_inline_result callback_query shipping_query pre_checkout_query poll poll_answer my_chat_member chat_member chat_join_request
    message_reaction chat_boost business_connection business_message edited_business_message deleted_business_messages purchased_paid_media guest_message subscription stopped_message_generation""".split()
def dispatcher(strategy, no_fsm):
    dp = Dispatcher(name="root", fsm_strategy=FSMStrategy[strategy], disable_fsm=no_fsm); dp.update.outer_middleware(mw_update)
    dp.message.register(handler("command"), F.text.startswith("/")); dp.message.register(handler("picture"), F.photo); dp.message.middleware(swallows("swallow root"))
    inner = Router(name="inner"); inner.message.middleware(swallows("swallow inner")); inner.message.register(handler("first"), F.text); inner.message.register(handler("second"), F.text)
    inner.error.register(on_error, ExceptionTypeFilter(ValueError)); other = Router(name="other")
    for e in ON_EVENTS: other.observers[e].register(handler("on_" + e))
    dp.include_routers(inner, other); return dp

# --- spellings -----------------------------------------------------------------------------------------------
SPELLINGS += [("rights=administrator_rights(is_anonymous=True))` or `promote(user, is_anonymous=True)`", 'rights: .Some(ChatAdministratorRights { is_anonymous: true, ..administrator_rights() }))` or `promote(["is_anonymous"], subject: .Some(user))`'),
    ("`add_user(..., is_bot=True, bot_to_bot_mode=True)`", "`add_user(.., is_bot: true, bot_to_bot_mode: true)`"), ("`Blueprint(bot_to_bot_mode=True)`", "`Blueprint.new(bot_to_bot_mode: true)`"),
    ("without `anonymous=True`", "without `anonymous: true`"), ("with deliver=False", "with deliver: false"), ("(deliver_service_messages_from_bots=False)", "(deliver_service_messages_from_bots: false)"),
    ("`members={user: ChatMemberStatus.CREATOR}`, or `promote(user, can_manage_topics=True)`", '`members: [(user, "creator")]`, or `promote(["can_manage_topics"], subject: .Some(user))`'), ("with `members={user: ChatMemberStatus.CREATOR}`", 'with `members: [(user, "creator")]`'),
    ("rights=administrator_rights())`", "rights: .Some(administrator_rights()))`"), ("`add_supergroup(..., is_forum=True)`", "`add_supergroup(.., is_forum: true)`"), ("`owner.set_topics(True)`", "`owner.set_topics(true)`"),
    ("`.in_(chat, topic=...)`", "`.in_(chat, topic: ...)`"), ("`.in_(chat, business=...)`", "`.in_(chat, business: ...)`"), ("`data={...}`", "`data: ..`"), ("__main__.", "")]
def told(e):
    if isinstance(e, TelegramAPIError): return f"!{type(e).__name__} {e.message}"
    return f"?{respelled(str(e))}" if isinstance(e, W.WorldLookupError) else f"#{type(e).__name__}: {respelled(str(e))}"
def shown(r):
    e = "-" if r.exception is None else f"{type(r.exception).__name__}: {respelled(str(r.exception))}"
    return f"{r.update_id} {r.event_type or '-'} {str(r.handled).lower()} {r.handler or '-'} {r.router or '-'} {e}"

# --- what a handler does -------------------------------------------------------------------------------------
LINKS = ["https://t.me/test_bot?start=abc", "t.me/test_bot", "https://t.me/Test_Bot?start=", "tg://resolve?domain=test_bot&start=z-_9", "https://t.me/test_bot?start=bad%3Dpayload", "https://t.me/test_bot?start=" + "x" * 65, "https://t.me/test_bot?start=a&startapp=b",
    "https://t.me/test_bot?startgroup=g", "https://t.me/test_bot?startchannel&admin=post", "https://t.me/test_bot?startapp=x&text=y", "https://t.me/test_bot/app?startapp=1", "https://t.me/chat?attach=test_bot&startattach=1", "https://t.me/+79990001122?attach=test_bot",
    "https://t.me/test_bot?game=tetris", "https://t.me/test_bot?ref=r", "https://t.me/test_bot?profile", "https://t.me/test_bot?text=hi%20there", "https://t.me/test_bot?utm=1", "https://t.me/other_bot?start=1", "https://t.me/+abcDEF", "https://t.me/+123", "https://t.me/joinchat/xyz",
    "https://t.me/durov/42", "https://t.me/durov/7/42", "https://t.me/durov/s/3", "https://t.me/s/durov", "https://t.me/share?url=x", "https://t.me/$slug", "https://t.me/durov?boost", "https://t.me/durov?videochat", "https://t.me/m/slug", "https://t.me/addstickers/x", "tg://user?id=5",
    "tg://settings", "https://t.me/a/b/c", "https://t.me/", "https://example.com/x", "ftp://t.me/test_bot", "HTTPS://T.ME/test_bot?start=Up", "tg://resolve?phone=123", "tg://resolve?domain="]
def rich_buttons(): return {"blocks": [{"type": "paragraph", "text": ["see ", {"type": "button", "button": {"text": "in", "callback_data": R.choice(["d", "deep"])}}]}, {"type": "buttons", "buttons": [{"text": "b", "callback_data": "blk"}, {"text": "u", "url": R.choice(LINKS)}]}]}
def buttons(): return {"inline_keyboard": [[R.choice([{"text": "A", "callback_data": R.choice(["d", "e", "vote:1"])}, {"text": "L", "url": R.choice(LINKS[:5] if some(.5) else LINKS)}]) for _ in range(R.randrange(1, 3))] for _ in range(R.randrange(1, 3))]}
def one_call(a, near=None):
    """A call and its arguments; `near` is the chat where something is happening."""
    k = R.random(); here = near if near is not None and some(.8) else a.chat()
    if k < .3:
        o = {"chat_id": here.id, "text": R.choice(["ok", "see /help", "x"]), **({"reply_markup": buttons()} if some(.8) else {})}
        if here.topics and some(.5): o["message_thread_id"] = R.choice(list(here.topics))
        if here.type in ("group", "supergroup") and some(.3): o["ephemeral_message_parameters"] = {"receiver_user_id": a.user(here)}
        return "SendMessage", o
    if k < .36: return "SendRichMessage", {"chat_id": here.id, "rich_message": rich_buttons()}
    if k < .48: return "SendPoll", {"chat_id": here.id, "question": "Q?", "options": ["a", "b", "c"], "is_anonymous": some(.2), **({"allows_multiple_answers": some(.5), "allows_revoting": some(.5)} if some(.7) else {}), **({"open_period": R.choice([5, 60, 600])} if some(.4) else {}), **({"is_closed": True} if some(.1) else {})}
    if k < .56:
        m = a.message(here, lambda m: m.reply_markup); o = {"chat_id": here.id, "message_id": m.message_id if m else 1, "text": "edited"}
        if some(.5): o["reply_markup"] = buttons()
        return "EditMessageText", o
    if k < .6: return "AnswerCallbackQuery", {"callback_query_id": str(a.w.last_query_id + 1)}
    if k < .64: return "AnswerPreCheckoutQuery", {"pre_checkout_query_id": str(a.w.last_query_id + 1), "ok": True}
    if k < .68: return R.choice(["ApproveChatJoinRequest", "DeclineChatJoinRequest"]), {"chat_id": here.id, "user_id": a.user(here)}
    name = R.choice(MODELED); a.right = MO.BOT_RIGHTS.get(getattr(M, name)); args = arguments(a, name); a.right = None
    return name, args
def call_for_both(a, near=None):
    """(the port's name and arguments, Python's method), or None when Python can't build the call."""
    name, args = one_call(a, near)
    try: return name, for_port(args, a.w), getattr(M, name).model_validate(for_python(args))
    except pydantic.ValidationError: return None
def script(a, near=None):
    out = []
    for _ in range(R.choice([0, 1, 1, 1, 2, 3])):
        k = R.random()
        if k < .74:
            c = call_for_both(a, near)
            if c: out.append({"kind": "call", "name": c[0], "value": c[1], "method": c[2], "catch_it": some(.7)})
        elif k < .8: out.append({"kind": "state", "text": R.choice(["Form:name", "x"])})
        elif k < .85: out.append({"kind": "put", "value": R.randrange(5)})
        elif k < .9: out.append({"kind": "fail", "name": R.choice(["ValueError", "RuntimeError"]), "text": "boom"}); break
        elif k < .94: out.append({"kind": "skip"}); break
        elif k < .96: out.append({"kind": "cancel"}); break
        else: out.append({"kind": "value", "value": R.choice(["done", 7])}); break
    return out

# --- what users do --------------------------------------------------------------------------------------------
def typed(fields, model=T.Message):
    base = {"message_id": 1, "date": 1, "chat": {"id": 1, "type": "private"}} if model is T.Message else {"id": "1", "from": {"id": 1, "is_bot": False, "first_name": "x"}, "query": "", "offset": ""}
    m = model.model_validate({**base, **fields}); return {k: getattr(m, k) for k in fields}
def hidden(c): return [u for u, m in c.members.items() if m.rights is not None and m.rights.is_anonymous and m.status in ("administrator", "creator")]
STALE = []
class Acting(Aim):
    def bind(self, *kinds, want=None, who=None, alone=.3, topics=.35):
        """Who acts and where: mostly somebody who may, now and then somebody who may not."""
        people = list(self.w.users)
        if not kinds and want is None and some(alone): return {"user": R.choice(people)}
        c = self.chat(*kinds, want=want); u = R.choice([x for x in who(c) if x in self.w.users] or people) if who and some(.85) else self.user(c)
        if c.type == "private" and some(.85) and c.id in self.w.users: u = c.id
        b = {"user": u if u in self.w.users or some(.02) else R.choice(people), "chat": c.id if some(.985) else -4040}
        if c.topics and some(topics): b["topic"] = R.choice(list(c.topics)) if some(.94) else self.thread(c)
        elif c.is_forum and some(.06): b["general"] = True
        if c.type == "private" and self.w.business_connections and some(.3): b["business"] = self.connection()
        anonymous = hidden(c) if c.type == "supergroup" else []
        if anonymous and some(.35): b.update(user=R.choice(anonymous), anonymous=True)
        elif some(.01): b["anonymous"] = True
        return b
    def home(self, b): return self.w.chats.get(b.get("chat", b["user"]))
def fields_of(a, c):
    k = R.random(); f = {}
    if k < .25: f["photo"] = [PHOTO]; f.update({"caption": R.choice(["cap", "see /x"])} if some(.6) else {})
    elif k < .35: f["document"] = {"file_id": "u2", "file_unique_id": "u2u"}; f.update({"caption": "/do it", "caption_entities": []} if some(.5) else {})
    elif k < .42: f["dice"] = {"emoji": "🎲", "value": 3}
    elif k < .5: f["new_chat_title"] = "t"
    elif k < .56: f["poll"] = {"id": "user-poll", "question": "Q", "options": [{"persistent_id": "0", "text": "a", "voter_count": 0}], "total_voter_count": 0, "is_closed": False, "is_anonymous": True, "type": "regular", "allows_multiple_answers": False, "allows_revoting": True, "members_only": False}
    if some(.15): f["message_id"] = R.choice([c.last_message_id + 5 if c else 9, a.message_id(c) if c else 1, 1])
    if some(.1): f["entities"] = []
    if some(.1): f["author_signature"] = "Sig"
    if some(.1): f["has_protected_content"] = True
    if some(.12): f["reply_markup"] = buttons()
    if some(.05): f["forward_origin"] = {"type": "hidden_user", "date": 1, "sender_user_name": "H"}
    if some(.08): f["text"] = R.choice(["/over ride", "words"])
    if c and c.messages and some(.05): f["reply_to_message"] = js(R.choice(c.messages).model_copy(update={"reply_to_message": None}))
    return f
WORDS = ["hi", "/start", "/help@test_bot now", "/help@other_bot", "swallow inner", "swallow root", "привет 😀 /go", "it's", "a/b", ""]
def mine(u, c, anonymous): return lambda m: (m.from_user and m.from_user.id == u) or (c.type == "channel" and m.sender_chat) or (anonymous and m.sender_chat)
def a_send(a):
    b = a.bind(); c = a.home(b); text = R.choice(WORDS) if some(.85) else None; f = fields_of(a, c) if some(.3) or text is None else {}; port = {"text": text, "fields": f}; kw = {"fields": typed(f) if f else None}
    if c and some(.25):
        m = a.message(c)
        if m and some(.6): port["reply_message"] = js(m); kw["reply_to"] = m
        else: port["reply_id"] = kw["reply_to"] = m.message_id if m else 404
    groups = c and c.type in ("group", "supergroup")
    if some(.2 if groups else .02):
        if some(.8): port["ephemeral"] = kw["ephemeral"] = True
        if some(.25) or not port.get("ephemeral"): i = R.choice([c.last_ephemeral_message_id + 3 if c else 1, 1, 2]); port["ephemeral_message_id"] = i; kw["fields"] = {**(kw["fields"] or {}), "ephemeral_message_id": i}
        if "message_id" in f: del f["message_id"]; kw["fields"].pop("message_id", None)
    return b, port, lambda who, more: who.send(text, **kw, **more)
def a_reply(a):
    b = a.bind(want=lambda c: c.messages, alone=.2); c = a.home(b); m = a.message(c) if c else None
    if m is None: return None
    if c.sent_ephemeral and some(.1): m = next((x for l in c.sent_ephemeral.values() for x in l), m)
    return b, {"message": js(m), "text": "re"}, lambda who, more: who.reply(m, "re", **more)
def a_edit(a):
    b = a.bind(want=lambda c: any(m.from_user and m.from_user.id != BOT or c.type == "channel" for m in c.messages), topics=.1); c = a.home(b)
    if not c: return None
    good = [m for m in c.messages if mine(b["user"], c, b.get("anonymous"))(m)]; other = [m for x in a.w.chats.values() for m in x.messages]; k = R.random()
    pool = good if good and k < .8 else other if k < .9 else [m for l in c.received_ephemeral.values() for m in l] or other
    if not pool: return None
    m = R.choice(pool[-6:]); text = R.choice(["new", "/new one", "😀"]) if some(.7) else None; f = {}
    if some(.4) or text is None: f = R.choice([{"caption": "c"}, {"edit_date": 5}, {"reply_markup": buttons()}, {"entities": [{"type": "bold", "offset": 0, "length": 1}]}, {"has_protected_content": True}])
    return b, {"message": js(m), "text": text, "fields": f}, lambda who, more: who.edit(m, text, fields=typed(f) if f else None, **more)
def a_guest(a): b = a.bind(); text = R.choice(WORDS); f = fields_of(a, a.home(b)) if some(.2) else {}; return b, {"text": text, "fields": f}, lambda who, more: who.guest_message(text, fields=typed(f) if f else None, **more)
def pressed(a, kind):
    """A chat, a message with such a button and the button."""
    found = [(c, m, b) for c in a.w.chats.values() for m in [*c.messages, *(x for l in c.sent_ephemeral.values() for x in l)] for b in AC._buttons_of(m) if getattr(b, kind) is not None]
    return R.choice(found) if found else None
def near_button(a, hit):
    c, m, _ = hit; secret = m.receiver_user.id if m.ephemeral_message_id else None
    b = {"user": secret if secret and some(.8) else c.id if c.type == "private" and some(.95) else a.user(c)}
    if b["user"] not in a.w.users: b["user"] = R.choice(list(a.w.users))
    if c.type != "private" or some(.2): b["chat"] = c.id if some(.9) else a.chat().id
    return b
def a_click(a):
    hit = pressed(a, "callback_data")
    if not hit: return a.bind(), {"data": "nope"}, lambda who, more: who.click("nope", **more)
    c, m, button = hit; b = near_button(a, hit); data = button.callback_data if some(.93) else "nope"; port = {"data": data}; kw = {}; target = data
    if isinstance(button, T.InlineKeyboardButton) and some(.2): target = button if some(.9) else T.InlineKeyboardButton(text="x", url="u"); port["button"] = js(target)
    if some(.3): kept = R.choice([x for x in STALE if x.chat.id == c.id] or [m]) if some(.4) else m; kw["message"] = kept; port["message"] = js(kept)
    STALE.append(m); del STALE[:-40]
    return b, port, lambda who, more: who.click(target, **kw, **more)
def a_link(a):
    hit = pressed(a, "url")
    if not hit: return a.bind(), {}, lambda who, more: who.follow_deep_link(**more)
    c, m, button = hit; b = near_button(a, hit); port = {}; kw = {}; target = None
    if some(.55): target = button.url if some(.95) else "https://t.me/test_bot?start=absent"; port["url"] = target
    elif isinstance(button, T.InlineKeyboardButton) and some(.3): target = button if some(.9) else T.InlineKeyboardButton(text="x", callback_data="d"); port["button"] = js(target)
    if some(.35): kw["message"] = m; port["message"] = js(m)
    if some(.15): kw["validate_payload"] = port["validate"] = False
    return b, port, lambda who, more: who.follow_deep_link(target, **kw, **more)
def a_inline(a): f = {"location": {"latitude": 1.5, "longitude": 2.5}} if some(.2) else {"chat_type": "channel"} if some(.1) else {}; q = R.choice(["", "cats"]); return a.bind(), {"text": q, "offset": "5", "fields": f}, lambda who, more: who.inline_query(q, offset="5", fields=typed(f, T.InlineQuery) if f else None, **more)
def plain_act(name, *args, keys=(), bind=None):
    """A method whose arguments are values."""
    def go(a):
        vs = [v() if callable(v) else v for v in args]; return (bind(a) if bind else a.bind()), dict(zip(keys, vs)), lambda who, more: getattr(who, name)(*vs, **more)
    return go
def named_act(name, bind=None, /, **make):
    def go(a):
        b = bind(a) if bind else a.bind(); vs = {k: v for k, v in ((k, f(a, b)) for k, f in make.items()) if v is not None}; return b, vs, lambda who, more: getattr(who, name)(**{PYTHON.get((name, k), PYTHON.get(k, k)): v for k, v in vs.items()}, **more)
    return go
PYTHON = {"service": "service_message", "payload": "invoice_payload", ("purchase_paid_media", "payload"): "payload", "amount": "total_amount", "subscription": "is_subscription", "ids": "message_ids", "color": "icon_color", "emoji": "icon_custom_emoji_id", "id": "draft_id"}
groups = lambda a: a.bind("group", "supergroup", "channel", topics=.1)
def rights_act(name):
    def go(a):
        b = a.bind("group", "supergroup", "channel", topics=.05); c = a.home(b); subject = None if some(.4) or not c else a.user(c); port = {}; args = []
        if name == "demote" and c and some(.7): subject = R.choice([u for u, m in c.members.items() if m.status == "administrator"] or [1000]); subject = None if subject == BOT and some(.5) else subject
        if subject is not None: port["subject"] = subject; args = [subject]
        names = [n for n in T.ChatAdministratorRights.model_fields if some(.3)] + (["can_fly"] if some(.03) else []) if name == "promote" else []
        if name == "promote": port["rights"] = names
        return b, port, lambda who, more: getattr(who, name)(*args, data={k: more.pop(k) for k in ("script", "lost") if k in more}, **dict.fromkeys(names, True), **more)
    return go
def managers(c): return [u for u in c.members if MO.holds_right(c, u, "can_manage_topics")]
forums = lambda a: a.bind("supergroup", want=lambda c: c.is_forum, who=managers, topics=.15) if some(.93) else a.bind()
def topic_act(name):
    def go(a):
        b = forums(a); c = a.home(b); t = a.thread(c) if c and some(.8) else None; args = [t] if t is not None else []
        return b, {"topic": t}, lambda who, more: getattr(who, name)(*args, **more)
    return go
def a_create_topic(a): return named_act("create_topic", lambda a: a.bind("supergroup", want=lambda c: c.is_forum, topics=.1) if some(.93) else a.bind(), name=lambda a, b: R.choice(["Topic", "Тема"]), color=lambda a, b: R.choice([None, 0, 7322096]), emoji=lambda a, b: R.choice([None, None, "5"]))(a)
owners = lambda c: [u for u, m in c.members.items() if m.status == "creator"]
def community(name): return lambda a: (lambda b, i: (b, {"id": i}, lambda who, more: getattr(who, name)(i, **more)))(a.bind(), R.choice(list(a.w.communities)) if a.w.communities and some(.95) else 9)
def in_business(a):
    b = {"user": R.choice(list(a.w.users))}; k = a.connection(); c = a.chat("private"); b.update(user=c.id if c.id in a.w.users else b["user"], chat=c.id, business=k); return b if some(.95) else a.bind()
def a_vote(a):
    open_ = [p for p in a.w.polls.values() if not p.is_closed and not p.is_anonymous]; p = R.choice(open_ if open_ and some(.85) else list(a.w.polls.values()) or [None]); i = p.id if p and some(.98) else "404"; n = len(p.options) if p else 2
    c = a.w.chats.get(p.chat_id) if p and p.chat_id else None; b = a.bind(); voters = [u for u in p.votes if u in a.w.users] if p else []
    if c and some(.7): b = {"user": R.choice(voters) if voters and some(.5) else a.user(c), "chat": c.id}; b["user"] = b["user"] if b["user"] in a.w.users else 1000
    if c and c.type == "supergroup" and hidden(c) and some(.6): b.update(user=R.choice(hidden(c)), anonymous=True)
    o = R.choice([[0], [0], [1], [0, 1], [], [n - 1], [n]]) if some(.95) else [-1, 9]
    return b, {"poll": i, "options": o}, lambda who, more: who.vote(i, o, **more)
def a_poll_update(a): i = R.choice(list(a.w.polls) or ["404"]) if some(.95) else "404"; return a.bind(), {"poll": i}, lambda who, more: who.poll_update(i, **more)
def a_react(a):
    b = a.bind(want=lambda c: c.messages, alone=.1); c = a.home(b); i = a.message_id(c) if c else 1; k = R.random()
    if k < .6: e = R.choice(["👍", "🔥"]); return b, {"id": i, "text": e}, lambda who, more: who.react(i, e, **more)
    if k < .8: return b, {"id": i}, lambda who, more: who.react(i, **more)
    ts = [{"type": "emoji", "emoji": "👎"}, {"type": "custom_emoji", "custom_emoji_id": "5"}]; return b, {"id": i, "types": ts}, lambda who, more: who.react(i, [T.ReactionTypeEmoji(emoji="👎"), T.ReactionTypeCustomEmoji(custom_emoji_id="5")], **more)
def a_count(a): b = a.bind(want=lambda c: c.reactions or c.messages); c = a.home(b); i = a.message_id(c) if c else 1; return b, {"id": i}, lambda who, more: who.reaction_count(i, **more)
def a_state(a):
    async def run(who, more): s = who.state(); k = s.key; return [f"{k.bot_id} {k.chat_id} {k.user_id} {k.thread_id or 0} {k.business_connection_id or '-'} {k.destiny} {str(getattr(k, 'is_guest', False)).lower()}", await s.get_state() or "", (await s.get_data()).get("n", 0)]
    return a.bind(), {}, run
def a_chat(a):
    async def run(who, more): return who.chat.id
    return a.bind(), {}, run
pays = dict(payload=lambda a, b: R.choice([None, "sub", "order"]), currency=lambda a, b: R.choice([None, None, "USD"]), amount=lambda a, b: R.choice([None, 50]))
ACTORS = {"send": a_send, "reply": a_reply, "edit": a_edit, "guest_message": a_guest, "click": a_click, "follow_deep_link": a_link, "inline_query": a_inline,
    "chosen_inline_result": plain_act("chosen_inline_result", "r1", lambda: R.choice(["", "q"]), keys=("name", "text")),
    "join": named_act("join", groups, service=lambda a, b: R.choice([None, None, False])), "leave": named_act("leave", groups), "add_bot": named_act("add_bot", groups, service=lambda a, b: R.choice([None, None, False])), "remove_bot": named_act("remove_bot", groups),
    "promote": rights_act("promote"), "demote": rights_act("demote"), "enable_business_connection": named_act("enable_business_connection", in_business), "disable_business_connection": named_act("disable_business_connection", in_business),
    "delete_business_messages": named_act("delete_business_messages", in_business, ids=lambda a, b: [a.message_id(a.home(b) or a.chat()) for _ in range(R.randrange(0, 3))]),
    "set_topics": lambda a: (lambda b, on: (b, {"enabled": on}, lambda who, more: who.set_topics(on)))(a.bind("supergroup", who=owners), some(.7)), "create_topic": a_create_topic, "close_topic": topic_act("close_topic"), "reopen_topic": topic_act("reopen_topic"),
    "delete_topic": lambda a: (lambda x: (x[0], x[1], lambda who, more: x[2](who, {})))(topic_act("delete_topic")(a)), **{n: named_act(n, forums) for n in ("hide_general_topic", "unhide_general_topic", "close_general_topic", "reopen_general_topic")},
    "add_chat_to_community": community("add_chat_to_community"), "remove_chat_from_community": community("remove_chat_from_community"), "request_join": named_act("request_join", groups),
    "shipping_query": named_act("shipping_query", payload=pays["payload"]), "pre_checkout_query": named_act("pre_checkout_query", **pays), "pay": named_act("pay", **pays, subscription=lambda a, b: R.choice([None, True])), "purchase_paid_media": named_act("purchase_paid_media", payload=pays["payload"]),
    "update_subscription": named_act("update_subscription", payload=pays["payload"], state=lambda a, b: R.choice([None, "canceled", "failed", "active"]) if some(.93) else "gone"), "widget_query": plain_act("widget_query", "dd", keys=("data",)), "shared_widget_query": plain_act("shared_widget_query", "w", "dd", keys=("widget", "data")),
    "boost": named_act("boost"), "remove_boost": named_act("remove_boost"), "stop_message_generation": named_act("stop_message_generation", lambda a: a.bind("private") if some(.85) else a.bind(), id=lambda a, b: R.choice([1, 7])), "manage_bot": named_act("manage_bot"),
    "vote": a_vote, "poll_update": a_poll_update, "react": a_react, "reaction_count": a_count, "state": a_state, "chat": a_chat}
PUBLIC = {n for n, f in vars(AC.UserActor).items() if not n.startswith("_") and n not in ("in_", "bot_user")}
assert PUBLIC <= set(ACTORS), PUBLIC ^ set(ACTORS)
WEIGHT = {"send": 9, "click": 7, "edit": 3, "reply": 2, "follow_deep_link": 5, "vote": 5, "join": 2, "leave": 2, "promote": 2, "create_topic": 2, "pay": 2, "react": 2}
NAMES = [n for n in ACTORS for _ in range(WEIGHT.get(n, 1))]

# --- what the test does ----------------------------------------------------------------------------------------
def spot(a):
    c = a.chat(); k = R.random()
    if k < .3 and c.is_forum: return ["topic", c.id, R.choice([0, *c.topics])]
    if k < .5 and c.sent_ephemeral: return ["ephemeral", c.id, R.choice(list(c.sent_ephemeral))]
    return ["chat", c.id, 0]
def view(env, s): return env.topic(s[1], s[2]) if s[0] == "topic" and s[2] else env.chat(s[1]).general_topic if s[0] == "topic" else env.chat(s[1])
def g_test(a):
    """(an act for the port, a coroutine for Python)."""
    env, w = a.env, a.w; k = R.choice(["advance"] * 4 + ["feed"] * 3 + ["assert_handled_by", "assert_unhandled", "assert_updates_handled", "assert_overrides_consumed", "declare", "blocked", "wait_for", "wait_for_message", "wait_for_message", "wait_for_message_in",
        "add_user", "add_private_chat", "add_group", "add_supergroup", "add_channel", "chat", "topic", "mode", "mode"]); op = {"op": k}
    if k == "advance":
        step = R.choice([0, 1, 5, 10, 11, 30, 61, 600, 3600, 200000]); op["args"] = {"ns": step * 10**9}
        async def run(): await env.advance_time(step); return True
    elif k == "feed":
        c = a.chat(); u = a.user(c); u = u if u in w.users else 1000; now = int(w.now.timestamp()); kind = R.choice(["message", "message", "edited_message", "channel_post", "business_message", "callback_query", "poll", "none"]); k2 = R.random()
        m = {"message_id": c.last_message_id + 3 if k2 < .5 else a.message_id(c), "date": now, "chat": js(c.as_chat()) if k2 < .95 else {"id": 77, "type": "private"}, "from": js(w.users[u].as_user()), "text": R.choice(["fed", "/fed"])}
        if k2 > .5 and some(.3) and c.messages: m = dict(js(R.choice(c.messages)))
        if some(.15): m.update(message_id=0, ephemeral_message_id=R.choice([1, 2, c.last_ephemeral_message_id + 2])); m.pop("from") if some(.1) else 0
        if kind == "business_message" and w.business_connections: m["business_connection_id"] = a.connection()
        up = {"update_id": w.last_update_id + 50, **({} if kind == "none" else {"callback_query": {"id": "q", "from": js(w.users[u].as_user()), "chat_instance": "1", "data": "x"}} if kind == "callback_query" else {"poll": js(R.choice(list(w.polls.values())).as_poll())} if kind == "poll" and w.polls else {"message" if kind == "poll" else kind: m})}
        s = script(a, c); op.update(args=up, script=for_wire(s)); update = T.Update.model_validate(up)
        async def run(): return answer_of(await env.feed(update, script=s))
    elif k == "assert_handled_by": n = R.choice(["command", "first", "on_", "nobody"]); op["args"] = {"name": n}; run = now_(lambda: shown(env.assert_handled_by(n)))
    elif k == "assert_unhandled": run = now_(lambda: [shown(r) for r in env.assert_unhandled()])
    elif k == "assert_updates_handled": run = now_(lambda: env.assert_updates_handled() or True)
    elif k == "assert_overrides_consumed": run = now_(lambda: env.assert_overrides_consumed() or True)
    elif k == "declare": c = a.chat(); op["chat"] = c.id; run = now_(lambda: bool(env.on(SendMessage, chat_id=c.id).raises(TelegramForbiddenError, "Forbidden: declared", times=1)))
    elif k == "blocked":
        c, d = a.chat(), a.chat(); op.update(chat=c.id, args={"chat_id": d.id, "text": "x"})
        async def run():
            with env.blocked(c.id):
                try: return js(await env.bot(SendMessage(chat_id=d.id, text="x")))
                except TelegramAPIError: return "refused"
    elif k == "wait_for":
        ws = [s for s in (spot(a) for _ in range(R.randrange(3))) if s[0] != "ephemeral"]; op["args"] = {"name": "night", "watch": ws}
        async def run(): return await env.wait_for(lambda: False, "night", watch=[view(env, s) for s in ws], timeout=0.0)
    elif k == "wait_for_message":
        s = spot(a); t = R.choice(["ok", "x", "nope"]); op["args"] = {"name": "word", "watch": [s], "text": t}; fits = lambda m: bool(m.text) and t in m.text
        async def run(): m = await (view(env, s).wait_for_message(fits, "word", timeout=0.0, **({"receiver": s[2]} if s[0] == "ephemeral" else {}))); return [m.message_id, m.ephemeral_message_id or 0]
    elif k == "wait_for_message_in":
        ws = [s for s in (spot(a) for _ in range(R.randrange(1, 4))) if s[0] != "ephemeral"]; t = R.choice(["ok", "h", "nope"]); op["args"] = {"name": "word", "watch": ws, "text": t}
        async def run(): return [[i, m.message_id] for i, m in (await env.wait_for_message_in([view(env, s) for s in ws], lambda m: bool(m.text) and t in m.text, "word", timeout=0.0)).items()]
    elif k == "add_user":
        i = R.choice([None, None, 1000, 2000]); bot = some(.4); mode = some(.3); op["args"] = {"name": "New", "username": "newbie", "id": i, "is_bot": bot, "mode": mode}
        run = now_(lambda: env.add_user("New", username="newbie", id=i, is_bot=bot, bot_to_bot_mode=mode).user.id)
    elif k == "add_private_chat": u = R.choice([*w.users, 4040]) if some(.95) else BOT; op["user"] = u; run = now_(lambda: env.add_private_chat(u).id)
    elif k in ("add_group", "add_supergroup", "add_channel"):
        ms = [[u, R.choice(["member", "administrator", "creator"])] for u in w.users if some(.5)] + ([[4040, "member"]] if some(.1) else []); i = R.choice([None, None, None, -1000, -5]); st = R.choice([None, "administrator", "member"]); kw = {"is_forum": some(.5)} if k == "add_supergroup" else {}
        op["args"] = {"name": "Added", "members": ms, "id": i, "status": st, **kw}; run = now_(lambda: getattr(env, k)("Added", members=dict(map(tuple, ms)), id=i, bot_status=st, **kw).id)
    elif k == "chat": i = R.choice([*w.users, *w.chats, 4040]); op["chat"] = i; run = now_(lambda: env.chat(i).id)
    elif k == "topic": c = a.chat(); t = a.thread(c); op.update(chat=c.id, topic=t); run = now_(lambda: env.topic(c.id, t).name)
    elif k == "mode":
        u = R.choice([0, 0, *[u for u, s in w.users.items() if s.is_bot]]); on = some(.7); op.update(user=u, args={"on": on}); target = w.users[u] if u else w.bot_user
        async def run(): target.bot_to_bot_mode = on; return True
    return op, run
def now_(f):
    async def run(): return f()
    return run
def for_wire(s): return [{k: v for k, v in do.items() if k != "method"} for do in s]
def answer_of(r):
    if isinstance(r, AC.Withheld): return {"handled": False, "withheld": respelled(r.reason)}
    return {"handled": r is not UNHANDLED, **({"value": r} if r is not UNHANDLED and r is not None else {})}

# --- lives --------------------------------------------------------------------------------------------------------
OK, NO, WHY, HELD = collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter(); ONLY = [x for x in os.environ.get("ONLY", "").split(",") if x]
def reason(text):
    """A refusal without its names and numbers."""
    return re.sub(r"'[^']*'|\"[^\"]*\"|@\w+|-?\d+", "_", text)[:int(os.environ.get("WIDE", 70))]
async def live_one():
    b = BP.Blueprint(); made = declared(None, b, None); start = 1767268800 + R.randrange(10**7); defaults = {"parse_mode": "HTML"} if some(.1) else {}
    b.default = DefaultBotProperties(**defaults); limits = ((3, 10.0), None) if some(.05) else None
    life = {"start": start * 10**9, "enforce": some(.8), "perturb": some(.04), **defaults, "declare": [d[0] for d in made], "steps": []}
    if limits: life.update(limited=True, per_chat=limits[0], per_group=limits[1])
    strategy = R.choice([s.name for s in FSMStrategy]); play = {"life": life, "strategy": strategy, "no_fsm": some(.05), "service": some(.8), "acts": []}
    env = EN.BotTestEnvironment(b, dispatcher(strategy, play["no_fsm"]), clock_start=datetime.datetime.fromtimestamp(start, UTC), enforce_bot_rights=life["enforce"], perturb_rejection_descriptions=life["perturb"],
        deliver_service_messages_from_bots=play["service"], rate_limits=FL.RateLimits(*[x and FL.RateLimit(*x) for x in limits]) if limits else None)
    env.rate_clock = lambda: (env.world.now - env._clock_origin).total_seconds(); SEEN.clear(); STALE.clear(); a = Acting(env); calls = 0
    want = [d[1] for d in made] + [{"answer": None, "seen": [], "calls": [], "routes": [], "telling": "", "all_routes": 0, "state": sections(env)}]
    async def play_one(op, run, name=None):
        nonlocal calls
        play["acts"].append(op); before = len(env.all_routes)
        try:
            answer = await run()
            if name: OK[name] += 1; HELD[name] += isinstance(answer, dict) and "withheld" in answer
        except Exception as e:
            answer = told(e)
            # A failing handler is the script's doing, not a refusal of the act.
            if name and len(env.all_routes) == before: NO[name] += 1; WHY[name][reason(answer)] += 1
            elif name: OK[name] += 1
        CLOCK[0] = int(env.world.now.timestamp()); done = [[type(c).__name__[0].lower() + type(c).__name__[1:], dump(c)] for c in env.calls.entries[calls:]]; CLOCK[0] = 0; calls = len(env.calls.entries)
        r = env.last_route; want.append({"answer": answer, "seen": list(SEEN), "calls": done, "routes": [shown(x) for x in env.routes], "telling": respelled(r.describe()) if r else "", "all_routes": len(env.all_routes), "state": sections(env)}); SEEN.clear()
    for _ in range(ACTS):
        k = R.random()
        if k < .12:
            while True:
                op, run = g_scene(env)
                if op["op"] not in ("advance", "charge"): break  # acts of their own here: `advance`, and `pay`
            await play_one({"op": "scene", "step": op}, run)
        elif k < .2:
            c = call_for_both(a)
            if c:
                async def run(c=c): return js(await env.bot(c[2]))
                await play_one({"op": "call", "name": c[0], "args": c[1]}, run)
        elif k < .32: await play_one(*g_test(a))
        else:
            name = R.choice(ONLY or NAMES); made_ = ACTORS[name](a)
            if made_ is None: continue
            bind, args, go = made_; near = a.home(bind); s = script(a, near); deliver = some(.95); lost = some(.02)
            op = {"op": "actor", "name": name, **bind, "args": {k: v for k, v in args.items() if v is not None}, "script": for_wire(s), "deliver": deliver, "lost": lost}
            async def run(bind=bind, go=go, s=s, deliver=deliver, lost=lost, name=name):
                who = env.user(bind["user"])
                if "chat" in bind: who = who.in_(bind["chat"], topic=env.chat(bind["chat"]).general_topic if bind.get("general") and bind["chat"] in env.world.chats else bind.get("topic"), business=bind.get("business"), anonymous=bind.get("anonymous", False))
                if name in ("state", "chat"): return await go(who, {})
                more = {"script": s, **({"lost": True} if lost else {}), **({} if deliver else {"deliver": False})}
                if name == "set_topics": return await go(who, {})
                r = await go(who, more)
                return r.message_thread_id if name == "create_topic" else None if name == "delete_topic" else answer_of(r)
            await play_one(op, run, name)
    await env.dispose(); CACHE.clear()
    return play, want

def drop_nulls(v):
    if isinstance(v, dict): return {k: drop_nulls(x) for k, x in v.items() if x is not None}
    return [drop_nulls(x) for x in v] if isinstance(v, list) else v
def num(v):
    if isinstance(v, dict): return {k: num(x) for k, x in v.items()}
    if isinstance(v, list): return [num(x) for x in v]
    return float(v) if isinstance(v, int) and not isinstance(v, bool) and abs(v) < 2**53 else v
def same(a, b): return json.dumps(num(a), sort_keys=True) == json.dumps(num(b), sort_keys=True)
def dig(a, b, path):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted({*a, *b}):
            if not same(a.get(k), b.get(k)): return dig(a.get(k), b.get(k), path + [k])
    if isinstance(a, list) and isinstance(b, list):
        for i in range(max(len(a), len(b))):
            x, y = a[i] if i < len(a) else "(none)", b[i] if i < len(b) else "(none)"
            if not same(x, y): return dig(x, y, path + [i])
    return path, a, b
def compare(play, want, got):
    """The first act where the two lives part, or None."""
    if isinstance(got, str): return "life", ["job"], None, got
    steps = [*play["life"]["declare"], {"op": "start"}, *play["acts"]]; have = {}; last = {}; n = len(play["life"]["declare"])
    for i, (step, w) in enumerate(zip(steps, want)):
        if i >= len(got): return step, ["no answer"], None, None
        g = got[i]
        if i < n:
            if not same(w, g): return step, ["declared"], w, g
            continue
        if isinstance(g, str): return step, ["build"], None, g
        g = {**g, "answer": drop_nulls(g.get("answer")), "seen": drop_nulls(g.get("seen") or []), "calls": drop_nulls(g.get("calls") or [])}; have.update(g.get("changed") or {})
        for part in ("answer", "seen", "routes", "telling", "all_routes", "calls"):
            if not same(w[part], g.get(part) if part not in ("routes",) else g.get(part) or []): return step, *dig(w[part], g.get(part), [part])
        for name, part in w["state"].items():
            if name in (g.get("changed") or {}) or part != last.get(name):
                if not same(part, have.get(name)): return step, *dig(part, have.get(name), [name])
        last = w["state"]
    return None
def main():
    exe = os.environ.get("DIFF_ACTORS", os.path.join(ROOT, "target", "diff_actors")); bad, acts, done = [], 0, 0
    async def many(k): return [await live_one() for _ in range(k)]
    while done < LIVES:
        k = min(25, LIVES - done); lives = None; gc.collect(); lives = asyncio.run(many(k)); done += k
        got = subprocess.run([exe], input=("\n".join(json.dumps(l) for l, _ in lives) + "\n").encode(), capture_output=True)
        if got.returncode: print("exit", got.returncode, got.stderr.decode()[-2000:])
        lines = [json.loads(x) for x in got.stdout.decode().split("\n")[:-1]]
        if len(lines) != k: print(f"{len(lines)} answers for {k} lives")
        if os.environ.get("BREAK") and done == k: lines[k // 2][-1]["telling"] = "spoiled"
        for (play, want), g in zip(lives, lines):
            acts += len(play["acts"]); d = compare(play, want, g)
            if d: bad.append((play, d))
        bad += [(play, ("life", ["missing"], None, None)) for play, _ in lives[len(lines):]]
    print(f"{LIVES} lives, {acts} acts ({sum(OK.values())} by actors succeeded, of them {sum(HELD.values())} withheld; {sum(NO.values())} refused by both), {len(bad)} lives differ")
    print(f"actor methods: {len(ACTORS)}; never succeeded: {', '.join(n for n in ACTORS if not OK[n]) or 'none'}; never refused: {', '.join(n for n in ACTORS if not NO[n]) or 'none'}")
    if os.environ.get("TABLE"):
        print(f"{'method':30} reached succeeded withheld refused")
        for n in ACTORS: print(f"{n:30} {OK[n] + NO[n]:7} {OK[n]:9} {HELD[n]:8} {NO[n]:7}   {len(WHY[n])} kinds: " + "; ".join(f"{v}x {k}" for k, v in WHY[n].most_common(4)))
    if os.environ.get("KINDS"): open(os.environ["KINDS"], "w").write("\n".join(sorted(f"{n}: {k}" for n in WHY for k in WHY[n])))
    shown_ = collections.Counter()
    for play, (step, where, x, y) in bad:
        kind = (step if isinstance(step, str) else step.get("name") or step["op"], str(where[0]) if where else ""); shown_[kind] += 1
        if shown_[kind] > 1 or len(shown_) > int(os.environ.get("SHOW", 8)): continue
        print("-- act", json.dumps(step, ensure_ascii=False)[:1100]); print("   at  ", where); print("   want", json.dumps(x, ensure_ascii=False)[:900]); print("   got ", json.dumps(y, ensure_ascii=False)[:900])
    if bad: print("differences by act:", dict(shown_.most_common()))
    sys.exit(1 if bad else 0)
main()
