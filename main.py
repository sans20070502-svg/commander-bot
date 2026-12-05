import os, json
from datetime import datetime, timezone, timedelta
import discord
from discord import app_commands
from discord.ext import commands, tasks

try:
    from google import genai
except ImportError:
    genai = None

JST = timezone(timedelta(hours=9))
DATA_FILE = "kinoko_data.json"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "codes": [{"code": "KINOKO777", "reward": "ダイヤ×200"}],
        "events": [],
        "msg_counts": {},
        "intros": {},
        "perm_roles": {"mod_id": None, "admin_id": None}
    }

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_level(interaction: discord.Interaction) -> int:
    u, g = interaction.user, interaction.guild
    if not g:
        return 1
    if u.id == g.owner_id:
        return 4
    d = load_data().get("perm_roles", {})
    r_ids = [r.id for r in u.roles]
    r_names = [r.name for r in u.roles]
    if (d.get("admin_id") in r_ids) or ("管理人" in r_names) or u.guild_permissions.administrator:
        return 3
    if (d.get("mod_id") in r_ids) or ("モデレーター" in r_names):
        return 2
    return 1

def kinoko_rank(c: int) -> str:
    if c >= 500: return "🌈 神話キノコ(LR)"
    if c >= 200: return "✨ 超越キノコ(UR)"
    if c >= 80: return "💛 伝説キノコ(SSR)"
    if c >= 30: return "💜 史詩キノコ(SR)"
    if c >= 10: return "💙 精良キノコ(R)"
    return "🍄 見習いキノコ(N)"

class IntroModal(discord.ui.Modal, title="🍄 自己紹介の記入・編集"):
    uname = discord.ui.TextInput(label="ユーザー名", max_length=30)
    history = discord.ui.TextInput(label="キノコ伝説歴", max_length=30)
    age = discord.ui.TextInput(label="年齢", max_length=20)
    job = discord.ui.TextInput(label="職業・ビルド", max_length=30)
    comment = discord.ui.TextInput(label="一言", style=discord.TextStyle.paragraph, max_length=200)

    async def on_submit(self, interaction: discord.Interaction):
        data = load_data()
        uid = str(interaction.user.id)
        old = data.get("intros", {}).get(uid)
        embed = discord.Embed(title=f"🍄 {interaction.user.display_name} の自己紹介", color=0x32CD32)
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        embed.add_field(name="ユーザー名", value=self.uname.value, inline=True)
        embed.add_field(name="歴", value=self.history.value, inline=True)
        embed.add_field(name="年齢", value=self.age.value, inline=True)
        embed.add_field(name="職業", value=self.job.value, inline=True)
        embed.add_field(name="一言", value=self.comment.value, inline=False)
        if old:
            try:
                ch = interaction.guild.get_channel(old["ch_id"])
                msg = await ch.fetch_message(old["msg_id"])
                await msg.edit(embed=embed)
                return await interaction.response.send_message("✅ 自己紹介を編集しました！", ephemeral=True)
            except Exception:
                pass
        msg = await interaction.channel.send(embed=embed)
        data.setdefault("intros", {})[uid] = {"ch_id": interaction.channel_id, "msg_id": msg.id}
        save_data(data)
        await interaction.response.send_message("✅ 自己紹介を投稿しました！", ephemeral=True)

class IntroPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="✍️ 自己紹介を書く・編集", style=discord.ButtonStyle.success, custom_id="intro_write")
    async def write_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(IntroModal())

    @discord.ui.button(label="🗑️ 自分の自己紹介を取り消す", style=discord.ButtonStyle.danger, custom_id="intro_del")
    async def del_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        data = load_data()
        old = data.get("intros", {}).pop(str(interaction.user.id), None)
        save_data(data)
        if old:
            try:
                ch = interaction.guild.get_channel(old["ch_id"])
                msg = await ch.fetch_message(old["msg_id"])
                await msg.delete()
            except Exception:
                pass
            return await interaction.response.send_message("🗑️ 自己紹介を取り消しました。", ephemeral=True)
        await interaction.response.send_message("⚠️ 自己紹介が見つかりません。", ephemeral=True)

class GuideModal(discord.ui.Modal, title="📖 キノコ伝説 AI攻略検索"):
    q = discord.ui.TextInput(label="知りたいことを入力", placeholder="例：レイドおすすめ職業", max_length=100)

    async def on_submit(self, interaction: discord.Interaction):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or not genai:
            return await interaction.response.send_message("⚠️ AIキー未設定です。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        try:
            client = genai.Client(api_key=api_key)
            prompt = f"スマホゲーム『キノコ伝説』の攻略を初心者向けに簡潔に箇条書きで答えて。質問：{self.q.value}"
            res = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            embed = discord.Embed(title=f"🔍 検索：{self.q.value}", description=res.text[:3800], color=0x1E90FF)
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"⚠️ エラー：{e}", ephemeral=True)

class GuidePanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🔍 攻略を検索する", style=discord.ButtonStyle.primary, custom_id="guide_search")
    async def search_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(GuideModal())

class NoticeCreateModal(discord.ui.Modal, title="📢 お知らせ新規作成"):
    ntitle = discord.ui.TextInput(label="タイトル", max_length=80)
    nbody = discord.ui.TextInput(label="本文", style=discord.TextStyle.paragraph, max_length=1500)

    async def on_submit(self, interaction: discord.Interaction):
        embed = discord.Embed(title=f"📢 {self.ntitle.value}", description=self.nbody.value, color=0xFFD700)
        embed.set_footer(text=f"投稿者: {interaction.user.display_name}")
        msg = await interaction.channel.send(embed=embed)
        await interaction.response.send_message(f"✅ 投稿完了！（ID: `{msg.id}`）", ephemeral=True)

class NoticeEditModal(discord.ui.Modal, title="✏️ お知らせ編集"):
    msg_id = discord.ui.TextInput(label="メッセージID", max_length=30)
    ntitle = discord.ui.TextInput(label="新しいタイトル", max_length=80)
    nbody = discord.ui.TextInput(label="新しい本文", style=discord.TextStyle.paragraph, max_length=1500)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            msg = await interaction.channel.fetch_message(int(self.msg_id.value.strip()))
            embed = discord.Embed(title=f"📢 {self.ntitle.value}", description=self.nbody.value, color=0xFFD700)
            embed.set_footer(text=f"編集済み: {interaction.user.display_name}")
            await msg.edit(embed=embed)
            await interaction.response.send_message("✅ 編集しました！", ephemeral=True)
        except Exception:
            await interaction.response.send_message("⚠️ メッセージが見つかりません。", ephemeral=True)

class NoticeDelModal(discord.ui.Modal, title="🗑️ お知らせ削除"):
    msg_id = discord.ui.TextInput(label="削除するメッセージID", max_length=30)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            msg = await interaction.channel.fetch_message(int(self.msg_id.value.strip()))
            await msg.delete()
            await interaction.response.send_message("🗑️ 削除しました！", ephemeral=True)
        except Exception:
            await interaction.response.send_message("⚠️ メッセージが見つかりません。", ephemeral=True)


class NoticePanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📢 新規投稿", style=discord.ButtonStyle.success, custom_id="notice_new")
    async def new_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if get_level(interaction) < 4:
            return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
        await interaction.response.send_modal(NoticeCreateModal())

    @discord.ui.button(label="✏️ 編集", style=discord.ButtonStyle.primary, custom_id="notice_edit")
    async def edit_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if get_level(interaction) < 4:
            return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
        await interaction.response.send_modal(NoticeEditModal())

    @discord.ui.button(label="🗑️ 削除", style=discord.ButtonStyle.danger, custom_id="notice_del")
    async def del_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if get_level(interaction) < 4:
            return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
        await interaction.response.send_modal(NoticeDelModal())

class CodeSelect(discord.ui.Select):
    def __init__(self):
        codes = load_data().get("codes", [])[:25]
        opts = [discord.SelectOption(label=c["code"], description=c["reward"][:50], emoji="🎁") for c in codes]
        if not opts:
            opts = [discord.SelectOption(label="登録なし", description="現在コードはありません")]
        super().__init__(placeholder="📋 コピーしたいコードを選択", options=opts, custom_id="code_sel")

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "登録なし":
            return await interaction.response.send_message("現在登録がありません。", ephemeral=True)
        await interaction.response.send_message(f"👇 コピーしてね！\n```{self.values[0]}```", ephemeral=True)

class CodeView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(CodeSelect())

class JobBtn(discord.ui.Button):
    def __init__(self, label: str, rname: str, style: discord.ButtonStyle):
        super().__init__(label=label, style=style, custom_id=f"job_{rname}")
        self.rname = rname

    async def callback(self, interaction: discord.Interaction):
        role = discord.utils.get(interaction.guild.roles, name=self.rname)
        if not role:
            role = await interaction.guild.create_role(name=self.rname)
        if role in interaction.user.roles:
            await interaction.user.remove_roles(role)
            await interaction.response.send_message(f"**@{self.rname}** を解除しました。", ephemeral=True)
        else:
            await interaction.user.add_roles(role)
            await interaction.response.send_message(f"**@{self.rname}** を付与しました！", ephemeral=True)

class JobView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        for lb, rn, st in [("⚔️ 剣士", "剣士", discord.ButtonStyle.danger), ("🏹 弓使い", "弓使い", discord.ButtonStyle.success), ("🪄 魔導士", "魔導士", discord.ButtonStyle.primary)]:
            self.add_item(JobBtn(lb, rn, st))


class KinokoBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)
        self.reminded = set()

    async def setup_hook(self):
        for v in (IntroPanelView(), GuidePanelView(), NoticePanelView(), CodeView(), JobView()):
            self.add_view(v)
        self.ev_loop.start()
        await self.tree.sync()

    @tasks.loop(seconds=30)
    async def ev_loop(self):
        target = datetime.now(JST) + timedelta(minutes=5)
        wday = ["月", "火", "水", "木", "金", "土", "日"][target.weekday()]
        tstr, dkey = target.strftime("%H:%M"), target.strftime("%Y-%m-%d")
        for i, ev in enumerate(load_data().get("events", [])):
            if ev["day"] in ("毎日", wday) and ev["time"] == tstr:
                k = f"{dkey}_{i}_{tstr}"
                if k not in self.reminded:
                    self.reminded.add(k)
                    ch = self.get_channel(ev["channel_id"])
                    if ch:
                        await ch.send(f"@everyone ⏰ まもなく **【{ev['name']}】**（{tstr}〜）が始まります！準備しよう！🍄")

    @ev_loop.before_loop
    async def before_ev(self):
        await self.wait_until_ready()

bot = KinokoBot()

@bot.event
async def on_message(msg: discord.Message):
    if not msg.author.bot and msg.guild:
        d = load_data()
        uid = str(msg.author.id)
        d.setdefault("msg_counts", {})[uid] = d["msg_counts"].get(uid, 0) + 1
        save_data(d)
    await bot.process_commands(msg)


@bot.tree.command(name="status", description="自分の役職と菌族ステータスを確認します")
async def status(interaction: discord.Interaction):
    u, lv = interaction.user, get_level(interaction)
    rnames = {4: "👑 オーナー", 3: "🛡️ 管理人", 2: "🔧 モデレーター", 1: "🍄 メンバー"}
    cnt = load_data().get("msg_counts", {}).get(str(u.id), 0)
    roles = " ".join([r.mention for r in u.roles if r.name != "@everyone"]) or "なし"
    embed = discord.Embed(title=f"🍄 {u.display_name} のステータス", color=0x32CD32)
    embed.set_thumbnail(url=u.display_avatar.url)
    embed.add_field(name="権限", value=rnames[lv], inline=True)
    embed.add_field(name="菌族ランク", value=f"{kinoko_rank(cnt)}（{cnt}発言）", inline=True)
    embed.add_field(name="役職・ロール", value=roles, inline=False)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="create_channel", description="【モデ以上】テキストチャンネル作成")
async def create_channel(interaction: discord.Interaction, name: str, category: discord.CategoryChannel = None):
    if get_level(interaction) < 2: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    ch = await interaction.guild.create_text_channel(name=name, category=category)
    await interaction.response.send_message(f"✅ {ch.mention} を作成しました！")

@bot.tree.command(name="edit_channel", description="【モデ以上】チャンネル名を変更")
async def edit_channel(interaction: discord.Interaction, channel: discord.TextChannel, new_name: str):
    if get_level(interaction) < 2: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    await channel.edit(name=new_name)
    await interaction.response.send_message(f"✅ チャンネル名を **{new_name}** に変更しました！")

@bot.tree.command(name="delete_channel", description="【モデ以上】チャンネルを削除（取り消し）")
async def delete_channel(interaction: discord.Interaction, channel: discord.TextChannel):
    if get_level(interaction) < 2: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    cname = channel.name
    await channel.delete()
    await interaction.response.send_message(f"🗑️ チャンネル **#{cname}** を削除しました！", ephemeral=True)

@bot.tree.command(name="create_category", description="【モデ以上】カテゴリー作成")
async def create_category(interaction: discord.Interaction, name: str):
    if get_level(interaction) < 2: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    cat = await interaction.guild.create_category(name=name)
    await interaction.response.send_message(f"✅ カテゴリー **{cat.name}** を作成しました！")

@bot.tree.command(name="delete_category", description="【モデ以上】カテゴリーを削除（取り消し）")
async def delete_category(interaction: discord.Interaction, category: discord.CategoryChannel):
    if get_level(interaction) < 2: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    cname = category.name
    await category.delete()
    await interaction.response.send_message(f"🗑️ カテゴリー **{cname}** を削除しました！", ephemeral=True)


@bot.tree.command(name="timeout", description="【管理人以上】メンバーをタイムアウト")
async def timeout_cmd(interaction: discord.Interaction, member: discord.Member, minutes: int, reason: str = "ルール違反"):
    if get_level(interaction) < 3: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    await member.timeout(timedelta(minutes=minutes), reason=reason)
    await interaction.response.send_message(f"🔇 {member.mention} を **{minutes}分** タイムアウトしました。")

@bot.tree.command(name="untimeout", description="【管理人以上】タイムアウトを解除（取り消し）")
async def untimeout_cmd(interaction: discord.Interaction, member: discord.Member):
    if get_level(interaction) < 3: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    await member.timeout(None)
    await interaction.response.send_message(f"🔊 {member.mention} のタイムアウトを解除しました！")

@bot.tree.command(name="ban", description="【管理人以上】メンバーをBAN")
async def ban_cmd(interaction: discord.Interaction, member: discord.Member, reason: str = "重大な違反"):
    if get_level(interaction) < 3: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    await member.ban(reason=reason)
    await interaction.response.send_message(f"🔨 **{member.display_name}** をBANしました。")

@bot.tree.command(name="unban", description="【管理人以上】ユーザーIDでBAN解除（取り消し）")
async def unban_cmd(interaction: discord.Interaction, user_id: str):
    if get_level(interaction) < 3: return await interaction.response.send_message("⛔ 権限不足", ephemeral=True)
    user = await bot.fetch_user(int(user_id))
    await interaction.guild.unban(user)
    await interaction.response.send_message(f"🕊️ **{user.name}** のBANを解除しました！")


@bot.tree.command(name="set_perm_role", description="【オーナー】モデと管理人のロールを設定")
async def set_perm_role(interaction: discord.Interaction, mod_role: discord.Role, admin_role: discord.Role):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    d = load_data()
    d["perm_roles"] = {"mod_id": mod_role.id, "admin_id": admin_role.id}
    save_data(d)
    await interaction.response.send_message(f"✅ 設定完了！モデ:{mod_role.mention} / 管理人:{admin_role.mention}", ephemeral=True)

@bot.tree.command(name="reset_perm_role", description="【オーナー】権限ロール設定をリセット")
async def reset_perm_role(interaction: discord.Interaction):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    d = load_data()
    d["perm_roles"] = {"mod_id": None, "admin_id": None}
    save_data(d)
    await interaction.response.send_message("🗑️ 権限ロール設定をリセットしました。", ephemeral=True)

@bot.tree.command(name="intro_panel", description="【オーナー】自己紹介パネルを設置")
async def intro_panel(interaction: discord.Interaction):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    embed = discord.Embed(title="🍄 菌族メンバー自己紹介パネル", description="下のボタンから自己紹介の作成・編集・取り消しができます！", color=0x32CD32)
    await interaction.response.send_message(embed=embed, view=IntroPanelView())

@bot.tree.command(name="guide_panel", description="【オーナー】AI攻略検索パネルを設置")
async def guide_panel(interaction: discord.Interaction):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    embed = discord.Embed(title="📖 キノコ伝説 AI攻略検索パネル", description="「レイドおすすめ職業」など知りたいことを検索するとAIが自動で回答します！", color=0x1E90FF)
    await interaction.response.send_message(embed=embed, view=GuidePanelView())

@bot.tree.command(name="notice_panel", description="【オーナー】お知らせ管理パネルを設置")
async def notice_panel(interaction: discord.Interaction):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    embed = discord.Embed(title="📢 お知らせ管理パネル（オーナー用）", description="お知らせの新規投稿・編集・削除ができます。", color=0xFFD700)
    await interaction.response.send_message(embed=embed, view=NoticePanelView())

@bot.tree.command(name="role_panel", description="【オーナー】職業ロール選択パネルを設置")
async def role_panel(interaction: discord.Interaction):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    embed = discord.Embed(title="🍄 職業ロール選択パネル", description="ボタンを押すとロールが付与・解除されます。", color=0x32CD32)
    await interaction.response.send_message(embed=embed, view=JobView())

@bot.tree.command(name="code_panel", description="【オーナー】交換コードパネルを設置")
async def code_panel(interaction: discord.Interaction):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    d = load_data()
    embed = discord.Embed(title="🍄 キノコ伝説 交換コード一覧", description="メニューから選ぶとコピー用コードが出ます！", color=0xFF8C00)
    for c in d.get("codes", []):
        embed.add_field(name=f"🔑 `{c['code']}`", value=c["reward"], inline=False)
    await interaction.response.send_message(embed=embed, view=CodeView())

@bot.tree.command(name="code_add", description="【オーナー】交換コードを追加")
async def code_add(interaction: discord.Interaction, code: str, reward: str):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    d = load_data()
    d.setdefault("codes", []).append({"code": code.strip(), "reward": reward.strip()})
    save_data(d)
    await interaction.response.send_message(f"✅ `{code}` を追加しました！", ephemeral=True)

@bot.tree.command(name="code_edit", description="【オーナー】交換コードの報酬内容を編集")
async def code_edit(interaction: discord.Interaction, code: str, new_reward: str):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    d = load_data()
    for c in d.get("codes", []):
        if c["code"].lower() == code.strip().lower():
            c["reward"] = new_reward.strip()
            save_data(d)
            return await interaction.response.send_message(f"✏️ `{code}` の報酬を編集しました！", ephemeral=True)
    await interaction.response.send_message("⚠️ コードが見つかりません。", ephemeral=True)

@bot.tree.command(name="code_del", description="【オーナー】交換コードを削除")
async def code_del(interaction: discord.Interaction, code: str):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    d = load_data()
    d["codes"] = [c for c in d.get("codes", []) if c["code"].lower() != code.strip().lower()]
    save_data(d)
    await interaction.response.send_message(f"🗑️ `{code}` を削除しました！", ephemeral=True)


@bot.tree.command(name="event_add", description="【オーナー】イベント5分前通知を追加")
async def event_add(interaction: discord.Interaction, name: str, day: str, time: str):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    if day not in ("毎日", "月", "火", "水", "木", "金", "土", "日"):
        return await interaction.response.send_message("⚠️ 曜日は `毎日` か `月〜日` で入力してね。", ephemeral=True)
    d = load_data()
    d.setdefault("events", []).append({"name": name, "day": day, "time": time, "channel_id": interaction.channel_id})
    save_data(d)
    await interaction.response.send_message(f"⏰ **【{name}】**（{day} {time}〜）を登録しました！")

@bot.tree.command(name="event_edit", description="【オーナー】登録済みイベントの曜日・時間を編集")
async def event_edit(interaction: discord.Interaction, number: int, day: str, time: str):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    d = load_data()
    if 1 <= number <= len(d.get("events", [])):
        d["events"][number - 1]["day"] = day
        d["events"][number - 1]["time"] = time
        save_data(d)
        return await interaction.response.send_message(f"✏️ {number}番のイベントを **{day} {time}** に変更しました！", ephemeral=True)
    await interaction.response.send_message("⚠️ 番号が見つかりません。", ephemeral=True)

@bot.tree.command(name="event_list", description="【オーナー】登録済みイベント一覧")
async def event_list(interaction: discord.Interaction):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    evs = load_data().get("events", [])
    if not evs: return await interaction.response.send_message("登録なし", ephemeral=True)
    txt = "\n".join([f"**{i+1}.** {e['name']}（{e['day']} {e['time']}）" for i, e in enumerate(evs)])
    await interaction.response.send_message(txt, ephemeral=True)

@bot.tree.command(name="event_del", description="【オーナー】イベント通知を削除")
async def event_del(interaction: discord.Interaction, number: int):
    if get_level(interaction) < 4: return await interaction.response.send_message("⛔ オーナー専用", ephemeral=True)
    d = load_data()
    if 1 <= number <= len(d.get("events", [])):
        rem = d["events"].pop(number - 1)
        save_data(d)
        return await interaction.response.send_message(f"🗑️ **{rem['name']}** を削除しました。", ephemeral=True)
    await interaction.response.send_message("⚠️ 番号が見つかりません。", ephemeral=True)

if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise ValueError("DISCORD_TOKEN が未設定です")
    bot.run(token)
