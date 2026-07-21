"""opencode-go-monitor — SolidJS SSR 解析模块

将 OpenCode Go 页面嵌入的 SolidJS SSR $R 数据提取为 Python 字典。
"""

from __future__ import annotations

import json
import re


def js_object_to_json(text: str) -> str:
    """将 JS 对象字面量转为合法 JSON。

    按顺序执行清洗步骤:
    1. new Date("...") → "..."
    2. !0 → true, !1 → false
    3. undefined → null
    4. 移除 $R[N]= 前缀
    5. 给未加引号的属性名加引号（状态机，避免破坏字符串内容）
    """
    # Step 1: new Date("...") → "..."  (also handle single quotes)
    text = re.sub(r"""new\s+Date\(['"]([^'"]*)['"]\)""", r'"\1"', text)

    # Step 2: !0 → true, !1 → false
    text = text.replace("!0", "true").replace("!1", "false")

    # Step 3: undefined → null
    text = re.sub(r"\bundefined\b", "null", text)

    # Step 4: 移除 $R[N]= 前缀
    text = re.sub(r"\$R\[\d+\]\s*=\s*", "", text)

    # Step 5: 状态机给未加引号的 key 加引号
    result = []
    in_string = False
    escaped = False
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]

        # Handle escape sequences inside strings
        if escaped:
            escaped = False
            result.append(ch)
            i += 1
            continue

        if ch == "\\" and in_string:
            escaped = True
            result.append(ch)
            i += 1
            continue

        # Toggle string state
        if ch == '"':
            in_string = not in_string
            result.append(ch)
            i += 1
            continue

        # Only process structural characters outside strings
        if not in_string and ch in "{,":
            result.append(ch)
            i += 1
            # Peek ahead: skip whitespace, check if next token is identifier + ':'
            j = i
            while j < n and text[j].isspace():
                j += 1

            if j < n and (text[j].isalpha() or text[j] in "_$"):
                # Could be an unquoted key — scan the identifier
                k = j
                while k < n and (text[k].isalnum() or text[k] in "_$"):
                    k += 1
                # Skip whitespace before ':'
                l = k
                while l < n and text[l].isspace():
                    l += 1
                if l < n and text[l] == ":":
                    # Confirmed: unquoted key — add quotes
                    result.append('"')
                    result.extend(text[j:k])
                    result.append('"')
                    # Skip whitespace to colon
                    i = l
                    while i < n and text[i].isspace():
                        i += 1
                    # i now at ':' — will be appended by the main loop
                    continue
            # Not a key — continue normally from where we were
            i = j
            continue

        result.append(ch)
        i += 1

    return "".join(result)


def _balanced_extract(text: str, start: int, open_ch: str, close_ch: str) -> tuple[str | None, int]:
    """从 start 开始，提取平衡括号/花括号内的内容。

    Args:
        text: 源文本
        start: 开始搜索的位置（会定位到第一个 open_ch）
        open_ch: 开括号字符 ({ 或 [)
        close_ch: 闭括号字符 (} 或 ])

    Returns:
        (括号内的内容, 闭括号后的下一个位置)
        如果未找到匹配则返回 (None, len(text))
    """
    depth = 0
    in_string = False
    escaped = False
    started = False
    content_start = -1

    i = start
    n = len(text)

    while i < n:
        ch = text[i]

        if escaped:
            escaped = False
            i += 1
            continue

        if ch == "\\" and in_string:
            escaped = True
            i += 1
            continue

        if ch == '"':
            in_string = not in_string
            i += 1
            continue

        if not in_string:
            if ch == open_ch:
                if not started:
                    started = True
                    content_start = i + 1
                depth += 1
                i += 1
                continue
            if ch == close_ch:
                depth -= 1
                i += 1
                if depth == 0 and started:
                    return text[content_start : i - 1], i
                continue

        i += 1

    return None, n


def _extract_objects(text: str) -> list[str]:
    """从文本中提取所有平衡的顶层 {…} 对象字面量。"""
    objects: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "{":
            content, end = _balanced_extract(text, i, "{", "}")
            if content is not None:
                objects.append("{" + content + "}")
                i = end
                continue
        i += 1
    return objects


def extract_records_from_script(script: str) -> list[dict]:
    """从 SolidJS SSR script 中提取用量记录。

    找到 $R[N]=[ 数组，平衡括号提取，逐个解析 {} 对象，
    调用 js_object_to_json 清洗后用 json.loads 解析。
    只保留含 'inputTokens' 字段的对象。
    """
    records: list[dict] = []

    # Step 1: remove $R[N]= prefixes globally so nested references are flattened
    cleaned = re.sub(r"\$R\[\d+\]\s*=\s*", "", script)

    # Step 2: find array assignments — look for [...]
    i = 0
    n = len(cleaned)
    while i < n:
        # Look for array start
        if cleaned[i] == "[":
            content, end = _balanced_extract(cleaned, i, "[", "]")
            if content is not None:
                # Extract top-level objects from this array
                for obj_str in _extract_objects(content):
                    try:
                        json_str = js_object_to_json(obj_str)
                        obj = json.loads(json_str)
                        if "inputTokens" in obj:
                            records.append(obj)
                    except (json.JSONDecodeError, ValueError):
                        continue
                i = end
                continue
        i += 1

    return records


def extract_email(html: str) -> str:
    """从 HTML 中提取用户邮箱。"""
    # Common patterns: data-email, text content with @, etc.
    # Try <span class="email"> or similar common patterns
    m = re.search(
        r'<span[^>]*class=["\'].*?email.*?["\'][^>]*>([^<]+@[^<]+)</span>',
        html,
        re.IGNORECASE,
    )
    if m:
        return m.group(1).strip()

    # Try data attributes
    m = re.search(r'data-email=["\']([^"\']+@[^"\']+)["\']', html, re.IGNORECASE)
    if m:
        return m.group(1)

    # Try general email pattern in text
    m = re.search(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", html)
    if m:
        return m.group(1)

    return ""


def extract_quota_from_go_page(html: str) -> dict | None:
    """从 /go 页面 SSR 提取 quota 百分比。

    匹配模式: rollingUsage:$R[N]={status:"ok",resetInSec:N,usagePercent:N}
    """
    # Global cleanup of $R[N]= prefixes
    cleaned = re.sub(r"\$R\[\d+\]\s*=\s*", "", html)

    # Find rollingUsage:{...} pattern
    m = re.search(r"rollingUsage\s*:\s*(\{)", cleaned)
    if m:
        obj_start = m.start(1) - 1  # include the opening brace
        content, _ = _balanced_extract(cleaned, obj_start, "{", "}")
        if content is not None:
            obj_str = "{" + content + "}"
            try:
                json_str = js_object_to_json(obj_str)
                result = json.loads(json_str)
                # Validate expected structure
                if isinstance(result, dict) and "usagePercent" in result:
                    return {"rolling": result}
            except (json.JSONDecodeError, ValueError):
                pass

    return None
