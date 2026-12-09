# -*- coding: utf-8 -*-
"""Фильтры: это заказ на программирование или нет."""
import re

# ================= GmodStore =================
# Слово -> вес. Ищется в названии (вес x2) и описании (вес x1, максимум 1 раз за слово).
CODE_KEYWORDS = {
    r"\blua\b": 3, r"\bglua\b": 3, r"\bcod(e|er|ers|ing)\b": 3, r"\bscript(s|er|ers|ing)?\b": 3,
    r"\bprogramm(er|ers|ing)\b": 3, r"\bdeveloper(s)?\b": 2, r"\bdev\b": 1,
    r"\baddon(s)?\b": 2, r"\bplugin(s)?\b": 2, r"\bmodule(s)?\b": 1,
    r"\bhud\b": 2, r"\bvgui\b": 3, r"\bderma\b": 3, r"\b(ui|gui)\b": 1, r"\bmenu\b": 1,
    r"\bgamemode\b": 2, r"\bschema\b": 2, r"\bhelix\b": 2, r"\bnutscript\b": 2,
    r"\bswep(s)?\b": 2, r"\bsent(s)?\b": 1, r"\bentit(y|ies)\b": 1, r"\bnet ?messages?\b": 3,
    r"\bsql(ite)?\b": 3, r"\bmysql(oo)?\b": 3, r"\bdatabase\b": 2, r"\bapi\b": 2,
    r"\bweb ?site\b": 1, r"\bweb\b": 1, r"\bphp\b": 3, r"\blaravel\b": 3, r"\bjavascript\b": 3,
    r"\bjs\b": 2, r"\btypescript\b": 3, r"\breact\b": 2, r"\bnode(\.?js)?\b": 2, r"\bpython\b": 3,
    r"\bhtml\b": 2, r"\bcss\b": 2, r"\bdiscord bot\b": 3, r"\bbot\b": 1,
    r"\bbug(s)?\b": 2, r"\bfix(es|ing)?\b": 1, r"\boptimi[sz]": 2, r"\bexploit(s)?\b": 1,
    r"\bconfig(ure|uration)?\b": 1, r"\bsystem\b": 1, r"\bdarkrp\b": 1, r"\bulx\b": 1,
    r"\bsam\b": 1, r"\binventory\b": 1, r"\bf4 ?menu\b": 2, r"\bscoreboard\b": 2,
    r"\bloading ?screen\b": 1, r"\bdonat(e|ion) (system|store)\b": 2, r"\bnpc(s)?\b": 1,
    r"\bnetworking\b": 2, r"\bbackend\b": 3, r"\bfrontend\b": 2, r"\bfull[- ]?stack\b": 3,
    r"\b(ui ?/? ?ux|uix|uiux)\b": 2, r"\bweapon ?base\b": 3, r"\bskill ?tree\b": 2,
    r"\bauction house\b": 2, r"\bclockwork\b": 2, r"\bscripter(s)?\b": 3,
}

# если в НАЗВАНИИ есть такие слова, категорию автора не учитываем (её часто ставят наугад)
STRONG_TITLE_RX = re.compile(r"\b(lua|glua|developer|dev|coder|programmer|scripter|script|helix|nutscript|"
                             r"clockwork|schema|plugin|hud|vgui|derma|ui ?/? ?ux|uiux|weapon ?base)\b")

NON_CODE_KEYWORDS = {
    r"\bmap(per|pers|ping|s)?\b": 3, r"\bhammer\b": 2, r"\bvmf\b": 3, r"\bbsp\b": 2,
    r"\bmodel(l)?(er|ers|ing)?\b": 3, r"\bplayer ?models?\b": 3, r"\bblender\b": 3, r"\btextur(e|es|ing)\b": 2,
    r"\brig(ging)?\b": 2, r"\banimat(or|ion|ions)\b": 2, r"\bsfm\b": 3, r"\btrailer\b": 3,
    r"\bvideo\b": 2, r"\bartwork\b": 2, r"\blogo(s)?\b": 3, r"\bbanner(s)?\b": 2, r"\bgraphic(s)?\b": 2,
    r"\bdesign(er)?\b": 1, r"\bpose\b": 2, r"\bposter\b": 2, r"\bthumbnail(s)?\b": 2,
    r"\badverti[sz]": 3, r"\bmarketing\b": 3, r"\bpromo(tion)?\b": 2,
    r"\bstaff\b": 2, r"\bmoderator(s)?\b": 2, r"\bmanager\b": 2, r"\bleadership\b": 2,
    r"\bsound(s)?\b": 1, r"\bmusic\b": 2, r"\bvoice\b": 2, r"\bmodels? port\b": 2,
}

CLOSED_RX = re.compile(r"\b(closed|job (is )?finish(ed)?|filled|taken|found( someone)?)\b", re.I)

CODE_CATEGORIES = {"hud": 2, "vgui": 2, "web": 2, "gamemode": 1, "ttt": 1, "prophunt": 1,
                   "loading screen": 1, "donation": 1, "darkrp": 0, "administration": 0}
NON_CODE_CATEGORIES = {"mapping": 3, "modelling": 3, "artwork": 3, "holiday": 0}


def score_gmod(title: str, description: str, category: str):
    """Возвращает (score, совпавшие слова за, совпавшие слова против)."""
    title_l = title.lower()
    desc_l = description.lower()
    plus, minus = [], []
    score = 0
    for rx, w in CODE_KEYWORDS.items():
        if re.search(rx, title_l):
            score += w * 2
            plus.append(re.search(rx, title_l).group(0))
        elif re.search(rx, desc_l):
            score += w
            plus.append(re.search(rx, desc_l).group(0))
    for rx, w in NON_CODE_KEYWORDS.items():
        if re.search(rx, title_l):
            score -= w * 2
            minus.append(re.search(rx, title_l).group(0))
        elif re.search(rx, desc_l):
            score -= w
            minus.append(re.search(rx, desc_l).group(0))
    cat = (category or "").lower()
    score += CODE_CATEGORIES.get(cat, 0) * 2
    if not STRONG_TITLE_RX.search(title_l):
        score -= NON_CODE_CATEGORIES.get(cat, 0) * 2
    return score, plus, minus


# ================= Форумы: Cfx.re (FiveM / RedM) и Roblox DevForum =================
# На форумах много постов "[FOR HIRE] я разработчик" и реклама серверов — их отсекаем.
FOR_HIRE_RX = re.compile(r"\bfor[\s-]*hire\b|\boffering\b|\bmy services\b|\bcommissions? (are )?open\b|"
                         r"\bavailable for (work|hire|commissions?)\b|\bportfolio\b", re.I)
CLOSED_FORUM_RX = re.compile(r"\[(closed|filled|found|done|taken)\]|\(closed\)|\bclosed\b|\bposition filled\b", re.I)
UNPAID_RX = re.compile(r"\bvolunteer(s|ing)?\b|\bunpaid\b|\bfor free\b|\btester(s)?\b|\bplaytest|\bqa\b", re.I)
DEV_WORDS = (r"dev(eloper)?s?|scripter(s)?|programmer(s)?|coder(s)?|lua|luau|script(s|ing)?|programming|coding|"
             r"framework|esx|qb-?core|qbox|ox_\w+|vorp|rsg|redem(:rp)?|nui|react|javascript|typescript|backend|c#")
DEV_RX = re.compile(r"\b(" + DEV_WORDS + r")\b", re.I)
HIRE_PHRASE_RX = re.compile(r"\b(hiring|looking for|seeking|searching for|need(ed|s)?|wanted|recruit(ing)?|"
                            r"require[sd]?|in search of|commission(ing)?)\b[^.\n!?]{0,70}?\b(" + DEV_WORDS + r")\b"
                            r"|\b(" + DEV_WORDS + r")\b[^.\n!?]{0,25}?\b(wanted|needed|required)\b", re.I)
PAID_RX = re.compile(r"\$|€|£|\busd\b|\beur\b|\brobux\b|\bR\$|\bpaid\b|\bpay(ment|ing|s)?\b|\bbudget\b|"
                     r"\bcompensat|\bsalary\b|\bper hour\b|/hr\b|\bhourly\b|\bcommission\b", re.I)
NO_PAY_RX = re.compile(r"\bpay(ment)? (is )?not guaranteed\b|\bno (upfront )?pay(ment)?\b|\bunpaid\b|"
                       r"\b(rev(enue)?[ -]?share|percentage|%) only\b|\bonly (rev(enue)?[ -]?share|percentage|%)\b|"
                       r"\bpaid (later|once the game|when the game)", re.I)
MONEY_RX = re.compile(r"(\$\s?\d[\d,.]*\s?k?(\s?(-|–|to)\s?\$?\s?\d[\d,.]*\s?k?)?(\s?(/|per)\s?(hr|hour|h|month|mo|week))?"
                      r"|\d[\d,.]*\s?k?\s?(usd|eur|€|£|robux|r\$)"
                      r"|€\s?\d[\d,.]*|£\s?\d[\d,.]*)", re.I)


def score_forum(title: str, description: str, tags=()):
    """Возвращает (ok, причина/совпадения)."""
    t = title
    d = description[:3000]
    if FOR_HIRE_RX.search(t):
        return False, "предлагает услуги (for hire)"
    if CLOSED_FORUM_RX.search(t):
        return False, "закрыт"
    if UNPAID_RX.search(t) or any(x in ("volunteer", "tester", "testing", "qa", "betatesters") for x in tags):
        return False, "бесплатно / тестировщики"
    tag_dev = any(x in ("scripting", "scripter", "programmer", "programming", "developers", "development",
                        "fivem-scripts", "customscripts", "lua") for x in tags)
    dev_in_title = bool(DEV_RX.search(t))
    hire = HIRE_PHRASE_RX.search(t) or HIRE_PHRASE_RX.search(d)
    if not (hire or (dev_in_title and re.search(r"\b(hiring|looking|need|wanted|seeking|recruit)", t, re.I))):
        return False, "нет запроса на разработчика"
    if not (dev_in_title or tag_dev or hire):
        return False, "не про код"
    if not PAID_RX.search(t + " " + d):
        return False, "оплата не упомянута"
    if NO_PAY_RX.search(t + " " + d):
        return False, "оплата не гарантирована / только % от дохода"
    return True, (hire.group(0) if hire else t)[:80]


def money_from_text(text: str) -> str:
    m = MONEY_RX.search(text or "")
    return m.group(0).strip() if m else ""


# ================= Русские биржи (Kwork, FL.ru) =================
# В разделе "программирование" там всё подряд (1С, сайты, боты). По умолчанию оставляем игровое.
GAME_RX = re.compile(
    r"\b(видео|мини)?игр|\bgame|майнкрафт|minecraft|плагин|\bмод(ы|ов|а|ом|ами|у)?\b|модпак|"
    r"fivem|\bgta|\bгта|rage ?mp|ragemp|alt:?v|\bsamp\b|\bсамп\b|\bcrmp\b|\bкрмп\b|\bmta\b|redm|"
    r"roblox|роблокс|\brust\b|\bраст\b|garry|gmod|гмод|unity|юнити|unreal|godot|\blua\b|\bluau\b|\bлуа\b|"
    r"discord|дискорд|\bsteam|cs ?2|counter[- ]strike|\bкс ?2|sourcemod|amx ?mod|\bdota|\bдота|"
    r"hytale|хайтейл|s&box|sbox|spigot|paper ?mc|bukkit|forge|fabric|\bmcpe\b|\bsa-?mp\b",
    re.I)


def score_ru(title: str, description: str, mode: str = "games"):
    if mode == "all":
        return True, ""
    if re.search(r"\b1[сc]\b|битрикс|bitrix|amocrm|wordpress|\bwp\b", title, re.I):
        return False, "1С/CRM/CMS"
    m = GAME_RX.search(title) or GAME_RX.search(description[:2000])
    return (True, m.group(0)) if m else (False, "не игровое")
