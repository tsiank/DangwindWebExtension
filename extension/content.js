// DangwindWebExtension - content.js

const DEFAULT_SETTINGS = {
  globalEnabled: true,
  fontEnabled: true,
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
  oaPreference: "o", // "o" (ion/iom/ioy) | "a" (ian/iam/iay) | "both"
  toneDisplayMode: "tone", // "tone" (声调符号) | "coda" (韵尾标记)
  zhConvMode: "off", // "off" | "s2t" | "t2s"
  polyColor: "#d93025",
  normalColor: "#555555",
  siteRules: {}
};

const SKIP_TAGS = new Set([
  "SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "INPUT", "SELECT", "OPTION",
  "CODE", "PRE", "SVG", "CANVAS", "RUBY", "RT", "RP", "MATH", "IFRAME", "BUTTON", "NAV"
]);

const CHROME_SKIP_SELECTOR = "ruby, button, [role='button'], [role='navigation'], [role='banner'], [contenteditable='true'], code, pre, svg, nav, header:not(article header, main header), #biliMainHeader, [id*='biliMainHeader'], .bili-header, [class*='bili-header'], #internationalHeader, .international-header, .mini-header, .bpx-player-container, .bpx-player-dm-wrap, .bili-danmaku-x-dm, [class*='danmaku']";

const SKIP_TEXTS = new Set(["展开", "展開", "收起", "全文", "查看全文"]);

const HANZI_RE = /[\u3400-\u9FFF\uF900-\uFAFF]/;

let currentSettings = { ...DEFAULT_SETTINGS };
let pinyinDict = null;
let dictPromise = null;
let zhConvDict = null;
let convPromise = null;
let observer = null;
let pendingNodes = new Set();
let pendingTextNodes = new Set();
const trackedTextNodes = new Set();
let flushTimer = null;

function getEffectiveConfig(settings) {
  const host = location.hostname;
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
  let styleEl = document.getElementById("dangwind-ext-style");
  if (!cfg.enabled) {
    if (styleEl) styleEl.remove();
    return;
  }
  if (!styleEl) {
    styleEl = document.createElement("style");
    styleEl.id = "dangwind-ext-style";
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
        html, body, p, div, span, a, li, td, th, h1, h2, h3, h4, h5, h6, article, section, blockquote, label, strong, em, b {
          font-family: ${fontFamilyCss} !important;
        }
        i, [class*="icon"], [class*="fa-"], [class*="material-icons"], [class*="glyphicon"], svg, code, pre, kbd, samp {
          font-family: revert !important;
        }
      `;
    }
  }

  if (cfg.lineHeight > 0) {
    // 只针对正文块级元素及实际包含 Ruby 注音的元素调大行距，避免破坏网站小角标(badge/dot/sup)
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

async function ensureDict() {
  if (pinyinDict) return pinyinDict;
  if (!dictPromise) {
    const url = chrome.runtime.getURL("pinyin_dict.json");
    dictPromise = fetch(url)
      .then((res) => res.json())
      .then((data) => {
        pinyinDict = data;
        return pinyinDict;
      });
  }
  return dictPromise;
}

async function ensureConvDict() {
  if (zhConvDict) return zhConvDict;
  if (!convPromise) {
    const url = chrome.runtime.getURL("zh_conv.json");
    convPromise = fetch(url)
      .then((res) => res.json())
      .then((data) => {
        zhConvDict = data;
        return zhConvDict;
      });
  }
  return convPromise;
}

function shouldSkipElement(el) {
  if (!el || el.nodeType !== Node.ELEMENT_NODE) return true;
  if (el.id === "biliMainHeader" || (el.id && el.id.includes("biliMainHeader"))) return true;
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
  for (const [re, repl] of TONE_TO_CODA_RULES) {
    s = s.replace(re, repl);
  }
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
    if (toneDisplayMode === "coda") {
      s = toCodaMarkedPinyin(s);
    }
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
  // 若过滤 4% 低频读音后仅剩 0 或 1 个常规读音，则不视为多音字高亮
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

function annotateTextNode(textNode, dict, convMap, cfg) {
  if (!textNode || !textNode.parentNode) return;
  const text = textNode.nodeValue;
  if (textNode._dgNodes) {
    if (!text) return;
    clearAnnotatedForTextNode(textNode, false);
  }
  if (!text || !HANZI_RE.test(text)) return;
  if (SKIP_TEXTS.has(text.trim())) return;

  let parent = textNode.parentElement;
  if (!parent || shouldSkipElement(parent)) return;
  if (parent.closest && parent.closest(CHROME_SKIP_SELECTOR)) return;

  const frag = document.createDocumentFragment();
  let buf = "";
  let changed = false;

  for (const origCh of text) {
    const ch = (convMap && convMap[origCh]) ? convMap[origCh] : origCh;
    const rawList = cfg.rubyEnabled && dict ? dict[ch] : null;

    if (rawList && rawList.length > 0) {
      if (buf) {
        frag.appendChild(document.createTextNode(buf));
        buf = "";
      }
      const { allPys, normalPys, isPoly } = splitPinyinEntry(rawList, cfg.filterLowFreqPoly, cfg.oaPreference, cfg.toneDisplayMode);
      const ruby = document.createElement("ruby");
      ruby.className = "dg-ruby";
      if (origCh !== ch) {
        ruby.dataset.orig = origCh;
      }
      ruby.appendChild(document.createTextNode(ch));

      const rt = document.createElement("rt");
      rt.textContent = allPys[0];
      if (isPoly) {
        const displayList = cfg.filterLowFreqPoly ? normalPys : allPys;
        rt.className = "dg-poly";
        rt.dataset.char = ch;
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
  // 保留原 TextNode 引用在 DOM 中（置空），防止 Vue/React 等 SPA 框架更新或卸载时找不到节点报错/失效
  const insertedNodes = Array.from(frag.childNodes);
  textNode.parentNode.insertBefore(frag, textNode);
  textNode._dgNodes = insertedNodes;
  textNode._dgOrig = text;
  textNode._dgIgnoreClear = (textNode._dgIgnoreClear || 0) + 1;
  textNode.nodeValue = "";
  trackedTextNodes.add(textNode);
}

function annotateSubtree(root, dict, convMap, cfg) {
  if (!root || shouldSkipElement(root)) return;
  const walker = document.createTreeWalker(
    root,
    NodeFilter.SHOW_TEXT,
    {
      acceptNode(node) {
        if (!node.nodeValue || !HANZI_RE.test(node.nodeValue)) {
          return NodeFilter.FILTER_REJECT;
        }
        if (SKIP_TEXTS.has(node.nodeValue.trim())) {
          return NodeFilter.FILTER_REJECT;
        }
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
  while ((cur = walker.nextNode())) {
    nodes.push(cur);
  }
  for (const n of nodes) {
    annotateTextNode(n, dict, convMap, cfg);
  }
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

function startObserver(dict, convMap, cfg) {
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
          if (tn.isConnected) {
            annotateTextNode(tn, dict, convMap, cfg);
          }
        }
        for (const el of batch) {
          if (document.contains(el)) {
            annotateSubtree(el, dict, convMap, cfg);
          }
        }
      }, 150);
    }
  });
  if (document.body) {
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  }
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

// 点击多音字 <rt> 循环切换读音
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
    const dict = cfg.rubyEnabled ? await ensureDict() : null;
    let convMap = null;
    if (cfg.zhConvMode !== "off") {
      const convData = await ensureConvDict();
      convMap = convData[cfg.zhConvMode] || null;
    }
    await waitForBiliHydration();
    if (document.body) {
      annotateSubtree(document.body, dict, convMap, cfg);
      startObserver(dict, convMap, cfg);
    }
  }
}

chrome.storage.local.get(DEFAULT_SETTINGS, (items) => {
  currentSettings = { ...DEFAULT_SETTINGS, ...items };
  refreshPage();
});

chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
  for (const [k, v] of Object.entries(changes)) {
    currentSettings[k] = v.newValue;
  }
  refreshPage();
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg && msg.type === "GET_HOST") {
    sendResponse({ host: location.hostname });
  }
});
