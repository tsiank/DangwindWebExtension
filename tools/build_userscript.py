# -*- coding: utf-8 -*-
r"""
将 DangwindWebExtension 的逻辑与词典数据内联打包为单文件油猴脚本:
D:\0音韻處理\dangwind_ruby.user.js
兼容桌面 Chrome/Edge 与安卓手机 Edge (Tampermonkey / Violentmonkey)。
"""

import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT_DIR = os.path.join(REPO_ROOT, "extension")
DICT_JSON = os.path.join(EXT_DIR, "pinyin_dict.json")
CONV_JSON = os.path.join(EXT_DIR, "zh_conv.json")
OUT_USER_JS = os.path.join(REPO_ROOT, "userscript", "dangwind_ruby.user.js")

TEMPLATE_HEAD = r"""// ==UserScript==
// @name         唐韵中古拼音网页助手 (Dangwind Ruby & Font)
// @namespace    https://dangwind.local/
// @version      1.0.0
// @description  强制网页使用指定中英字体、调整全局/单站行距，并为网页汉字加注中古汉语（唐韵2026）Ruby拼音，支持多音字高亮与点击切音、简繁互转、4%低频过滤、ion/ian切换与等宽对齐。
// @author       tsiaqk
// @match        *://*/*
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_registerMenuCommand
// @run-at       document-idle
// ==/UserScript==

(function () {
  "use strict";
  if (window.top !== window.self) return;

  const PINYIN_DICT = __PINYIN_DICT__;
  const ZH_CONV = __ZH_CONV__;
"""

TEMPLATE_BODY = r"""
  const STORAGE_KEY = "dangwind_userscript_settings_v1";

  const DEFAULT_SETTINGS = {
    globalEnabled: true,
    fontEnabled: false,
    zhFont: "XHei Square",
    enFont: "Segoe UI",
    defaultLineHeight: 1.95,
    rubyEnabled: true,
    rubySizeEm: 0.55,
    rubyOffsetEm: 0.08,
    rubyGapEm: 0.18,
    rubyMonoEnabled: false,
    rubyMonoWidthEm: 2.2,
    filterLowFreqPoly: true,
    oaPreference: "o",
    toneDisplayMode: "tone",
    zhConvMode: "off",
    polyColor: "#d93025",
    normalColor: "#555555",
    showFab: true,
    siteRules: {}
  };

  const SKIP_TAGS = new Set([
    "SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "INPUT", "SELECT", "OPTION",
    "CODE", "PRE", "SVG", "CANVAS", "RUBY", "RT", "RP", "MATH", "IFRAME", "BUTTON", "NAV"
  ]);
  const CHROME_SKIP_SELECTOR = "#dg-us-panel, #dg-us-fab, ruby, button, [role='button'], [role='navigation'], [role='banner'], [contenteditable='true'], code, pre, svg, nav, header:not(article header, main header), #biliMainHeader, [id*='biliMainHeader'], .bili-header, [class*='bili-header'], #internationalHeader, .international-header, .mini-header, .bpx-player-container, .bpx-player-dm-wrap, .bili-danmaku-x-dm, [class*='danmaku']";
  const SKIP_TEXTS = new Set(["展开", "展開", "收起", "全文", "查看全文"]);
  const HANZI_RE = /[\u3400-\u9FFF\uF900-\uFAFF]/;

  function loadSettings() {
    try {
      if (typeof GM_getValue === "function") {
        const raw = GM_getValue(STORAGE_KEY, null);
        if (raw) {
          const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
          return { ...DEFAULT_SETTINGS, ...parsed };
        }
      }
    } catch (_) {}
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) return { ...DEFAULT_SETTINGS, ...JSON.parse(raw) };
    } catch (_) {}
    return { ...DEFAULT_SETTINGS };
  }

  function saveSettings(settings) {
    try {
      if (typeof GM_setValue === "function") {
        GM_setValue(STORAGE_KEY, JSON.stringify(settings));
      }
    } catch (_) {}
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
    } catch (_) {}
  }

  let currentSettings = loadSettings();
  let observer = null;
  let pendingNodes = new Set();
  let pendingTextNodes = new Set();
  const trackedTextNodes = new Set();
  let flushTimer = null;

  function getEffectiveConfig(settings) {
    const host = location.hostname || "local";
    const site = (settings.siteRules && settings.siteRules[host]) || {};
    const enabled = site.enabled !== undefined ? site.enabled : settings.globalEnabled;
    const lineHeight = site.lineHeight !== undefined ? site.lineHeight : settings.defaultLineHeight;
    const rubyEnabled = site.rubyEnabled !== undefined ? site.rubyEnabled : settings.rubyEnabled;
    const zhConvMode = site.zhConvMode !== undefined ? site.zhConvMode : settings.zhConvMode;
    return {
      enabled,
      fontEnabled: settings.fontEnabled,
      zhFont: settings.zhFont || "XHei Square",
      enFont: settings.enFont || "Segoe UI",
      lineHeight: Number(lineHeight) || 1.95,
      rubyEnabled,
      rubySizeEm: Number(settings.rubySizeEm) || 0.55,
      rubyOffsetEm: settings.rubyOffsetEm !== undefined ? Number(settings.rubyOffsetEm) : 0.08,
      rubyGapEm: settings.rubyGapEm !== undefined ? Number(settings.rubyGapEm) : 0.18,
      rubyMonoEnabled: Boolean(settings.rubyMonoEnabled),
      rubyMonoWidthEm: Number(settings.rubyMonoWidthEm) || 2.2,
      filterLowFreqPoly: settings.filterLowFreqPoly !== undefined ? Boolean(settings.filterLowFreqPoly) : true,
      oaPreference: settings.oaPreference || "o",
      toneDisplayMode: settings.toneDisplayMode || "tone",
      zhConvMode: zhConvMode || "off",
      polyColor: settings.polyColor || "#d93025",
      normalColor: settings.normalColor || "#555555"
    };
  }

  function applyStyles(cfg) {
    let styleEl = document.getElementById("dangwind-us-style");
    if (!cfg.enabled) {
      if (styleEl) styleEl.remove();
      return;
    }
    if (!styleEl) {
      styleEl = document.createElement("style");
      styleEl.id = "dangwind-us-style";
      (document.head || document.documentElement).appendChild(styleEl);
    }

    const fontList = [];
    if (cfg.enFont.trim()) fontList.push(`"${cfg.enFont.trim()}"`);
    if (cfg.zhFont.trim()) fontList.push(`"${cfg.zhFont.trim()}"`);
    fontList.push("sans-serif");
    const fontFamilyCss = fontList.join(", ");

    let css = "";

    if (cfg.fontEnabled && (cfg.zhFont.trim() || cfg.enFont.trim())) {
      const isBili = location.hostname.endsWith("bilibili.com");
      if (isBili) {
        const biliContainers = ".video-info-container, .video-desc-container, #commentapp, .bili-comment, .up-info-container, .video-pod, .recommend-list-v1, .bili-video-card, .feed-card, .reply-list, .sub-reply-list, .dynamic-card";
        css += `
          :is(${biliContainers}), :is(${biliContainers}) :is(p, div, span, a, li, td, th, h1, h2, h3, h4, h5, h6, strong, em, b) {
            font-family: ${fontFamilyCss} !important;
          }
          :is(${biliContainers}) :is(i, [class*="icon"], svg, code, pre) {
            font-family: revert !important;
          }
        `;
      } else {
        css += `
          html, body, p, div:not(#dg-us-panel):not(#dg-us-fab), span, a, li, td, th, h1, h2, h3, h4, h5, h6, article, section, blockquote, label, strong, em, b {
            font-family: ${fontFamilyCss} !important;
          }
          i, [class*="icon"], [class*="fa-"], [class*="material-icons"], [class*="glyphicon"], svg, code, pre, kbd, samp, #dg-us-panel, #dg-us-panel *, #dg-us-fab {
            font-family: revert !important;
          }
        `;
      }
    }

    if (cfg.lineHeight > 0) {
      css += `
        p, dd, dt, blockquote, article, h1, h2, h3, h4, h5, h6,
        li:has(ruby.dg-ruby),
        :has(> ruby.dg-ruby):not([class*="badge"]):not([class*="dot"]):not([class*="tag"]):not([class*="desc"]):not([class*="ellipsis"]):not(sup):not(sub) {
          line-height: ${cfg.lineHeight} !important;
        }
        a {
          text-underline-offset: 0.16em;
        }
      `;
    }

    const padBottom = cfg.rubyOffsetEm > 0 ? cfg.rubyOffsetEm : 0;
    const topShift = cfg.rubyOffsetEm < 0 ? -cfg.rubyOffsetEm : 0;

    const rubyLayoutCss = cfg.rubyMonoEnabled
      ? `
      ruby.dg-ruby {
        display: inline-flex !important;
        flex-direction: column-reverse !important;
        align-items: center !important;
        justify-content: flex-start !important;
        vertical-align: bottom !important;
        width: ${cfg.rubyMonoWidthEm}em !important;
        text-align: center !important;
        line-height: 1.15 !important;
      }
      `
      : `
      ruby.dg-ruby {
        ruby-position: over !important;
        ruby-align: center !important;
        display: ruby !important;
      }
      `;

    css += `
      ${rubyLayoutCss}
      ruby.dg-ruby > rt {
        font-size: ${cfg.rubySizeEm}em !important;
        line-height: 1.35 !important;
        padding-bottom: ${padBottom}em !important;
        position: relative !important;
        top: ${topShift}em !important;
        font-family: "${cfg.enFont.trim() || "Segoe UI"}", sans-serif !important;
        font-weight: 500 !important;
        letter-spacing: 0 !important;
        user-select: none;
        text-decoration: none !important;
        padding-left: ${cfg.rubyGapEm}em !important;
        padding-right: ${cfg.rubyGapEm}em !important;
      }
      ruby.dg-ruby > rt.dg-poly {
        color: ${cfg.polyColor} !important;
        cursor: pointer;
      }
      ruby.dg-ruby > rt.dg-single {
        color: ${cfg.normalColor} !important;
      }
    `;

    styleEl.textContent = css;
  }

  function shouldSkipElement(el) {
    if (!el || el.nodeType !== Node.ELEMENT_NODE) return true;
    if (el.id === "dg-us-panel" || el.id === "dg-us-fab" || el.id === "biliMainHeader" || (el.id && el.id.includes("biliMainHeader"))) return true;
    if (el.tagName === "HEADER" && !el.closest("article, main")) return true;
    if (SKIP_TAGS.has(el.tagName)) return true;
    if (el.isContentEditable) return true;
    const role = el.getAttribute && el.getAttribute("role");
    if (role === "button" || role === "navigation" || role === "banner") return true;
    if (el.classList) {
      if (el.classList.contains("dg-ruby")) return true;
      const cls = typeof el.className === "string" ? el.className : "";
      if (/expand|collapse|badge|dot|bili-header|danmaku/i.test(cls)) return true;
    }
    return false;
  }

  const TONE_TO_CODA_RULES = [
    [/ám/g, "amp"], [/án/g, "ant"], [/áŋ/g, "aqk"], [/áu/g, "ao"], [/á/g, "ax"],
    [/àm/g, "amb"], [/àn/g, "and"], [/àŋ/g, "aqg"], [/ày/g, "ay"], [/àu/g, "aw"], [/à/g, "ah"],
    [/ém/g, "emp"], [/én/g, "ent"], [/éŋ/g, "eqk"], [/éi/g, "ej"], [/éu/g, "eo"], [/é/g, "ex"],
    [/èm/g, "emb"], [/èn/g, "end"], [/èŋ/g, "eqg"], [/eèy/g, "eey"], [/([ivywü])èy/g, "$1ey"], [/èi/g, "ey"], [/èu/g, "ew"], [/è/g, "eh"],
    [/ím/g, "imp"], [/ín/g, "int"], [/íŋ/g, "iqk"], [/íl/g, "ij"], [/í/g, "ix"],
    [/ìm/g, "imb"], [/ìn/g, "ind"], [/ìŋ/g, "iqg"], [/ìl/g, "iy"], [/ì/g, "ih"],
    [/óm/g, "omp"], [/ón/g, "ont"], [/óŋ/g, "oqk"], [/ói/g, "oj"], [/ó/g, "ox"],
    [/òm/g, "omb"], [/òn/g, "ond"], [/òŋ/g, "oqg"], [/([ivü])òy/g, "$1oy"], [/òi/g, "oy"], [/ò/g, "oh"],
    [/úm/g, "ump"], [/ún/g, "unt"], [/úŋ/g, "uqk"], [/úi/g, "uj"], [/ú/g, "ux"],
    [/ùm/g, "umb"], [/ùn/g, "und"], [/ùŋ/g, "uqg"], [/ùi/g, "uy"], [/ù/g, "uh"],
    [/ǘm/g, "ümp"], [/ǘn/g, "ünt"], [/ǘŋ/g, "üqk"], [/ǘi/g, "üj"], [/ǘ/g, "üx"],
    [/ǜm/g, "ümb"], [/ǜn/g, "ünd"], [/ǜŋ/g, "üqg"], [/ǜi/g, "üy"], [/ǜ/g, "üh"]
  ];

  function toCodaMarkedPinyin(py) {
    let s = py;
    for (const [re, repl] of TONE_TO_CODA_RULES) s = s.replace(re, repl);
    return s;
  }

  function splitPinyinEntry(rawList, filterLowFreq, oaPreference, toneDisplayMode) {
    const parsed = rawList.map((item) => {
      let s = item;
      let isLow = false;
      if (s.endsWith("~")) {
        isLow = true;
        s = s.slice(0, -1);
      }
      let oa = "";
      if (s.endsWith("@o")) {
        oa = "o";
        s = s.slice(0, -2);
      } else if (s.endsWith("@a")) {
        oa = "a";
        s = s.slice(0, -2);
      }
      if (toneDisplayMode === "coda") s = toCodaMarkedPinyin(s);
      return { py: s, isLow, oa };
    });

    let filtered = parsed;
    if (oaPreference === "o" || oaPreference === "a") {
      const hasPreferred = parsed.some((x) => x.oa === oaPreference);
      if (hasPreferred) {
        const other = oaPreference === "o" ? "a" : "o";
        filtered = parsed.filter((x) => x.oa !== other);
      }
    }

    const allPys = filtered.map((x) => x.py);
    const normalPys = filtered.filter((x) => !x.isLow).map((x) => x.py);
    const isPoly = filterLowFreq ? (normalPys.length > 1) : (allPys.length > 1);
    return { allPys, normalPys, isPoly };
  }

  function clearAnnotatedForTextNode(textNode, restoreText) {
    if (!textNode || !textNode._dgNodes) return;
    for (const n of textNode._dgNodes) {
      if (n.parentNode) n.parentNode.removeChild(n);
    }
    if (restoreText && textNode.isConnected && textNode.nodeValue === "" && textNode._dgOrig !== undefined) {
      textNode.nodeValue = textNode._dgOrig;
    }
    delete textNode._dgNodes;
    delete textNode._dgOrig;
    trackedTextNodes.delete(textNode);
  }

  function annotateTextNode(textNode, convMap, cfg) {
    if (!textNode || !textNode.parentNode) return;
    const text = textNode.nodeValue;
    if (textNode._dgNodes) {
      if (!text) return;
      clearAnnotatedForTextNode(textNode, false);
    }
    if (!text || !HANZI_RE.test(text)) return;
    if (SKIP_TEXTS.has(text.trim())) return;

    const parent = textNode.parentElement;
    if (!parent || shouldSkipElement(parent)) return;
    if (parent.closest && parent.closest(CHROME_SKIP_SELECTOR)) return;

    const frag = document.createDocumentFragment();
    let buf = "";
    let changed = false;

    for (const origCh of text) {
      const ch = (convMap && convMap[origCh]) ? convMap[origCh] : origCh;
      const rawList = cfg.rubyEnabled ? PINYIN_DICT[ch] : null;

      if (rawList && rawList.length > 0) {
        if (buf) {
          frag.appendChild(document.createTextNode(buf));
          buf = "";
        }
        const { allPys, normalPys, isPoly } = splitPinyinEntry(rawList, cfg.filterLowFreqPoly, cfg.oaPreference, cfg.toneDisplayMode);
        const ruby = document.createElement("ruby");
        ruby.className = "dg-ruby";
        if (origCh !== ch) ruby.dataset.orig = origCh;
        ruby.appendChild(document.createTextNode(ch));

        const rt = document.createElement("rt");
        rt.textContent = allPys[0];
        if (isPoly) {
          const displayList = cfg.filterLowFreqPoly ? normalPys : allPys;
          rt.className = "dg-poly";
          rt.dataset.idx = "0";
          rt.dataset.list = JSON.stringify(displayList);
          rt.title = `多音字（点击切换）：${displayList.join(" / ")}`;
        } else {
          rt.className = "dg-single";
          if (allPys.length > 1) {
            rt.title = `常规音：${allPys[0]}（另含低频音：${allPys.slice(1).join(" / ")}）`;
          }
        }
        ruby.appendChild(rt);
        frag.appendChild(ruby);
        changed = true;
      } else {
        if (origCh !== ch) changed = true;
        buf += ch;
      }
    }

    if (!changed) return;
    if (buf) frag.appendChild(document.createTextNode(buf));
    const insertedNodes = Array.from(frag.childNodes);
    textNode.parentNode.insertBefore(frag, textNode);
    textNode._dgNodes = insertedNodes;
    textNode._dgOrig = text;
    textNode._dgIgnoreClear = (textNode._dgIgnoreClear || 0) + 1;
    textNode.nodeValue = "";
    trackedTextNodes.add(textNode);
  }

  function annotateSubtree(root, convMap, cfg) {
    if (!root || shouldSkipElement(root)) return;
    const walker = document.createTreeWalker(
      root,
      NodeFilter.SHOW_TEXT,
      {
        acceptNode(node) {
          if (!node.nodeValue || !HANZI_RE.test(node.nodeValue)) return NodeFilter.FILTER_REJECT;
          if (SKIP_TEXTS.has(node.nodeValue.trim())) return NodeFilter.FILTER_REJECT;
          const p = node.parentElement;
          if (!p || shouldSkipElement(p)) return NodeFilter.FILTER_REJECT;
          if (p.closest && p.closest(CHROME_SKIP_SELECTOR)) {
            return NodeFilter.FILTER_REJECT;
          }
          return NodeFilter.FILTER_ACCEPT;
        }
      }
    );
    const nodes = [];
    let cur;
    while ((cur = walker.nextNode())) nodes.push(cur);
    for (const n of nodes) annotateTextNode(n, convMap, cfg);
  }

  function removeAllRuby() {
    for (const tn of Array.from(trackedTextNodes)) {
      clearAnnotatedForTextNode(tn, true);
    }
    trackedTextNodes.clear();
    const rubies = document.querySelectorAll("ruby.dg-ruby");
    for (const r of rubies) {
      const ch = r.dataset.orig || (r.firstChild ? r.firstChild.nodeValue : "");
      const parent = r.parentNode;
      if (parent) {
        parent.replaceChild(document.createTextNode(ch || ""), r);
        parent.normalize();
      }
    }
  }

  function startObserver(convMap, cfg) {
    if (observer) return;
    observer = new MutationObserver((mutations) => {
      for (const m of mutations) {
        if (m.type === "characterData") {
          const tn = m.target;
          if (tn._dgIgnoreClear > 0 && tn.nodeValue === "") {
            tn._dgIgnoreClear--;
            continue;
          }
          if (tn._dgNodes) {
            if (tn.nodeValue === "") {
              clearAnnotatedForTextNode(tn, false);
            } else {
              pendingTextNodes.add(tn);
            }
          } else if (tn.parentElement && !shouldSkipElement(tn.parentElement)) {
            pendingTextNodes.add(tn);
          }
          continue;
        }
        for (const node of m.removedNodes) {
          if (node.nodeType === Node.TEXT_NODE && node._dgNodes && !node.isConnected) {
            clearAnnotatedForTextNode(node, false);
          }
        }
        for (const node of m.addedNodes) {
          if (node.nodeType === Node.ELEMENT_NODE && !shouldSkipElement(node)) {
            pendingNodes.add(node);
          } else if (node.nodeType === Node.TEXT_NODE && node.parentElement && node.nodeValue) {
            pendingTextNodes.add(node);
          }
        }
      }
      if ((pendingNodes.size > 0 || pendingTextNodes.size > 0) && !flushTimer) {
        flushTimer = setTimeout(() => {
          flushTimer = null;
          const batch = Array.from(pendingNodes);
          const textBatch = Array.from(pendingTextNodes);
          pendingNodes.clear();
          pendingTextNodes.clear();
          for (const tn of textBatch) {
            if (tn.isConnected) annotateTextNode(tn, convMap, cfg);
          }
          for (const el of batch) {
            if (document.contains(el)) annotateSubtree(el, convMap, cfg);
          }
        }, 150);
      }
    });
    if (document.body) observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  }

  function stopObserver() {
    if (observer) {
      observer.disconnect();
      observer = null;
    }
    if (flushTimer) {
      clearTimeout(flushTimer);
      flushTimer = null;
    }
    pendingNodes.clear();
    pendingTextNodes.clear();
  }

  async function waitForBiliHydration() {
    if (!location.hostname.endsWith("bilibili.com") || window._dgBiliHydrated) return;
    if (document.readyState !== "complete") {
      await new Promise((r) => window.addEventListener("load", r, { once: true }));
    }
    const deadline = Date.now() + 3000;
    while (Date.now() < deadline) {
      if (document.querySelector("#biliMainHeader .bili-header__bar, .bili-header__bar")) break;
      await new Promise((r) => setTimeout(r, 150));
    }
    await new Promise((r) => setTimeout(r, 400));
    window._dgBiliHydrated = true;
  }

  async function refreshPage() {
    const cfg = getEffectiveConfig(currentSettings);
    applyStyles(cfg);
    stopObserver();
    removeAllRuby();

    if (cfg.enabled && (cfg.rubyEnabled || cfg.zhConvMode !== "off")) {
      const convMap = cfg.zhConvMode !== "off" ? (ZH_CONV[cfg.zhConvMode] || null) : null;
      await waitForBiliHydration();
      if (document.body) {
        annotateSubtree(document.body, convMap, cfg);
        startObserver(convMap, cfg);
      }
    }
  }

  // 点击多音字 <rt> 切音
  document.addEventListener("click", (e) => {
    const rt = e.target;
    if (!rt || rt.tagName !== "RT" || !rt.classList.contains("dg-poly")) return;
    let pys = null;
    if (rt.dataset.list) {
      try { pys = JSON.parse(rt.dataset.list); } catch (_) {}
    }
    if (!pys || pys.length <= 1) return;
    e.preventDefault();
    e.stopPropagation();
    const nextIdx = (Number(rt.dataset.idx || 0) + 1) % pys.length;
    rt.dataset.idx = String(nextIdx);
    rt.textContent = pys[nextIdx];
  }, true);

  // ================= 手机/桌面悬浮设置面板 =================
  function ensurePanelUI() {
    if (document.getElementById("dg-us-fab")) return;

    const uiStyle = document.createElement("style");
    uiStyle.id = "dg-us-ui-style";
    uiStyle.textContent = `
      #dg-us-fab {
        position: fixed !important;
        right: 14px !important;
        bottom: 84px !important;
        z-index: 2147483646 !important;
        width: 42px !important;
        height: 42px !important;
        border-radius: 50% !important;
        background: rgba(43, 108, 176, 0.92) !important;
        color: #fff !important;
        font-size: 18px !important;
        font-weight: bold !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        box-shadow: 0 3px 10px rgba(0,0,0,0.28) !important;
        cursor: pointer !important;
        user-select: none !important;
        pointer-events: auto !important;
        border: 2px solid rgba(255,255,255,0.85) !important;
      }
      #dg-us-panel {
        position: fixed !important;
        right: 12px !important;
        bottom: 134px !important;
        z-index: 2147483647 !important;
        width: min(330px, calc(100vw - 24px)) !important;
        max-height: 75vh !important;
        overflow-y: auto !important;
        background: #f8fafc !important;
        color: #1a202c !important;
        border: 1px solid #cbd5e0 !important;
        border-radius: 12px !important;
        box-shadow: 0 8px 28px rgba(0,0,0,0.28) !important;
        padding: 12px !important;
        font-size: 13px !important;
        line-height: 1.45 !important;
        display: none !important;
        text-align: left !important;
      }
      #dg-us-panel.open { display: block !important; }
      #dg-us-panel .dg-hd { display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; font-weight:700; font-size:14px; }
      #dg-us-panel .dg-card { background:#fff; border:1px solid #e2e8f0; border-radius:8px; padding:8px 10px; margin-bottom:8px; }
      #dg-us-panel .dg-row { display:flex; align-items:center; justify-content:space-between; gap:6px; margin-top:6px; }
      #dg-us-panel input[type="range"] { flex:1; }
      #dg-us-panel input[type="number"] { width:54px; padding:2px 4px; border:1px solid #cbd5e0; border-radius:4px; text-align:center; }
      #dg-us-panel input[type="text"], #dg-us-panel select { flex:1; padding:4px 6px; border:1px solid #cbd5e0; border-radius:4px; background:#fff; font-size:12px; }
      #dg-us-panel .dg-btns { display:flex; gap:8px; margin-top:8px; }
      #dg-us-panel button { padding:6px 10px; border-radius:6px; border:none; cursor:pointer; font-size:13px; }
      #dg-us-save { flex:1; background:#2b6cb0; color:#fff; }
      #dg-us-close { background:#e2e8f0; color:#2d3748; }
    `;
    (document.head || document.documentElement).appendChild(uiStyle);

    const fab = document.createElement("div");
    fab.id = "dg-us-fab";
    fab.textContent = "韻";
    fab.title = "打开唐韵中古拼音设置";
    if (currentSettings.showFab === false) fab.style.display = "none";

    const panel = document.createElement("div");
    panel.id = "dg-us-panel";
    const host = location.hostname || "local";
    panel.innerHTML = `
      <div class="dg-hd">
        <span>唐韵中古拼音设置</span>
        <label style="font-weight:normal;font-size:12px;"><input type="checkbox" id="dg_globalEnabled"> 全局启用</label>
      </div>
      <div class="dg-card">
        <div style="font-weight:600;font-size:12px;color:#2b6cb0;">当前站点：${host}</div>
        <div class="dg-row">
          <label><input type="checkbox" id="dg_siteEnabled"> 本站启用</label>
          <label><input type="checkbox" id="dg_siteRubyEnabled"> 本站Ruby</label>
        </div>
        <div class="dg-row">
          <span>本站行距</span>
          <input type="range" id="dg_siteLhR" min="1.2" max="3.0" step="0.05">
          <input type="number" id="dg_siteLh" min="1.0" max="4.0" step="0.05">
        </div>
      </div>
      <div class="dg-card">
        <div class="dg-row">
          <label><input type="checkbox" id="dg_fontEnabled"> 强制字体</label>
          <label><input type="checkbox" id="dg_rubyEnabled"> 全局Ruby</label>
        </div>
        <div class="dg-row"><span>中文字体</span><input type="text" id="dg_zhFont"></div>
        <div class="dg-row"><span>英文字体</span><input type="text" id="dg_enFont"></div>
        <div class="dg-row">
          <span>简繁转换</span>
          <select id="dg_zhConv">
            <option value="off">不转换</option>
            <option value="s2t">简体 → 繁体</option>
            <option value="t2s">繁体 → 简体</option>
          </select>
        </div>
        <div class="dg-row">
          <span>上去声</span>
          <select id="dg_toneMode">
            <option value="tone">声调符号（á/à）</option>
            <option value="coda">韵尾标记（ax/ah）</option>
          </select>
        </div>
        <div class="dg-row">
          <span>元严废</span>
          <select id="dg_oaPref">
            <option value="o">只显 ion/iom/ioy</option>
            <option value="a">只显 ian/iam/iay</option>
            <option value="both">两类都保留</option>
          </select>
        </div>
        <div class="dg-row">
          <label><input type="checkbox" id="dg_filter4"> 过滤4%低频后再判多音</label>
        </div>
      </div>
      <div class="dg-card">
        <div class="dg-row">
          <span>字号(em)</span>
          <input type="range" id="dg_rSizeR" min="0.35" max="0.85" step="0.02">
          <input type="number" id="dg_rSize" step="0.02">
        </div>
        <div class="dg-row">
          <span>上下距</span>
          <input type="range" id="dg_rOffR" min="-0.2" max="0.6" step="0.02">
          <input type="number" id="dg_rOff" step="0.02">
        </div>
        <div class="dg-row">
          <span>左右距</span>
          <input type="range" id="dg_rGapR" min="0" max="0.5" step="0.02">
          <input type="number" id="dg_rGap" step="0.02">
        </div>
        <div class="dg-row">
          <label><input type="checkbox" id="dg_mono"> 等宽(em)</label>
          <input type="range" id="dg_monoWR" min="1.5" max="3.5" step="0.1">
          <input type="number" id="dg_monoW" step="0.1">
        </div>
        <div class="dg-row">
          <label>多音色 <input type="color" id="dg_polyC"></label>
          <label>单音色 <input type="color" id="dg_normC"></label>
        </div>
        <div class="dg-row">
          <label><input type="checkbox" id="dg_showFab"> 显示右下角悬浮球</label>
        </div>
      </div>
      <div class="dg-btns">
        <button id="dg-us-save">保存并应用</button>
        <button id="dg-us-close">关闭</button>
      </div>
    `;

    document.body.appendChild(fab);
    document.body.appendChild(panel);

    const bindRN = (rId, nId) => {
      const r = document.getElementById(rId);
      const n = document.getElementById(nId);
      r.addEventListener("input", () => { n.value = r.value; });
      n.addEventListener("input", () => { r.value = n.value; });
    };
    bindRN("dg_siteLhR", "dg_siteLh");
    bindRN("dg_rSizeR", "dg_rSize");
    bindRN("dg_rOffR", "dg_rOff");
    bindRN("dg_rGapR", "dg_rGap");
    bindRN("dg_monoWR", "dg_monoW");

    const syncUI = () => {
      const s = currentSettings;
      const site = (s.siteRules && s.siteRules[host]) || {};
      document.getElementById("dg_globalEnabled").checked = s.globalEnabled;
      document.getElementById("dg_siteEnabled").checked = site.enabled !== undefined ? site.enabled : s.globalEnabled;
      document.getElementById("dg_siteRubyEnabled").checked = site.rubyEnabled !== undefined ? site.rubyEnabled : s.rubyEnabled;
      const lh = site.lineHeight !== undefined ? site.lineHeight : s.defaultLineHeight;
      document.getElementById("dg_siteLh").value = lh;
      document.getElementById("dg_siteLhR").value = lh;

      document.getElementById("dg_fontEnabled").checked = s.fontEnabled;
      document.getElementById("dg_rubyEnabled").checked = s.rubyEnabled;
      document.getElementById("dg_zhFont").value = s.zhFont;
      document.getElementById("dg_enFont").value = s.enFont;
      document.getElementById("dg_zhConv").value = s.zhConvMode || "off";
      document.getElementById("dg_toneMode").value = s.toneDisplayMode || "tone";
      document.getElementById("dg_oaPref").value = s.oaPreference || "o";
      document.getElementById("dg_filter4").checked = s.filterLowFreqPoly !== false;

      document.getElementById("dg_rSize").value = s.rubySizeEm;
      document.getElementById("dg_rSizeR").value = s.rubySizeEm;
      document.getElementById("dg_rOff").value = s.rubyOffsetEm;
      document.getElementById("dg_rOffR").value = s.rubyOffsetEm;
      document.getElementById("dg_rGap").value = s.rubyGapEm;
      document.getElementById("dg_rGapR").value = s.rubyGapEm;
      document.getElementById("dg_mono").checked = Boolean(s.rubyMonoEnabled);
      document.getElementById("dg_monoW").value = s.rubyMonoWidthEm;
      document.getElementById("dg_monoWR").value = s.rubyMonoWidthEm;
      document.getElementById("dg_polyC").value = s.polyColor;
      document.getElementById("dg_normC").value = s.normalColor;
      document.getElementById("dg_showFab").checked = s.showFab !== false;
    };

    fab.addEventListener("click", () => {
      syncUI();
      panel.classList.toggle("open");
    });

    document.getElementById("dg-us-close").addEventListener("click", () => {
      panel.classList.remove("open");
    });

    document.getElementById("dg-us-save").addEventListener("click", () => {
      const ns = {
        ...currentSettings,
        globalEnabled: document.getElementById("dg_globalEnabled").checked,
        fontEnabled: document.getElementById("dg_fontEnabled").checked,
        rubyEnabled: document.getElementById("dg_rubyEnabled").checked,
        zhFont: document.getElementById("dg_zhFont").value.trim(),
        enFont: document.getElementById("dg_enFont").value.trim(),
        zhConvMode: document.getElementById("dg_zhConv").value,
        toneDisplayMode: document.getElementById("dg_toneMode").value,
        oaPreference: document.getElementById("dg_oaPref").value,
        filterLowFreqPoly: document.getElementById("dg_filter4").checked,
        rubySizeEm: parseFloat(document.getElementById("dg_rSize").value) || 0.55,
        rubyOffsetEm: Number.isFinite(parseFloat(document.getElementById("dg_rOff").value)) ? parseFloat(document.getElementById("dg_rOff").value) : 0.08,
        rubyGapEm: Number.isFinite(parseFloat(document.getElementById("dg_rGap").value)) ? parseFloat(document.getElementById("dg_rGap").value) : 0.18,
        rubyMonoEnabled: document.getElementById("dg_mono").checked,
        rubyMonoWidthEm: parseFloat(document.getElementById("dg_monoW").value) || 2.2,
        polyColor: document.getElementById("dg_polyC").value,
        normalColor: document.getElementById("dg_normC").value,
        showFab: document.getElementById("dg_showFab").checked,
        siteRules: { ...(currentSettings.siteRules || {}) }
      };

      const siteEn = document.getElementById("dg_siteEnabled").checked;
      const siteRuby = document.getElementById("dg_siteRubyEnabled").checked;
      const siteLh = parseFloat(document.getElementById("dg_siteLh").value) || ns.defaultLineHeight;
      if (siteEn !== ns.globalEnabled || siteRuby !== ns.rubyEnabled || Math.abs(siteLh - ns.defaultLineHeight) > 0.001) {
        ns.siteRules[host] = { enabled: siteEn, rubyEnabled: siteRuby, lineHeight: siteLh };
      } else {
        delete ns.siteRules[host];
      }

      currentSettings = ns;
      saveSettings(ns);
      fab.style.display = ns.showFab ? "flex" : "none";
      panel.classList.remove("open");
      refreshPage();
    });

    if (typeof GM_registerMenuCommand === "function") {
      GM_registerMenuCommand("打开唐韵中古拼音设置", () => {
        syncUI();
        panel.classList.add("open");
      });
    }
  }

  if (document.body) {
    ensurePanelUI();
    refreshPage();
  } else {
    window.addEventListener("DOMContentLoaded", () => {
      ensurePanelUI();
      refreshPage();
    });
  }
})();
"""


def main():
    with open(DICT_JSON, "r", encoding="utf-8") as f:
        dict_str = f.read().strip()
    with open(CONV_JSON, "r", encoding="utf-8") as f:
        conv_str = f.read().strip()

    content = (
        TEMPLATE_HEAD.replace("__PINYIN_DICT__", dict_str).replace("__ZH_CONV__", conv_str)
        + TEMPLATE_BODY
    )
    with open(OUT_USER_JS, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)

    size_kb = os.path.getsize(OUT_USER_JS) / 1024.0
    print(f"Generated {OUT_USER_JS} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
