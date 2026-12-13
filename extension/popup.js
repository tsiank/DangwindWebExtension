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
  oaPreference: "o",
  toneDisplayMode: "tone",
  zhConvMode: "off",
  polyColor: "#d93025",
  normalColor: "#555555",
  siteRules: {}
};

let currentHost = "";
let cachedSettings = { ...DEFAULT_SETTINGS };

const $ = (id) => document.getElementById(id);

function bindRangeAndNumber(rangeId, numId) {
  const r = $(rangeId);
  const n = $(numId);
  r.addEventListener("input", () => { n.value = r.value; });
  n.addEventListener("input", () => { r.value = n.value; });
}

function renderUI(settings) {
  $("globalEnabled").checked = settings.globalEnabled;
  $("fontEnabled").checked = settings.fontEnabled;
  $("zhFont").value = settings.zhFont;
  $("enFont").value = settings.enFont;
  $("defaultLineHeight").value = settings.defaultLineHeight;
  $("defaultLineHeightRange").value = settings.defaultLineHeight;
  $("rubyEnabled").checked = settings.rubyEnabled;
  $("zhConvMode").value = settings.zhConvMode || "off";
  $("toneDisplayMode").value = settings.toneDisplayMode || "tone";
  $("oaPreference").value = settings.oaPreference || "o";
  $("filterLowFreqPoly").checked = settings.filterLowFreqPoly !== undefined ? settings.filterLowFreqPoly : true;
  $("rubySizeEm").value = settings.rubySizeEm;
  $("rubySizeRange").value = settings.rubySizeEm;
  $("rubyOffsetEm").value = settings.rubyOffsetEm;
  $("rubyOffsetRange").value = settings.rubyOffsetEm;
  $("rubyGapEm").value = settings.rubyGapEm !== undefined ? settings.rubyGapEm : 0.18;
  $("rubyGapRange").value = $("rubyGapEm").value;
  $("rubyMonoEnabled").checked = Boolean(settings.rubyMonoEnabled);
  $("rubyMonoWidthEm").value = settings.rubyMonoWidthEm !== undefined ? settings.rubyMonoWidthEm : 2.2;
  $("rubyMonoWidthRange").value = $("rubyMonoWidthEm").value;
  $("polyColor").value = settings.polyColor;
  $("normalColor").value = settings.normalColor;

  const site = (currentHost && settings.siteRules && settings.siteRules[currentHost]) || {};
  $("currentHost").textContent = currentHost || "(未知页面)";
  $("siteEnabled").checked = site.enabled !== undefined ? site.enabled : settings.globalEnabled;
  $("siteRubyEnabled").checked = site.rubyEnabled !== undefined ? site.rubyEnabled : settings.rubyEnabled;
  const lh = site.lineHeight !== undefined ? site.lineHeight : settings.defaultLineHeight;
  $("siteLineHeight").value = lh;
  $("siteLineHeightRange").value = lh;
}

function showStatus(text) {
  $("statusMsg").textContent = text;
  setTimeout(() => {
    if ($("statusMsg").textContent === text) {
      $("statusMsg").textContent = "";
    }
  }, 2000);
}

async function init() {
  bindRangeAndNumber("siteLineHeightRange", "siteLineHeight");
  bindRangeAndNumber("defaultLineHeightRange", "defaultLineHeight");
  bindRangeAndNumber("rubySizeRange", "rubySizeEm");
  bindRangeAndNumber("rubyOffsetRange", "rubyOffsetEm");
  bindRangeAndNumber("rubyGapRange", "rubyGapEm");
  bindRangeAndNumber("rubyMonoWidthRange", "rubyMonoWidthEm");

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab && tab.url) {
      const url = new URL(tab.url);
      if (url.protocol.startsWith("http") || url.protocol === "file:") {
        currentHost = url.hostname || "local-file";
      }
    }
  } catch (e) {
    // ignore
  }

  chrome.storage.local.get(DEFAULT_SETTINGS, (items) => {
    cachedSettings = { ...DEFAULT_SETTINGS, ...items };
    renderUI(cachedSettings);
  });

  $("saveBtn").addEventListener("click", () => {
    const newSettings = {
      globalEnabled: $("globalEnabled").checked,
      fontEnabled: $("fontEnabled").checked,
      zhFont: $("zhFont").value.trim(),
      enFont: $("enFont").value.trim(),
      defaultLineHeight: parseFloat($("defaultLineHeight").value) || 1.95,
      rubyEnabled: $("rubyEnabled").checked,
      zhConvMode: $("zhConvMode").value,
      toneDisplayMode: $("toneDisplayMode").value,
      oaPreference: $("oaPreference").value,
      filterLowFreqPoly: $("filterLowFreqPoly").checked,
      rubySizeEm: parseFloat($("rubySizeEm").value) || 0.55,
      rubyOffsetEm: Number.isFinite(parseFloat($("rubyOffsetEm").value)) ? parseFloat($("rubyOffsetEm").value) : 0.08,
      rubyGapEm: Number.isFinite(parseFloat($("rubyGapEm").value)) ? parseFloat($("rubyGapEm").value) : 0.18,
      rubyMonoEnabled: $("rubyMonoEnabled").checked,
      rubyMonoWidthEm: parseFloat($("rubyMonoWidthEm").value) || 2.2,
      polyColor: $("polyColor").value,
      normalColor: $("normalColor").value,
      siteRules: { ...(cachedSettings.siteRules || {}) }
    };

    if (currentHost) {
      const siteEn = $("siteEnabled").checked;
      const siteRuby = $("siteRubyEnabled").checked;
      const siteLh = parseFloat($("siteLineHeight").value) || newSettings.defaultLineHeight;
      if (
        siteEn !== newSettings.globalEnabled ||
        siteRuby !== newSettings.rubyEnabled ||
        Math.abs(siteLh - newSettings.defaultLineHeight) > 0.001
      ) {
        newSettings.siteRules[currentHost] = {
          enabled: siteEn,
          rubyEnabled: siteRuby,
          lineHeight: siteLh
        };
      } else {
        delete newSettings.siteRules[currentHost];
      }
    }

    cachedSettings = newSettings;
    chrome.storage.local.set(newSettings, () => {
      showStatus("已保存并实时应用！");
    });
  });

  $("clearSiteRule").addEventListener("click", () => {
    if (!currentHost || !cachedSettings.siteRules) return;
    delete cachedSettings.siteRules[currentHost];
    chrome.storage.local.set({ siteRules: cachedSettings.siteRules }, () => {
      renderUI(cachedSettings);
      showStatus("已恢复当前网站为全局设置");
    });
  });

  $("resetBtn").addEventListener("click", () => {
    cachedSettings = { ...DEFAULT_SETTINGS, siteRules: {} };
    chrome.storage.local.set(cachedSettings, () => {
      renderUI(cachedSettings);
      showStatus("已恢复默认设置");
    });
  });
}

document.addEventListener("DOMContentLoaded", init);
