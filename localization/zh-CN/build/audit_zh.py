"""找出启动器界面里没有中文的字符串（覆盖所有会走翻译的写法）。

界面的文字最终都进 ``tr(lang, "English")``：先查 i18n.json 的 ``extra[lang]``，再查
``keys``/``translations`` 位置表，最后查各文件里自带的多语言表（``UI_EXTRA``、
``PAD_STYLES``、``button_icon::LABELS``）。三处都没有中文的，中文界面就会显示英文。

直接搜 ``tr(lang, "…")`` 只能抓到一部分，所以这里还处理：

* ``tr(lang, CONST)`` —— 常量里存着的英文；
* ``let hint = |english: &str| tr(lang, english);`` 之后再 ``hint("…")`` 的闭包别名；
* ``("English", &[("pt", "…"), …])`` 这种自带翻译的表。

输出按源文件分组；``!`` 表示这张自带表里缺中文。

用法::

    python audit_zh.py <launcher-rust 目录>
"""

import json
import re
import sys
from pathlib import Path

LITERAL = r'"(?:[^"\\]|\\.)*"'
# tr(lang, "…") / tr(lang, CONST) / tr(&lang, …) / tr(lang.as_str(), …)
TR_CALL = re.compile(r'\btr(?:_fmt)?\(\s*(?:&?\w+(?:\.as_str\(\))?)\s*,\s*(' + LITERAL + r'|[A-Za-z_]\w*)\s*[,)]')
CLOSURE_ALIAS = re.compile(r'let\s+(\w+)\s*=\s*\|[^|]*\|\s*tr\(\s*&?\w+\s*,\s*\w+\s*\)')
CONST = re.compile(r'(?:pub\s+)?(?:const|static)\s+([A-Z][A-Z0-9_]*)\s*:\s*&(?:\'static\s+)?str\s*=\s*"((?:[^"\\]|\\.)*)"')
# ("English", &[("pt", "…"), …])  —— 自带翻译的条目
TABLE_ENTRY = re.compile(r'\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*&\[(.*?)\]\s*,?\s*\)', re.S)


def unescape(text: str) -> str:
    return text.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")


def parse_tables(sources: dict) -> dict:
    """所有「英文 + 自带语言列表」的表，合并成 {english: set(langs)}。"""
    tables = {}
    for text in sources.values():
        # 只看带 &[ ... ] 的条目，普通 ("a", "b") 元组不会匹配。
        for match in TABLE_ENTRY.finditer(text):
            english = unescape(match.group(1))
            languages = set(re.findall(r'\(\s*"(\w+)"\s*,', match.group(2)))
            if languages:
                tables.setdefault(english, set()).update(languages)
    return tables


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    table = json.loads((root / "assets" / "i18n.json").read_text(encoding="utf-8"))
    keys = list(table["keys"])
    index = {key: i for i, key in enumerate(keys)}
    extra_zh = table.get("extra", {}).get("zh", {})
    positional_zh = table.get("translations", {}).get("zh", [])

    sources = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
               for p in sorted((root / "src").rglob("*.rs"))}
    tables = parse_tables(sources)

    consts = {}
    for text in sources.values():
        for name, value in CONST.findall(text):
            consts.setdefault(name, unescape(value))

    def translated(english: str) -> bool:
        if extra_zh.get(english, "").strip():
            return True
        position = index.get(english)
        if position is not None and position < len(positional_zh) and positional_zh[position].strip():
            return True
        return "zh" in tables.get(english, set())

    missing = {}
    for name, text in sources.items():
        aliases = set(CLOSURE_ALIAS.findall(text))
        found = []

        for match in TR_CALL.finditer(text):
            argument = match.group(1)
            if argument.startswith('"'):
                english = unescape(argument[1:-1])
            else:
                english = consts.get(argument)
                if english is None:
                    continue
            if english and not translated(english):
                found.append((text.count("\n", 0, match.start()) + 1, english))

        for alias in aliases:
            for match in re.finditer(r'\b' + re.escape(alias) + r'\(\s*"((?:[^"\\]|\\.)*)"\s*\)', text):
                english = unescape(match.group(1))
                if english and not translated(english):
                    found.append((text.count("\n", 0, match.start()) + 1, english))

        if found:
            seen = set()
            unique = []
            for line, english in sorted(found):
                if english in seen:
                    continue
                seen.add(english)
                unique.append((line, english))
            missing[name] = unique

    total = sum(len(items) for items in missing.values())
    print(f"缺少中文：{total} 条，分布在 {len(missing)} 个文件")
    print(f"（i18n.json keys {len(keys)}、extra.zh {len(extra_zh)}；自带翻译表 {len(tables)} 条）")
    print()
    for name in sorted(missing, key=lambda n: (-len(missing[n]), n)):
        items = missing[name]
        print(f"--- {name}  ({len(items)}) ---")
        for line, english in items:
            print(f"  L{line:<5} {english}")
        print()


if __name__ == "__main__":
    main()
