import json, os
from astrbot.api.event import filter, AstrMessageEvent
from astrbot.api.star import Context, Star, register
from astrbot.api import logger
from astrbot.api.all import *

DATA_FILE = os.path.join(os.path.dirname(__file__), "help_data.json")
DEFAULT_MENU = {"main": {}}

def load_data():
    if not os.path.exists(DATA_FILE):
        return DEFAULT_MENU.copy()
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

@register(name="helplist", author="NWANGUE", version="1.0.0", desc="可编辑的帮助菜单系统")
class HelpListPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)
        if not os.path.exists(DATA_FILE):
            save_data(DEFAULT_MENU)

    # ========== 核心命令 /help ==========
    @filter.command("help")
    async def help_handler(self, event: AstrMessageEvent):
        """
        框架已将 /help 去掉，event.message_str 可能为：
        - ""            → 主菜单
        - "manage ..."  → 管理
        - "help astrbot" → 需要去掉开头多余的 "help "
        - "astrbot"      → 直接子菜单
        """
        raw = event.message_str.strip()

        # 如果 raw 以 "help " 开头，说明是 /help 后面跟了真正的参数，去掉开头的 "help "
        if raw.lower().startswith("help "):
            raw = raw[5:].strip()
        # 如果 raw 就是单独的 "help"（即用户输入了 /help），处理为空 → 主菜单
        elif raw.lower() == "help":
            raw = ""

        # 无参数 → 主菜单
        if not raw:
            async for m in self._show_main_menu(event):
                yield m
            return

        parts = raw.split()
        first = parts[0].lower()

        # 管理模式
        if first == "manage":
            async for m in self._handle_manage(event, parts[1:]):
                yield m
            return

        # 再次防止用户输入类似 "/help help something" 的边界情况
        if first == "help":
            yield event.plain_result(
                "💡 直接发送 /help 即可查看主菜单。\n"
                "若要查看某个分类的详情，请使用 `/help <分类名>`，例如 `/help astrbot`。"
            )
            return

        # 子菜单查询
        async for m in self._show_sub_menu(event, first):
            yield m

    # ---------- 显示菜单 ----------
    async def _show_main_menu(self, event: AstrMessageEvent):
        data = load_data()
        mains = data.get("main", {})
        if not mains:
            yield event.plain_result("📭 帮助菜单暂无内容，请联系管理员添加。")
            return
        lines = ["📚 **帮助菜单**\n"]
        for idx, (title, info) in enumerate(mains.items(), 1):
            desc = info.get("desc", "无描述")
            sub_count = len(info.get("subs", {}))
            lines.append(f"{idx}. {title}  —  {desc}  （{sub_count} 条详情）")
        lines.append("\n✅ 回复 `/help 分类名` 查看详细帮助。")
        lines.append('💡 例如：`/help astrbot`')
        yield event.plain_result("\n".join(lines))

    async def _show_sub_menu(self, event: AstrMessageEvent, main_title: str):
        data = load_data()
        main_info = data.get("main", {}).get(main_title)
        if not main_info:
            yield event.plain_result(f"❌ 未找到名为「{main_title}」的帮助分类。")
            return
        subs = main_info.get("subs", {})
        if not subs:
            yield event.plain_result(f"📭 {main_title} 下暂无详细说明。")
            return
        lines = [f"📖 **{main_title}** 详细帮助"]
        for sub_title, sub_desc in subs.items():
            lines.append(f"▸ /{sub_title}：{sub_desc}")
        yield event.plain_result("\n".join(lines))

    # ---------- 管理部分 ----------
    def _is_admin(self, event): return event.is_admin()

    async def _handle_manage(self, event, args):
        if not args:
            yield event.plain_result(
                "🛠️ **帮助菜单管理命令**\n"
                "/help manage add main <分类名> <描述>\n"
                "/help manage add sub <分类名> <条目名> <描述>\n"
                "/help manage del main <分类名>\n"
                "/help manage del sub <分类名> <条目名>\n"
                "/help manage edit main <分类名> <新描述>\n"
                "/help manage edit sub <分类名> <条目名> <新描述>\n"
                "/help manage rename main <旧分类名> <新分类名>\n"
                "/help manage rename sub <分类名> <旧条目名> <新条目名>"
            )
            return
        action = args[0].lower()
        if action not in ("add","del","edit","rename"):
            yield event.plain_result("❌ 未知管理操作，输入 /help manage 查看帮助。")
            return
        if not self._is_admin(event):
            yield event.plain_result("⛔ 此操作仅限管理员使用。")
            return
        if action == "add":
            async for m in self._manage_add(event, args[1:]): yield m
        elif action == "del":
            async for m in self._manage_del(event, args[1:]): yield m
        elif action == "edit":
            async for m in self._manage_edit(event, args[1:]): yield m
        elif action == "rename":
            async for m in self._manage_rename(event, args[1:]): yield m

    # ---- 增删改实现 ----
    async def _manage_add(self, event, args):
        if len(args) < 2:
            yield event.plain_result("❌ 用法：add main <分类名> <描述>  或  add sub <分类名> <条目名> <描述>"); return
        target = args[0].lower()
        if target not in ("main","sub"):
            yield event.plain_result("❌ 第一个参数必须是 main 或 sub。"); return
        data = load_data()
        if target == "main":
            if len(args) < 3:
                yield event.plain_result("❌ 用法：add main <分类名> <描述>"); return
            title, desc = args[1], " ".join(args[2:])
            if title in data["main"]:
                yield event.plain_result(f"❌ 分类「{title}」已存在。"); return
            data["main"][title] = {"desc": desc, "subs": {}}
            save_data(data)
            yield event.plain_result(f"✅ 已添加主分类「{title}」。")
        else:
            if len(args) < 4:
                yield event.plain_result("❌ 用法：add sub <分类名> <条目名> <描述>"); return
            mtitle, stitle, desc = args[1], args[2], " ".join(args[3:])
            if mtitle not in data["main"]:
                data["main"][mtitle] = {"desc": "（自动创建）", "subs": {}}
                save_data(data)
                yield event.plain_result(f"⚠️ 主分类「{mtitle}」不存在，已自动创建。")
            if stitle in data["main"][mtitle]["subs"]:
                yield event.plain_result(f"❌ 条目「{stitle}」已存在。"); return
            data["main"][mtitle]["subs"][stitle] = desc
            save_data(data)
            yield event.plain_result(f"✅ 已在「{mtitle}」下添加条目「{stitle}」。")

    async def _manage_del(self, event, args):
        if len(args) < 2:
            yield event.plain_result("❌ 用法：del main <分类名>  或  del sub <分类名> <条目名>"); return
        target = args[0].lower()
        if target not in ("main","sub"):
            yield event.plain_result("❌ 第一个参数必须是 main 或 sub。"); return
        data = load_data()
        if target == "main":
            title = args[1]
            if title not in data["main"]:
                yield event.plain_result(f"❌ 分类「{title}」不存在。"); return
            del data["main"][title]; save_data(data)
            yield event.plain_result(f"🗑️ 已删除分类「{title}」。")
        else:
            if len(args) < 3:
                yield event.plain_result("❌ 用法：del sub <分类名> <条目名>"); return
            mtitle, stitle = args[1], args[2]
            if mtitle not in data["main"]:
                yield event.plain_result(f"❌ 分类「{mtitle}」不存在。"); return
            subs = data["main"][mtitle].get("subs",{})
            if stitle not in subs:
                yield event.plain_result(f"❌ 条目「{stitle}」不存在。"); return
            del subs[stitle]; save_data(data)
            yield event.plain_result(f"🗑️ 已从「{mtitle}」删除条目「{stitle}」。")

    async def _manage_edit(self, event, args):
        if len(args) < 3:
            yield event.plain_result("❌ 用法：edit main <分类名> <新描述>  或  edit sub <分类名> <条目名> <新描述>"); return
        target = args[0].lower()
        if target not in ("main","sub"):
            yield event.plain_result("❌ 第一个参数必须是 main 或 sub。"); return
        data = load_data()
        if target == "main":
            title, newd = args[1], " ".join(args[2:])
            if title not in data["main"]:
                yield event.plain_result(f"❌ 分类「{title}」不存在。"); return
            data["main"][title]["desc"] = newd; save_data(data)
            yield event.plain_result(f"✏️ 分类「{title}」描述已更新。")
        else:
            if len(args) < 4:
                yield event.plain_result("❌ 用法：edit sub <分类名> <条目名> <新描述>"); return
            mtitle, stitle, newd = args[1], args[2], " ".join(args[3:])
            if mtitle not in data["main"]:
                yield event.plain_result(f"❌ 分类「{mtitle}」不存在。"); return
            subs = data["main"][mtitle].get("subs",{})
            if stitle not in subs:
                yield event.plain_result(f"❌ 条目「{stitle}」不存在。"); return
            subs[stitle] = newd; save_data(data)
            yield event.plain_result(f"✏️ 条目「{stitle}」描述已更新。")

    async def _manage_rename(self, event, args):
        if len(args) < 3:
            yield event.plain_result("❌ 用法：rename main <旧分类名> <新分类名>  或  rename sub <分类名> <旧条目名> <新条目名>"); return
        target = args[0].lower()
        if target not in ("main","sub"):
            yield event.plain_result("❌ 第一个参数必须是 main 或 sub。"); return
        data = load_data()
        if target == "main":
            old, new = args[1], args[2]
            if old not in data["main"]:
                yield event.plain_result(f"❌ 分类「{old}」不存在。"); return
            if new in data["main"]:
                yield event.plain_result(f"❌ 新分类名「{new}」已存在。"); return
            data["main"][new] = data["main"].pop(old); save_data(data)
            yield event.plain_result(f"🔄 已重命名「{old}」→「{new}」。")
        else:
            if len(args) < 4:
                yield event.plain_result("❌ 用法：rename sub <分类名> <旧条目名> <新条目名>"); return
            mtitle, oldsub, newsub = args[1], args[2], args[3]
            if mtitle not in data["main"]:
                yield event.plain_result(f"❌ 分类「{mtitle}」不存在。"); return
            subs = data["main"][mtitle].get("subs",{})
            if oldsub not in subs:
                yield event.plain_result(f"❌ 条目「{oldsub}」不存在。"); return
            if newsub in subs:
                yield event.plain_result(f"❌ 新条目名「{newsub}」已存在。"); return
            subs[newsub] = subs.pop(oldsub); save_data(data)
            yield event.plain_result(f"🔄 已重命名条目「{oldsub}」→「{newsub}」（位于「{mtitle}」）。")