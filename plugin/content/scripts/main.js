/* Zotero Obsidian Agent sidebar module */

(() => {
  const HTML_NS = "http://www.w3.org/1999/xhtml";
  const PLUGIN_ID = "zotero-obsidian-agent@local.dev";
  const PANE_ID = "zotero-obsidian-agent-pane";
  const PREF_BRIDGE_URL = "extensions.zotero.obsidianAgent.bridgeUrl";
  const PREF_DEFAULT_ENGINE = "extensions.zotero.obsidianAgent.defaultEngine";
  const PREF_MODEL = "extensions.zotero.obsidianAgent.model";
  const PREF_REASONING_EFFORT = "extensions.zotero.obsidianAgent.reasoningEffort";
  const PREF_CODEX_MODEL = "extensions.zotero.obsidianAgent.codexModel";
  const PREF_CODEX_EFFORT = "extensions.zotero.obsidianAgent.codexReasoningEffort";
  const PREF_PERMISSION_MODE = "extensions.zotero.obsidianAgent.permissionMode";
  const DEFAULT_BRIDGE_URL = "http://127.0.0.1:19835";

  const ALL_EFFORTS = ["low", "medium", "high", "xhigh", "max"];
  const EFFORT_LABELS = {
    none: "None",
    minimal: "Minimal",
    low: "Low",
    medium: "Medium",
    high: "High",
    xhigh: "XHigh",
    max: "Max",
    ultra: "Ultra",
  };
  const PERMISSION_DEFS = [
    {
      value: "read_only",
      label: "只读",
      title: "只读模式：仅检索读取，禁止一切写入和命令",
      cls: "is-readonly",
    },
    {
      value: "review",
      label: "逐项审批",
      title: "逐项审批（默认）：写入、归档与命令需在侧栏确认",
      cls: "is-review",
    },
    {
      value: "workspace_auto",
      label: "工作区自动",
      title: "工作区自动：自动放行 Vault 笔记写入，终端命令和 raw/ 仍审批",
      cls: "is-workspace-auto",
    },
    {
      value: "full_auto",
      label: "完全自动",
      title: "完全自动：免审批自动执行所有工具调用",
      cls: "is-full-auto",
    },
  ];
  const CODEX_PERMISSION_DEFS = [
    {
      value: "read_only",
      label: "只读",
      title: "Codex CLI 可检索 Vault 和执行只读命令",
      cls: "is-readonly",
    },
    {
      value: "workspace_auto",
      label: "Vault 可写",
      title: "Codex CLI 可在工作区沙箱内写入 Vault，工具调用无需侧栏审批",
      cls: "is-workspace-auto",
    },
  ];

  const ACTION_DEFS = [
    {
      id: "query_wiki",
      label: "Vault 问答",
      defaultPrompt: "请基于 Obsidian Vault 概括与当前文献主题相关的已有 Wiki 结论，并给出关联页面。",
    },
    {
      id: "ingest_raw",
      label: "Ingest 待处理",
      defaultPrompt: "请扫描并处理 raw/unprocessed 中的下一条待处理剪藏，完成后停在 pending_review。",
    },
    {
      id: "approve_ingest",
      label: "批准归档",
      defaultPrompt: "请列出当前处于 pending_review 的待确认单元及核对情况，等待我确认后再执行归档。",
    },
    {
      id: "inspool",
      label: "问题归档",
      defaultPrompt: "请将本轮高价值问答结论按 inspool 规范沉淀回最匹配的 Wiki 页面。",
    },
  ];

  const ACTION_LABELS = Object.fromEntries(ACTION_DEFS.map((item) => [item.id, item.label]));

  const TOOL_META = {
    read_file: { label: "读取文件", icon: "📄" },
    read_vault_file: { label: "读取文件", icon: "📄" },
    list_dir: { label: "浏览目录", icon: "📁" },
    list_vault_files: { label: "浏览目录", icon: "📁" },
    grep_search: { label: "检索笔记", icon: "🔍" },
    find_by_name: { label: "查找文件", icon: "🔍" },
    search_vault: { label: "检索笔记", icon: "🔍" },
    write_file: { label: "写入文件", icon: "✍️" },
    write_to_file: { label: "写入文件", icon: "✍️" },
    write_vault_file: { label: "写入文件", icon: "✍️" },
    edit_file: { label: "编辑文件", icon: "✏️" },
    replace_file_content: { label: "编辑文件", icon: "✏️" },
    multi_replace_file_content: { label: "批量编辑", icon: "✏️" },
    run_command: { label: "执行命令", icon: "⌨️" },
  };

  const APPROVAL_STATUS_LABEL = {
    pending: "待确认",
    approved: "已批准",
    rejected: "已拒绝",
    timeout: "已超时",
  };

  let registeredPaneID = null;

  function el(doc, tag, opts = {}, ...children) {
    const node = doc.createElementNS(HTML_NS, tag);
    if (opts.className) node.className = opts.className;
    if (opts.id) node.id = opts.id;
    if (opts.text !== undefined) node.textContent = opts.text;
    if (opts.type !== undefined) node.type = opts.type;
    if (opts.title !== undefined) node.title = opts.title;
    if (opts.value !== undefined) node.value = opts.value;
    if (opts.placeholder !== undefined) node.placeholder = opts.placeholder;
    if (opts.hidden !== undefined) node.hidden = opts.hidden;
    if (opts.attrs) {
      for (const [key, val] of Object.entries(opts.attrs)) {
        if (val !== undefined && val !== null) node.setAttribute(key, String(val));
      }
    }
    if (opts.dataset) {
      for (const [key, val] of Object.entries(opts.dataset)) {
        if (val !== undefined && val !== null) node.dataset[key] = String(val);
      }
    }
    if (opts.on) {
      for (const [evt, fn] of Object.entries(opts.on)) {
        node.addEventListener(evt, fn);
      }
    }
    for (const child of children) {
      if (child != null) node.append(child);
    }
    return node;
  }

  function button(doc, label, handler, className = "zoa-btn-sm") {
    return el(doc, "button", { type: "button", className, text: label, on: { click: handler } });
  }

  function getBridgeUrl() {
    try {
      const value = Zotero.Prefs.get(PREF_BRIDGE_URL, true);
      if (typeof value === "string" && value.trim()) {
        return value.trim().replace(/\/+$/, "");
      }
    } catch (_) {}
    return DEFAULT_BRIDGE_URL;
  }

  function getDefaultEngine() {
    try {
      const value = Zotero.Prefs.get(PREF_DEFAULT_ENGINE, true);
      if (["antigravity_cli", "antigravity", "gemini", "codex_cli"].includes(value)) {
        return value;
      }
    } catch (_) {}
    return "antigravity_cli";
  }

  function getPrefString(key, fallback = "") {
    try {
      const value = Zotero.Prefs.get(key, true);
      if (typeof value === "string") return value;
    } catch (_) {}
    return fallback;
  }

  function setPrefString(key, value) {
    try {
      Zotero.Prefs.set(key, String(value ?? ""), true);
    } catch (_) {}
  }

  function getPermissionMode() {
    const value = getPrefString(PREF_PERMISSION_MODE, "review");
    return PERMISSION_DEFS.some((item) => item.value === value) ? value : "review";
  }

  function getFetch(doc) {
    return doc?.defaultView?.fetch?.bind(doc.defaultView) || globalThis.fetch;
  }

  function getAbortController(doc) {
    return doc?.defaultView?.AbortController || globalThis.AbortController;
  }

  function getTextDecoder(doc) {
    return doc?.defaultView?.TextDecoder || globalThis.TextDecoder;
  }

  function ensureStylesheet(doc) {
    if (!doc) return;
    const mount = doc.head || doc.documentElement;
    if (!mount) return;
    const sheets = [
      ["sidebar", "chrome://obsidianagent/content/styles/sidebar.css"],
      ["katex", "chrome://obsidianagent/content/vendor/katex/katex.min.css"],
    ];
    for (const [key, href] of sheets) {
      if (doc.querySelector(`link[data-zoa-style="${key}"]`)) continue;
      mount.appendChild(
        el(doc, "link", {
          attrs: { rel: "stylesheet", type: "text/css", href },
          dataset: { zoaStyle: key },
        }),
      );
    }
  }

  function removeStylesheets(doc) {
    if (!doc) return;
    for (const node of doc.querySelectorAll("link[data-zoa-style]")) {
      node.remove();
    }
  }

  const copyBtnTimers = new WeakMap();

  function copyToClipboard(doc, text) {
    if (typeof ZOARenderer !== "undefined" && typeof ZOARenderer.copyText === "function") {
      return ZOARenderer.copyText(doc, text);
    }
    const value = String(text ?? "");
    if (value.length === 0) return false;
    if (typeof Components !== "undefined" && Components.classes?.["@mozilla.org/widget/clipboardhelper;1"]) {
      try {
        Components.classes["@mozilla.org/widget/clipboardhelper;1"]
          .getService(Components.interfaces.nsIClipboardHelper)
          .copyString(value);
        return true;
      } catch (err) {
        if (typeof Zotero !== "undefined" && Zotero.logError) Zotero.logError(err);
      }
    }
    if (typeof Zotero !== "undefined" && typeof Zotero.Utilities?.Internal?.copyTextToClipboard === "function") {
      try {
        Zotero.Utilities.Internal.copyTextToClipboard(value);
        return true;
      } catch (err) {
        if (typeof Zotero !== "undefined" && Zotero.logError) Zotero.logError(err);
      }
    }
    const clipboard = doc?.defaultView?.navigator?.clipboard;
    if (clipboard && typeof clipboard.writeText === "function") {
      try {
        const res = clipboard.writeText(value);
        if (res && typeof res.catch === "function") {
          res.catch((err) => {
            if (typeof Zotero !== "undefined" && Zotero.logError) Zotero.logError(err);
          });
        }
        return true;
      } catch (err) {
        if (typeof Zotero !== "undefined" && Zotero.logError) Zotero.logError(err);
      }
    }
    return false;
  }

  function flashCopied(doc, btn, defaultLabel = "复制") {
    if (!btn) return;
    btn.textContent = "已复制";
    btn.classList.add("is-copied");
    const win = doc?.defaultView;
    if (win?.setTimeout) {
      const oldTimer = copyBtnTimers.get(btn);
      if (oldTimer) win.clearTimeout(oldTimer);
      const timer = win.setTimeout(() => {
        copyBtnTimers.delete(btn);
        if (btn.isConnected) {
          btn.textContent = defaultLabel;
          btn.classList.remove("is-copied");
        }
      }, 1800);
      copyBtnTimers.set(btn, timer);
    }
  }

  function isEditableElement(node) {
    if (!node) return false;
    const target = node.nodeType === 3 ? node.parentElement : node;
    if (!target) return false;
    const tag = String(target.localName || target.tagName || "").toLowerCase();
    if (tag === "textarea" || tag === "input") return true;
    return Boolean(target.isContentEditable);
  }

  function extractSelectedText(doc) {
    try {
      const win = doc?.defaultView;
      const selection = win?.getSelection?.();
      if (!selection || selection.isCollapsed === true) return null;
      const root = doc.getElementById("zoa-root");
      if (
        root &&
        (
          (selection.anchorNode && root.contains(selection.anchorNode)) ||
          (selection.focusNode && root.contains(selection.focusNode))
        )
      ) {
        return null;
      }
      const sel = selection.toString?.()?.trim();
      if (sel) return sel;
    } catch (_) {}
    return null;
  }

  function extractZoteroContext(item, doc) {
    if (!item) return null;
    try {
      let targetItem = item;
      if (typeof item.isRegularItem === "function" && !item.isRegularItem() && item.parentItem) {
        targetItem = item.parentItem;
      }

      const creators = [];
      try {
        for (const c of targetItem.getCreators?.() || []) {
          const full = [c.firstName, c.lastName].filter(Boolean).join(" ").trim();
          if (full) creators.push(full);
        }
      } catch (_) {}

      const tags = [];
      try {
        for (const t of targetItem.getTags?.() || []) {
          if (t?.tag) tags.push(String(t.tag));
        }
      } catch (_) {}

      const attachments = [];
      try {
        const attachmentIDs = targetItem.getAttachments?.() || [];
        for (const attID of attachmentIDs.slice(0, 10)) {
          const att = Zotero.Items.get(attID);
          if (!att) continue;
          const filename = att.attachmentFilename || att.getField?.("title") || "";
          if (filename) attachments.push(String(filename));
        }
      } catch (_) {}

      const getFieldSafe = (field) => {
        try {
          return String(targetItem.getField?.(field) || "").trim() || null;
        } catch (_) {
          return null;
        }
      };

      const itemType = (() => {
        try {
          return Zotero.ItemTypes.getName(targetItem.itemTypeID) || null;
        } catch (_) {
          return null;
        }
      })();

      return {
        item_key: targetItem.key || null,
        title: getFieldSafe("title"),
        item_type: itemType,
        creators,
        date: getFieldSafe("date"),
        doi: getFieldSafe("DOI"),
        url: getFieldSafe("url"),
        abstract_note: getFieldSafe("abstractNote"),
        tags,
        attachments,
        selected_text: extractSelectedText(doc),
      };
    } catch (_) {
      return null;
    }
  }

  function formatTime(iso) {
    if (!iso) return "";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "";
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    const hm = `${pad(date.getHours())}:${pad(date.getMinutes())}`;
    const sameDay =
      date.getFullYear() === now.getFullYear() &&
      date.getMonth() === now.getMonth() &&
      date.getDate() === now.getDate();
    return sameDay ? hm : `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${hm}`;
  }

  function extractThoughtTokens(usage) {
    if (!usage || typeof usage !== "object") return 0;
    const candidates = [
      usage.thoughts_token_count,
      usage.thoughtsTokenCount,
      usage.thinking_tokens,
      usage.thinkingTokens,
      usage.reasoning_tokens,
      usage.completion_tokens_details?.reasoning_tokens,
    ];
    for (const val of candidates) {
      if (typeof val === "number" && val > 0) return val;
    }
    return 0;
  }

  function truncateLines(text, maxLines = 16, maxChars = 1600) {
    const raw = String(text ?? "");
    const lines = raw.split(/\r?\n/);
    const sliced = lines.slice(0, maxLines);
    let joined = sliced.join("\n");
    let clipped = lines.length > maxLines;
    if (joined.length > maxChars) {
      joined = joined.slice(0, maxChars);
      clipped = true;
    }
    const remainingLines = Math.max(0, lines.length - sliced.length);
    return { text: joined, clipped, remainingLines, totalLines: lines.length, totalChars: raw.length };
  }

  class SidebarController {
    constructor(doc, body) {
      this.doc = doc;
      this.body = body;
      this.sessionId = null;
      this.engine = getDefaultEngine();
      this.model = getPrefString(PREF_MODEL, "");
      this.reasoningEffort = getPrefString(PREF_REASONING_EFFORT, "");
      this.codexModel = getPrefString(PREF_CODEX_MODEL, "");
      this.codexReasoningEffort = getPrefString(PREF_CODEX_EFFORT, "");
      this.permissionMode = getPermissionMode();
      this.codexPermissionMode = "read_only";
      this.modelsByEngine = {};
      this._effortSupported = false;
      this.includeContext = true;
      this.currentContext = null;
      this.vaultName = "Obsidian Vault";
      this.vaultPaths = [];
      this.historyRevision = 0;
      this.activeApprovals = new Map();
      this.abortController = null;
      this.isStreaming = false;
      this.messageTextGetters = new WeakMap();
      this._activeContextMenu = null;
      this._lastMsgEl = null;
      this._onDocKeyDown = (ev) => this.handleDocumentKeyDown(ev);
      this.root = null;
      this.els = {};
      this.buildDOM();
    }

    shortenPath(rawPath) {
      if (typeof rawPath !== "string") return "";
      const trimmed = rawPath.trim();
      if (!trimmed) return "";
      for (const root of this.vaultPaths) {
        const normRoot = String(root || "").replace(/\/+$/, "");
        if (!normRoot) continue;
        if (trimmed === normRoot) return ".";
        if (trimmed.startsWith(normRoot + "/")) {
          return trimmed.slice(normRoot.length + 1);
        }
      }
      return trimmed;
    }

    buildDOM() {
      const doc = this.doc;

      const dot = el(doc, "span", { className: "zoa-dot" });
      const statusText = el(doc, "span", { className: "zoa-status-text", text: "正在检测本地 Bridge..." });
      const queueBadges = el(doc, "div", { className: "zoa-queue-badges" });
      const statusGroup = el(doc, "div", { className: "zoa-status-group" }, dot, statusText, queueBadges);

      const newBtn = button(doc, "新会话", () => this.resetSession(), "zoa-btn-sm");
      const historyBtn = button(doc, "历史", () => {
        const nextOpen = this.els.history.hidden;
        this.els.history.hidden = !nextOpen;
        historyBtn.setAttribute("aria-expanded", String(nextOpen));
        historyBtn.classList.toggle("is-active", nextOpen);
        if (nextOpen) this.loadHistory();
      }, "zoa-btn-sm");
      historyBtn.setAttribute("aria-expanded", "false");
      const refreshBtn = button(doc, "刷新", () => this.refreshStatus(true), "zoa-btn-sm");
      const topActions = el(doc, "div", { className: "zoa-top-actions" }, newBtn, historyBtn, refreshBtn);

      const topbar = el(doc, "div", { className: "zoa-topbar" }, statusGroup, topActions);

      const contextCheck = el(doc, "span", { className: "zoa-context-check", text: "✓" });
      const contextTitle = el(doc, "span", { className: "zoa-context-title", text: "未选中文献条目" });
      const contextChip = el(doc, "div", {
        className: "zoa-context-chip",
        title: "点击切换是否向模型附带当前选中文献信息",
        on: {
          click: () => {
            this.includeContext = !this.includeContext;
            contextCheck.textContent = this.includeContext ? "✓" : "○";
            contextChip.classList.toggle("is-off", !this.includeContext);
          },
        },
      }, contextCheck, contextTitle);

      const engineSelect = el(doc, "select", {
        className: "zoa-select",
        title: "切换推理引擎",
        on: {
          change: () => {
            this.engine = engineSelect.value;
            this.syncPermissionStyle();
            this.updateModelOptions();
            this.resetSession();
            this.refreshStatus();
          },
        },
      });
      for (const optDef of [
        { value: "antigravity_cli", label: "Antigravity CLI" },
        { value: "antigravity", label: "Antigravity SDK" },
        { value: "gemini", label: "Gemini API" },
        { value: "codex_cli", label: "Codex CLI" },
      ]) {
        engineSelect.appendChild(el(doc, "option", { value: optDef.value, text: optDef.label }));
      }
      engineSelect.value = this.engine;

      const metaRow = el(doc, "div", { className: "zoa-meta-row" }, contextChip, engineSelect);

      const modelSelect = el(doc, "select", {
        className: "zoa-select zoa-select-model",
        title: "切换推理模型",
        on: {
          change: () => {
            this.selectedModel = modelSelect.value;
            this.updateEffortOptions();
          },
        },
      });
      const effortSelect = el(doc, "select", {
        className: "zoa-select zoa-select-effort",
        title: "调整思考强度",
        on: {
          change: () => {
            this.selectedEffort = effortSelect.value;
          },
        },
      });
      const permissionSelect = el(doc, "select", {
        className: "zoa-select zoa-select-perm",
        title: "调整本地操作权限模式",
        on: {
          change: () => {
            if (this.engine === "codex_cli") {
              this.codexPermissionMode = permissionSelect.value;
            } else {
              this.permissionMode = permissionSelect.value;
              setPrefString(PREF_PERMISSION_MODE, this.permissionMode);
            }
            this.syncPermissionStyle();
          },
        },
      });
      const controlRow = el(
        doc,
        "div",
        { className: "zoa-control-row" },
        modelSelect,
        effortSelect,
        permissionSelect,
      );

      const actionButtons = [];
      const actions = el(doc, "div", { className: "zoa-actions" });
      for (const act of ACTION_DEFS) {
        const btn = button(doc, act.label, () => {
          const customText = this.els.input.value.trim();
          this.els.input.value = "";
          this.sendMessage(customText || act.defaultPrompt, act.id);
        }, "zoa-action-btn");
        actions.appendChild(btn);
        actionButtons.push(btn);
      }

      const header = el(doc, "div", { className: "zoa-header" }, topbar, metaRow, controlRow, actions);

      const historyFilter = el(doc, "select", {
        className: "zoa-select zoa-select-sm",
        on: { change: () => this.loadHistory() },
      });
      for (const [value, label] of [["item", "当前文献"], ["all", "全部会话"]]) {
        historyFilter.appendChild(el(doc, "option", { value, text: label }));
      }
      const historyClose = button(doc, "×", () => {
        history.hidden = true;
        historyBtn.setAttribute("aria-expanded", "false");
        historyBtn.classList.remove("is-active");
      }, "zoa-btn-xs");
      historyClose.title = "关闭历史面板";
      const historyHead = el(
        doc,
        "div",
        { className: "zoa-history-head" },
        el(doc, "span", { className: "zoa-history-heading", text: "历史会话" }),
        el(doc, "div", { className: "zoa-history-head-actions" }, historyFilter, historyClose),
      );
      const historyList = el(doc, "div", { className: "zoa-history-list" });
      const history = el(doc, "section", { className: "zoa-history", hidden: true }, historyHead, historyList);

      const messages = el(doc, "div", {
        className: "zoa-messages",
        attrs: { tabindex: "-1" },
        on: {
          mousedown: (ev) => {
            this._lastMsgEl = ev.target?.closest?.(".zoa-msg") || null;
            if (ev.button !== 0) return;
            if (ev.target?.closest?.("button, a, input, textarea, select, option, summary")) return;
            if (doc.activeElement !== messages && typeof messages.focus === "function") {
              try {
                messages.focus({ preventScroll: true });
              } catch (_) {
                messages.focus();
              }
            }
          },
          contextmenu: (ev) => this.handleMessagesContextMenu(ev),
        },
      });
      this.renderEmptyHint(messages);

      const input = el(doc, "textarea", {
        className: "zoa-input",
        placeholder: "向 Obsidian Vault 提问，或输入处理指令…",
        on: {
          keydown: (ev) => {
            if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
              ev.preventDefault();
              this.handleSendOrStop();
            }
          },
        },
      });
      const hint = el(doc, "span", { className: "zoa-hint", text: "Enter 发送 · Shift+Enter 换行" });
      const sendBtn = button(doc, "发送", () => this.handleSendOrStop(), "zoa-send-btn");
      const composerFoot = el(doc, "div", { className: "zoa-composer-foot" }, hint, sendBtn);
      const composerBox = el(doc, "div", { className: "zoa-composer-box" }, input, composerFoot);
      const composer = el(doc, "div", { className: "zoa-composer" }, composerBox);

      const root = el(doc, "div", { id: "zoa-root", className: "zoa-root" }, header, history, messages, composer);

      while (this.body.firstChild) {
        this.body.removeChild(this.body.firstChild);
      }
      this.body.appendChild(root);

      this.root = root;
      this.els = {
        dot,
        statusText,
        queueBadges,
        engineSelect,
        modelSelect,
        effortSelect,
        permissionSelect,
        newBtn,
        history,
        historyBtn,
        historyFilter,
        historyList,
        contextChip,
        contextTitle,
        actionButtons,
        messages,
        input,
        sendBtn,
      };
      this.syncPermissionStyle();
      this.updateModelOptions();
      this.refreshStatus();
      doc.removeEventListener?.("keydown", this._onDocKeyDown, true);
      doc.addEventListener("keydown", this._onDocKeyDown, true);
    }

    destroy() {
      this.abortController?.abort();
      this.doc?.removeEventListener?.("keydown", this._onDocKeyDown, true);
      if (this._activeContextMenu) {
        try {
          this._activeContextMenu.hidePopup?.();
        } catch (_) {}
        try {
          this._activeContextMenu.remove?.();
        } catch (_) {}
        this._activeContextMenu = null;
      }
    }

    getSelectedMessageText() {
      const messages = this.els.messages;
      if (!messages) return "";
      const selection = this.doc.defaultView?.getSelection?.();
      if (!selection || selection.isCollapsed === true) return "";
      const a = selection.anchorNode;
      const f = selection.focusNode;
      if (!a && !f) return "";
      const root = this.root || messages;
      const anchorInMsg = Boolean(a && (a === messages || messages.contains(a)));
      const focusInMsg = Boolean(f && (f === messages || messages.contains(f)));
      const anchorInRoot = Boolean(a && (a === root || root.contains(a)));
      const focusInRoot = Boolean(f && (f === root || root.contains(f)));
      const inChat =
        (anchorInMsg && focusInMsg) ||
        (anchorInMsg && focusInRoot) ||
        (focusInMsg && anchorInRoot);
      if (!inChat) return "";
      return String(selection.toString?.() ?? "");
    }

    selectNodeContents(node) {
      if (!node) return;
      const win = this.doc.defaultView;
      const selection = win?.getSelection?.();
      if (!selection || typeof this.doc.createRange !== "function") return;
      const range = this.doc.createRange();
      range.selectNodeContents(node);
      selection.removeAllRanges();
      selection.addRange(range);
    }

    _isNodeFullySelected(selection, node) {
      if (!selection || !node || selection.isCollapsed === true) return false;
      const nodeText = String(node.textContent ?? "");
      if (
        nodeText.length > 0 &&
        String(selection.toString?.() ?? "") === nodeText &&
        selection.anchorNode &&
        selection.focusNode &&
        (selection.anchorNode === node || node.contains(selection.anchorNode)) &&
        (selection.focusNode === node || node.contains(selection.focusNode))
      ) {
        return true;
      }
      if (
        typeof selection.rangeCount === "number" &&
        selection.rangeCount > 0 &&
        typeof selection.getRangeAt === "function" &&
        typeof this.doc.createRange === "function"
      ) {
        try {
          const curRange = selection.getRangeAt(0);
          if (typeof curRange?.compareBoundaryPoints === "function") {
            const nodeRange = this.doc.createRange();
            nodeRange.selectNodeContents(node);
            const RangeCtor = this.doc.defaultView?.Range || globalThis.Range;
            const START_TO_START = RangeCtor?.START_TO_START ?? 0;
            const END_TO_END = RangeCtor?.END_TO_END ?? 2;
            return (
              curRange.compareBoundaryPoints(START_TO_START, nodeRange) <= 0 &&
              curRange.compareBoundaryPoints(END_TO_END, nodeRange) >= 0
            );
          }
        } catch (_) {}
      }
      return false;
    }

    handleDocumentKeyDown(ev) {
      if (!this.root?.isConnected) return;
      const isMac =
        (typeof Zotero !== "undefined" && Zotero.isMac) ||
        /mac/i.test(this.doc.defaultView?.navigator?.platform || "");
      const accel = isMac ? (ev.metaKey && !ev.ctrlKey) : (ev.ctrlKey && !ev.metaKey);
      if (!accel || ev.altKey || ev.shiftKey) return;

      const key = String(ev.key || "").toLowerCase();
      if (key === "c") {
        const active = this.doc.activeElement;
        if (
          (isEditableElement(active) && active !== this.els.input) ||
          (isEditableElement(ev.target) && ev.target !== this.els.input)
        ) {
          return;
        }
        if (active === this.els.input || ev.target === this.els.input) {
          const start = this.els.input?.selectionStart ?? 0;
          const end = this.els.input?.selectionEnd ?? 0;
          if (start !== end) return;
        }
        const selected = this.getSelectedMessageText();
        if (selected.length > 0 && copyToClipboard(this.doc, selected)) {
          ev.preventDefault();
          ev.stopPropagation();
        }
        return;
      }

      if (key === "a") {
        const active = this.doc.activeElement;
        const messages = this.els.messages;
        if (
          !messages ||
          !active ||
          (active !== messages && !messages.contains(active)) ||
          isEditableElement(active) ||
          isEditableElement(ev.target)
        ) {
          return;
        }
        const win = this.doc.defaultView;
        const selection = win?.getSelection?.();
        let msgEl = null;
        if (selection && selection.anchorNode) {
          const anchorEl = selection.anchorNode.nodeType === 1
            ? selection.anchorNode
            : selection.anchorNode.parentElement;
          if (anchorEl && (anchorEl === messages || messages.contains(anchorEl))) {
            msgEl = anchorEl.closest?.(".zoa-msg") || null;
          }
        }
        if (!msgEl && this._lastMsgEl && this._lastMsgEl.isConnected && messages.contains(this._lastMsgEl)) {
          msgEl = this._lastMsgEl;
        }
        const msgBody = msgEl?.querySelector?.(".zoa-msg-body") || null;
        if (msgBody && !this._isNodeFullySelected(selection, msgBody)) {
          this.selectNodeContents(msgBody);
        } else {
          this.selectNodeContents(messages);
        }
        ev.preventDefault();
        ev.stopPropagation();
      }
    }

    handleMessagesContextMenu(ev) {
      if (isEditableElement(ev.target)) return;
      ev.preventDefault();
      ev.stopPropagation();

      const selectedText = this.getSelectedMessageText();
      const msgEl = ev.target?.closest?.(".zoa-msg") || null;
      const msgBody = msgEl?.querySelector?.(".zoa-msg-body") || null;
      const msgRawText = msgEl ? (this.messageTextGetters.get(msgEl)?.() || msgBody?.textContent || "") : "";
      const linkEl = ev.target?.closest?.("a[href]") || null;
      const linkHref = linkEl?.getAttribute?.("href") || "";
      const linkCopyTarget = linkHref && linkHref !== "#"
        ? (linkEl.classList?.contains?.("zoa-vault-link") ? (linkEl.getAttribute("title") || linkHref) : linkHref)
        : "";

      if (this._activeContextMenu) {
        try {
          this._activeContextMenu.hidePopup?.();
        } catch (_) {}
        try {
          this._activeContextMenu.remove?.();
        } catch (_) {}
        this._activeContextMenu = null;
      }

      if (typeof this.doc.createXULElement !== "function") return;
      const popup = this.doc.createXULElement("menupopup");
      popup.className = "zoa-context-menu";
      const addItem = (label, onCommand, disabled = false) => {
        const item = this.doc.createXULElement("menuitem");
        item.setAttribute("label", label);
        if (disabled) {
          item.setAttribute("disabled", "true");
        } else {
          item.addEventListener("command", onCommand);
        }
        popup.appendChild(item);
        return item;
      };

      addItem("复制", () => {
        if (selectedText) copyToClipboard(this.doc, selectedText);
      }, !selectedText);

      if (linkCopyTarget) {
        addItem("复制链接", () => {
          copyToClipboard(this.doc, linkCopyTarget);
        });
      }

      if (msgEl && msgRawText) {
        addItem("复制整条消息", () => {
          copyToClipboard(this.doc, msgRawText);
        });
      }

      popup.appendChild(this.doc.createXULElement("menuseparator"));

      if (msgBody) {
        addItem("全选当前消息", () => {
          try {
            this.els.messages?.focus?.({ preventScroll: true });
          } catch (_) {
            this.els.messages?.focus?.();
          }
          this.selectNodeContents(msgBody);
        });
      }

      addItem("全选聊天内容", () => {
        try {
          this.els.messages?.focus?.({ preventScroll: true });
        } catch (_) {
          this.els.messages?.focus?.();
        }
        this.selectNodeContents(this.els.messages);
      });

      const container = this.doc.querySelector("popupset") || this.doc.documentElement;
      if (!container) return;
      popup.addEventListener("popuphidden", () => {
        if (this._activeContextMenu === popup) this._activeContextMenu = null;
        popup.remove?.();
      }, { once: true });
      container.appendChild(popup);
      this._activeContextMenu = popup;
      if (typeof popup.openPopupAtScreen === "function") {
        popup.openPopupAtScreen((ev.screenX ?? 0) + 1, (ev.screenY ?? 0) + 1, true);
      }
    }

    syncPermissionStyle() {
      const sel = this.els.permissionSelect;
      if (!sel) return;
      const codex = this.engine === "codex_cli";
      const choices = codex ? CODEX_PERMISSION_DEFS : PERMISSION_DEFS;
      const mode = codex ? this.codexPermissionMode : this.permissionMode;
      const def = choices.find((item) => item.value === mode) || choices[0];
      sel.replaceChildren(...choices.map((item) =>
        el(this.doc, "option", { value: item.value, text: item.label, title: item.title }),
      ));
      sel.className = `zoa-select zoa-select-perm ${def.cls}`;
      sel.title = def.title;
      sel.value = def.value;
      this.syncActionButtons();
    }

    syncActionButtons() {
      const codexReadOnly = this.engine === "codex_cli" && this.codexPermissionMode === "read_only";
      this.els.actionButtons.forEach((btn, index) => {
        btn.disabled = this.isStreaming || (codexReadOnly && ACTION_DEFS[index].id !== "query_wiki");
      });
    }

    get selectedModel() {
      return this.engine === "codex_cli" ? this.codexModel : this.model;
    }

    set selectedModel(value) {
      if (this.engine === "codex_cli") {
        this.codexModel = value;
        setPrefString(PREF_CODEX_MODEL, value);
      } else {
        this.model = value;
        setPrefString(PREF_MODEL, value);
      }
    }

    get selectedEffort() {
      return this.engine === "codex_cli" ? this.codexReasoningEffort : this.reasoningEffort;
    }

    set selectedEffort(value) {
      if (this.engine === "codex_cli") {
        this.codexReasoningEffort = value;
        setPrefString(PREF_CODEX_EFFORT, value);
      } else {
        this.reasoningEffort = value;
        setPrefString(PREF_REASONING_EFFORT, value);
      }
    }

    get codexModelDetails() {
      const catalog = this.modelsByEngine.codex_cli;
      const model = this.codexModel || catalog?.default_model;
      return catalog?.models?.find((item) => item.id === model);
    }

    updateModelOptions() {
      const sel = this.els.modelSelect;
      if (!sel) return;
      const doc = this.doc;
      const engineInfo = this.modelsByEngine?.[this.engine];
      const codex = this.engine === "codex_cli";
      const models = Array.isArray(engineInfo?.models) ? engineInfo.models : [];

      const defaultModel = codex ? models.find((item) => item.id === engineInfo?.default_model) : null;
      const defaultLabel = defaultModel ? `默认（${defaultModel.label}）` : "默认模型";
      sel.replaceChildren(el(doc, "option", { value: "", text: defaultLabel }));
      for (const item of models) {
        sel.appendChild(el(doc, "option", { value: item.id, text: item.label || item.id }));
      }

      if (this.selectedModel && !models.some((item) => item.id === this.selectedModel)) {
        if (models.length === 0) {
          sel.appendChild(el(doc, "option", { value: this.selectedModel, text: this.selectedModel }));
        } else {
          this.selectedModel = "";
        }
      }
      sel.value = this.selectedModel;
      sel.disabled = this.isStreaming || (codex && sel.options.length <= 1);
      this.updateEffortOptions();
    }

    updateEffortOptions() {
      const sel = this.els.effortSelect;
      if (!sel) return;
      const doc = this.doc;
      const engineInfo = this.modelsByEngine?.[this.engine];
      const models = Array.isArray(engineInfo?.models) ? engineInfo.models : [];
      const codex = this.engine === "codex_cli";
      const selected = codex ? this.codexModelDetails : models.find((item) => item.id === this.model);

      let efforts = [];
      if (selected) {
        efforts = Array.isArray(selected.efforts) ? selected.efforts : [];
      } else if (!this.model && this.engine === "antigravity_cli") {
        efforts = ALL_EFFORTS;
      }

      const defaultEffort = codex && selected?.default_effort;
      const defaultLabel = defaultEffort ? `默认（${EFFORT_LABELS[defaultEffort]}）` : "默认强度";
      sel.replaceChildren(el(doc, "option", { value: "", text: defaultLabel }));
      if (efforts.length > 0) {
        for (const eff of efforts) {
          sel.appendChild(el(doc, "option", { value: eff, text: EFFORT_LABELS[eff] || eff }));
        }
        this._effortSupported = true;
        if (this.selectedEffort && !efforts.includes(this.selectedEffort)) {
          this.selectedEffort = "";
        }
        sel.value = this.selectedEffort;
        sel.disabled = this.isStreaming;
        sel.title = "调整思考强度";
      } else if (models.length === 0 && this.reasoningEffort && this.engine === "antigravity_cli") {
        this._effortSupported = true;
        sel.appendChild(
          el(doc, "option", { value: this.reasoningEffort, text: EFFORT_LABELS[this.reasoningEffort] || this.reasoningEffort }),
        );
        sel.value = this.reasoningEffort;
        sel.disabled = this.isStreaming;
        sel.title = "调整思考强度";
      } else {
        this._effortSupported = false;
        sel.value = "";
        sel.disabled = true;
        sel.title = "当前模型不支持调整思考强度";
      }
    }

    renderEmptyHint(container) {
      const doc = this.doc;
      const empty = el(
        doc,
        "div",
        { className: "zoa-empty" },
        el(doc, "div", { className: "zoa-empty-title", text: "Obsidian Vault 助手已就绪" }),
        el(doc, "div", { className: "zoa-empty-desc", text: "支持基于知识库问答、整理待处理剪藏与回写结论。" }),
        el(
          doc,
          "ul",
          { className: "zoa-empty-tips" },
          el(doc, "li", { text: "选中 Zotero 文献后，点击「Vault 问答」检索相关笔记" }),
          el(doc, "li", { text: "写入或命令操作会弹出审批卡片，由你逐项确认" }),
          el(doc, "li", { text: "回答中的 [[双链]] 与表格、公式均支持离线交互" }),
        ),
      );
      container.appendChild(empty);
    }

    updateItem(item) {
      const previousItem = this.currentContext?.item_key;
      this.currentContext = extractZoteroContext(item, this.doc);
      if (
        previousItem !== this.currentContext?.item_key &&
        this.els.historyFilter?.value === "item" &&
        !this.els.history.hidden
      ) {
        this.loadHistory();
      }
      if (!this.els.contextTitle) return;
      if (this.currentContext && this.currentContext.title) {
        this.els.contextTitle.textContent = this.currentContext.title;
        this.els.contextChip.title = `当前文献：${this.currentContext.title}（点击切换附带）`;
      } else {
        this.els.contextTitle.textContent = "未选中文献条目（纯 Vault 对话）";
        this.els.contextChip.title = "未选中文献条目，当前以纯 Vault 模式对话";
      }
    }

    async refreshStatus(forceRefreshModels = false) {
      const fetchFn = getFetch(this.doc);
      const base = getBridgeUrl();
      const modelsQuery = `?engine=${this.engine}${forceRefreshModels ? "&refresh=1" : ""}`;
      try {
        const [healthRes, vaultRes, modelsRes] = await Promise.all([
          fetchFn(`${base}/health`),
          fetchFn(`${base}/vault/status`),
          fetchFn(`${base}/models${modelsQuery}`).catch(() => null),
        ]);
        if (!healthRes.ok) {
          throw new Error(`HTTP ${healthRes.status}`);
        }
        const health = await healthRes.json();
        const engineInfo = health.engines?.[this.engine] || {};
        this.vaultPaths = [health.vault?.vault_path, health.vault?.resolved_path].filter(Boolean);
        this.vaultName = health.vault?.vault_path?.split("/").filter(Boolean).at(-1) || "Obsidian Vault";

        if (modelsRes?.ok) {
          const modelsData = await modelsRes.json().catch(() => null);
          if (modelsData?.engines) {
            Object.assign(this.modelsByEngine, modelsData.engines);
            this.updateModelOptions();
          }
        }

        const badges = [];
        if (vaultRes.ok) {
          const vaultData = await vaultRes.json();
          const counts = vaultData.queue?.counts || {};
          const unprocessed = counts.unprocessed ?? 0;
          const pending = counts.pending_review ?? 0;
          badges.push(el(this.doc, "span", {
            className: `zoa-queue-badge${unprocessed > 0 ? " is-active" : ""}`,
            text: `未处理 ${unprocessed}`,
          }));
          if (pending > 0) {
            badges.push(el(this.doc, "span", {
              className: "zoa-queue-badge is-warn",
              text: `待确认 ${pending}`,
            }));
          }
        }
        this.els.queueBadges.replaceChildren(...badges);

        if (!health.vault?.ready) {
          this.els.dot.className = "zoa-dot is-warn";
          this.els.statusText.textContent = "Vault 未就绪";
        } else if (!engineInfo.ready) {
          this.els.dot.className = "zoa-dot is-warn";
          this.els.statusText.textContent = engineInfo.message || "引擎未就绪";
        } else {
          this.els.dot.className = "zoa-dot is-ok";
          this.els.statusText.textContent = "已连接";
        }
      } catch (_) {
        this.els.queueBadges.replaceChildren();
        this.els.dot.className = "zoa-dot is-err";
        this.els.statusText.textContent = "Bridge 未连接";
      }
    }

    resetSession() {
      if (this.isStreaming) return;
      this.sessionId = null;
      this.activeApprovals.clear();
      this.els.messages.replaceChildren();
      this.renderEmptyHint(this.els.messages);
    }

    async bridge(path, options) {
      const response = await getFetch(this.doc)(`${getBridgeUrl()}${path}`, options);
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : `HTTP ${response.status}`);
      }
      return response.json();
    }

    async loadHistory() {
      const revision = ++this.historyRevision;
      const { historyList, historyFilter } = this.els;
      const key = this.currentContext?.item_key;
      if (historyFilter.value === "item" && !key) {
        historyList.replaceChildren(
          el(this.doc, "div", { className: "zoa-history-empty", text: "请选择 Zotero 文献，或切换为「全部会话」。" }),
        );
        return;
      }
      const query = historyFilter.value === "item" ? `?item_key=${encodeURIComponent(key)}` : "";
      historyList.replaceChildren(el(this.doc, "div", { className: "zoa-history-empty", text: "正在加载历史…" }));
      try {
        const sessions = await this.bridge(`/sessions${query}`);
        if (revision !== this.historyRevision) return;
        historyList.replaceChildren();
        if (!sessions.length) {
          historyList.appendChild(el(this.doc, "div", { className: "zoa-history-empty", text: "暂无历史会话" }));
          return;
        }
        for (const session of sessions) {
          const path = `/sessions/${encodeURIComponent(session.id)}`;
          const isCurrent = session.id === this.sessionId;
          const metaParts = [formatTime(session.updated_at), session.item_title].filter(Boolean);
          const mainBtn = el(
            this.doc,
            "button",
            {
              type: "button",
              className: "zoa-history-main",
              title: [session.title, ...metaParts].filter(Boolean).join(" · "),
              on: { click: () => this.restoreSession(path) },
            },
            el(this.doc, "span", { className: "zoa-history-name", text: session.title || "未命名会话" }),
            el(this.doc, "span", { className: "zoa-history-meta", text: metaParts.join(" · ") || "本地会话" }),
          );

          const renameBtn = button(this.doc, "重命名", async () => {
            const newTitle = this.doc.defaultView.prompt("会话标题", session.title)?.trim();
            if (newTitle && newTitle !== session.title) {
              await this.editHistory(path, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ title: newTitle }),
              });
            }
          }, "zoa-btn-xs");

          const removeBtn = button(this.doc, "删除", async () => {
            if (this.isStreaming || !this.doc.defaultView.confirm(`删除会话「${session.title}」？`)) return;
            await this.editHistory(path, { method: "DELETE" }, session.id);
          }, "zoa-btn-xs is-danger");

          const row = el(
            this.doc,
            "div",
            { className: `zoa-history-item${isCurrent ? " is-current" : ""}` },
            mainBtn,
            el(this.doc, "div", { className: "zoa-history-ops" }, renameBtn, removeBtn),
          );
          historyList.appendChild(row);
        }
      } catch (err) {
        if (revision === this.historyRevision) {
          historyList.replaceChildren(
            el(this.doc, "div", { className: "zoa-history-empty", text: `无法加载历史：${err.message}` }),
          );
        }
      }
    }

    async editHistory(path, options, deletedId) {
      try {
        await this.bridge(path, options);
        if (deletedId === this.sessionId) this.resetSession();
        await this.loadHistory();
      } catch (err) {
        this.doc.defaultView.alert(err.message);
      }
    }

    async restoreSession(path) {
      if (this.isStreaming) return;
      const revision = ++this.historyRevision;
      try {
        const session = await this.bridge(path);
        if (this.isStreaming || revision !== this.historyRevision) return;
        this.resetSession();
        this.sessionId = session.id;
        this.engine = session.engine;
        this.els.engineSelect.value = session.engine;
        this.syncPermissionStyle();
        this.updateModelOptions();
        this.els.history.hidden = true;
        this.els.historyBtn.setAttribute("aria-expanded", "false");
        this.els.historyBtn.classList.remove("is-active");
        for (const message of session.messages) {
          if (message.role === "user") {
            this.appendUserBubble(message.content, message.action);
          } else {
            const bubble = this.appendAssistantBubble({ streaming: false });
            for (const thought of message.thoughts || []) {
              this.addTraceEvent(bubble, { type: "thought", content: thought });
            }
            for (const toolEvt of message.tools || []) {
              this.addTraceEvent(bubble, toolEvt);
            }
            this.renderTrace(bubble);
            const answerContent = message.content || "（没有返回文本）";
            bubble.rawText = answerContent;
            if (bubble.copyBtn) bubble.copyBtn.hidden = !answerContent;
            this.renderAnswer(bubble.body, answerContent, true);
            for (const approval of message.approvals || []) {
              this.showApproval(bubble, approval);
            }
          }
        }
        this.scrollToBottom();
        this.refreshStatus();
      } catch (err) {
        this.doc.defaultView.alert(err.message);
      }
    }

    renderAnswer(container, text, complete = false) {
      try {
        ZOARenderer.render(this.doc, container, text, {
          complete,
          vaultName: this.vaultName,
          vaultPaths: this.vaultPaths,
          drawDiagram: renderZOADiagram,
        });
      } catch (err) {
        if (typeof Zotero !== "undefined" && Zotero.logError) Zotero.logError(err);
        container.textContent = String(text || "");
      }
    }

    extractToolTarget(name, args) {
      if (!args || typeof args !== "object") return "";
      if (name === "run_command") {
        return String(args.toolSummary || args.CommandLine || "").trim();
      }
      const pathKeys = [
        "Path", "TargetFile", "AbsolutePath", "DirectoryPath", "SearchPath",
        "path", "file_path", "relative_path", "source_rel_path",
      ];
      let target = "";
      for (const key of pathKeys) {
        if (typeof args[key] === "string" && args[key].trim()) {
          target = this.shortenPath(args[key]);
          break;
        }
      }
      const query = args.Query || args.Pattern || args.query;
      if (typeof query === "string" && query.trim()) {
        return target ? `${target} · "${query.trim()}"` : `"${query.trim()}"`;
      }
      return target;
    }

    addTraceEvent(bubble, event) {
      const trace = bubble.trace;
      if (event.type === "thought") {
        if (event.content) trace.thoughts.push(event.content);
        return;
      }
      const data = event.data || {};
      const name = data.name || event.content || "tool";
      if (event.type === "tool_call") {
        const args = data.args && typeof data.args === "object" ? data.args : {};
        trace.steps.push({
          name,
          args,
          target: this.extractToolTarget(name, args),
          status: "running",
          output: null,
          error: null,
        });
        return;
      }
      if (event.type === "tool_result") {
        let step = null;
        for (let i = trace.steps.length - 1; i >= 0; i--) {
          if (trace.steps[i].name === name && trace.steps[i].status === "running") {
            step = trace.steps[i];
            break;
          }
        }
        if (!step) {
          step = { name, args: {}, target: "", status: "ok", output: null, error: null };
          trace.steps.push(step);
        }
        step.error = data.error ? String(data.error) : null;
        step.output = data.output ?? null;
        step.status = step.error ? "error" : "ok";
      }
    }

    renderTrace(bubble) {
      const doc = this.doc;
      const { thoughts, steps, usage, streaming } = bubble.trace;
      const thoughtText = thoughts.join("").trim();
      const thoughtTokens = extractThoughtTokens(usage);
      if (!thoughtText && !steps.length && !thoughtTokens) {
        bubble.traceDetails.hidden = true;
        return;
      }
      bubble.traceDetails.hidden = false;

      const errCount = steps.filter((s) => s.status === "error").length;
      if (streaming && steps.length) {
        let activeStep = steps[steps.length - 1];
        for (let i = steps.length - 1; i >= 0; i--) {
          if (steps[i].status === "running") {
            activeStep = steps[i];
            break;
          }
        }
        const meta = TOOL_META[activeStep.name] || { label: activeStep.name, icon: "⚙" };
        const targetPart = activeStep.target ? ` ${activeStep.target}` : "";
        bubble.traceSummary.textContent = `正在${meta.label}${targetPart}…（已执行 ${steps.length} 步）`;
      } else {
        const parts = [];
        if (steps.length) parts.push(`执行过程 · ${steps.length} 次工具调用`);
        else parts.push("思考过程");
        if (thoughtTokens) parts.push(`思考 ${thoughtTokens} tokens`);
        if (errCount) parts.push(`${errCount} 项异常`);
        bubble.traceSummary.textContent = parts.join(" · ");
      }

      const nodes = [];
      if (thoughtText) {
        nodes.push(
          el(
            doc,
            "div",
            { className: "zoa-thought-box" },
            el(doc, "div", { className: "zoa-thought-label", text: "思考正文" }),
            el(doc, "div", { className: "zoa-thought-text", text: thoughtText }),
          ),
        );
      }

      if (steps.length) {
        const list = el(doc, "div", { className: "zoa-step-list" });
        for (const step of steps) {
          const meta = TOOL_META[step.name] || { label: step.name, icon: "⚙" };
          const outputStr = step.output == null
            ? ""
            : (typeof step.output === "string" ? step.output.trim() : JSON.stringify(step.output));
          let badgeText = "";
          if (step.status === "running") badgeText = "进行中";
          else if (step.error) badgeText = "失败";
          else if (outputStr && !outputStr.includes("\n") && outputStr.length <= 36) badgeText = outputStr;
          else if (outputStr) badgeText = "已完成";

          const summary = el(
            doc,
            "summary",
            { className: "zoa-step-summary" },
            el(doc, "span", { className: "zoa-step-dot" }),
            el(doc, "span", { className: "zoa-step-icon", text: meta.icon }),
            el(doc, "span", { className: "zoa-step-name", text: meta.label }),
            step.target
              ? el(doc, "span", { className: "zoa-step-target", text: step.target, title: step.target })
              : null,
            badgeText ? el(doc, "span", { className: "zoa-step-result", text: badgeText }) : null,
          );

          const detailParts = [];
          const filteredArgs = Object.fromEntries(
            Object.entries(step.args || {}).filter(([k]) => k !== "WaitMsBeforeAsync"),
          );
          if (Object.keys(filteredArgs).length) {
            detailParts.push(`参数: ${JSON.stringify(filteredArgs, null, 2)}`);
          }
          if (step.error) {
            detailParts.push(`错误: ${step.error}`);
          } else if (outputStr) {
            detailParts.push(`输出: ${outputStr.slice(0, 1500)}`);
          }

          const stepEl = el(
            doc,
            "details",
            { className: "zoa-step", dataset: { status: step.status } },
            summary,
            detailParts.length
              ? el(doc, "pre", { className: "zoa-step-detail", text: detailParts.join("\n\n") })
              : null,
          );
          list.appendChild(stepEl);
        }
        nodes.push(list);
      }
      bubble.traceBody.replaceChildren(...nodes);
    }

    renderApprovalPreview(container, record) {
      const doc = this.doc;
      container.replaceChildren();
      let args = null;
      if (record.preview) {
        try {
          const parsed = JSON.parse(record.preview);
          if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) args = parsed;
        } catch (_) {}
      }

      if (!args) {
        if (record.preview) {
          container.appendChild(el(doc, "pre", { className: "zoa-approval-text", text: record.preview }));
        }
        return;
      }

      const tool = record.tool_name;
      if (tool === "run_command") {
        if (args.toolSummary) {
          container.appendChild(el(doc, "div", { className: "zoa-approval-note", text: String(args.toolSummary) }));
        }
        if (args.CommandLine) {
          container.appendChild(el(doc, "pre", { className: "zoa-cmd-box", text: `$ ${args.CommandLine}` }));
        }
      } else if (["write_file", "write_to_file", "write_vault_file"].includes(tool)) {
        const content = args.Content ?? args.content ?? args.CodeContent ?? "";
        const info = truncateLines(content, 16, 1600);
        container.appendChild(
          el(doc, "div", {
            className: "zoa-approval-stats",
            text: `写入内容 · ${info.totalLines} 行 · ${info.totalChars} 字符`,
          }),
        );
        if (info.text) {
          container.appendChild(el(doc, "pre", { className: "zoa-approval-text", text: info.text }));
        }
        if (info.clipped) {
          container.appendChild(
            el(doc, "div", {
              className: "zoa-approval-more",
              text: info.remainingLines ? `… 还有 ${info.remainingLines} 行（可在下方原始参数中查看）` : "… 内容已截断",
            }),
          );
        }
      } else if (["edit_file", "replace_file_content"].includes(tool)) {
        const before = args.Target ?? args.TargetContent ?? "";
        const after = args.Replacement ?? args.ReplacementContent ?? "";
        const diffWrap = el(doc, "div", { className: "zoa-diff-box" });
        if (before) {
          const b = truncateLines(before, 8, 600);
          diffWrap.appendChild(el(doc, "pre", { className: "zoa-diff-del", text: `- ${b.text}${b.clipped ? "\n…" : ""}` }));
        }
        if (after) {
          const a = truncateLines(after, 8, 600);
          diffWrap.appendChild(el(doc, "pre", { className: "zoa-diff-add", text: `+ ${a.text}${a.clipped ? "\n…" : ""}` }));
        }
        if (diffWrap.childNodes.length) container.appendChild(diffWrap);
      } else {
        const kv = el(doc, "div", { className: "zoa-kv-list" });
        for (const [key, value] of Object.entries(args)) {
          if (key === "WaitMsBeforeAsync") continue;
          const formatted = typeof value === "string"
            ? this.shortenPath(value)
            : JSON.stringify(value);
          const previewStr = formatted.length > 220 ? formatted.slice(0, 220) + "…" : formatted;
          kv.appendChild(
            el(
              doc,
              "div",
              { className: "zoa-kv-row" },
              el(doc, "span", { className: "zoa-kv-key", text: key }),
              el(doc, "span", { className: "zoa-kv-val", text: previewStr }),
            ),
          );
        }
        if (kv.childNodes.length) container.appendChild(kv);
      }

      container.appendChild(
        el(
          doc,
          "details",
          { className: "zoa-raw-params" },
          el(doc, "summary", { text: "查看原始参数" }),
          el(doc, "pre", { text: record.preview }),
        ),
      );
    }

    showApproval(bubble, record) {
      const doc = this.doc;
      const { approval_id: id, status } = record;
      let card = this.activeApprovals.get(id);
      if (!card) {
        const meta = TOOL_META[record.tool_name] || { label: record.tool_name, icon: "⚙" };
        const shortTarget = this.shortenPath(record.target || "");
        const titleEl = el(doc, "span", { className: "zoa-approval-title", text: `${meta.icon} ${meta.label}` });
        const statusBadge = el(doc, "span", { className: "zoa-approval-badge" });
        const head = el(doc, "div", { className: "zoa-approval-head" }, titleEl, statusBadge);
        const targetEl = shortTarget
          ? el(doc, "div", { className: "zoa-approval-target", text: shortTarget, title: shortTarget })
          : null;
        const previewEl = el(doc, "div", { className: "zoa-approval-preview" });
        this.renderApprovalPreview(previewEl, record);

        const reasonEl = el(doc, "div", { className: "zoa-approval-reason", hidden: true });
        reasonEl.setAttribute("role", "status");
        const buttons = el(doc, "div", { className: "zoa-approval-buttons" });

        const decide = async (decision, reason = "") => {
          for (const btn of buttons.children) btn.disabled = true;
          try {
            const update = await this.bridge(`/approvals/${encodeURIComponent(id)}/decision`, {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
                "X-ZOA-Approval-Token": this.approvalToken || "",
              },
              body: JSON.stringify({ decision, reason }),
            });
            this.showApproval(bubble, update);
          } catch (err) {
            if (card.status !== "pending") return;
            reasonEl.hidden = false;
            reasonEl.textContent = `无法提交审批：${err.message}`;
            for (const btn of buttons.children) btn.disabled = false;
          }
        };

        if (status === "pending") {
          buttons.appendChild(button(doc, "批准本次", () => decide("approve"), "zoa-btn-sm zoa-btn-approve"));
          if (record.allow_session) {
            buttons.appendChild(
              button(doc, "本会话放行同类写操作", () => decide("session"), "zoa-btn-sm zoa-btn-secondary"),
            );
          }
          buttons.appendChild(
            button(
              doc,
              "拒绝",
              () => {
                const reason = this.doc.defaultView.prompt("拒绝原因（可留空）", "");
                if (reason !== null) decide("reject", reason.slice(0, 500));
              },
              "zoa-btn-sm zoa-btn-reject",
            ),
          );
        }

        const section = el(
          doc,
          "section",
          { className: "zoa-approval" },
          head,
          targetEl,
          previewEl,
          reasonEl,
          buttons,
        );
        bubble.msg.insertBefore(section, bubble.body);
        card = { section, statusBadge, previewEl, reasonEl, buttons, status };
        this.activeApprovals.set(id, card);
      }

      card.status = status;
      card.section.dataset.status = status;
      card.statusBadge.textContent = APPROVAL_STATUS_LABEL[status] || status;
      if (record.reason) {
        card.reasonEl.hidden = false;
        card.reasonEl.textContent = `原因：${record.reason}`;
      } else {
        card.reasonEl.hidden = true;
      }
      if (status !== "pending") {
        card.buttons.replaceChildren();
        card.previewEl.classList.add("is-compact");
      }
    }

    setStreamingState(streaming) {
      this.isStreaming = streaming;
      this.els.sendBtn.textContent = streaming ? "停止" : "发送";
      this.els.sendBtn.classList.toggle("is-stop", streaming);
      this.els.engineSelect.disabled = streaming;
      if (this.els.modelSelect) {
        this.els.modelSelect.disabled = streaming ||
          (this.engine === "codex_cli" && this.els.modelSelect.options.length <= 1);
      }
      if (this.els.effortSelect) this.els.effortSelect.disabled = streaming || !this._effortSupported;
      if (this.els.permissionSelect) this.els.permissionSelect.disabled = streaming;
      this.els.newBtn.disabled = streaming;
      this.els.historyBtn.disabled = streaming;
      if (streaming) {
        this.els.history.hidden = true;
        this.els.historyBtn.setAttribute("aria-expanded", "false");
        this.els.historyBtn.classList.remove("is-active");
      }
      this.syncActionButtons();
    }

    handleSendOrStop() {
      if (this.isStreaming) {
        this.abortController?.abort();
        return;
      }
      const text = this.els.input.value.trim();
      if (!text) return;
      this.els.input.value = "";
      this.sendMessage(text, null);
    }

    appendUserBubble(text, action) {
      const doc = this.doc;
      const empty = this.els.messages.querySelector(".zoa-empty");
      if (empty) empty.remove();

      const actionLabel = action ? (ACTION_LABELS[action] || action) : "";
      const copyBtn = el(doc, "button", {
        type: "button",
        className: "zoa-msg-copy-btn",
        text: "复制",
        title: "复制消息内容",
        on: {
          click: () => {
            if (copyToClipboard(doc, text)) flashCopied(doc, copyBtn);
          },
        },
      });
      const headActions = el(
        doc,
        "div",
        { className: "zoa-msg-head-actions" },
        actionLabel ? el(doc, "span", { className: "zoa-action-badge", text: actionLabel }) : null,
        copyBtn,
      );
      const head = el(
        doc,
        "div",
        { className: "zoa-msg-head" },
        el(doc, "span", { className: "zoa-msg-role", text: "你" }),
        headActions,
      );
      const body = el(doc, "div", { className: "zoa-msg-body zoa-user-text", text });
      const msg = el(doc, "div", { className: "zoa-msg is-user" }, head, body);
      this.messageTextGetters.set(msg, () => String(text ?? ""));
      this.els.messages.appendChild(msg);
      this.scrollToBottom();
    }

    appendAssistantBubble({ streaming = true } = {}) {
      const doc = this.doc;
      const empty = this.els.messages.querySelector(".zoa-empty");
      if (empty) empty.remove();

      const roleText = { gemini: "Gemini", codex_cli: "Codex" }[this.engine] || "Antigravity";
      const streamBadge = el(
        doc,
        "span",
        { className: "zoa-stream-badge", hidden: !streaming },
        el(doc, "span", { className: "zoa-pulse" }),
        el(doc, "span", { text: "生成中" }),
      );
      const copyBtn = el(doc, "button", {
        type: "button",
        className: "zoa-msg-copy-btn",
        text: "复制",
        title: "复制回复（Markdown）",
        hidden: streaming,
      });
      const headActions = el(
        doc,
        "div",
        { className: "zoa-msg-head-actions" },
        streamBadge,
        copyBtn,
      );
      const head = el(
        doc,
        "div",
        { className: "zoa-msg-head" },
        el(doc, "span", { className: "zoa-msg-role", text: roleText }),
        headActions,
      );

      const traceSummary = el(doc, "summary", { text: "执行过程" });
      const traceBody = el(doc, "div", { className: "zoa-trace-body" });
      const traceDetails = el(doc, "details", { className: "zoa-trace", hidden: true }, traceSummary, traceBody);

      const body = el(doc, "div", { className: "zoa-msg-body" });
      if (streaming) {
        body.appendChild(el(doc, "div", { className: "zoa-loading-hint", text: "正在连接并检索 Vault…" }));
      }

      const msg = el(doc, "div", { className: "zoa-msg is-assistant" }, head, traceDetails, body);
      this.els.messages.appendChild(msg);
      this.scrollToBottom();

      const bubble = {
        msg,
        streamBadge,
        copyBtn,
        rawText: "",
        traceDetails,
        traceSummary,
        traceBody,
        body,
        trace: { thoughts: [], steps: [], usage: null, streaming },
      };
      copyBtn.addEventListener("click", () => {
        const content = bubble.rawText || bubble.body.textContent || "";
        if (copyToClipboard(doc, content)) flashCopied(doc, copyBtn);
      });
      this.messageTextGetters.set(msg, () => bubble.rawText || bubble.body.textContent || "");
      return bubble;
    }

    scrollToBottom() {
      this.els.messages.scrollTop = this.els.messages.scrollHeight;
    }

    async sendMessage(text, action) {
      if (this.isStreaming) return;
      const crypto = this.doc.defaultView.crypto;
      const randomHex = (size) => Array.from(
        crypto.getRandomValues(new Uint8Array(size)),
        (byte) => byte.toString(16).padStart(2, "0"),
      ).join("");
      if (!this.sessionId) this.sessionId = randomHex(16);
      this.approvalToken = randomHex(32);
      this.appendUserBubble(text, action);
      const bubble = this.appendAssistantBubble({ streaming: true });

      const AbortCtor = getAbortController(this.doc);
      const DecoderCtor = getTextDecoder(this.doc);
      const fetchFn = getFetch(this.doc);

      this.abortController = new AbortCtor();
      this.setStreamingState(true);

      let answerText = "";
      let hasError = false;
      let completed = false;
      let renderFrame = null;
      const win = this.doc.defaultView;
      const renderPartial = () => {
        if (renderFrame !== null) return;
        renderFrame = win.requestAnimationFrame(() => {
          renderFrame = null;
          try {
            bubble.rawText = answerText;
            if (bubble.copyBtn) bubble.copyBtn.hidden = !answerText;
            this.renderAnswer(bubble.body, answerText);
            this.scrollToBottom();
          } catch (err) {
            if (typeof Zotero !== "undefined" && Zotero.logError) Zotero.logError(err);
          }
        });
      };

      const codexModel = this.engine === "codex_cli" ? this.codexModelDetails : null;
      try {
        const resp = await fetchFn(`${getBridgeUrl()}/chat/stream`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal: this.abortController.signal,
          body: JSON.stringify({
            session_id: this.sessionId,
            message: text,
            engine: this.engine,
            model: this.selectedModel || codexModel?.id || null,
            reasoning_effort: this._effortSupported ? this.selectedEffort || codexModel?.default_effort || null : null,
            permission_mode: this.engine === "codex_cli" ? this.codexPermissionMode : this.permissionMode || null,
            approval_token: this.approvalToken,
            action,
            zotero_context: this.includeContext ? this.currentContext : null,
          }),
        });

        if (!resp.ok || !resp.body) {
          const body = await resp.json().catch(() => ({}));
          throw new Error(typeof body.detail === "string" ? body.detail : `Bridge 请求失败：HTTP ${resp.status}`);
        }

        const reader = resp.body.getReader();
        const decoder = new DecoderCtor("utf-8");
        let buffer = "";

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          let sepIndex;
          while ((sepIndex = buffer.indexOf("\n\n")) !== -1) {
            const rawEvent = buffer.slice(0, sepIndex);
            buffer = buffer.slice(sepIndex + 2);

            for (const line of rawEvent.split("\n")) {
              if (!line.startsWith("data: ")) continue;
              let evt;
              try {
                evt = JSON.parse(line.slice(6));
              } catch (_) {
                continue;
              }
              if (["thought", "tool_call", "tool_result"].includes(evt.type)) {
                this.addTraceEvent(bubble, evt);
                this.renderTrace(bubble);
              } else if (evt.type === "approval_request" || evt.type === "approval_update") {
                this.showApproval(bubble, evt.data);
              } else if (evt.type === "delta") {
                answerText += evt.content || "";
                renderPartial();
              } else if (evt.type === "done") {
                completed = true;
                if (evt.data?.usage) {
                  bubble.trace.usage = evt.data.usage;
                }
              } else if (evt.type === "error") {
                hasError = true;
                bubble.msg.classList.add("is-error");
                answerText += `\n\n错误：${evt.content}`;
              }
              this.scrollToBottom();
            }
          }
        }

        if (!answerText && !hasError) answerText = "（已完成，未返回文本内容）";
      } catch (err) {
        if (err?.name === "AbortError") {
          answerText += "\n\n[已停止]";
        } else {
          bubble.msg.classList.add("is-error");
          answerText += `\n\n连接失败：${err?.message || err}`;
        }
      } finally {
        try {
          if (renderFrame !== null) win.cancelAnimationFrame(renderFrame);
          bubble.trace.streaming = false;
          bubble.streamBadge.hidden = true;
          this.renderTrace(bubble);
          bubble.rawText = answerText;
          if (bubble.copyBtn) bubble.copyBtn.hidden = !answerText;
          this.renderAnswer(bubble.body, answerText, completed);
          for (const [id, card] of this.activeApprovals) {
            if (card.status === "pending") {
              this.showApproval(bubble, { approval_id: id, status: "rejected", reason: "会话已结束" });
            }
          }
          this.scrollToBottom();
        } catch (err) {
          if (typeof Zotero !== "undefined" && Zotero.logError) Zotero.logError(err);
        } finally {
          this.abortController = null;
          this.approvalToken = null;
          this.setStreamingState(false);
          this.refreshStatus();
        }
      }
    }
  }

  const controllers = new WeakMap();

  function registerSection() {
    if (registeredPaneID) {
      Zotero.ItemPaneManager.unregisterSection(registeredPaneID);
      registeredPaneID = null;
    }

    registeredPaneID = Zotero.ItemPaneManager.registerSection({
      paneID: PANE_ID,
      pluginID: PLUGIN_ID,
      header: {
        l10nID: "obsidian-agent-panel-head",
        icon: "chrome://obsidianagent/content/icons/icon.svg",
      },
      sidenav: {
        l10nID: "obsidian-agent-panel-sidenav",
        icon: "chrome://obsidianagent/content/icons/icon.svg",
      },
      onInit: ({ doc, body, setEnabled }) => {
        ensureStylesheet(doc);
        setEnabled(true);
      },
      onItemChange: ({ doc, body, item, setEnabled }) => {
        setEnabled(true);
        const controller = controllers.get(body);
        if (controller) {
          controller.updateItem(item || null);
        }
        return true;
      },
      onRender: ({ doc, body, item }) => {
        ensureStylesheet(doc);
        let controller = controllers.get(body);
        if (!controller || !body.querySelector("#zoa-root")) {
          controller?.destroy?.();
          controller = new SidebarController(doc, body);
          controllers.set(body, controller);
        }
        controller.updateItem(item || null);
      },
      onDestroy: ({ body }) => {
        controllers.get(body)?.destroy?.();
        controllers.delete(body);
      },
    });
  }

  Zotero.ObsidianAgent = {
    hooks: {
      async onStartup() {
        registerSection();
      },
      async onMainWindowLoad(win) {
        win?.MozXULElement?.insertFTLIfNeeded("obsidian-agent.ftl");
      },
      async onMainWindowUnload(win) {
        removeStylesheets(win?.document);
      },
      async onShutdown() {
        for (const win of Zotero.getMainWindows()) {
          removeStylesheets(win?.document);
        }
        if (registeredPaneID) {
          Zotero.ItemPaneManager.unregisterSection(registeredPaneID);
          registeredPaneID = null;
        }
      },
    },
  };
})();
