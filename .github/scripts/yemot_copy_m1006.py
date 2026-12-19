#!/usr/bin/env python3
"""Scan Yemot IVR extensions for type=playfile and copy M1006 if missing.

Modes:
  - scan (read-only): crawls the Yemot IVR tree, finds all M1006* files and all
    extensions with type=playfile in ext.ini, and reports which playfile
    extensions already have M1006 vs. which are missing it.
  - apply: copies the selected/auto-detected M1006 source file into every
    type=playfile extension that does not already contain any M1006* file,
    then verifies each target directory.
"""
import concurrent.futures
import json
import os
import re
import sys
import threading
import time
import requests

API = "https://www.call2all.co.il/ym/api"
M1006_RE = re.compile(r"^m1006(?:\.[^.]+)?$", re.IGNORECASE)
SKIP_DIRS = {
    "Log",
    "Logs",
    "System",
    "Backup",
    "RecycleBin",
    "Trash",
    "Delete",
    "Temp",
    "TMP",
    "EnterID",
    "Points",
}


def join_yemot_path(dir_path, name):
    if dir_path == "ivr2:":
        return f"ivr2:{name}"
    return f"{dir_path.rstrip('/')}/{name}"


def parse_ini_kv(text):
    kv = {}
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith(";") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        kv[k.strip().lower()] = v.strip()
    return kv


class YemotClient:
    def __init__(self, username, password):
        self.username = username
        self.password = password
        self.fallback_token = f"{username}:{password}"
        self.token = self.fallback_token
        self.token_lock = threading.Lock()
        self.tls = threading.local()
        self.login()

    def sess(self):
        if not hasattr(self.tls, "sess"):
            self.tls.sess = requests.Session()
        return self.tls.sess

    def login(self):
        with self.token_lock:
            try:
                r = requests.get(
                    f"{API}/Login",
                    params={"username": self.username, "password": self.password},
                    timeout=30,
                )
                d = r.json()
                if d.get("responseStatus") == "OK" and d.get("token"):
                    self.token = d["token"]
                    print("Authenticated with Yemot session token via Login.")
                    return self.token
                print(f"Login returned {d.get('responseStatus')}; using direct token.")
            except Exception as e:
                print(f"Login error ({e}); using direct token.")
            self.token = self.fallback_token
            return self.token

    def _maybe_relogin(self, resp_dict):
        msg = str(resp_dict.get("message", "")).lower()
        if "token" in msg or resp_dict.get("responseStatus") == "FORBIDDEN":
            self.login()
            return True
        return False

    def get_dir(self, path):
        for attempt in range(4):
            try:
                r = self.sess().get(
                    f"{API}/GetIVR2Dir",
                    params={"token": self.token, "path": path},
                    timeout=45,
                )
                d = r.json()
                if d.get("responseStatus") == "OK":
                    return d
                if self._maybe_relogin(d):
                    continue
                print(f"  get_dir non-OK on {path} (attempt {attempt + 1}): {d.get('responseStatus')} {d.get('message', '')}")
            except Exception as e:
                print(f"  get_dir retry {attempt + 1} on {path}: {e}")
            time.sleep(2 * (attempt + 1))
        return None

    def get_text_file(self, what):
        for attempt in range(4):
            try:
                r = self.sess().post(
                    f"{API}/GetTextFile",
                    data={"token": self.token, "what": what},
                    timeout=30,
                )
                d = r.json()
                if d.get("responseStatus") == "OK":
                    return True, str(d.get("contents", ""))
                msg = str(d.get("message", "")).lower()
                if d.get("responseStatus") == "ERROR" and any(
                    k in msg for k in ("not exist", "doesn't exist", "not found")
                ):
                    return False, ""
                if self._maybe_relogin(d):
                    continue
                print(f"  get_text_file non-OK on {what} (attempt {attempt + 1}): {d.get('responseStatus')} {d.get('message', '')}")
            except Exception as e:
                print(f"  get_text_file retry {attempt + 1} on {what}: {e}")
            time.sleep(2 * (attempt + 1))
        return False, ""

    def copy_file(self, src_path, target):
        for attempt in range(4):
            try:
                r = self.sess().post(
                    f"{API}/FileAction",
                    data={
                        "token": self.token,
                        "action": "copy",
                        "what0": src_path,
                        "target": target,
                    },
                    timeout=60,
                )
                d = r.json()
                if d.get("responseStatus") == "OK":
                    return True, d
                if self._maybe_relogin(d):
                    continue
                print(f"  copy non-OK {src_path} -> {target} (attempt {attempt + 1}): {d}")
            except Exception as e:
                print(f"  copy retry {attempt + 1} {src_path} -> {target}: {e}")
            time.sleep(2 * (attempt + 1))
        return False, {"responseStatus": "FAILED"}


def crawl_yemot_tree(client, max_workers=6):
    """Breadth-first crawl of the entire Yemot IVR tree."""
    visited = set()
    frontier = ["ivr2:"]
    dir_entries = {}

    while frontier:
        batch = []
        for p in frontier:
            if p not in visited:
                visited.add(p)
                batch.append(p)
        if not batch:
            break

        next_frontier = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(client.get_dir, p): p for p in batch}
            for fut in concurrent.futures.as_completed(futs):
                p = futs[fut]
                data = fut.result()
                if not data:
                    print(f"[WARN] Failed to list directory: {p}")
                    continue
                files = data.get("files") or []
                messages = data.get("messages") or []
                ini_files = data.get("ini") or []
                dirs = data.get("dirs") or []
                ext_ini_raw = data.get("extIni")
                dir_entries[p] = {
                    "files": files,
                    "messages": messages,
                    "ini": ini_files,
                    "dirs": dirs,
                    "extIni": ext_ini_raw,
                }
                for sub in dirs:
                    sname = str(sub.get("name", "")).strip()
                    if not sname or sname in SKIP_DIRS or sname.startswith("."):
                        continue
                    next_frontier.append(join_yemot_path(p, sname))
        frontier = next_frontier

    return dir_entries


def fetch_all_ext_inis(client, dir_entries, max_workers=6):
    """Extract ext.ini key-values from GetIVR2Dir (extIni) or fetch via GetTextFile."""
    ini_map = {}
    need_fetch = []

    for dpath, info in dir_entries.items():
        ext_ini_raw = info.get("extIni")
        if isinstance(ext_ini_raw, dict) and ext_ini_raw:
            kv = {str(k).strip().lower(): str(v).strip() for k, v in ext_ini_raw.items()}
            if "type" in kv:
                ini_map[dpath] = kv
                continue
        elif isinstance(ext_ini_raw, str) and ext_ini_raw.strip():
            kv = parse_ini_kv(ext_ini_raw)
            if "type" in kv:
                ini_map[dpath] = kv
                continue

        # Check if ext.ini is listed in either 'ini' or 'files'
        has_ini_entry = False
        ini_name = "ext.ini"
        for f in (info.get("ini") or []) + (info.get("files") or []):
            fname = str(f.get("name", ""))
            if fname.lower() == "ext.ini":
                has_ini_entry = True
                ini_name = fname
                break
        if has_ini_entry or ext_ini_raw is None:
            need_fetch.append((dpath, join_yemot_path(dpath, ini_name)))

    if need_fetch:
        print(f"Fetching ext.ini via GetTextFile for {len(need_fetch)} directories...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(client.get_text_file, what): dpath for dpath, what in need_fetch}
            for fut in concurrent.futures.as_completed(futs):
                dpath = futs[fut]
                ok, contents = fut.result()
                if ok:
                    ini_map[dpath] = parse_ini_kv(contents)
    return ini_map


def find_m1006_files(files, messages=None):
    matches = []
    seen = set()
    for f in (files or []):
        name = str(f.get("name", ""))
        if M1006_RE.fullmatch(name) and name.lower() not in seen:
            if f.get("exists") is False:
                continue
            seen.add(name.lower())
            matches.append(
                {
                    "name": name,
                    "size": f.get("size"),
                    "mtime": f.get("mtime"),
                }
            )
    for f in (messages or []):
        name = str(f.get("name", ""))
        if M1006_RE.fullmatch(name) and name.lower() not in seen:
            # Yemot GetIVR2Dir 'messages' lists placeholder templates with size=None / exists=False
            if f.get("exists") is False or (f.get("size") is None and f.get("mtime") is None):
                continue
            seen.add(name.lower())
            matches.append(
                {
                    "name": name,
                    "size": f.get("size"),
                    "mtime": f.get("mtime"),
                }
            )
    return matches


def verify_m1006_in_dir(client, dst_dir, expected_name=None):
    data = client.get_dir(dst_dir)
    if not data:
        return False, []
    found = find_m1006_files(data.get("files") or [], data.get("messages") or [])
    if expected_name:
        ok = any(f["name"].lower() == expected_name.lower() for f in found)
    else:
        ok = bool(found)
    return ok, found


def main():
    username = os.environ["YEMOT_NAME"].strip()
    password = os.environ["YEMOT_PASS"].strip()
    mode = os.environ.get("MODE", "scan").strip().lower()
    source_override = os.environ.get("SOURCE_PATH", "").strip()

    if mode not in ("scan", "apply"):
        sys.exit(f"Invalid MODE={mode!r}; expected 'scan' or 'apply'")

    client = YemotClient(username, password)
    print(f"=== Yemot M1006 Copy Tool | mode={mode} | source_override={source_override or '<auto>'} ===")

    t0 = time.time()
    dir_entries = crawl_yemot_tree(client)
    ini_map = fetch_all_ext_inis(client, dir_entries)
    print(f"Scanned {len(dir_entries)} directories ({len(ini_map)} with ext.ini) in {time.time() - t0:.1f}s.")

    all_m1006 = []
    playfile_with_m1006 = []
    playfile_missing_m1006 = []
    type_counts = {}

    for dpath in sorted(dir_entries.keys()):
        info = dir_entries[dpath]
        m_files = find_m1006_files(info.get("files"), info.get("messages"))
        for mf in m_files:
            all_m1006.append(
                {
                    "dir": dpath,
                    "path": join_yemot_path(dpath, mf["name"]),
                    "name": mf["name"],
                    "size": mf["size"],
                    "mtime": mf["mtime"],
                }
            )

        ext_type = ini_map.get(dpath, {}).get("type", "").strip().lower()
        if ext_type:
            type_counts[ext_type] = type_counts.get(ext_type, 0) + 1
        if ext_type == "playfile":
            if m_files:
                playfile_with_m1006.append((dpath, m_files))
            else:
                playfile_missing_m1006.append(dpath)

    print(f"\nExtension types found: {json.dumps(type_counts, ensure_ascii=False, sort_keys=True)}")
    print(f"\n--- Existing M1006 files found anywhere ({len(all_m1006)}) ---")
    for item in all_m1006:
        print(f"  {item['path']}  (size={item['size']}, mtime={item['mtime']})")

    print(f"\n--- Playfile extensions summary ---")
    print(f"  Total type=playfile: {len(playfile_with_m1006) + len(playfile_missing_m1006)}")
    print(f"  Already have M1006 : {len(playfile_with_m1006)}")
    for dpath, m_files in playfile_with_m1006:
        names = ", ".join(f"{m['name']} (size={m['size']})" for m in m_files)
        print(f"    [HAS ] {dpath} -> {names}")
    print(f"  Missing M1006      : {len(playfile_missing_m1006)}")
    for dpath in playfile_missing_m1006:
        print(f"    [MISS] {dpath}")

    if mode == "scan":
        print("\n=== SCAN COMPLETE (read-only) ===")
        return

    # Resolve source M1006 file
    if source_override:
        src_path = source_override if source_override.startswith("ivr2:") else f"ivr2:{source_override.lstrip('/')}"
        matches = [m for m in all_m1006 if m["path"].lower() == src_path.lower()]
        if not matches:
            sys.exit(f"ERROR: source_path {src_path!r} not found among discovered M1006 files.")
        src_item = matches[0]
    else:
        if not all_m1006:
            sys.exit("ERROR: No existing M1006 file found anywhere in the Yemot system.")
        distinct_sigs = {(m["name"].lower(), m["size"]) for m in all_m1006}
        if len(distinct_sigs) > 1:
            print("\nERROR: Multiple distinct M1006 files found (different name or size). Specify source_path explicitly:")
            for item in all_m1006:
                print(f"  - {item['path']} (size={item['size']}, mtime={item['mtime']})")
            sys.exit(2)
        src_item = all_m1006[0]

    src_path = src_item["path"]
    src_name = src_item["name"]
    print(f"\n=== APPLY MODE | source={src_path} (size={src_item['size']}) | targets={len(playfile_missing_m1006)} ===")

    if not playfile_missing_m1006:
        print("All type=playfile extensions already have M1006. Nothing to copy.")
        return

    # Determine whether FileAction copy expects target=dst_dir or target=dst_dir/filename using the first target.
    target_style = None  # "dir" or "file"
    copied_ok = []
    failed = []

    for idx, dst_dir in enumerate(playfile_missing_m1006, 1):
        # Double-check target does not already have M1006
        already, existing = verify_m1006_in_dir(client, dst_dir)
        if already:
            print(f"[{idx}/{len(playfile_missing_m1006)}] [SKIP] {dst_dir} already has {existing}")
            continue

        if target_style is None:
            # Try directory target first (standard Yemot FileAction copy behavior)
            ok, resp = client.copy_file(src_path, dst_dir)
            verified, found = verify_m1006_in_dir(client, dst_dir, expected_name=src_name)
            if ok and verified:
                target_style = "dir"
                print(f"[{idx}/{len(playfile_missing_m1006)}] [OK  ] {dst_dir} (style=dir) -> {found}")
                copied_ok.append(dst_dir)
                continue

            # Fallback: try full file path target
            full_target = join_yemot_path(dst_dir, src_name)
            print(f"  dir-target copy did not verify ({resp}); trying file-target {full_target} ...")
            ok2, resp2 = client.copy_file(src_path, full_target)
            verified2, found2 = verify_m1006_in_dir(client, dst_dir, expected_name=src_name)
            if ok2 and verified2:
                target_style = "file"
                print(f"[{idx}/{len(playfile_missing_m1006)}] [OK  ] {dst_dir} (style=file) -> {found2}")
                copied_ok.append(dst_dir)
                continue

            print(f"[{idx}/{len(playfile_missing_m1006)}] [FAIL] {dst_dir}: dir_resp={resp} file_resp={resp2}")
            failed.append(dst_dir)
            sys.exit("Aborting on first copy failure to avoid partial/unexpected state.")
        else:
            target = dst_dir if target_style == "dir" else join_yemot_path(dst_dir, src_name)
            ok, resp = client.copy_file(src_path, target)
            verified, found = verify_m1006_in_dir(client, dst_dir, expected_name=src_name)
            if ok and verified:
                print(f"[{idx}/{len(playfile_missing_m1006)}] [OK  ] {dst_dir} -> {found}")
                copied_ok.append(dst_dir)
            else:
                print(f"[{idx}/{len(playfile_missing_m1006)}] [FAIL] {dst_dir}: ok={ok} verified={verified} resp={resp}")
                failed.append(dst_dir)

    print("\n=== APPLY SUMMARY ===")
    print(f"  Source             : {src_path}")
    print(f"  Already had M1006  : {len(playfile_with_m1006)}")
    print(f"  Copied & verified  : {len(copied_ok)}")
    print(f"  Failed             : {len(failed)}")
    if failed:
        print(f"  Failed extensions  : {failed}")
        sys.exit(1)


if __name__ == "__main__":
    main()
