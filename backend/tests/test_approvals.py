import asyncio

from app.approvals import ApprovalManager


def test_approval_scope_and_timeout():
    async def run():
        gate = ApprovalManager(timeout=0.05)
        queue = asyncio.Queue()
        token = gate.start("s", queue)
        assert gate.authorized("s", token)
        assert not gate.authorized("s", "wrong")
        args = {"TargetFile": "/vault/wiki/notes.md"}
        task = asyncio.create_task(gate.request("s", "write_to_file", args, "/vault"))
        event = await queue.get()
        assert event.type == "approval_request"
        assert gate.decide(event.data["approval_id"], "session", "")["status"] == "approved"
        assert (await task)["status"] == "approved"
        assert (await gate.request("s", "write_to_file", args, "/vault"))["status"] == "approved"
        archive = asyncio.create_task(gate.request("s", "write_to_file", {"TargetFile": "/vault/raw/processed/x.md"}, "/vault"))
        while (event := await queue.get()).type != "approval_request":
            pass
        assert not event.data["allow_session"]
        assert gate.decide(event.data["approval_id"], "reject", "skip")["status"] == "rejected"
        assert (await archive)["reason"] == "skip"
        assert (await gate.request("s", "run_command", {"CommandLine": "pwd"}, "/vault"))["status"] == "timeout"
        assert gate.pending("s") == []
        gate.finish("s", token)

    asyncio.run(run())


def test_approval_credentials_are_separated():
    gate = ApprovalManager()
    sidebar = "a" * 64
    hook = gate.start("s", asyncio.Queue(), sidebar)
    assert hook != sidebar
    assert gate.authorized("s", hook)
    assert not gate.authorized("s", sidebar)
    assert gate.ui_authorized("s", sidebar)
    assert not gate.ui_authorized("s", hook)
    gate.finish("s", hook)
    assert not gate.ui_authorized("s", sidebar)


def test_permission_modes():
    async def run():
        gate = ApprovalManager(timeout=0.05)

        # read_only: 直接拒绝
        q_ro = asyncio.Queue()
        tok_ro = gate.start("ro", q_ro, permission_mode="read_only")
        res_ro = await gate.request("ro", "write_to_file", {"TargetFile": "/vault/wiki/a.md"}, "/vault")
        assert res_ro["status"] == "rejected"
        gate.finish("ro", tok_ro)

        # workspace_auto: 自动放行 wiki/ 等非 raw/ 写入，拦截 raw/ 写入与命令
        q_wa = asyncio.Queue()
        tok_wa = gate.start("wa", q_wa, permission_mode="workspace_auto")
        res_wiki = await gate.request("wa", "write_to_file", {"TargetFile": "/vault/wiki/a.md"}, "/vault")
        assert res_wiki["status"] == "approved"
        assert (await q_wa.get()).type == "approval_update"

        raw_task = asyncio.create_task(
            gate.request("wa", "write_to_file", {"TargetFile": "/vault/raw/unprocessed/a.md"}, "/vault")
        )
        while (raw_evt := await q_wa.get()).type != "approval_request":
            pass
        gate.decide(raw_evt.data["approval_id"], "approve", "ok")
        assert (await raw_task)["status"] == "approved"

        cmd_task = asyncio.create_task(gate.request("wa", "run_command", {"CommandLine": "ls"}, "/vault"))
        while (cmd_evt := await q_wa.get()).type != "approval_request":
            pass
        gate.decide(cmd_evt.data["approval_id"], "reject", "no")
        assert (await cmd_task)["status"] == "rejected"
        gate.finish("wa", tok_wa)

        # full_auto: 全部自动放行
        q_fa = asyncio.Queue()
        tok_fa = gate.start("fa", q_fa, permission_mode="full_auto")
        res_cmd = await gate.request("fa", "run_command", {"CommandLine": "pwd"}, "/vault")
        assert res_cmd["status"] == "approved"
        res_raw = await gate.request("fa", "write_to_file", {"TargetFile": "/vault/raw/a.md"}, "/vault")
        assert res_raw["status"] == "approved"
        gate.finish("fa", tok_fa)

    asyncio.run(run())
