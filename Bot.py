# economy_bot_public.py
import discord
from discord import app_commands
from discord.ext import commands
import aiosqlite
import asyncio
import random
from typing import Optional, List, Tuple

# ---------- CONFIG ----------
TOKEN = "MTUyOTUyNTM3MTM0MTUwNDU0Mw.GO7AJi.z4c5pkHf86vCMbUPjv4M-XyY-xEpX_0kOfKhMw"
OWNER_ID = 1405098486239858819  # your Discord user id (bot owner)
DB_PATH = "economy.db"

CHEST_WEIGHTS = {
    "mythic": 0.005,
    "legendary": 0.02,
    "epic": 0.12,
    "rare": 0.30,
    "common": 0.555
}

CHEST_REWARDS = {
    "common": (5, 10),
    "rare": (10, 15),
    "epic": (20, 30),
    "legendary": (50, 70),
    "mythic": (100, 200),
    "exclusive": (350, 700)
}

MINING_GEMS = 2
DAILY_COOLDOWN = 24 * 3600
MINING_COOLDOWN = 10

# ---------- END CONFIG ----------

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree

# ---------- DB ----------
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            gems INTEGER DEFAULT 0,
            last_daily INTEGER DEFAULT 0,
            last_mining INTEGER DEFAULT 0
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            item_type TEXT,
            item_sub TEXT,
            created_at INTEGER DEFAULT (strftime('%s','now'))
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS shop (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            server_id INTEGER,
            item_type TEXT,
            item_sub TEXT,
            price INTEGER,
            quantity INTEGER DEFAULT -1,
            is_exclusive INTEGER DEFAULT 0
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS chest_roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            server_id INTEGER,
            chest_rarity TEXT,
            role_id INTEGER,
            chance INTEGER
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount INTEGER,
            type TEXT,
            note TEXT,
            ts INTEGER DEFAULT (strftime('%s','now'))
        )""")
        await db.commit()

async def ensure_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR IGNORE INTO users(user_id,gems) VALUES(?,0)", (user_id,))
        await db.commit()

async def get_gems(user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT gems FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        return row[0] if row else 0

async def add_gems(user_id: int, amount: int, tx_type="system", note=""):
    await ensure_user(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET gems = gems + ? WHERE user_id=?", (amount, user_id))
        await db.execute("INSERT INTO transactions(user_id,amount,type,note) VALUES(?,?,?,?)",
                         (user_id, amount, tx_type, note))
        await db.commit()

async def set_last_daily(user_id: int, ts: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET last_daily=? WHERE user_id=?", (ts, user_id))
        await db.commit()

async def get_last_daily(user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT last_daily FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        return row[0] if row else 0

async def add_inventory(user_id: int, item_type: str, item_sub: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO inventory(user_id,item_type,item_sub) VALUES(?,?,?)",
                         (user_id, item_type, item_sub))
        await db.commit()

async def get_inventory(user_id: int) -> List[Tuple]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT id,item_type,item_sub,created_at FROM inventory WHERE user_id=?", (user_id,))
        rows = await cur.fetchall()
        return rows

async def list_shop(server_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT id,item_type,item_sub,price,quantity,is_exclusive FROM shop WHERE server_id=?", (server_id,))
        return await cur.fetchall()

async def add_shop_item(server_id:int, item_type:str, item_sub:str, price:int, quantity:int=-1, is_exclusive:int=0):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO shop(server_id,item_type,item_sub,price,quantity,is_exclusive) VALUES(?,?,?,?,?,?)",
                         (server_id, item_type, item_sub, price, quantity, is_exclusive))
        await db.commit()

async def remove_shop_item(item_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM shop WHERE id=?", (item_id,))
        await db.commit()

async def decrement_shop_quantity(item_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE shop SET quantity = quantity - 1 WHERE id=? AND quantity>0", (item_id,))
        await db.commit()

async def add_chest_role(server_id:int, chest_rarity:str, role_id:int, chance:int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO chest_roles(server_id,chest_rarity,role_id,chance) VALUES(?,?,?,?)",
                         (server_id, chest_rarity, role_id, chance))
        await db.commit()

async def get_chest_roles(server_id:int, chest_rarity:str):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT role_id,chance FROM chest_roles WHERE server_id=? AND chest_rarity=?", (server_id, chest_rarity))
        return await cur.fetchall()

async def top_earners(limit=20):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id,gems FROM users ORDER BY gems DESC LIMIT ?", (limit,))
        return await cur.fetchall()

# ---------- Utils ----------
def is_owner_or_guild_owner(interaction: discord.Interaction) -> bool:
    if interaction.user.id == OWNER_ID:
        return True
    if interaction.guild and interaction.guild.owner_id == interaction.user.id:
        return True
    return False

def weighted_choice(weights: dict) -> str:
    items = list(weights.items())
    keys = [k for k,_ in items]
    vals = [v for _,v in items]
    total = sum(vals)
    r = random.random() * total
    upto = 0
    for k, w in zip(keys, vals):
        if upto + w >= r:
            return k
        upto += w
    return keys[-1]

def make_embed(title: str, description: str, color: int = 0x00FFCC) -> discord.Embed:
    e = discord.Embed(title=title, description=description, color=color)
    return e

# ---------- Views ----------
class MiningView(discord.ui.View):
    def __init__(self, user_id:int, server_id:int, timeout=30):
        super().__init__(timeout=timeout)
        self.user_id = user_id
        self.server_id = server_id

    @discord.ui.button(label="Mine (Red)", style=discord.ButtonStyle.danger, custom_id="mine_red")
    async def mine_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(embed=make_embed("Not your session", "This mining session belongs to someone else."), ephemeral=True)
            return
        rarity = weighted_choice(CHEST_WEIGHTS)
        give_chest = False
        if rarity != "common":
            give_chest = True
        else:
            if random.random() < 0.3:
                give_chest = True

        if give_chest:
            await add_inventory(self.user_id, "chest", rarity)
            embed = make_embed("You found a chest!", f"🎉 You found a **{rarity.title()} Chest**! Use `/openchest` to open it.")
            await interaction.response.send_message(embed=embed)
        else:
            await add_gems(self.user_id, MINING_GEMS, tx_type="mining", note="mining click")
            embed = make_embed("Mining success", f"⛏️ You mined and got **{MINING_GEMS} gems**.")
            await interaction.response.send_message(embed=embed)
        self.stop()

# ---------- Commands ----------
@bot.event
async def on_ready():
    await init_db()
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    try:
        synced = await tree.sync()
        print(f"Synced {len(synced)} commands.")
    except Exception as e:
        print("Sync failed:", e)

@tree.command(name="balance", description="Show your balance or another user's balance")
@app_commands.describe(user="Optional user to check")
async def balance(interaction: discord.Interaction, user: Optional[discord.Member] = None):
    target = user or interaction.user
    await ensure_user(target.id)
    gems = await get_gems(target.id)
    embed = make_embed(f"{target.display_name}'s Balance", f"💎 **{gems} gems**")
    await interaction.response.send_message(embed=embed)

@tree.command(name="daily", description="Claim daily 50 gems")
async def daily(interaction: discord.Interaction):
    await ensure_user(interaction.user.id)
    now = int(discord.utils.utcnow().timestamp())
    last = await get_last_daily(interaction.user.id)
    if now - last < DAILY_COOLDOWN:
        remaining = DAILY_COOLDOWN - (now - last)
        hrs = remaining // 3600
        mins = (remaining % 3600) // 60
        embed = make_embed("Daily already claimed", f"⏳ Come back in {hrs}h {mins}m.")
        await interaction.response.send_message(embed=embed)
        return
    await add_gems(interaction.user.id, 50, tx_type="daily", note="daily claim")
    await set_last_daily(interaction.user.id, now)
    embed = make_embed("Daily Claimed", "✅ You claimed **50 gems** for today!")
    await interaction.response.send_message(embed=embed)

@tree.command(name="mining", description="Start mining. Click the red button to mine.")
async def mining(interaction: discord.Interaction):
    await ensure_user(interaction.user.id)
    now = int(discord.utils.utcnow().timestamp())
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT last_mining FROM users WHERE user_id=?", (interaction.user.id,))
        row = await cur.fetchone()
        last_mining = row[0] if row else 0
        if now - last_mining < MINING_COOLDOWN:
            embed = make_embed("Mining cooldown", "⏳ Wait a bit before mining again.")
            await interaction.response.send_message(embed=embed)
            return
        await db.execute("UPDATE users SET last_mining=? WHERE user_id=?", (now, interaction.user.id))
        await db.commit()

    view = MiningView(interaction.user.id, interaction.guild.id if interaction.guild else 0, timeout=30)
    embed = make_embed("Mining", "Click the red button to mine!")
    await interaction.response.send_message(embed=embed, view=view)

@tree.command(name="openchest", description="Open a chest from your inventory")
async def openchest(interaction: discord.Interaction):
    inv = await get_inventory(interaction.user.id)
    if not inv:
        embed = make_embed("Inventory empty", "You have no items.")
        await interaction.response.send_message(embed=embed)
        return
    chest_rows = [r for r in inv if r[1] == "chest"]
    if not chest_rows:
        embed = make_embed("No chests", "You have no chests to open.")
        await interaction.response.send_message(embed=embed)
        return

    options = []
    for row in chest_rows:
        item_id, _, rarity, _ = row
        options.append(discord.SelectOption(label=f"{rarity.title()} Chest (id:{item_id})", value=str(item_id)))

    class ChestSelect(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=60)

        @discord.ui.select(placeholder="Choose a chest to open", min_values=1, max_values=1, options=options, custom_id="open_chest_select")
        async def select_callback(self, select: discord.ui.Select, select_interaction: discord.Interaction):
            if select_interaction.user.id != interaction.user.id:
                await select_interaction.response.send_message(embed=make_embed("Not your selection", "This is not your selection."), ephemeral=True)
                return
            chosen_id = int(select.values[0])
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute("SELECT item_sub FROM inventory WHERE id=? AND user_id=?", (chosen_id, interaction.user.id))
                row = await cur.fetchone()
                if not row:
                    await select_interaction.response.send_message(embed=make_embed("Not found", "Chest not found."))
                    return
                rarity = row[0]
                await db.execute("DELETE FROM inventory WHERE id=?", (chosen_id,))
                await db.commit()

            roles = await get_chest_roles(interaction.guild.id if interaction.guild else 0, rarity)
            got_role = False
            role_assigned = None
            for role_id, chance in roles:
                if random.randint(1,100) <= chance:
                    role = interaction.guild.get_role(role_id) if interaction.guild else None
                    if role:
                        try:
                            await interaction.user.add_roles(role, reason="Chest reward")
                            got_role = True
                            role_assigned = role.name
                            break
                        except Exception:
                            pass

            if got_role:
                embed = make_embed("Chest Opened", f"🎁 You opened a **{rarity.title()} Chest** and got the role **{role_assigned}**!")
                await select_interaction.response.send_message(embed=embed)
                return

            low, high = CHEST_REWARDS.get(rarity, (5,10))
            amount = random.randint(low, high)
            await add_gems(interaction.user.id, amount, tx_type="openchest", note=f"opened {rarity}")
            embed = make_embed("Chest Opened", f"🎉 You opened a **{rarity.title()} Chest** and received **{amount} gems**!")
            await select_interaction.response.send_message(embed=embed)

    embed = make_embed("Open Chest", "Select a chest to open:")
    await interaction.response.send_message(embed=embed, view=ChestSelect())

@tree.command(name="shop", description="View server shop")
async def shop(interaction: discord.Interaction):
    items = await list_shop(interaction.guild.id if interaction.guild else 0)
    if not items:
        embed = make_embed("Shop is empty", "No items listed.")
        await interaction.response.send_message(embed=embed)
        return
    embed = discord.Embed(title=f"{interaction.guild.name} Shop", color=0xFFD700)
    for item in items:
        item_id, item_type, item_sub, price, quantity, is_exclusive = item
        qtext = "∞" if quantity == -1 else str(quantity)
        ex = " (Exclusive)" if is_exclusive else ""
        if item_type == "role":
            role = interaction.guild.get_role(int(item_sub))
            name = role.name if role else f"Role ID {item_sub}"
            embed.add_field(name=f"[{item_id}] {name}{ex}", value=f"Type: Role • Price: {price} • Qty: {qtext}", inline=False)
        elif item_type == "chest":
            embed.add_field(name=f"[{item_id}] {item_sub.title()} Chest{ex}", value=f"Type: Chest • Price: {price} • Qty: {qtext}", inline=False)
        else:
            embed.add_field(name=f"[{item_id}] {item_sub}{ex}", value=f"Type: Custom • Price: {price} • Qty: {qtext}", inline=False)

    view = discord.ui.View(timeout=None)
    for item in items[:7]:
        item_id, item_type, item_sub, price, quantity, is_exclusive = item
        label = f"Buy [{item_id}]"
        async def make_callback(iid=item_id):
            async def callback(inter: discord.Interaction):
                user_gems = await get_gems(inter.user.id)
                async with aiosqlite.connect(DB_PATH) as db:
                    cur = await db.execute("SELECT item_type,item_sub,price,quantity FROM shop WHERE id=?", (iid,))
                    row = await cur.fetchone()
                    if not row:
                        await inter.response.send_message(embed=make_embed("Not found", "Item not found."))
                        return
                    itype, isub, iprice, iqty = row
                    if user_gems < iprice:
                        await inter.response.send_message(embed=make_embed("Insufficient gems", "You don't have enough gems."))
                        return
                    await db.execute("UPDATE users SET gems = gems - ? WHERE user_id=?", (iprice, inter.user.id))
                    await db.execute("INSERT INTO transactions(user_id,amount,type,note) VALUES(?,?,?,?)",
                                     (inter.user.id, -iprice, "buy", f"bought shop item {iid}"))
                    if itype == "role":
                        role = inter.guild.get_role(int(isub))
                        if role:
                            try:
                                await inter.user.add_roles(role, reason="Shop purchase")
                                await inter.response.send_message(embed=make_embed("Purchase complete", f"✅ You bought and received the role **{role.name}**."))
                            except Exception:
                                await inter.response.send_message(embed=make_embed("Role assign failed", "Could not assign role. Check bot permissions."))
                        else:
                            await inter.response.send_message(embed=make_embed("Role missing", "Role not found."))
                    elif itype == "chest":
                        await db.execute("INSERT INTO inventory(user_id,item_type,item_sub) VALUES(?,?,?)",
                                         (inter.user.id, "chest", isub))
                        await inter.response.send_message(embed=make_embed("Purchase complete", f"✅ You bought a **{isub.title()} Chest**. Use `/openchest` to open it."))
                    else:
                        await db.execute("INSERT INTO inventory(user_id,item_type,item_sub) VALUES(?,?,?)",
                                         (inter.user.id, "custom", isub))
                        await inter.response.send_message(embed=make_embed("Purchase complete", f"✅ You bought **{isub}**."))
                    if iqty > 0:
                        await db.execute("UPDATE shop SET quantity = quantity - 1 WHERE id=?", (iid,))
                    await db.commit()
            return callback
        btn = discord.ui.Button(label=label, style=discord.ButtonStyle.primary)
        btn.callback = make_callback()
        view.add_item(btn)
    await interaction.response.send_message(embed=embed, view=view)

@tree.command(name="inventory", description="Check your inventory")
async def inventory(interaction: discord.Interaction):
    inv = await get_inventory(interaction.user.id)
    if not inv:
        embed = make_embed("Inventory empty", "You have no items.")
        await interaction.response.send_message(embed=embed)
        return
    embed = discord.Embed(title=f"{interaction.user.display_name}'s Inventory", color=0x8A2BE2)
    for row in inv:
        iid, itype, isub, ts = row
        embed.add_field(name=f"[{iid}] {itype.title()}", value=f"{isub} • added <t:{ts}:R>", inline=False)
    await interaction.response.send_message(embed=embed)

@tree.command(name="list", description="Owner: list an item for sale in server shop")
async def list_item(interaction: discord.Interaction):
    if not is_owner_or_guild_owner(interaction):
        await interaction.response.send_message(embed=make_embed("Permission denied", "Only the server owner or bot owner can list items."))
        return

    await interaction.response.send_message(embed=make_embed("Listing flow", "Check your messages in channel and reply to proceed."))
    def check(m: discord.Message):
        return m.author.id == interaction.user.id and m.channel == interaction.channel

    try:
        msg = await bot.wait_for("message", check=check, timeout=60)
    except asyncio.TimeoutError:
        await interaction.followup.send(embed=make_embed("Timed out", "Listing cancelled."))
        return

    item_type = msg.content.lower().strip()
    if item_type not in ("role","chest","custom"):
        await interaction.followup.send(embed=make_embed("Invalid type", "Cancelled."))
        return

    if item_type == "role":
        await interaction.followup.send(embed=make_embed("Role", "Mention the role to sell (ping it)."))
        try:
            msg2 = await bot.wait_for("message", check=check, timeout=60)
        except asyncio.TimeoutError:
            await interaction.followup.send(embed=make_embed("Timed out", "Cancelled."))
            return
        if not msg2.role_mentions:
            await interaction.followup.send(embed=make_embed("No role", "Cancelled."))
            return
        role = msg2.role_mentions[0]
        item_sub = str(role.id)
    elif item_type == "chest":
        await interaction.followup.send(embed=make_embed("Chest rarity", "Which chest rarity? common, rare, epic, legendary, mythic"))
        try:
            msg2 = await bot.wait_for("message", check=check, timeout=60)
        except asyncio.TimeoutError:
            await interaction.followup.send(embed=make_embed("Timed out", "Cancelled."))
            return
        rarity = msg2.content.lower().strip()
        if rarity not in CHEST_REWARDS:
            await interaction.followup.send(embed=make_embed("Invalid rarity", "Cancelled."))
            return
        item_sub = rarity
    else:
        await interaction.followup.send(embed=make_embed("Custom item", "Type the custom item name."))
        try:
            msg2 = await bot.wait_for("message", check=check, timeout=60)
        except asyncio.TimeoutError:
            await interaction.followup.send(embed=make_embed("Timed out", "Cancelled."))
            return
        item_sub = msg2.content.strip()

    await interaction.followup.send(embed=make_embed("Price", "Set a price (integer gems):"))
    try:
        msg3 = await bot.wait_for("message", check=check, timeout=60)
        price = int(msg3.content.strip())
    except Exception:
        await interaction.followup.send(embed=make_embed("Invalid price", "Cancelled."))
        return

    await interaction.followup.send(embed=make_embed("Quantity", "Quantity (-1 for infinite):"))
    try:
        msg4 = await bot.wait_for("message", check=check, timeout=60)
        quantity = int(msg4.content.strip())
    except Exception:
        await interaction.followup.send(embed=make_embed("Invalid quantity", "Cancelled."))
        return

    await add_shop_item(interaction.guild.id, item_type, item_sub, price, quantity)
    await interaction.followup.send(embed=make_embed("Listed", f"Listed {item_type} `{item_sub}` for {price} gems (qty {quantity})."))

@tree.command(name="soldout", description="Owner: mark a shop item sold out")
async def soldout(interaction: discord.Interaction):
    if not is_owner_or_guild_owner(interaction):
        await interaction.response.send_message(embed=make_embed("Permission denied", "Only the server owner or bot owner can do this."))
        return
    items = await list_shop(interaction.guild.id)
    if not items:
        await interaction.response.send_message(embed=make_embed("No items", "No items in shop."))
        return
    options = [discord.SelectOption(label=f"[{i[0]}] {i[2]}", value=str(i[0])) for i in items]
    class SoldOutView(discord.ui.View):
        @discord.ui.select(placeholder="Select item to mark sold out", min_values=1, max_values=1, options=options)
        async def sel(self, select: discord.ui.Select, inter: discord.Interaction):
            if inter.user.id != interaction.user.id:
                await inter.response.send_message(embed=make_embed("Not your selection", "This is not your selection."), ephemeral=True)
                return
            iid = int(select.values[0])
            await remove_shop_item(iid)
            await inter.response.send_message(embed=make_embed("Removed", "Item removed from shop."))
    await interaction.response.send_message(embed=make_embed("Select item", "Choose item to mark sold out:"), view=SoldOutView())

@tree.command(name="pay", description="Pay another user gems")
@app_commands.describe(user="User to pay", amount="Amount of gems")
async def pay(interaction: discord.Interaction, user: discord.Member, amount: int):
    if user.id == interaction.user.id:
        await interaction.response.send_message(embed=make_embed("Invalid", "You cannot pay yourself."))
        return
    if amount <= 0:
        await interaction.response.send_message(embed=make_embed("Invalid amount", "Amount must be positive."))
        return
    await ensure_user(interaction.user.id)
    await ensure_user(user.id)
    bal = await get_gems(interaction.user.id)
    if bal < amount:
        await interaction.response.send_message(embed=make_embed("Insufficient gems", "You don't have enough gems."))
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET gems = gems - ? WHERE user_id=?", (amount, interaction.user.id))
        await db.execute("UPDATE users SET gems = gems + ? WHERE user_id=?", (amount, user.id))
        await db.execute("INSERT INTO transactions(user_id,amount,type,note) VALUES(?,?,?,?)",
                         (interaction.user.id, -amount, "pay", f"paid {user.id}"))
        await db.execute("INSERT INTO transactions(user_id,amount,type,note) VALUES(?,?,?,?)",
                         (user.id, amount, "receive", f"received from {interaction.user.id}"))
        await db.commit()
    embed = make_embed("Payment sent", f"✅ **{interaction.user.display_name}** paid **{amount} gems** to **{user.display_name}**.")
    await interaction.response.send_message(embed=embed)

@tree.command(name="leaderboard", description="Top 20 earners")
async def leaderboard(interaction: discord.Interaction):
    rows = await top_earners(20)
    if not rows:
        await interaction.response.send_message(embed=make_embed("No data", "No data yet."))
        return
    embed = discord.Embed(title="Top 20 Earners", color=0xFFD700)
    for i, (uid, gems) in enumerate(rows, start=1):
        member = interaction.guild.get_member(uid) if interaction.guild else None
        name = member.display_name if member else f"User {uid}"
        embed.add_field(name=f"{i}. {name}", value=f"{gems} gems", inline=False)
    await interaction.response.send_message(embed=embed)

@tree.command(name="chestroles", description="Owner: add a role to a chest with chance")
@app_commands.describe(role="Role to add", chest="Chest rarity (common/rare/epic/legendary/mythic/exclusive)", chance="Chance 1..100 (1 means 1 in 100)")
async def chestroles(interaction: discord.Interaction, role: discord.Role, chest: str, chance: int):
    if not is_owner_or_guild_owner(interaction):
        await interaction.response.send_message(embed=make_embed("Permission denied", "Only server owner or bot owner can do this."))
        return
    chest = chest.lower()
    if chest not in CHEST_REWARDS and chest != "exclusive":
        await interaction.response.send_message(embed=make_embed("Invalid chest", "Invalid chest rarity."))
        return
    if chance < 1 or chance > 100:
        await interaction.response.send_message(embed=make_embed("Invalid chance", "Chance must be 1..100."))
        return
    await add_chest_role(interaction.guild.id, chest, role.id, chance)
    embed = make_embed("Chest role added", f"Added role **{role.name}** to **{chest}** chest with chance 1 in {chance}.")
    await interaction.response.send_message(embed=embed)

@bot.command(name="exclusive")
@commands.is_owner()
async def exclusive(ctx: commands.Context):
    # keep this secret: send DM to owner only
    try:
        await ctx.author.send("Exclusive chest event toggled (secret). Use /list to add exclusive chest items or /chestroles to add roles to exclusive chest.")
        await ctx.message.delete()
    except Exception:
        await ctx.send("Exclusive toggled (owner).")

@tree.command(name="addgems", description="Owner: add gems to a user")
@app_commands.describe(user="User to add gems to", amount="Amount")
async def addgems(interaction: discord.Interaction, user: discord.Member, amount: int):
    if not is_owner_or_guild_owner(interaction):
        await interaction.response.send_message(embed=make_embed("Permission denied", "Only server owner or bot owner can do this."))
        return
    if amount == 0:
        await interaction.response.send_message(embed=make_embed("Invalid", "Amount must be non-zero."))
        return
    await add_gems(user.id, amount, tx_type="admin_add", note=f"added by {interaction.user.id}")
    embed = make_embed("Gems added", f"✅ Added **{amount} gems** to **{user.display_name}**.")
    await interaction.response.send_message(embed=embed)

# ---------- Run ----------
if __name__ == "__main__":
    bot.run("your yoke ")
