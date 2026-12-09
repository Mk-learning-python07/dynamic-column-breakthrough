// Optional update check (desktop app only, off until the user opts in): reads the latest GitHub release at most
// once a week, picks the asset for this OS, and shows a link. It never downloads or runs anything.
const GITHUB_REPO = "Mk-learning-python07/dynamic-column-breakthrough";
/**
 * GitHub REST URL for a repository's latest release.
 *
 * Inputs:
 *   r : string - "owner/repo"
 * Outputs:
 *   url : string - releases/latest API URL
 */
const UPDATE_API = r => `https://api.github.com/repos/${r}/releases/latest`;
const UPD_PREF = "bt.updateCheck";
const UPD_CACHE = "bt.updateCache";
const UPD_ASKED = "bt.updateAsked";
const UPD_SKIP = "bt.updateSkip";
const UPD_ETAG = "bt.updateEtag";
const UPD_BACKOFF = "bt.updateBackoff";
// Update checks contact GitHub at most once a week.
const UPD_INTERVAL_MS = 7 * 24 * 60 * 60 * 1000;

let updLatest = null;

/**
 * Sets or (v === null) removes a localStorage key; ignores storage errors.
 *
 * Inputs:
 *   k : string - storage key
 *   v : string|null - value; null removes
 * Outputs:
 *   void - writes localStorage
 */
function updStore(k, v) {
  try {
    if (v === null) localStorage.removeItem(k);
    else localStorage.setItem(k, v);
  } catch (e) {}
}

/**
 * Reads a localStorage key; null on error.
 *
 * Inputs:
 *   k : string - storage key
 * Outputs:
 *   v : string|null - stored value
 */
function updRead(k) {
  try {
    return localStorage.getItem(k);
  } catch (e) {
    return null;
  }
}

/**
 * True if the user has opted in to update checks.
 *
 * Inputs:
 *   none
 * Outputs:
 *   on : boolean - update-check preference
 */
function updateCheckEnabled() {
  return updRead(UPD_PREF) === "1";
}

/**
 * Saves the update-check opt-in, syncs the toggle and hides the consent bar.
 * Turning on clears cache/ETag/backoff and checks immediately.
 *
 * Inputs:
 *   on : boolean - enable update checks
 * Outputs:
 *   void - updates localStorage, #updCheckToggle, #updConsent, #updNotice
 */
function setUpdateCheck(on) {
  updStore(UPD_PREF, on ? "1" : "0");
  updStore(UPD_ASKED, "1");
  const box = document.getElementById("updCheckToggle");
  if (box) box.checked = on;
  const bar = document.getElementById("updConsent");
  if (bar) bar.hidden = true;
  if (on) {
    updStore(UPD_CACHE, null);
    updStore(UPD_ETAG, null);
    updStore(UPD_BACKOFF, null);
    runUpdateCheck(true);
    showToast("Update checks on - contacts GitHub once a week");
  } else {
    const n = document.getElementById("updNotice");
    if (n) n.hidden = true;
    showToast("Update checks off");
  }
}

/**
 * Compares version strings by their numeric parts; missing parts count as 0.
 *
 * Inputs:
 *   a : string - version
 *   b : string - version
 * Outputs:
 *   cmp : number - -1 if a<b, 1 if a>b, 0 if equal
 */
function cmpVersion(a, b) {
  const parts = v => (String(v).match(/\d+/g) || []).map(Number);
  const pa = parts(a), pb = parts(b);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const xa = pa[i] === undefined ? 0 : pa[i];
    const ya = pb[i] === undefined ? 0 : pb[i];
    if (xa !== ya) return xa < ya ? -1 : 1;
  }
  return 0;
}

/**
 * Detects the OS from userAgentData/platform/userAgent.
 *
 * Inputs:
 *   none
 * Outputs:
 *   plat : object - {key: windows|macos|linux|"", label}
 */
function updPlatform() {
  const s = ((navigator.userAgentData && navigator.userAgentData.platform) ||
    navigator.platform || navigator.userAgent || "").toLowerCase();
  if (s.includes("win")) return { key: "windows", label: "Windows" };
  if (s.includes("mac") || s.includes("darwin")) return { key: "macos", label: "macOS" };
  if (s.includes("linux") || s.includes("x11")) return { key: "linux", label: "Linux" };
  return { key: "", label: "" };
}

/**
 * Picks the release asset for a platform, trying name patterns in priority order.
 *
 * Inputs:
 *   assets : object[] - release assets [{name,size,browser_download_url}]
 *   key    : string - platform key
 * Outputs:
 *   asset : object|null - matching asset
 */
function updPickAsset(assets, key) {
  if (!Array.isArray(assets) || !assets.length) return null;
  const pats = {
    windows: [/win(dows)?/i, /\.exe$/i, /\.msi$/i],
    macos: [/mac(os)?|osx|darwin/i, /\.dmg$/i, /\.app\.zip$/i],
    linux: [/linux/i, /\.appimage$/i, /\.tar\.gz$/i]
  }[key] || [];
  for (const re of pats) {
    const hit = assets.find(a => re.test(a.name || ""));
    if (hit) return hit;
  }
  return null;
}

/**
 * Finds the SHA256SUMS asset of a release.
 *
 * Inputs:
 *   assets : object[] - release assets
 * Outputs:
 *   asset : object|null - SHA256SUMS asset
 */
function updSums(assets) {
  if (!Array.isArray(assets)) return null;
  return assets.find(a => /^SHA256SUMS/i.test(a.name || "")) || null;
}

/**
 * Formats a byte count as MB (>= 1 MiB) or KB; "" if falsy.
 *
 * Inputs:
 *   n : number - size [bytes]
 * Outputs:
 *   s : string - e.g. "42 MB"
 */
function updFmtSize(n) {
  if (!n) return "";
  return n >= 1048576 ? (n / 1048576).toFixed(0) + " MB" : (n / 1024).toFixed(0) + " KB";
}

/**
 * Formats an ISO date as a short locale date; "" if missing or invalid.
 *
 * Inputs:
 *   iso : string - ISO timestamp
 * Outputs:
 *   s : string - formatted date
 */
function updFmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d) ? "" : d.toLocaleDateString(undefined,
    { year: "numeric", month: "short", day: "numeric" });
}

/**
 * Fills and opens the update dialog: version, platform download, checksum tip, notes.
 * Release notes clipped to 1400 characters.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #updateModalBody, shows #updateModal
 */
function openUpdateModal() {
  if (!updLatest) return;
  const m = document.getElementById("updateModal");
  const body = document.getElementById("updateModalBody");
  if (!m || !body) return;
  const d = updLatest;
  const plat = updPlatform();
  const asset = updPickAsset(d.assets, plat.key);
  const sums = updSums(d.assets);
  const notes = String(d.notes || "").trim();
  const clipped = notes.length > 1400 ? notes.slice(0, 1400) + "…" : notes;

  let h = `<p class="upd-head"><b>Version ${escapeHtml(String(d.tag).replace(/^v/i, ""))}</b>` +
    `<span class="tip" style="margin:0 0 0 8px">you have ${escapeHtml(APP_VERSION)}` +
    (d.date ? `, released ${escapeHtml(updFmtDate(d.date))}` : "") + `</span></p>`;

  h += `<div class="upd-actions">`;
  if (asset) {
    h += `<a class="btn" href="${escapeHtml(asset.browser_download_url)}" target="_blank" rel="noopener">` +
      `&#8595; Download for ${escapeHtml(plat.label)}` +
      (asset.size ? ` <span style="opacity:.75">(${escapeHtml(updFmtSize(asset.size))})</span>` : "") +
      `</a>`;
  }
  h += `<a class="btn secondary" href="${escapeHtml(d.url)}" target="_blank" rel="noopener">All downloads &amp; notes</a>`;
  h += `</div>`;

  if (asset && sums) {
    h += `<p class="tip" style="margin-top:10px">Verify your download against ` +
      `<a href="${escapeHtml(sums.browser_download_url)}" target="_blank" rel="noopener">SHA256SUMS</a>: ` +
      `<code>certutil -hashfile &lt;file&gt; SHA256</code> on Windows, ` +
      `<code>shasum -a 256 -c SHA256SUMS</code> elsewhere.</p>`;
  } else if (!asset) {
    h += `<p class="tip" style="margin-top:10px">No build listed for your platform on this ` +
      `release. Open the release page for the builds available.</p>`;
  }

  if (clipped) {
    h += `<p class="upd-notes-label">What changed</p><pre class="upd-notes">${escapeHtml(clipped)}</pre>`;
  }
  h += `<p class="tip" style="margin-top:12px">Your settings, saved cases and data are untouched ` +
    `by updating: preferences live in this browser's local storage and saved cases in your cases folder, both outside the application.</p>`;
  body.innerHTML = h;
  m.hidden = false;
  syncScrollLock();
}

/**
 * Hides the update dialog.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - hides #updateModal; resyncs scroll lock
 */
function closeUpdateModal() {
  const m = document.getElementById("updateModal");
  if (m) m.hidden = true;
  syncScrollLock();
}

/**
 * Stores the latest tag as skipped, hides the notice and closes the dialog.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - writes UPD_SKIP, hides #updNotice and #updateModal
 */
function skipThisVersion() {
  if (updLatest) {
    updStore(UPD_SKIP, String(updLatest.tag));
    const n = document.getElementById("updNotice");
    if (n) n.hidden = true;
    showToast("This version will not be mentioned again");
  }
  closeUpdateModal();
}

/**
 * Records the release and shows the footer "Version X available" link.
 * Does nothing further if the user skipped this tag.
 *
 * Inputs:
 *   d : object - release record {tag,url,date,notes,assets}
 * Outputs:
 *   void - updates updLatest and #updNotice; logs
 */
function showUpdateNotice(d) {
  updLatest = d;
  if (updRead(UPD_SKIP) === String(d.tag)) return;
  const n = document.getElementById("updNotice");
  if (!n) return;
  n.innerHTML = "";
  const a = document.createElement("a");
  a.href = "#";
  a.onclick = e => { e.preventDefault(); openUpdateModal(); };
  a.textContent = `Version ${String(d.tag).replace(/^v/i, "")} available`;
  n.appendChild(a);
  n.hidden = false;
  log(`Version ${d.tag} is available - see the link in the footer.`, "info");
}

/**
 * Checks GitHub for a newer release at most weekly, if opted in.
 * Uses cached result, ETag conditional GET and backoff on rate-limit/errors.
 *
 * Inputs:
 *   force : boolean - ignore weekly cache and backoff
 * Outputs:
 *   Promise<void> - updates cache in localStorage; may show notice
 */
async function runUpdateCheck(force) {
  if (!GITHUB_REPO || !updateCheckEnabled()) return;
  const backoff = parseInt(updRead(UPD_BACKOFF) || "0", 10);
  // Respect a stored backoff (rate limit or error) unless forced.
  if (!force && backoff && Date.now() < backoff) return;

  let cached = null;
  try {
    cached = JSON.parse(updRead(UPD_CACHE) || "null");
  } catch (e) {}
  if (!force && cached && Date.now() - cached.at < UPD_INTERVAL_MS) {
    if (cached.tag && cmpVersion(APP_VERSION, cached.tag) < 0) showUpdateNotice(cached);
    return;
  }

  const headers = { Accept: "application/vnd.github+json" };
  const etag = updRead(UPD_ETAG);
  // Conditional GET: a 304 does not count against the GitHub rate limit.
  if (etag && cached) headers["If-None-Match"] = etag;

  try {
    const res = await fetch(UPDATE_API(GITHUB_REPO), { headers, cache: "no-store" });

    if (res.status === 304 && cached) {
      cached.at = Date.now();
      updStore(UPD_CACHE, JSON.stringify(cached));
      if (cmpVersion(APP_VERSION, cached.tag) < 0) showUpdateNotice(cached);
      return;
    }
    if (res.status === 403 || res.status === 429) {
      // Rate-limited: back off until X-RateLimit-Reset (epoch s), else one hour.
      const reset = parseInt(res.headers.get("X-RateLimit-Reset") || "0", 10);
      updStore(UPD_BACKOFF, String(reset ? reset * 1000 : Date.now() + 3600000));
      return;
    }
    if (!res.ok) {
      updStore(UPD_BACKOFF, String(Date.now() + 6 * 3600000));
      return;
    }

    const j = await res.json();
    const tag = j.tag_name || j.name;
    // Draft releases and responses without a tag are ignored.
    if (!tag || j.draft) return;
    const tagEtag = res.headers.get("ETag");
    if (tagEtag) updStore(UPD_ETAG, tagEtag);

    const rec = {
      at: Date.now(),
      tag,
      url: j.html_url,
      date: j.published_at,
      notes: (j.body || "").slice(0, 1600),
      assets: (j.assets || []).map(a => ({
        name: a.name, size: a.size, browser_download_url: a.browser_download_url
      }))
    };
    updStore(UPD_CACHE, JSON.stringify(rec));
    updStore(UPD_BACKOFF, null);
    if (cmpVersion(APP_VERSION, tag) < 0) showUpdateNotice(rec);
  } catch (e) {
    updStore(UPD_BACKOFF, String(Date.now() + 6 * 3600000));
  }
}

/**
 * Shows the app version; runs the update check if opted in, else asks consent once.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #appVersion, #updCheckToggle; may show #updConsent
 */
function initUpdateChecks() {
  const ver = document.getElementById("appVersion");
  if (ver) ver.textContent = "v" + APP_VERSION;
  const verc = document.getElementById("appVersionCredits");
  if (verc) verc.textContent = APP_VERSION;
  const box = document.getElementById("updCheckToggle");
  if (box) box.checked = updateCheckEnabled();
  const row = document.getElementById("updCheckRow");
  // The browser build is always the published version: no desktop download to check for.
  const web = typeof window !== "undefined" && !!window.BT_WEB;
  if (row && (!GITHUB_REPO || web)) row.hidden = true;
  if (!GITHUB_REPO || web) return;
  if (updateCheckEnabled()) {
    runUpdateCheck(false);
    return;
  }
  if (updRead(UPD_ASKED) !== "1") {
    const bar = document.getElementById("updConsent");
    if (bar) bar.hidden = false;
  }
}
