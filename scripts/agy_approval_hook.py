#!/usr/bin/env python3
"""Forward Antigravity tool decisions to the Zotero bridge."""

import json
import os
import sys
from urllib.request import Request, urlopen

READ_ONLY_TOOLS = {
    "view_file", "read_file", "list_dir", "find_by_name", "grep_search",
    "view_file_outline", "list_permissions", "list_directory", "find_file", "search_directory",
}


def decision():
    session_id = os.getenv("ZOA_SESSION_ID")
    if not session_id:
        return {"decision": "allow"}
    tool = json.load(sys.stdin)["toolCall"]
    name = tool["name"]
    if name in READ_ONLY_TOOLS:
        return {"decision": "allow"}
    mode = os.getenv("ZOA_PERMISSION_MODE", "review")
    if mode == "read_only":
        return {"decision": "deny", "reason": "Zotero 当前为只读模式"}
    if mode == "full_auto":
        return {"decision": "auto_approve"}
    body = json.dumps({"session_id": session_id, "tool_name": name, "args": tool["args"]}).encode()
    request = Request(
        os.environ["ZOA_BRIDGE_URL"] + "/approvals/wait", data=body,
        headers={"Content-Type": "application/json", "X-ZOA-Hook-Token": os.environ["ZOA_HOOK_TOKEN"]},
    )
    with urlopen(request, timeout=310) as response:
        approval = json.load(response)
    if approval["status"] == "approved":
        return {"decision": "auto_approve"}
    return {"decision": "deny", "reason": approval.get("reason") or "用户拒绝该操作"}


if __name__ == "__main__":
    try:
        result = decision()
    except Exception:
        result = {"decision": "deny", "reason": "无法联系 Zotero 审批服务"}
    print(json.dumps(result, ensure_ascii=False))
