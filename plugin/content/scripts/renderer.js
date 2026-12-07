/* Markdown rendering for the privileged Zotero sidebar. */
(() => {
  const HTML_NS = "http://www.w3.org/1999/xhtml";
  const md = markdownit({ html: false, xhtmlOut: true, linkify: false, typographer: false });
  const defaultValidateLink = md.validateLink.bind(md);
  md.validateLink = (url) => defaultValidateLink(url) || /^file:\/\//i.test(String(url || "").trim());
  const escape = md.utils.escapeHtml;
  const vaultRoots = "wiki|raw|notes";
  const vaultPath = new RegExp(`^(?:${vaultRoots})/[^\\n]+\\.md(?:#[^\\n]+)?$`, "i");
  const pathInText = new RegExp(
    `\\b(?:${vaultRoots})/[^\\s<>"'\\[\\]，。；、]+?\\.md(?:#[^\\s，。；、]+)?(?=$|[\\s),.!?，。；、])`,
    "gi"
  );
  let diagramId = 0;

  function createEl(doc, tag, className, text) {
    const node = doc.createElementNS(HTML_NS, tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function obsidianURL(path, env) {
    const clean = String(path || "").trim();
    const parts = clean.split("/");
    if (!clean || /[\\\u0000-\u001f]/.test(clean) || parts.some(part => !part || part === ".." || part === ".")) {
      return "";
    }
    const vault = encodeURIComponent(env?.vaultName || "Obsidian Vault");
    return `obsidian://open?vault=${vault}&file=${encodeURIComponent(clean)}`;
  }

  function obsidianLink(target, label, env) {
    const cleanTarget = String(target || "").trim();
    const url = obsidianURL(cleanTarget, env);
    if (!url) return escape(label);
    return `<a class="zoa-wikilink zoa-vault-link" href="${escape(url)}" title="${escape(cleanTarget)}">${escape(label)}</a>`;
  }

  function extractVaultRelFromFileUrl(url, env) {
    if (!/^file:\/\//i.test(url)) return "";
    let raw = url.replace(/^file:\/\/(?:localhost)?/i, "");
    const hashIdx = raw.indexOf("#");
    if (hashIdx >= 0) raw = raw.slice(0, hashIdx);
    const queryIdx = raw.indexOf("?");
    if (queryIdx >= 0) raw = raw.slice(0, queryIdx);
    let decoded = raw;
    try {
      decoded = decodeURIComponent(raw);
    } catch (_) {
      return "";
    }
    const normalizedPath = decoded.replace(/\/+$/, "");
    const roots = Array.isArray(env?.vaultPaths) ? env.vaultPaths : [];
    for (const root of roots) {
      if (!root) continue;
      const normRoot = String(root).replace(/\/+$/, "");
      if (!normRoot) continue;
      if (normalizedPath.startsWith(normRoot + "/")) {
        const rel = normalizedPath.slice(normRoot.length + 1);
        if (rel && !rel.split("/").some(part => !part || part === ".." || part === ".")) {
          return rel;
        }
      }
    }
    return "";
  }

  md.inline.ruler.before("link", "vault_link", (state, silent) => {
    const match = /^\[\[([^\]\n]+)\]\]/.exec(state.src.slice(state.pos, state.posMax));
    if (!match) return false;
    if (!silent) state.push("vault_link", "", 0).content = match[1];
    state.pos += match[0].length;
    return true;
  });

  md.renderer.rules.vault_link = (tokens, index, options, env) => {
    const text = tokens[index].content;
    const bar = text.indexOf("|");
    const target = bar < 0 ? text : text.slice(0, bar);
    const alias = bar < 0 ? text : text.slice(bar + 1);
    return obsidianLink(target, alias || target, env);
  };

  md.core.ruler.after("text_join", "plain_vault_paths", state => {
    for (const block of state.tokens) {
      if (!block.children) continue;
      let insideLink = 0;
      block.children = block.children.flatMap(token => {
        if (token.type === "link_open") insideLink++;
        if (token.type === "link_close") insideLink--;
        if (token.type !== "text" || insideLink) return [token];
        const result = [];
        let last = 0;
        for (const match of token.content.matchAll(pathInText)) {
          if (match.index > last) {
            result.push(Object.assign(new state.Token("text", "", 0), {
              content: token.content.slice(last, match.index),
            }));
          }
          result.push(Object.assign(new state.Token("vault_link", "", 0), { content: match[0] }));
          last = match.index + match[0].length;
        }
        if (!last) return [token];
        if (last < token.content.length) {
          result.push(Object.assign(new state.Token("text", "", 0), { content: token.content.slice(last) }));
        }
        return result;
      });
    }
  });

  md.renderer.rules.code_inline = (tokens, index, options, env) => {
    const raw = tokens[index].content.trim();
    const wikiMatch = /^\[\[([^\]\n]+)\]\]$/.exec(raw);
    if (wikiMatch) {
      const inner = wikiMatch[1];
      const bar = inner.indexOf("|");
      const target = bar < 0 ? inner : inner.slice(0, bar);
      const alias = bar < 0 ? inner : inner.slice(bar + 1);
      return obsidianLink(target, alias || target, env);
    }
    if (vaultPath.test(raw)) {
      return obsidianLink(raw, raw, env);
    }
    return `<code>${escape(tokens[index].content)}</code>`;
  };

  md.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
    const token = tokens[index];
    const original = token.attrGet("href") || "";
    let decoded = original;
    try {
      decoded = decodeURIComponent(original);
    } catch (_) {}

    const fileRel = extractVaultRelFromFileUrl(original, env);
    if (fileRel) {
      token.attrSet("href", obsidianURL(fileRel, env) || "#");
      token.attrSet("class", "zoa-wikilink zoa-vault-link");
      token.attrSet("title", fileRel);
    } else if (vaultPath.test(decoded)) {
      const cleanRel = decoded.split("#")[0];
      token.attrSet("href", obsidianURL(cleanRel, env) || "#");
      token.attrSet("class", "zoa-wikilink zoa-vault-link");
      token.attrSet("title", cleanRel);
    } else if (/^https?:\/\//i.test(original)) {
      token.attrSet("class", "zoa-ext-link");
      token.attrSet("title", original);
    } else {
      token.attrSet("href", "#");
    }
    return renderer.renderToken(tokens, index, options);
  };

  // Render remote Markdown images as text so reading an answer makes no network requests.
  md.renderer.rules.image = (tokens, index) => escape(tokens[index].content);
  md.renderer.rules.table_open = () => '<div class="zoa-table-scroll"><table>';
  md.renderer.rules.table_close = () => '</table></div>';

  md.inline.ruler.before("escape", "math_inline", (state, silent) => {
    if (state.src[state.pos] !== "$") return false;
    const match = /^\$((?:\\.|[^$\n\\])+?)\$(?![\d$])/.exec(state.src.slice(state.pos, state.posMax));
    if (!match || /^\s|\s$/.test(match[1])) return false;
    if (!silent) state.push("math_inline", "", 0).content = match[1];
    state.pos += match[0].length;
    return true;
  });

  md.block.ruler.before("fence", "math_block", (state, start, end, silent) => {
    if (state.sCount[start] - state.blkIndent >= 4) return false;
    const first = state.src.slice(state.bMarks[start] + state.tShift[start], state.eMarks[start]).trim();
    if (!first.startsWith("$$")) return false;
    const lines = [first.slice(2)];
    let line = start;
    while (!lines.at(-1).endsWith("$$")) {
      line++;
      if (line >= end) return false;
      lines.push(state.src.slice(state.bMarks[line] + state.tShift[line], state.eMarks[line]).trimEnd());
    }
    if (silent) return true;
    lines[lines.length - 1] = lines.at(-1).slice(0, -2);
    state.line = line + 1;
    const token = state.push("math_block", "", 0);
    token.content = lines.join("\n").trim();
    token.map = [start, state.line];
    return true;
  }, { alt: ["paragraph", "reference", "blockquote", "list"] });

  function math(content, displayMode) {
    try {
      return katex.renderToString(content, { displayMode, trust: false, throwOnError: true });
    } catch (_) {
      return escape(displayMode ? `$$${content}$$` : `$${content}$`);
    }
  }

  md.renderer.rules.math_inline = (tokens, index) => math(tokens[index].content, false);
  md.renderer.rules.math_block = (tokens, index) => `<div class="zoa-math">${math(tokens[index].content, true)}</div>\n`;

  function codeBlock(token) {
    const rawLang = (token.info || "").trim().split(/\s+/)[0];
    const isMermaid = rawLang.toLowerCase() === "mermaid";
    const label = rawLang || "text";
    return `<div class="zoa-code${isMermaid ? " zoa-mermaid" : ""}">` +
      `<div class="zoa-code-bar">` +
      `<span class="zoa-code-lang">${escape(label)}</span>` +
      `<div class="zoa-code-actions"></div>` +
      `</div>` +
      `<pre><code>${escape(token.content)}</code></pre></div>\n`;
  }

  md.renderer.rules.fence = (tokens, index) => codeBlock(tokens[index]);
  md.renderer.rules.code_block = (tokens, index) => codeBlock(tokens[index]);

  async function renderDiagram(doc, block, drawDiagram) {
    const source = block.querySelector("pre");
    const code = source.querySelector("code").textContent.trim();
    // Flowcharts are rendered with fixed settings and SVG labels.
    if (!/^\s*(flowchart|graph)\s/i.test(code) || code.includes("%%{")) return;
    const output = createEl(doc, "div", "zoa-diagram", "正在绘制流程图…");
    block.appendChild(output);

    try {
      const svg = await drawDiagram(doc.defaultView, `zoa-diagram-${++diagramId}`, code);
      if (!block.isConnected) return;
      const image = createEl(doc, "img");
      image.alt = "Mermaid 流程图";
      image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
      output.replaceChildren(image);

      const actions = block.querySelector(".zoa-code-actions");
      const sourceToggle = createEl(doc, "button", "zoa-code-btn", "查看源码");
      sourceToggle.type = "button";
      sourceToggle.onclick = () => {
        source.hidden = !source.hidden;
        output.hidden = !source.hidden;
        sourceToggle.textContent = source.hidden ? "查看源码" : "查看流程图";
      };

      const zoom = createEl(doc, "button", "zoa-code-btn", "展开大图");
      zoom.type = "button";
      zoom.onclick = () => {
        const expanded = output.classList.toggle("is-expanded");
        zoom.textContent = expanded ? "缩小流程图" : "展开大图";
        source.hidden = true;
        output.hidden = false;
        sourceToggle.textContent = "查看源码";
      };

      actions.prepend(sourceToggle, zoom);
      source.hidden = true;
    } catch (error) {
      if (typeof Zotero !== "undefined" && Zotero.logError) Zotero.logError(error);
      output.textContent = "无法绘制流程图，已保留源码。";
      output.title = String(error?.message || error);
      output.setAttribute("aria-label", `无法绘制流程图：${output.title}`);
    }
  }

  function copyText(doc, text) {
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

  function setHtmlContent(doc, container, html) {
    const Parser = doc?.defaultView?.DOMParser || globalThis.DOMParser;
    if (typeof Parser === "function") {
      const parsed = new Parser().parseFromString(html, "text/html");
      if (parsed?.body) {
        const nodes = Array.from(parsed.body.childNodes, node => doc.importNode(node, true));
        container.replaceChildren(...nodes);
        return;
      }
    }
    container.innerHTML = html;
  }

  function render(doc, container, markdown, { complete = false, vaultName, vaultPaths = [], drawDiagram } = {}) {
    setHtmlContent(doc, container, md.render(String(markdown || ""), { vaultName, vaultPaths }));
    for (const link of container.querySelectorAll("a")) {
      link.addEventListener("click", event => {
        event.preventDefault();
        const url = link.getAttribute("href");
        if (url && /^(obsidian:\/\/open\?|https?:\/\/)/i.test(url)) Zotero.launchURL(url);
      });
    }
    for (const block of container.querySelectorAll(".zoa-code")) {
      const actions = block.querySelector(".zoa-code-actions");
      if (!actions) continue;
      const copyBtn = createEl(doc, "button", "zoa-code-btn", "复制");
      copyBtn.type = "button";
      let resetTimer = null;
      copyBtn.onclick = () => {
        const code = block.querySelector("code").textContent;
        if (!copyText(doc, code)) return;
        copyBtn.textContent = "已复制";
        const win = doc.defaultView;
        if (win?.setTimeout) {
          if (resetTimer) win.clearTimeout(resetTimer);
          resetTimer = win.setTimeout(() => {
            if (copyBtn.isConnected) copyBtn.textContent = "复制";
          }, 1800);
        }
      };
      actions.appendChild(copyBtn);
      if (complete && drawDiagram && block.classList.contains("zoa-mermaid")) {
        void renderDiagram(doc, block, drawDiagram);
      }
    }
  }

  globalThis.ZOARenderer = { render, copyText, _md: md };
})();
