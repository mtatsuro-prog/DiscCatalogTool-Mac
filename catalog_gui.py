SCRIPT_CLOSE = "</" + "script>"
HTML_CLOSE = "</" + "html>"
import os
import sys
import re
import json
import ctypes
import glob
import html
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox, filedialog, ttk
from tkinterdnd2 import DND_FILES, TkinterDnD

# このスクリプトがある場所を基準にする（どのMacに置いても動く）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CATALOG_DIR = os.path.join(BASE_DIR, "catalogs")
# このスクリプトを実行している Python（venv）と同じ場所の linuxdir2html を使う
LINUXDIR2HTML_BIN = os.path.join(os.path.dirname(sys.executable), "linuxdir2html")
INDEX_FILE = os.path.join(CATALOG_DIR, "00_全ディスク統合カタログ.html")

MARKER_START = "<!-- CUSTOM_COPY_START -->"
MARKER_END = "<!-- CUSTOM_COPY_END -->"

INJECT_SCRIPT = r'''<!-- CUSTOM_COPY_START -->
<style>
  #copy-toast {
    position: fixed; bottom: 24px; right: 24px;
    background: rgba(20, 20, 20, 0.92); color: #ffffff;
    padding: 14px 20px; border-radius: 8px;
    font-size: 13px; font-family: -apple-system, BlinkMacSystemFont, sans-serif;
    display: none; z-index: 2147483647;
    max-width: 85%; word-break: break-all;
    white-space: pre-wrap; box-shadow: 0 6px 18px rgba(0,0,0,0.35);
    line-height: 1.5;
  }
</style>
<div id="copy-toast"></div>
<script>
(function() {
  function showToast(msg) {
    let toast = document.getElementById('copy-toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.id = 'copy-toast';
      document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.style.display = 'block';
    clearTimeout(window.toastTimer);
    window.toastTimer = setTimeout(() => { toast.style.display = 'none'; }, 5000);
  }

  function copyText(text) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
      showToast('フルパスをコピーしました:\n' + text);
    } catch (e) {
      showToast('コピーに失敗しました: ' + text);
    }
    document.body.removeChild(ta);
  }

  function extractDirPath(raw) {
    const idx = raw.search(/[\x00-\x1f\ufffd*]/);
    return idx !== -1 ? raw.slice(0, idx) : raw;
  }

  document.addEventListener('dblclick', function(e) {
    const row = e.target.closest('tr');
    if (!row) return;
    const cells = row.querySelectorAll('td');
    if (cells.length === 0) return;
    const fileName = cells[0].innerText.trim();
    if (!fileName || fileName === '[..]') return;

    let folderPath = '';

    for (let i = 1; i < cells.length; i++) {
      const t = cells[i].innerText.trim();
      if (t.startsWith('/Volumes/')) {
        folderPath = t;
        break;
      }
    }

    if (!folderPath && typeof dirs !== 'undefined') {
      const table = row.closest('table');
      let container = table ? table.parentElement : document.body;
      let links = [];
      while (container && container !== document.body) {
        const found = Array.from(container.querySelectorAll('a')).filter(a => !table.contains(a));
        if (found.length > 0) {
          links = found;
          break;
        }
        container = container.parentElement;
      }
      if (links.length > 0) {
        const last = links[links.length - 1];
        const attr = (last.getAttribute('onclick') || '') + ' ' + (last.getAttribute('href') || '');
        const m = attr.match(/(\d+)/);
        if (m) {
          const id = parseInt(m[1], 10);
          if (dirs[id] && dirs[id][0]) folderPath = extractDirPath(dirs[id][0]);
        }
      }
    }

    if (!folderPath && typeof dirs !== 'undefined') {
      const activeEl = document.querySelector('[style*="bold"], .selected, .active');
      const activeName = activeEl ? activeEl.innerText.trim() : '';
      for (let i = 0; i < dirs.length; i++) {
        const p = extractDirPath(dirs[i][0]);
        if (activeName && !p.endsWith('/' + activeName) && p !== '/Volumes/' + activeName) continue;
        for (let j = 1; j < dirs[i].length - 2; j++) {
          if (typeof dirs[i][j] === 'string' && dirs[i][j].startsWith(fileName)) {
            folderPath = p;
            break;
          }
        }
        if (folderPath) break;
      }
    }

    folderPath = folderPath.replace(/\/+$/, '');
    const fullPath = folderPath ? folderPath + '/' + fileName : fileName;
    copyText(fullPath);
  }, true);
})();
</script>
<!-- CUSTOM_COPY_END -->'''

# ディスク一覧の名前変更・並び替え（f文字列の外に置くので { } はそのまま書ける）
DISK_LIST_JS = r'''
    const NAMES_KEY = 'discCatalog.names';
    const ORDER_KEY = 'discCatalog.order';

    function loadSetting(key, fallback) {
      try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
      catch (e) { return fallback; }
    }
    function saveSetting(key, value) {
      try { localStorage.setItem(key, JSON.stringify(value)); }
      catch (e) { alert('ブラウザに保存できませんでした。'); }
    }

    let diskNames = loadSetting(NAMES_KEY, {});   // {ファイル名: 表示名}
    const diskList = document.getElementById('disk-list');
    const sortSelect = document.getElementById('sort-order');
    const labelToFile = {};
    buttons.forEach(b => labelToFile[b.dataset.label] = b.dataset.file);

    // フォルダに移す前に付けた表示名を引き継ぐ（Documents_2-001… → Documents_2/001…）
    buttons.forEach(b => {
      const file = b.dataset.file;
      const oldKey = file.replace('/', '-');
      if (oldKey !== file && diskNames[oldKey] && !diskNames[file]) {
        diskNames[file] = diskNames[oldKey];
        delete diskNames[oldKey];
        saveSetting(NAMES_KEY, diskNames);
      }
      const before = file.replace('Documents-2/', 'Documents_2/');
      if (before !== file && diskNames[before] && !diskNames[file]) {
        diskNames[file] = diskNames[before];
        delete diskNames[before];
        saveSetting(NAMES_KEY, diskNames);
      }
    });

    function shortName(label) {
      return diskNames[labelToFile[label]] || label.split('/').pop();
    }
    function displayName(label) {   // 検索結果用（フォルダ名付き）
      const parts = label.split('/');
      parts[parts.length - 1] = shortName(label);
      return parts.join(' / ');
    }

    function refreshDiskList() {
      buttons.forEach(b => {
        b.textContent = shortName(b.dataset.label);
        b.title = '元の名前: ' + b.dataset.label;
      });
      const dir = sortSelect.value === 'desc' ? -1 : 1;
      const text = el => (el.querySelector('summary span') || el.querySelector('.disk-btn')).textContent;
      const compare = (a, b) => dir * text(a).localeCompare(text(b), 'ja', {numeric: true});
      // フォルダを先に、その後に直下のディスクを並べる
      const items = Array.from(diskList.children);
      const folders = items.filter(el => el.matches('.group')).sort(compare);
      const loose = items.filter(el => el.matches('.disk-row')).sort(compare);
      folders.concat(loose).forEach(el => diskList.appendChild(el));
      folders.forEach(g => Array.from(g.querySelectorAll('.disk-row'))
        .sort(compare).forEach(row => g.appendChild(row)));
      document.querySelectorAll('#result-body .badge').forEach(el => {
        el.textContent = displayName(el.dataset.label);
      });
    }

    function renameDisk(btn) {
      const file = btn.dataset.file;
      const label = btn.dataset.label;
      const input = prompt('新しい表示名（空欄にすると元の名前に戻ります）\\n元の名前: ' + label,
                           shortName(label));
      if (input === null) return;   // キャンセル
      const name = input.trim();
      diskNames = loadSetting(NAMES_KEY, {});
      if (name && name !== label.split('/').pop()) diskNames[file] = name;
      else delete diskNames[file];
      saveSetting(NAMES_KEY, diskNames);
      refreshDiskList();
    }

    diskList.addEventListener('click', e => {
      const row = e.target.closest('.disk-row');
      if (!row) return;
      const btn = row.firstElementChild;
      if (e.target.closest('.edit-btn')) renameDisk(btn);
      else loadCatalog(btn.dataset.file, btn);
    });

    sortSelect.value = loadSetting(ORDER_KEY, 'asc') === 'desc' ? 'desc' : 'asc';
    sortSelect.addEventListener('change', () => {
      saveSetting(ORDER_KEY, sortSelect.value);
      refreshDiskList();
    });

    refreshDiskList();
    const firstBtn = diskList.querySelector('.disk-btn');
    if (firstBtn) loadCatalog(firstBtn.dataset.file, firstBtn);
'''

def catalog_files():
    """直下と、1階層下のフォルダ内のHTMLを相対パスで返す"""
    top = glob.glob(os.path.join(CATALOG_DIR, "*.html"))
    sub = glob.glob(os.path.join(CATALOG_DIR, "*", "*.html"))
    return sorted(
        os.path.relpath(f, CATALOG_DIR) for f in top + sub
        if os.path.basename(f) != os.path.basename(INDEX_FILE)
    )

NAME_HELP = (
    "・保存先フォルダ： プルダウンで選びます（新しい名前を入力して作成もできます）\n"
    "・フォルダを選ぶと： 次の番号を付けた「004_ディスク名」が自動で入ります\n"
    "・直下に保存： 「名前_Catalog.html」で保存します"
)
TOP_FOLDER = "（直下に保存）"

def list_folders():
    """catalogs 直下のフォルダ一覧"""
    return sorted(
        d.name for d in os.scandir(CATALOG_DIR)
        if d.is_dir() and not d.name.startswith((".", "__"))
    )

def next_number(folder, reserved=()):
    """フォルダ内（と今回登録予定）の3桁の連番の次の番号"""
    path = os.path.join(CATALOG_DIR, folder)
    names = [n for n in os.listdir(path) if n.endswith(".html")] if os.path.isdir(path) else []
    names += [r.split("/", 1)[1] for r in reserved if r.startswith(folder + "/")]
    numbers = [int(m[1]) for m in (re.match(r"(\d{3})_", n) for n in names) if m]
    return max(numbers, default=0) + 1

def suggest_name(folder, base, reserved=()):
    if folder in ("", TOP_FOLDER):
        return base
    return f"{next_number(folder, reserved):03d}_{base}"

def volume_of(path):
    """パスがある外部ディスク（/Volumes/名前）を返す。起動ディスクなどは None"""
    parts = os.path.abspath(path).split("/")
    if len(parts) < 3 or parts[1] != "Volumes":
        return None
    volume = "/".join(parts[:3])
    return volume if os.path.realpath(volume) != "/" else None

def split_folder_name(disk_name):
    """「Documents_2/019_abc」→ ["Documents_2", "019_abc"]。「/」がなければ [名前]"""
    return [part.strip() for part in disk_name.split("/")]

def catalog_out_base(disk_name):
    """「フォルダ/名前」はフォルダ内の 名前、それ以外は直下の 名前_Catalog"""
    parts = split_folder_name(disk_name)
    if len(parts) == 2:
        return os.path.join(CATALOG_DIR, *parts)
    return os.path.join(CATALOG_DIR, f"{disk_name}_Catalog")

def inject_script_to_catalogs():
    for rel in catalog_files():
        filepath = os.path.join(CATALOG_DIR, rel)
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        if "D.p(" not in content:   # カタログ以外のHTMLは書き換えない
            continue
        content = re.sub(r'<!-- CUSTOM_COPY_START -->.*?<!-- CUSTOM_COPY_END -->', '', content, flags=re.DOTALL)
        content = re.sub(r'<style>\s*#copy-toast.*?</script>', '', content, flags=re.DOTALL)
        if "</html>" in content:
            content = content.replace("</html>", INJECT_SCRIPT + "\n</html>")
        else:
            content += "\n" + INJECT_SCRIPT
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

def extract_search_items(filepath, disk_label):
    with open(filepath, "r", encoding="utf-8") as f:
        text = f.read()
    groups = []   # [(フォルダパス, [ファイル名, ...]), ...]
    failed = 0
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("D.p([") and line.endswith(("])", "]));")):
            try:
                # 区切りに生のNUL文字が入っているので strict=False が必要
                entry = json.loads(line[line.index("["):line.rindex("]") + 1], strict=False)
            except ValueError:
                failed += 1
                continue
            if not entry or not isinstance(entry, list):
                continue
            dir_path = entry[0].split("\x00")[0].rstrip("/")
            names = []
            for item in entry[1:-2]:
                if isinstance(item, str):
                    name = item.split("\x00")[0]
                    if name:
                        names.append(name)
            if names:
                groups.append((dir_path, names))
    if failed:
        print(f"警告: {disk_label} の {failed} フォルダ分を読み込めませんでした")
    return groups

def update_master_index():
    os.makedirs(CATALOG_DIR, exist_ok=True)
    inject_script_to_catalogs()
    html_files = catalog_files()

    # 検索データは「ディスク名の表」と「フォルダごとのファイル名一覧」だけにする
    # （フォルダパスを1ファイルごとに繰り返し書かないので、サイズが大きく減る）
    disks = []
    groups = []   # [ディスク番号, フォルダパス, [ファイル名, ...]]
    for f in html_files:
        label = f.replace("_Catalog.html", "").replace(".html", "")
        disks.append(label)
        for dir_path, names in extract_search_items(os.path.join(CATALOG_DIR, f), label):
            groups.append([len(disks) - 1, dir_path, names])

    # ファイル名に "</script>" が含まれてもページが壊れないようにする
    search_json = json.dumps({"disks": disks, "groups": groups},
                             ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    groups = {}  # フォルダ名（直下は ""） -> ボタンのHTML
    for f in html_files:
        label = f.replace("_Catalog.html", "").replace(".html", "")
        folder, name = os.path.split(label)
        groups.setdefault(folder, []).append(
            f'<div class="disk-row">'
            f'<button class="disk-btn" data-file="{html.escape(f)}" data-label="{html.escape(label)}">'
            f'{html.escape(name)}</button>'
            f'<button class="edit-btn" title="表示名を変更">✏️</button></div>'
        )
    menu_items = "\n".join(
        f'<details class="group"><summary>📁 <span>{html.escape(folder)}</span>（{len(rows)}件）</summary>\n'
        + "\n".join(rows) + "\n</details>"
        if folder else "\n".join(rows)
        for folder, rows in sorted(groups.items(), key=lambda g: (g[0] == "", g[0]))
    )

    template = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<title>全ディスク統合カタログ</title>
<style>
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, sans-serif; display: flex; height: 100vh; overflow: hidden; }}
  #sidebar {{ width: 250px; background: #2c3e50; color: white; display: flex; flex-direction: column; padding: 12px; box-sizing: border-box; overflow-y: auto; flex-shrink: 0; }}
  #sidebar h2 {{ font-size: 14px; margin: 12px 0 8px; padding-bottom: 6px; border-bottom: 1px solid #465c71; color: #bdc3c7; }}
  #search-box {{ display: flex; gap: 4px; margin-bottom: 6px; }}
  #global-search {{ flex: 1; padding: 7px 8px; border-radius: 4px; border: none; font-size: 13px; min-width: 0; }}
  #search-btn {{ background: #27ae60; color: white; border: none; border-radius: 4px; padding: 0 10px; cursor: pointer; font-size: 12px; font-weight: bold; }}
  #search-btn:hover {{ background: #219150; }}
  .group summary {{ cursor: pointer; font-size: 13px; font-weight: bold; padding: 6px 2px; word-break: break-all; }}
  .group .disk-row {{ margin-left: 10px; }}
  .disk-row {{ display: flex; align-items: center; gap: 2px; margin-bottom: 4px; }}
  .edit-btn {{ background: none; border: none; cursor: pointer; padding: 4px; border-radius: 4px; font-size: 12px; opacity: 0.35; flex-shrink: 0; }}
  .disk-row:hover .edit-btn, .edit-btn:focus-visible {{ opacity: 1; }}
  .edit-btn:hover {{ background: #34495e; }}
  #sort-order {{ width: 100%; margin-bottom: 8px; font-size: 12px; }}
  #sidebar button.disk-btn {{ flex: 1; min-width: 0; background: none; border: none; color: #ecf0f1; text-align: left; padding: 9px 10px; cursor: pointer; border-radius: 4px; font-size: 13px; word-break: break-all; }}
  #sidebar button.disk-btn:hover {{ background: #34495e; }}
  #sidebar button.disk-btn.active {{ background: #3498db; font-weight: bold; }}
  #main {{ flex: 1; display: flex; flex-direction: column; height: 100%; overflow: hidden; }}
  #viewer {{ flex: 1; border: none; width: 100%; height: 100%; }}
  #search-results {{ flex: 1; display: none; flex-direction: column; overflow: hidden; background: #fff; }}
  #search-header {{ padding: 12px 16px; background: #ecf0f1; border-bottom: 1px solid #bdc3c7; font-size: 13px; display: flex; flex-direction: column; gap: 8px; }}
  #search-header .row {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }}
  #search-header select, #search-header input {{ font-size: 12px; padding: 4px 6px; border: 1px solid #bdc3c7; border-radius: 4px; background: #fff; }}
  #refine-box {{ min-width: 200px; flex: 1; max-width: 360px; }}
  #disk-filter {{ max-width: 240px; }}
  #filter-clear {{ font-size: 12px; padding: 4px 10px; border: 1px solid #bdc3c7; border-radius: 4px; background: #fff; cursor: pointer; }}
  #filter-clear:hover {{ background: #f0f0f0; }}
  #result-table-wrap {{ flex: 1; overflow-y: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; table-layout: fixed; }}
  th {{ position: sticky; top: 0; background: #34495e; color: white; text-align: left; padding: 8px 12px; }}
  td {{ padding: 7px 12px; border-bottom: 1px solid #eee; word-break: break-all; }}
  tr:hover {{ background: #ebf5fb; cursor: pointer; }}
  .badge {{ background: #3498db; color: white; padding: 2px 7px; border-radius: 4px; font-size: 11px; display: inline-block; word-break: break-all; }}
  #toast {{ position: fixed; bottom: 24px; right: 24px; background: rgba(20,20,20,0.92); color: #fff; padding: 14px 20px; border-radius: 8px; font-size: 13px; display: none; z-index: 99999; max-width: 85%; word-break: break-all; white-space: pre-wrap; box-shadow: 0 6px 18px rgba(0,0,0,0.35); }}
</style>
</head>
<body>
  <div id="sidebar">
    <div style="font-size:13px; font-weight:bold; margin-bottom:6px;">🔍 全ディスク横断検索</div>
    <div id="search-box">
      <input type="search" id="global-search" placeholder="全ディスクから検索..." onkeydown="if(event.key==='Enter') runGlobalSearch()">
      <button id="search-btn" onclick="runGlobalSearch()">検索</button>
    </div>
    <div style="font-size:11px; color:#95a5a6; margin-bottom:6px;">スペース区切りでAND検索可</div>
    <h2>ディスク一覧 ({len(html_files)}件)</h2>
    <select id="sort-order" aria-label="並び順">
      <option value="asc">並び順: 昇順（A→Z・古い順）</option>
      <option value="desc">並び順: 降順（Z→A・新しい順）</option>
    </select>
    <div id="disk-list">
{menu_items}
    </div>
  </div>
  <div id="main">
    <iframe id="viewer"></iframe>
    <div id="search-results">
      <div id="search-header">
        <div class="row">
          <span id="search-status">検索結果</span>
          <span style="color:#7f8c8d; font-size:12px;">※行をダブルクリックでフルパスをコピー</span>
        </div>
        <div class="row" style="justify-content:flex-start;">
          <label>検索対象:
            <select id="scope-select" onchange="runGlobalSearch(true)">
              <option value="both">ファイル名＋フォルダパス</option>
              <option value="name">ファイル名のみ</option>
              <option value="path">フォルダパスのみ</option>
            </select>
          </label>
          <input type="search" id="refine-box" placeholder="結果内を絞り込み（スペース区切りでAND）" oninput="renderResults()">
          <select id="disk-filter" onchange="renderResults()" aria-label="ディスクで絞り込み"></select>
          <button id="filter-clear" onclick="clearRefine()">絞り込み解除</button>
        </div>
      </div>
      <div id="result-table-wrap">
        <table>
        <thead><tr><th style="width:20%;">ディスク</th><th style="width:30%;">ファイル名</th><th>フォルダパス</th></tr></thead>
          <tbody id="result-body"></tbody>
        </table>
      </div>
    </div>
  </div>
  <div id="toast"></div>
  <script>
    const SEARCH_DATA = {search_json};
    const TOTAL_ITEMS = SEARCH_DATA.groups.reduce((s, g) => s + g[2].length, 0);
    const buttons = document.querySelectorAll('#sidebar button.disk-btn');
    const viewer = document.getElementById('viewer');
    const resultsPane = document.getElementById('search-results');

    function showToast(msg) {{
      const t = document.getElementById('toast');
      t.textContent = msg;
      t.style.display = 'block';
      clearTimeout(window.tt);
      window.tt = setTimeout(() => t.style.display = 'none', 5000);
    }}

    function copyText(text) {{
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      try {{
        document.execCommand('copy');
        showToast('フルパスをコピーしました:\\n' + text);
      }} catch(e) {{}}
      document.body.removeChild(ta);
    }}

    function loadCatalog(file, btn) {{
      resultsPane.style.display = 'none';
      viewer.style.display = 'block';
      viewer.src = file.split('/').map(encodeURIComponent).join('/');
      buttons.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }}

    function escapeHtml(s) {{
      return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
    }}

    let baseHits = [];     // 検索キーワードに一致した全件（絞り込みの元データ）
    let lastQuery = '';

    function norm(t) {{ return String(t).normalize('NFC').toLowerCase(); }}

    function scopeTarget(h, scope) {{
      if (scope === 'name') return norm(h.n);
      if (scope === 'path') return norm(h.p);
      return norm(h.n) + ' ' + norm(h.p);
    }}

    // fromScope=true: 検索対象を切り替えたとき（直前の検索語で再検索）
    function runGlobalSearch(fromScope) {{
      const box = document.getElementById('global-search');
      const q = (fromScope === true ? lastQuery : box.value).trim();
      if (!q) return;
      lastQuery = q;
      const kws = norm(q).split(/\\s+/);
      const scope = document.getElementById('scope-select').value;
      buttons.forEach(b => b.classList.remove('active'));
      viewer.style.display = 'none';
      resultsPane.style.display = 'flex';

      baseHits = [];
      for (const g of SEARCH_DATA.groups) {{
        const p = g[1];
        const pl = norm(p);
        for (const n of g[2]) {{
          const nl = norm(n);
          const target = scope === 'name' ? nl : scope === 'path' ? pl : nl + ' ' + pl;
          if (kws.every(k => target.includes(k))) baseHits.push({{di: g[0], p: p, n: n}});
        }}
      }}

      // ディスク絞り込みの選択肢（ヒット件数の多い順）
      const counts = new Map();
      baseHits.forEach(h => counts.set(h.di, (counts.get(h.di) || 0) + 1));
      const sel = document.getElementById('disk-filter');
      sel.innerHTML = '';
      sel.add(new Option(`すべてのディスク（${{counts.size}}）`, ''));
      Array.from(counts.entries()).sort((a, b) => b[1] - a[1]).forEach(([di, c]) => {{
        sel.add(new Option(`${{displayName(SEARCH_DATA.disks[di])}}（${{c.toLocaleString()}}）`, String(di)));
      }});
      document.getElementById('refine-box').value = '';
      renderResults();
    }}

    function clearRefine() {{
      document.getElementById('refine-box').value = '';
      document.getElementById('disk-filter').value = '';
      renderResults();
    }}

    function renderResults() {{
      const scope = document.getElementById('scope-select').value;
      const rq = norm(document.getElementById('refine-box').value.trim());
      const rk = rq ? rq.split(/\\s+/) : [];
      const diskSel = document.getElementById('disk-filter').value;
      const filtered = rk.length > 0 || diskSel !== '';

      const matched = [];
      let total = 0;
      for (const h of baseHits) {{
        if (diskSel !== '' && String(h.di) !== diskSel) continue;
        if (rk.length) {{
          const t = scopeTarget(h, scope);
          if (!rk.every(k => t.includes(k))) continue;
        }}
        total++;
        if (matched.length < 1000) matched.push({{d: SEARCH_DATA.disks[h.di], p: h.p, n: h.n, f: h.p ? h.p + '/' + h.n : h.n}});
      }}

      document.getElementById('search-status').textContent =
        `検索結果: ${{total.toLocaleString()}} 件ヒット（全 ${{TOTAL_ITEMS.toLocaleString()}} 件中）` +
        (filtered ? ` ※絞り込み前 ${{baseHits.length.toLocaleString()}} 件` : '') +
        (total > matched.length ? ' ※先頭1,000件を表示' : '');

      const tbody = document.getElementById('result-body');
      tbody.innerHTML = '';
      matched.forEach(it => {{
        const tr = document.createElement('tr');
        tr.ondblclick = () => copyText(it.f);
        tr.innerHTML = `<td><span class="badge" data-label="${{escapeHtml(it.d)}}">${{escapeHtml(displayName(it.d))}}</span></td><td><b>${{escapeHtml(it.n)}}</b></td><td style="color:#555;">${{escapeHtml(it.p)}}</td>`;
        tbody.appendChild(tr);
      }});
    }}
{DISK_LIST_JS}
  {SCRIPT_CLOSE}
</body>
</html>
"""
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        f.write(template)

def make_clipboard_counter():
    """クリップボードの更新回数を返す関数を作る（同じパスの再コピーも検知するため）"""
    try:
        ctypes.CDLL("/System/Library/Frameworks/AppKit.framework/AppKit")
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        send_obj = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        send_int = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        board = send_obj(objc.objc_getClass(b"NSPasteboard"), objc.sel_registerName(b"generalPasteboard"))
        selector = objc.sel_registerName(b"changeCount")
        if not board:
            return None
        return lambda: send_int(board, selector)
    except (OSError, AttributeError):
        return None

def read_clipboard():
    env = dict(os.environ, LC_CTYPE="UTF-8")  # 日本語の文字化け防止
    res = subprocess.run(["pbpaste"], capture_output=True, env=env)
    return res.stdout.decode("utf-8", errors="replace")

class CatalogApp(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("ディスクHTMLカタログ作成ツール")
        self.geometry("560x500")
        self.configure(bg="#f5f6fa")
        os.makedirs(CATALOG_DIR, exist_ok=True)
        self.label = tk.Label(
            self,
            text="ここにディスクやフォルダを\nドラッグ＆ドロップしてください\n\n（複数同時ドロップも可能）",
            bg="#e5e7eb",
            fg="#111111",
            font=("Hiragino Sans", 15, "bold"),
            relief="groove",
            bd=2,
            padx=20,
            pady=40
        )
        self.label.pack(expand=True, fill="both", padx=20, pady=(20, 12))
        self.label.drop_target_register(DND_FILES)
        self.label.dnd_bind("<<Drop>>", self.on_drop)
        # 連続読み取りの完了表示。D&D枠に重ねて表示する
        self.ok_box = tk.Frame(self.label, bg="#bbf7d0")
       # center = tk.Frame(self.ok_box, bg="#bbf7d0")
       # center.place(relx=0.5, rely=0.5, anchor="center")
        self.number_label = tk.Label(self.ok_box, bg="#bbf7d0", fg="#000000",
                                     font=("Hiragino Sans", 36, "bold"))
        self.ok_label = tk.Label(self.ok_box, text="OK", bg="#bbf7d0", fg="#000000",
                                 font=("Hiragino Sans", 72, "bold"))
        self.ok_label.place(relx=0.5, rely=0.4, y=-5, anchor="n")
        for widget in (self.ok_box, self.number_label, self.ok_label):
            widget.drop_target_register(DND_FILES)   # OK表示の上にもドロップできる
            widget.dnd_bind("<<Drop>>", self.on_drop)
        btn_frame = tk.Frame(self, bg="#f5f6fa")
        btn_frame.pack(fill="x", padx=20, pady=(0, 12))
        tk.Button(btn_frame, text="フォルダを選択...", command=self.select_folder).pack(side="left")
        tk.Button(btn_frame, text="統合カタログをブラウザで開く", command=self.open_index).pack(side="right")
        self.loaded_volumes = []   # 読み込みが終わった、取り出せるディスク
        self.eject_button = tk.Button(btn_frame, text="⏏ 取り出し", command=self.eject_disks, state="disabled")
        self.eject_button.pack(side="left", padx=(8, 0))
        self.status = tk.Label(
            self,
            text=f"保存先: {CATALOG_DIR}",
            bg="#f5f6fa",
            fg="#2f3640",
            font=("Hiragino Sans", 9)
        )
        self.status.pack(pady=(0, 15))
        tk.Button(
            self, text="登録名の書き方",
            command=lambda: messagebox.showinfo("登録名の書き方", NAME_HELP, parent=self)
        ).pack(before=btn_frame, anchor="w", padx=20, pady=(0, 8))
        self.reveal_enabled = tk.BooleanVar(value=True)
        tk.Checkbutton(
            self,
            text="コピーしたパスをFinderで表示（/Volumes/ のみ）",
            variable=self.reveal_enabled,
            bg="#f5f6fa",
            fg="#111111",
            activebackground="#f5f6fa"
        ).pack(before=btn_frame, anchor="w", padx=20, pady=(0, 8))
        self.continuous_enabled = tk.BooleanVar(value=False)  # 起動時はオフ
        tk.Checkbutton(
            self,
            text="連続読み取り（完了後に自動で取り出す）",
            variable=self.continuous_enabled,
            bg="#f5f6fa",
            fg="#111111",
            activebackground="#f5f6fa"
        ).pack(before=btn_frame, anchor="w", padx=20, pady=(0, 8))
        self.clipboard_counter = make_clipboard_counter()
        self.last_clip = self.clipboard_state()  # 起動前のコピー内容には反応しない
        self.after(500, self.watch_clipboard)

    def clipboard_state(self):
        if self.clipboard_counter:
            return self.clipboard_counter()
        return read_clipboard()

    def watch_clipboard(self):
        try:
            state = self.clipboard_state()
            if state != self.last_clip:
                self.last_clip = state
                if self.reveal_enabled.get():
                    self.reveal_in_finder(read_clipboard())
        finally:
            self.after(500, self.watch_clipboard)

    def reveal_in_finder(self, path):
        if not path.startswith("/Volumes/") or "\n" in path:
            return
        if os.path.exists(path):
            subprocess.run(["open", "-R", path])
            self.status.config(text=f"Finderで表示: {os.path.basename(path)}")
            return
        volume = "/".join(path.split("/")[:3])
        if os.path.isdir(volume):
            message = "ファイルが見つかりません。移動・削除された可能性があります。\n\n" + path
        else:
            message = f"ディスク「{os.path.basename(volume)}」が接続されていません。"
        self.attributes("-topmost", True)  # ブラウザの後ろに隠れないようにする
        self.lift()
        messagebox.showwarning("Finderで表示できません", message, parent=self)
        self.attributes("-topmost", False)

    def select_folder(self):
        path = filedialog.askdirectory(initialdir="/Volumes", title="カタログ化するディスクを選択")
        if path:
            self.start_processing([path])

    def on_drop(self, event):
        paths = self.tk.splitlist(event.data)
        valid_paths = [p for p in paths if os.path.isdir(p)]
        if not valid_paths:
            messagebox.showwarning("警告", "フォルダまたはディスクをドロップしてください。")
            return
        self.after(100, lambda: self.start_processing(valid_paths))

    def show_name_dialog(self, path, folder, name, base, reserved):
        """保存先フォルダと登録名を選ぶ画面。(フォルダ, 名前) を返す。キャンセルなら None"""
        win = tk.Toplevel(self)
        win.title("登録名")
        win.transient(self)
        win.resizable(False, False)
        box = ttk.Frame(win, padding=16)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=f"読み込み元: {path}", wraplength=420).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        ttk.Label(box, text="保存先フォルダ").grid(row=1, column=0, sticky="w", padx=(0, 8))
        folder_var = tk.StringVar(value=folder)
        combo = ttk.Combobox(box, textvariable=folder_var, width=38,
                             values=[TOP_FOLDER] + list_folders())
        combo.grid(row=1, column=1, sticky="ew", pady=4)

        ttk.Label(box, text="登録名").grid(row=2, column=0, sticky="w", padx=(0, 8))
        name_var = tk.StringVar(value=name)
        entry = ttk.Entry(box, textvariable=name_var, width=40)
        entry.grid(row=2, column=1, sticky="ew", pady=4)

        last_folder = [folder]
        def on_folder_change(event=None):
            current = folder_var.get().strip()
            if current == last_folder[0]:
                return
            text = name_var.get().strip()
            if last_folder[0] not in ("", TOP_FOLDER):   # 自動で付けた番号を外す
                text = re.sub(r"^\d{3}_", "", text)
            name_var.set(suggest_name(current, text or base, reserved))
            last_folder[0] = current
        combo.bind("<<ComboboxSelected>>", on_folder_change)
        combo.bind("<FocusOut>", on_folder_change)   # 新しいフォルダ名を手入力した場合

        result = []
        def ok(event=None):
            on_folder_change()
            result.append((folder_var.get().strip(), name_var.get().strip()))
            win.destroy()

        buttons = ttk.Frame(box)
        buttons.grid(row=3, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="キャンセル", command=win.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="OK", command=ok, default="active").pack(side="left")
        win.bind("<Return>", ok)
        win.bind("<Escape>", lambda e: win.destroy())

        self.place_below_main(win)
        win.lift()
        entry.focus_set()
        win.grab_set()
        self.wait_window(win)
        return result[0] if result else None

    def place_below_main(self, win):
        """小ウィンドウをメイン画面のすぐ下（左右中央）に置く"""
        self.update_idletasks()
        width, height = win.winfo_reqwidth(), win.winfo_reqheight()
        x = self.winfo_rootx() + (self.winfo_width() - width) // 2
        y = self.winfo_rooty() + self.winfo_height() + 4
        screen_height = self.winfo_screenheight()
        if self.winfo_rooty() < screen_height:   # 画面の下にはみ出すときは、入る位置まで上げる
            y = min(y, screen_height - height - 40)
        win.geometry(f"+{x}+{y}")

    def ask_disk_name(self, path, reserved=()):
        """登録名を決める。「フォルダ/名前」か「名前」を返す。キャンセルなら None"""
        disk = os.path.basename(os.path.normpath(path))
        folders = list_folders()
        # ディスク名が Documents_2-019_abc の形なら、番号を除いた abc を元の名前にする
        m = re.match(r"(.+?)-(\d{3})_(.+)$", disk)
        base = m[3] if m else disk
        if m and m[1] in folders:
            folder, name = m[1], f"{m[2]}_{base}"
        else:
            last = getattr(self, "last_folder", TOP_FOLDER)
            folder = last if last in folders else TOP_FOLDER
            name = suggest_name(folder, base, reserved)

        while True:
            answer = self.show_name_dialog(path, folder, name, base, reserved)
            if answer is None:
                return None
            folder, name = answer
            folder = folder or TOP_FOLDER
            top = folder == TOP_FOLDER
            if any(not x or x.startswith(".") or "/" in x for x in ([name] if top else [folder, name])):
                messagebox.showwarning("登録名", "空欄、「/」を含む名前、「.」で始まる名前は使えません。", parent=self)
                folder, name = TOP_FOLDER if top else folder, name or base
                continue
            if not top and not os.path.isdir(os.path.join(CATALOG_DIR, folder)):
                if not messagebox.askyesno(
                        "フォルダの作成",
                        f"フォルダ「{folder}」がありません。\n作成しますか？\n\n作成場所: {CATALOG_DIR}",
                        parent=self):
                    continue
                try:
                    os.makedirs(os.path.join(CATALOG_DIR, folder), exist_ok=True)
                except OSError as e:
                    messagebox.showerror("フォルダの作成", f"作成できませんでした。\n{e}", parent=self)
                    continue
            full = name if top else f"{folder}/{name}"
            target = catalog_out_base(full) + ".html"
            if full in reserved:
                messagebox.showwarning("登録名", "今回登録する別のディスクと同じ名前です。", parent=self)
                continue
            if os.path.exists(target) and not messagebox.askyesno(
                    "上書き確認",
                    f"{os.path.relpath(target, CATALOG_DIR)} はすでにあります。上書きしますか？",
                    parent=self):
                continue
            self.last_folder = folder
            return full

    def reset_label(self):
        """D&D枠を通常の表示に戻す"""
        self.ok_box.place_forget()
        self.label.config(
            text="ここにディスクやフォルダを\nドラッグ＆ドロップしてください\n\n（複数同時ドロップも可能）",
            bg="#e5e7eb",
            fg="#111111",
            font=("Hiragino Sans", 15, "bold")
        )

    def start_processing(self, paths):
        self.reset_label()   # 前回の「OK」表示を消す
        jobs = []
        for path in paths:
            name = self.ask_disk_name(path, [n for _, n in jobs])
            if name is not None:
                jobs.append((path, name))
        if not jobs:
            return
        self.label.config(text="カタログを作成中です...\nしばらくお待ちください", bg="#d1d5db", fg="#111111")
        self.eject_button.config(state="disabled")   # 読み込み中は取り出せないようにする
        threading.Thread(target=self.process_disks, args=(jobs,), daemon=True).start()

    def process_disks(self, jobs):
        created = []
        errors = []
        for path, disk_name in jobs:
            out_base = catalog_out_base(disk_name)
            self.after(0, lambda d=disk_name: self.status.config(text=f"スキャン中: {d} ..."))
            res = subprocess.run([LINUXDIR2HTML_BIN, path, out_base], capture_output=True, text=True)
            if res.returncode == 0:
                # 以前の 019_abc_Catalog.html が残っていると二重に表示されるので .bak にする
                old = out_base + "_Catalog.html"
                if os.path.dirname(out_base) != CATALOG_DIR and os.path.exists(old):
                    os.replace(old, old + ".bak")
                created.append(os.path.relpath(out_base, CATALOG_DIR) + ".html")
                volume = volume_of(path)
                if volume and volume not in self.loaded_volumes:
                    self.loaded_volumes.append(volume)
            else:
                errors.append(f"{disk_name}: {res.stderr}")
        update_master_index()
        self.after(0, lambda: self.finish_processing(created, errors))

    def eject_disks(self, on_done=None):
        volumes = [v for v in self.loaded_volumes if os.path.exists(v)]
        self.eject_button.config(state="disabled")
        self.status.config(text="取り出し中...")

        def run():
            done, failed = [], []
            for v in volumes:
                res = subprocess.run(["diskutil", "eject", v], capture_output=True, text=True)
                if res.returncode == 0:
                    done.append(os.path.basename(v))
                else:
                    failed.append((v, (res.stderr or res.stdout).strip()))
            self.after(0, lambda: self.finish_eject(done, failed, on_done))
        threading.Thread(target=run, daemon=True).start()

    def finish_eject(self, done, failed, on_done=None):
        self.loaded_volumes = [v for v, _ in failed]   # 失敗したものは再試行できる
        self.eject_button.config(state="normal" if failed else "disabled")
        self.status.config(text=f"取り出しました: {', '.join(done)}" if done else "取り出せるディスクはありません")
        if failed:
            self.status.config(text="取り出せないディスクがあります")
            messagebox.showerror(
                "取り出し",
                "取り出せませんでした。ディスク内のファイルを開いているアプリを閉じてから、もう一度押してください。\n\n"
                + "\n".join(f"{os.path.basename(v)}: {msg}" for v, msg in failed))
        if on_done and not failed:
            on_done()

    def finish_processing(self, created, errors):
        if self.loaded_volumes:
            self.eject_button.config(state="normal")
        self.reset_label()
        if errors:
            self.status.config(text="一部エラーが発生しました")
            messagebox.showerror("エラー", "\n".join(errors))
        else:
            self.status.config(text=f"完了: {', '.join(created)}")
            if not self.continuous_enabled.get():
                messagebox.showinfo(
                    "完了",
                    "カタログを作成し、統合ページを更新しました。\n\n作成ファイル:\n" + "\n".join(created)
                )
                return

            # 連続読み取り中はダイアログを出さず、D&D枠に「OK」を表示する
            def show_ok():
                # 登録名の先頭の3桁番号（019_abc → 019）があれば「OK」の上に表示する
                matches = [re.match(r"(\d{3})_", os.path.basename(f)) for f in created]
                numbers = "・".join(m[1] for m in matches if m)
                if numbers:
                    self.number_label.config(text=numbers)
                    self.number_label.place(relx=0.5, rely=0.4, anchor="s")
                else:
                    self.number_label.place_forget()
                self.ok_box.place(relx=0, rely=0, relwidth=1, relheight=1)
                self.status.config(text=f"完了: {', '.join(created)}")
            if self.loaded_volumes:
                self.eject_disks(on_done=show_ok)   # 取り出せたら「OK」を表示
            else:
                show_ok()

    def open_index(self):
        update_master_index()
        res = subprocess.run(["open", "-a", "Brave Browser", INDEX_FILE])
        if res.returncode != 0:   # Brave がなければ標準ブラウザで開く
            subprocess.run(["open", INDEX_FILE])

if __name__ == "__main__":
    app = CatalogApp()
    app.mainloop()
