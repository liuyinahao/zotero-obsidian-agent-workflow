var chromeHandle = null;
var disposeMermaid = null;

function install(data, reason) {}

async function startup({ id, version, resourceURI, rootURI }, reason) {
  const aomStartup = Components.classes[
    "@mozilla.org/addons/addon-manager-startup;1"
  ].getService(Components.interfaces.amIAddonManagerStartup);
  const manifestURI = Services.io.newURI(rootURI + "manifest.json");
  chromeHandle = aomStartup.registerChrome(manifestURI, [
    ["content", "obsidianagent", rootURI + "content/"],
    ["locale", "obsidianagent", "en-US", rootURI + "locale/en-US/"],
    ["locale", "obsidianagent", "zh-CN", rootURI + "locale/zh-CN/"],
  ]);

  const ctx = { rootURI };
  ctx._globalThis = ctx;

  const vendor = "chrome://obsidianagent/content/vendor/";
  for (const script of ["markdown-it/markdown-it.min.js", "katex/katex.min.js"]) {
    Services.scriptloader.loadSubScript(vendor + script, ctx);
  }
  const mermaidBrowsers = new Map();
  ctx.renderZOADiagram = async (win, id, source) => {
    let entry = mermaidBrowsers.get(win);
    if (!entry) {
      const browser = win.document.createXULElement("browser");
      browser.setAttribute("type", "content");
      browser.setAttribute("disableglobalhistory", "true");
      browser.setAttribute("aria-hidden", "true");
      browser.style.cssText = "position:fixed;left:-2000px;width:1000px;height:600px;opacity:0;pointer-events:none";
      win.document.documentElement.appendChild(browser);
      const ready = (async () => {
        browser.loadURI(Services.io.newURI(vendor + "mermaid/render.html"), {
          triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal(),
        });
        for (let tries = 0; tries < 60; tries++) {
          const frame = browser.contentWindow?.wrappedJSObject || browser.contentWindow;
          if (typeof frame?.zoaRenderDiagram === "function") return frame;
          await new Promise(resolve => win.setTimeout(resolve, 100));
        }
        throw new Error("Mermaid 绘图页面加载超时");
      })();
      entry = { browser, ready };
      mermaidBrowsers.set(win, entry);
      ready.catch(() => {
        browser.remove();
        if (mermaidBrowsers.get(win) === entry) mermaidBrowsers.delete(win);
      });
    }
    const frame = await entry.ready;
    return frame.zoaRenderDiagram(id, source);
  };
  disposeMermaid = () => {
    for (const { browser } of mermaidBrowsers.values()) browser.remove();
    mermaidBrowsers.clear();
  };

  Services.scriptloader.loadSubScript(rootURI + "content/scripts/renderer.js", ctx);

  Services.scriptloader.loadSubScript(
    `${rootURI}content/scripts/main.js`,
    ctx,
  );

  for (const win of Zotero.getMainWindows()) {
    win.MozXULElement?.insertFTLIfNeeded("obsidian-agent.ftl");
  }

  await Zotero.ObsidianAgent?.hooks?.onStartup({ id, version, rootURI });
}

async function onMainWindowLoad({ window }, reason) {
  window.MozXULElement?.insertFTLIfNeeded("obsidian-agent.ftl");
  await Zotero.ObsidianAgent?.hooks?.onMainWindowLoad(window);
}

async function onMainWindowUnload({ window }, reason) {
  await Zotero.ObsidianAgent?.hooks?.onMainWindowUnload(window);
}

async function shutdown({ id, version, resourceURI, rootURI }, reason) {
  if (reason === APP_SHUTDOWN) {
    return;
  }

  await Zotero.ObsidianAgent?.hooks?.onShutdown();
  disposeMermaid?.();
  disposeMermaid = null;

  if (chromeHandle) {
    chromeHandle.destruct();
    chromeHandle = null;
  }

  if (Zotero.ObsidianAgent) {
    delete Zotero.ObsidianAgent;
  }
}

async function uninstall(data, reason) {}
