"""Marvin: Discord front end for an OpenCode server. Chat only; allowlisted; rate-limited.

Run via the bot container (python /app/bot.py). Environment is read inside main(), not at import time,
so importing this module for tests never touches the environment or fails on a missing token.
"""
import os, re, time, asyncio, collections
import discord, requests

PER_USER_PER_MIN = 4
SESSION_TTL = 30 * 60        # a channel that has been idle for this long forgets its session
MAX_SESSIONS = 64            # ...and even an active swarm of channels can't grow this past 64
SECRET = re.compile(r"(?i)(token|secret|password|api[_-]?key)\s*[:=]\s*\S+|[A-Za-z0-9_\-]{32,}")
PRIVATE_IP = re.compile(r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+(?:\.\d+)?\b")

intents = discord.Intents.default(); intents.message_content = True
client = discord.Client(intents=intents)
hits = collections.defaultdict(collections.deque)
sessions = {}  # channel id -> (opencode session id, last used timestamp)


def limited(uid):
    q, now = hits[uid], time.time()
    while q and now - q[0] > 60: q.popleft()
    if not q:
        # drop the entry entirely so idle users don't accumulate forever
        del hits[uid]
        q = collections.deque()
        hits[uid] = q
    q.append(now)
    return len(q) > PER_USER_PER_MIN


def _evict_sessions(now):
    """Drop sessions that have been idle too long, and always cap the total."""
    for cid, (sid, used) in list(sessions.items()):
        if now - used > SESSION_TTL:
            del sessions[cid]
    while len(sessions) >= MAX_SESSIONS:
        oldest = min(sessions, key=lambda c: sessions[c][1])
        del sessions[oldest]


def ask(chan, text):
    now = time.time()
    _evict_sessions(now)
    rec = sessions.get(chan)
    if not rec:
        sid = requests.post(f"{URL}/session", json={}, auth=AUTH, timeout=15).json()["id"]
        rec = (sid, now)
        sessions[chan] = rec
    sid = rec[0]
    sessions[chan] = (sid, now)     # refresh the last-used time on every message
    r = requests.post(f"{URL}/session/{sid}/message", auth=AUTH, timeout=120,
                      json={"parts": [{"type": "text", "text": text}]})
    r.raise_for_status()
    return "".join(p.get("text", "") for p in r.json().get("parts", []) if p.get("type") == "text")


def clean(out):
    if SECRET.search(out) or PRIVATE_IP.search(out):
        return "I can't share that."
    return out.replace("@everyone", "everyone").replace("@here", "here")[:1900] or "..."


@client.event
async def on_message(m):
    if m.author.bot or m.author.id not in USERS:
        return
    dm = isinstance(m.channel, discord.DMChannel)
    if not (dm or (m.channel.id in CHANNELS and client.user in m.mentions)):
        return
    text = m.content.replace(f"<@{client.user.id}>", "").strip()
    if not text: return
    if limited(m.author.id):
        await m.reply("Slow down.", mention_author=False); return
    async with m.channel.typing():
        try:
            out = await asyncio.to_thread(ask, m.channel.id, text)
        except Exception:
            out = "Backend unavailable."
    await m.reply(clean(out), mention_author=False, allowed_mentions=discord.AllowedMentions.none())


def main():
    global TOKEN, URL, AUTH, USERS, CHANNELS
    TOKEN = os.environ["DISCORD_TOKEN"]   # read here, not at import time: a missing token is a clear error
    URL = os.environ.get("OPENCODE_URL", "http://opencode:4096")
    AUTH = ("opencode", os.environ.get("OPENCODE_SERVER_PASSWORD", ""))
    ids = lambda k: {int(x) for x in os.environ.get(k, "").replace(" ", "").split(",") if x}
    USERS, CHANNELS = ids("ALLOWED_USER_IDS"), ids("ALLOWED_CHANNEL_IDS")
    client.run(TOKEN)


if __name__ == "__main__":
    main()
