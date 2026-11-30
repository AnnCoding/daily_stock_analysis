# -*- coding: utf-8 -*-
"""
===================================
股票代码与名称映射
===================================

Shared stock code -> name mapping, used by analyzer, data_provider, and name_to_code_resolver.
"""

from __future__ import annotations

import re
from typing import Dict, Tuple

# Stock code -> name mapping (common stocks)
STOCK_NAME_MAP = {
    # === A-shares ===
    "600519": "贵州茅台",
    "000001": "平安银行",
    "300750": "宁德时代",
    "002594": "比亚迪",
    "600036": "招商银行",
    "601318": "中国平安",
    "000858": "五粮液",
    "600276": "恒瑞医药",
    "601012": "隆基绿能",
    "002475": "立讯精密",
    "300059": "东方财富",
    "002415": "海康威视",
    "600900": "长江电力",
    "601166": "兴业银行",
    "600028": "中国石化",
    "600030": "中信证券",
    "600031": "三一重工",
    "600050": "中国联通",
    "600104": "上汽集团",
    "600111": "北方稀土",
    "600150": "中国船舶",
    "600309": "万华化学",
    "600406": "国电南瑞",
    "600690": "海尔智家",
    "600760": "中航沈飞",
    "600809": "山西汾酒",
    "600887": "伊利股份",
    "600930": "华电新能",
    "601088": "中国神华",
    "601127": "赛力斯",
    "601211": "国泰海通",
    "601225": "陕西煤业",
    "601288": "农业银行",
    "601328": "交通银行",
    "601398": "工商银行",
    "601601": "中国太保",
    "601628": "中国人寿",
    "601658": "邮储银行",
    "601668": "中国建筑",
    "601728": "中国电信",
    "601816": "京沪高铁",
    "601857": "中国石油",
    "601888": "中国中免",
    "601899": "紫金矿业",
    "601919": "中远海控",
    "601985": "中国核电",
    "601988": "中国银行",
    "603019": "中科曙光",
    "603259": "药明康德",
    "603501": "豪威集团",
    "603993": "洛阳钼业",
    "688008": "澜起科技",
    "688012": "中微公司",
    "688041": "海光信息",
    "688111": "金山办公",
    "688256": "寒武纪",
    "688981": "中芯国际",
    # === A-share ETFs (6-digit) ===
    "159915": "创业板ETF",
    "510300": "沪深300ETF",
    "510050": "上证50ETF",
    "510500": "中证500ETF",
    "512100": "中证1000ETF",
    "588000": "科创50ETF",
    "510880": "红利ETF",
    "512890": "红利低波ETF",
    "513100": "纳指ETF",
    "513500": "标普500ETF",
    "513050": "中概互联ETF",
    "513180": "恒生科技ETF",
    "512480": "半导体ETF",
    "512880": "证券ETF",
    "512690": "酒ETF",
    "512010": "医药ETF",
    "512660": "军工ETF",
    "515790": "光伏ETF",
    "518880": "黄金ETF",
    # === US stocks ===
    "AAPL": "苹果",
    "TSLA": "特斯拉",
    "MSFT": "微软",
    "GOOGL": "谷歌A",
    "GOOG": "谷歌C",
    "AMZN": "亚马逊",
    "NVDA": "英伟达",
    "META": "Meta",
    "AMD": "AMD",
    "INTC": "英特尔",
    "BABA": "阿里巴巴",
    "PDD": "拼多多",
    "JD": "京东",
    "BIDU": "百度",
    "NIO": "蔚来",
    "XPEV": "小鹏汽车",
    "LI": "理想汽车",
    "COIN": "Coinbase",
    "MSTR": "MicroStrategy",
    # === HK stocks (5-digit) ===
    "00700": "腾讯控股",
    "03690": "美团",
    "01810": "小米集团",
    "09988": "阿里巴巴",
    "09618": "京东集团",
    "09888": "百度集团",
    "01024": "快手",
    "00981": "中芯国际",
    "02015": "理想汽车",
    "09868": "小鹏汽车",
    "00005": "汇丰控股",
    "01299": "友邦保险",
    "00941": "中国移动",
    "00883": "中国海洋石油",
    "02382": "舜宇光学",
    "01347": "华虹半导体",
    "00002": "中电控股",
    "00003": "香港中华煤气",
    "00006": "电能实业",
    "00011": "恒生银行",
    "00012": "恒基兆业地产",
    "00016": "新鸿基地产",
    "00017": "新世界发展",
    "00019": "太古股份公司A",
    "00027": "银河娱乐",
    "00066": "港铁公司",
    "00101": "恒隆地产",
    "00135": "昆仑能源",
    "00175": "吉利汽车",
    "00177": "江苏宁沪高速公路",
    "00241": "阿里健康",
    "00267": "中信股份",
    "00288": "WH GROUP",
    "00293": "国泰航空",
    "00354": "中国软件国际",
    "00384": "中国燃气",
    "00386": "中国石油化工",
    "00669": "创科实业",
    "00688": "中国海外发展",
    "00762": "中国联通",
    "00788": "中国铁塔",
    "00823": "领展房产基金",
    "00836": "华润电力",
    "00857": "中国石油股份",
    "00868": "信义玻璃",
    "00939": "建设银行",
    "00960": "龙湖集团",
    "00968": "信义光能",
    "00998": "中信银行",
    "01024": "快手",
    "01044": "恒安国际",
    "01066": "威高股份",
    "01088": "中国神华",
    "01109": "华润置地",
    "01113": "长城汽车",
    "01177": "中国生物制药",
    "01200": " Carnival",
    "01288": "农业银行",
    "01398": "工商银行",
    "01448": "福寿园",
    "01548": "金斯瑞生物科技",
    "01658": "邮储银行",
    "01876": "百威亚太",
    "01898": "中煤能源",
    "01919": "中远海控",
    "02018": "瑞声科技",
    "02039": "润米科技",
    "02202": "万科企业",
    "02208": "汇量科技",
    "02269": "药明生物",
    "02313": "申洲国际",
    "02318": "中国平安H",
    "02331": "李宁",
    "02333": "长城汽车",
    "02382": "舜宇光学",
    "02388": "中银香港",
    "02628": "中国人寿",
    "02688": "新奥能源",
    "02899": "紫金矿业",
    "03968": "招商银行H",
    "03988": "中国银行",
    "06030": "中信证券",
    "06618": "京东健康",
    "06690": "海尔智家H",
    "06862": "海底捞",
    "09626": "哔哩哔哩",
    "09698": "万国数据",
    "09878": "汇通达",
    "09999": "网易",
}


# ---------------------------------------------------------------------------
# Foreign-ticker English identity map (sibling of STOCK_NAME_MAP)
# ---------------------------------------------------------------------------
# Issue #2026: when STOCK_NAME_MAP maps a US/HK ticker to a Chinese display
# name (e.g. AAPL -> 苹果), ``SearchService._company_identity_terms`` cannot
# derive an English alias from that Chinese name, so English news headlines
# like "Apple reports earnings beat" never score as ``direct_company_news``.
#
# This map is the single source of truth for the English company identity
# (legal name + common media short form) of every foreign ticker currently
# mapped to Chinese by STOCK_NAME_MAP. The alias list per ticker is a tuple,
# ordered from most-specific (legal name) to least-specific (media short name)
# so callers can pick the granularity they need.
#
# Constraint (enforced by the assert below): the keys of this map are a subset
# of the foreign-ticker keys of STOCK_NAME_MAP. Adding an English alias for a
# ticker requires the ticker to already exist in STOCK_NAME_MAP, so the two
# maps cannot drift — exactly the single-source-of-truth property demanded by
# issue #2026 ("alias 来源建议不要再复制一份静态映射").
#
# Note: tickers map to a *tuple* of English names rather than a single legal
# name. ``_company_identity_terms`` only strips one legal suffix layer, so it
# cannot synthesise the common media short names ("Apple", "Amazon", "Google",
# "Alibaba", "Tencent", "Pinduoduo", "Xiaomi", ...) that journalists actually
# use in headlines. Encoding those short names explicitly here is the contract
# massif-01 asked for on PR #2047 ("将搜索 identity 建模为真实 alias 集, 不要
# 继续给 suffix stripping 堆启发式规则").
STOCK_ENGLISH_NAME_MAP: Dict[str, Tuple[str, ...]] = {
    # === US stocks ===
    "AAPL": ("Apple Inc.", "Apple"),
    "TSLA": ("Tesla, Inc.", "Tesla"),
    "MSFT": ("Microsoft Corporation", "Microsoft"),
    "GOOGL": ("Alphabet Inc.", "Google"),
    "GOOG": ("Alphabet Inc.", "Google"),
    "AMZN": ("Amazon.com, Inc.", "Amazon"),
    "NVDA": ("NVIDIA Corporation", "NVIDIA"),
    "META": ("Meta Platforms, Inc.", "Meta"),
    "AMD": ("Advanced Micro Devices, Inc.", "AMD"),
    "INTC": ("Intel Corporation", "Intel"),
    "BABA": ("Alibaba Group Holding Limited", "Alibaba"),
    "PDD": ("PDD Holdings Inc.", "Pinduoduo"),
    "JD": ("JD.com, Inc.", "JD.com"),
    "BIDU": ("Baidu, Inc.", "Baidu"),
    "NIO": ("NIO Inc.", "NIO"),
    "XPEV": ("XPeng Inc.", "XPeng"),
    "LI": ("Li Auto Inc.", "Li Auto"),
    "COIN": ("Coinbase Global, Inc.", "Coinbase"),
    "MSTR": ("MicroStrategy Incorporated", "MicroStrategy"),
    # === HK stocks (5-digit) ===
    "00700": ("Tencent Holdings", "Tencent"),
    "03690": ("Meituan",),
    "01810": ("Xiaomi Corporation", "Xiaomi"),
    "09988": ("Alibaba Group Holding", "Alibaba"),
    "09618": ("JD.com",),
    "09888": ("Baidu Inc.", "Baidu"),
    "01024": ("Kuaishou Technology", "Kuaishou"),
    "00981": ("SMIC",),
    "02015": ("Li Auto Inc.", "Li Auto"),
    "09868": ("XPeng Inc.", "XPeng"),
    "00005": ("HSBC Holdings", "HSBC"),
    "01299": ("AIA Group", "AIA"),
    "00941": ("China Mobile",),
    "00883": ("CNOOC",),
    "02382": ("Sunny Optical Technology", "Sunny Optical"),
    "01347": ("Hua Hong Semiconductor", "Hua Hong"),
    "00002": ("CLP Holdings", "CLP"),
    "00003": ("The Hong Kong and China Gas Company", "Towngas"),
    "00006": ("Power Assets Holdings", "Power Assets"),
    "00011": ("Hang Seng Bank",),
    "00012": ("Henderson Land Development", "Henderson Land"),
    "00016": ("Sun Hung Kai Properties", "SHKP"),
    "00017": ("New World Development",),
    "00019": ("Swire Pacific Limited", "Swire Pacific"),
    "00027": ("Galaxy Entertainment Group", "Galaxy Entertainment"),
    "00066": ("MTR Corporation", "MTR"),
    "00101": ("Hang Lung Properties", "Hang Lung"),
    "00135": ("Kunlun Energy Company", "Kunlun Energy"),
    "00175": ("Geely Automobile Holdings", "Geely"),
    "00177": ("Jiangsu Expressway Company", "Jiangsu Expressway"),
    "00241": ("Alibaba Health Information Technology", "Alibaba Health"),
    "00267": ("CITIC Limited", "CITIC"),
    "00288": ("WH Group Limited", "WH Group"),
    "00293": ("Cathay Pacific Airways", "Cathay Pacific"),
    "00354": ("Chinasoft International",),
    "00384": ("China Gas Holdings", "China Gas"),
    "00386": ("China Petroleum & Chemical Corporation", "Sinopec"),
    "00669": ("Techtronic Industries", "TTI"),
    "00688": ("China Overseas Land & Investment", "COLI"),
    "00762": ("China Unicom",),
    "00788": ("China Tower Corporation", "China Tower"),
    "00823": ("Link Real Estate Investment Trust", "Link REIT"),
    "00836": ("China Resources Power", "CR Power"),
    "00857": ("PetroChina Company", "PetroChina"),
    "00868": ("Xinyi Glass Holdings", "Xinyi Glass"),
    "00939": ("China Construction Bank", "CCB"),
    "00960": ("Longfor Group Holdings", "Longfor"),
    "00968": ("Xinyi Solar Holdings", "Xinyi Solar"),
    "00998": ("China CITIC Bank", "CITIC Bank"),
    "01044": ("Hengan International Group", "Hengan"),
    "01066": ("Shandong Weigao Group Medical Polymer", "Weigao"),
    "01088": ("China Shenhua Energy", "China Shenhua"),
    "01109": ("China Resources Land", "CR Land"),
    "01113": ("CK Asset Holdings", "CK Asset"),
    "01177": ("Sino Biopharmaceutical",),
    "01200": ("Midland Holdings",),
    "01288": ("Agricultural Bank of China", "ABC"),
    "01398": ("Industrial and Commercial Bank of China", "ICBC"),
    "01448": ("Fu Shou Yuan International Group", "Fu Shou Yuan"),
    "01548": ("GenScript Biotech Corporation", "GenScript"),
    "01658": ("Postal Savings Bank of China", "PSBC"),
    "01876": ("Budweiser Brewing Company APAC", "Budweiser APAC"),
    "01898": ("China Coal Energy", "China Coal"),
    "01919": ("COSCO SHIPPING Holdings", "COSCO Shipping"),
    "02018": ("AAC Technologies Holdings", "AAC Technologies"),
    "02039": ("China International Marine Containers", "CIMC"),
    "02202": ("China Vanke", "Vanke"),
    "02208": ("Goldwind Science & Technology", "Goldwind"),
    "02269": ("WuXi Biologics",),
    "02313": ("Shenzhou International Group", "Shenzhou International"),
    "02318": ("Ping An Insurance", "Ping An"),
    "02331": ("Li Ning Company", "Li Ning"),
    "02333": ("Great Wall Motor",),
    "02388": ("BOC Hong Kong", "BOCHK"),
    "02628": ("China Life Insurance", "China Life"),
    "02688": ("ENN Energy Holdings", "ENN Energy"),
    "02899": ("Zijin Mining Group", "Zijin Mining"),
    "03968": ("China Merchants Bank", "CMB"),
    "03988": ("Bank of China", "BOC"),
    "06030": ("CITIC Securities",),
    "06618": ("JD Health International", "JD Health"),
    "06690": ("Haier Smart Home", "Haier"),
    "06862": ("Haidilao International Holding", "Haidilao"),
    "09626": ("Bilibili Inc.", "Bilibili"),
    "09698": ("GDS Holdings", "GDS"),
    "09878": ("Huitongda Network", "Huitongda"),
    "09999": ("NetEase, Inc.", "NetEase"),
}


def _assert_foreign_english_map_invariant() -> None:
    """Verify STOCK_ENGLISH_NAME_MAP keys ⊆ foreign-ticker keys of STOCK_NAME_MAP."""
    foreign_keys_in_name_map = {
        code for code in STOCK_NAME_MAP
        if not (code.isdigit() and len(code) == 6)  # exclude A-shares
    }
    english_keys = set(STOCK_ENGLISH_NAME_MAP)
    extra = english_keys - foreign_keys_in_name_map
    missing = foreign_keys_in_name_map - english_keys
    if extra or missing:
        raise AssertionError(
            f"STOCK_ENGLISH_NAME_MAP drift detected: "
            f"extra={sorted(extra)}, missing={sorted(missing)}; "
            f"every foreign-ticker key in STOCK_NAME_MAP must have an English "
            f"alias entry here, and no foreign English entry may target a "
            f"ticker absent from STOCK_NAME_MAP."
        )


_assert_foreign_english_map_invariant()


_US_BASE_TICKER_RE = re.compile(r"^[A-Z]{1,5}(?:[.-][A-Z]{1,2})?$")
_US_EXCHANGE_SUFFIXES = (".NASDAQ", ".NYSE", ".AMEX", ".ARCA", ".US", ".N", ".O", ".A")
_CONTAINS_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _canonical_code_identity(value: str) -> tuple[str, str] | None:
    """Return market-scoped canonical identity for stock code alias comparisons."""
    upper = (value or "").strip().upper()
    if not upper:
        return None
    if upper.startswith("HK") and not upper.startswith("HK.") and upper[2:].isdigit() and 1 <= len(upper[2:]) <= 5:
        return ("hk", upper[2:].zfill(5))
    if upper.endswith(".HK") and upper[:-3].isdigit() and 1 <= len(upper[:-3]) <= 5:
        return ("hk", upper[:-3].zfill(5))
    for prefix in ("SH", "SZ", "BJ"):
        if upper.startswith(prefix) and len(upper) == 8 and upper[2:].isdigit():
            return ("cn", upper[2:])
    for suffix in (".SH", ".SZ", ".BJ", ".SS"):
        if upper.endswith(suffix) and len(upper) == 6 + len(suffix) and upper[:-len(suffix)].isdigit():
            return ("cn", upper[:-len(suffix)])
    if upper.isdigit() and len(upper) == 6:
        return ("cn", upper)
    for suffix in _US_EXCHANGE_SUFFIXES:
        if upper.endswith(suffix):
            base = upper[: -len(suffix)]
            if _US_BASE_TICKER_RE.fullmatch(base):
                return ("us", base.replace(".", "-"))
    if _US_BASE_TICKER_RE.fullmatch(upper):
        return ("us", upper.replace(".", "-"))
    return None


def _is_equivalent_code_alias(candidate: str, stock_code: str) -> bool:
    """Detect whether a returned label is merely another spelling of the same ticker."""
    cand_upper = (candidate or "").strip().upper()
    code_upper = (stock_code or "").strip().upper()
    if not cand_upper or not code_upper:
        return False
    cand_id = _canonical_code_identity(cand_upper)
    code_id = _canonical_code_identity(code_upper)
    if cand_id and code_id and cand_id == code_id:
        return True
    # Bare 4-5 digit string echoing an HK numeric code (e.g. "02142" for HK02142).
    if code_id and code_id[0] == "hk" and cand_upper.isdigit() and 1 <= len(cand_upper) <= 5:
        return cand_upper.zfill(5) == code_id[1]
    return False


def canonicalize_foreign_stock_code(stock_code: str) -> str:
    """Canonicalize a foreign ticker to the form used as keys in
    STOCK_NAME_MAP / STOCK_ENGLISH_NAME_MAP.

    Single canonical boundary for ``bare`` / ``prefix`` / ``suffix`` forms:

        ``AAPL``        -> ``AAPL``
        ``AAPL.US``     -> ``AAPL``
        ``AAPL.N``      -> ``AAPL``   (NYSE suffix)
        ``AAPL.O``      -> ``AAPL``   (NASDAQ suffix)
        ``00700``       -> ``00700``
        ``00700.HK``    -> ``00700``
        ``HK00700``     -> ``00700``

    A-share codes (``600519``, ``600519.SH``) and unknown forms return the
    uppercased stripped input unchanged. Callers that need to detect
    foreign-ness should call ``SearchService._is_foreign_stock`` (which now
    honours prefix/suffix forms) or check membership of the returned canonical
    key against STOCK_ENGLISH_NAME_MAP.
    """
    code = (stock_code or "").strip().upper()
    if not code:
        return ""
    # US exchange suffixes: .NASDAQ / .NYSE / .AMEX / .ARCA / .US / .N / .O / .A on non-numeric US bases
    for suffix in _US_EXCHANGE_SUFFIXES:
        if code.endswith(suffix):
            base = code[: -len(suffix)]
            if _US_BASE_TICKER_RE.fullmatch(base):
                return base
            return code
    # HK prefix: ``HK00700`` (7 chars: HK + 5 digits)
    if code.startswith("HK") and len(code) == 7 and code[2:].isdigit():
        return code[2:]
    # HK suffix: ``00700.HK``
    if code.endswith(".HK") and code[: -len(".HK")].isdigit():
        return code[: -len(".HK")]
    return code


def foreign_stock_english_aliases(stock_code: str, stock_name: str) -> Tuple[str, ...]:
    """Return English identity aliases for a foreign ticker whose
    pipeline-supplied ``stock_name`` (from STOCK_NAME_MAP) is Chinese.

    Returns an empty tuple when:
      * the stock code is not a foreign ticker covered by STOCK_ENGLISH_NAME_MAP
        (after canonicalization), or
      * the supplied ``stock_name`` is already English (no CJK chars), which
        means the data layer already returned an English display name and the
        search layer has no alias work to do.

    Keeping the alias source in ``stock_mapping`` (rather than as a private
    constant in ``SearchService``) means the data layer, the analyzer, and the
    search layer all share one foreign English-alias contract — the single
    source of truth requested in issue #2026.
    """
    raw_name = (stock_name or "").strip()
    if not raw_name:
        return ()
    # If the supplied name is already English (no CJK), no alias is needed.
    if not _CONTAINS_CJK_RE.search(raw_name):
        return ()
    canonical = canonicalize_foreign_stock_code(stock_code)
    if not canonical:
        return ()
    aliases = STOCK_ENGLISH_NAME_MAP.get(canonical)
    return tuple(aliases) if aliases else ()


def is_meaningful_stock_name(name: str | None, stock_code: str) -> bool:
    """Return whether a stock name is useful for display or caching."""
    if not name:
        return False

    normalized_name = str(name).strip()
    if not normalized_name:
        return False

    normalized_code = (stock_code or "").strip().upper()
    if normalized_name.upper() == normalized_code or _is_equivalent_code_alias(normalized_name, normalized_code):
        return False

    if normalized_name.startswith("股票"):
        return False

    placeholder_values = {
        "N/A",
        "NA",
        "NONE",
        "NULL",
        "--",
        "-",
        "UNKNOWN",
        "TICKER",
    }
    if normalized_name.upper() in placeholder_values:
        return False

    return True


def lookup_static_stock_name(
    stock_code: str,
    stock_name_map: Dict[str, str] | None = None,
) -> str | None:
    """Look up a stock name in ``STOCK_NAME_MAP`` across raw and foreign-canonical keys."""
    mapping = STOCK_NAME_MAP if stock_name_map is None else stock_name_map
    raw = (stock_code or "").strip()
    if not raw:
        return None

    upper = raw.upper()
    candidates: list[str] = [raw]
    if upper != raw:
        candidates.append(upper)

    canonical = canonicalize_foreign_stock_code(upper)
    if canonical and canonical not in candidates:
        candidates.append(canonical)

    # Normalize HK forms (HK700, HK00700, 700.HK, 0700.HK, bare 4-digit 0700) to 5-digit keys
    hk_digits = ""
    if upper.startswith("HK") and not upper.startswith("HK.") and upper[2:].isdigit() and 1 <= len(upper[2:]) <= 5:
        hk_digits = upper[2:]
    elif upper.endswith(".HK") and upper[:-3].isdigit() and 1 <= len(upper[:-3]) <= 5:
        hk_digits = upper[:-3]
    elif upper.isdigit() and len(upper) == 4:
        hk_digits = upper
    if hk_digits:
        padded = hk_digits.zfill(5)
        if padded not in candidates:
            candidates.append(padded)

    for key in candidates:
        name = mapping.get(key)
        if is_meaningful_stock_name(name, raw) and is_meaningful_stock_name(name, key):
            return str(name).strip()
    return None
