#!/usr/bin/env python3
"""Safe audit and WAV-only reset script for IYR0S/KAV-BOT Yemot extensions.

STRICT SAFETY RULE:
- ONLY deletes files matching ^\\d+\\.wav$ (pure digits followed by .wav, case-insensitive).
- NEVER deletes *.ini, M* system files (e.g. M1000.wav), LogRouting.ymgr, or any other file.
"""
import ast
import concurrent.futures
import json
import os
import re
import threading
import time
import requests

API = "https://www.call2all.co.il/ym/api"
PURE_NUMERIC_WAV_RE = re.compile(r"^\d+\.wav$", re.IGNORECASE)
SKIP_DIRS = {
    "Log", "Logs", "System", "Backup", "RecycleBin",
    "Trash", "Delete", "Temp", "TMP", "EnterID", "Points",
}


def load_channels_from_sync():
    with open("sync.py", "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename="sync.py")
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "CHANNELS":
                    return ast.literal_eval(node.value)
    return {}


def classify_files(files):
    numeric_wavs, ini_files, m_files, other_files = [], [], [], []
    for f in (files or []):
        name = f.get("name", "")
        if not name:
            continue
        if PURE_NUMERIC_WAV_RE.fullmatch(name):
            numeric_wavs.append(name)
        elif name.lower().endswith(".ini"):
            ini_files.append(name)
        elif name.lower().startswith("m"):
            m_files.append(name)
        else:
            other_files.append(name)
    return numeric_wavs, ini_files, m_files, other_files


class YemotClient:
    def __init__(self, username, password, use_login=True):
        self.username = username
        self.password = password
        self.use_login = use_login
        self.fallback_token = f"{username}:{password}"
        self.token = self.fallback_token
        self.token_lock = threading.Lock()
        self.tls = threading.local()
        if self.use_login:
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
                msg = str(d.get("message", ""))
                if self.use_login and ("token" in msg.lower() or d.get("responseStatus") == "FORBIDDEN"):
                    self.login()
                print(f"  get_dir non-OK on {path} (attempt {attempt + 1}): {d.get('responseStatus')} {msg}")
            except Exception as e:
                print(f"  get_dir retry {attempt + 1} on {path}: {e}")
            time.sleep(2 * (attempt + 1))
        return None

    def delete_numeric_wavs(self, full_paths):
        # Belt-and-suspenders safety guard: NEVER allow deleting anything except pure digits + .wav
        for fp in full_paths:
            fname = fp.rsplit("/", 1)[-1]
            if not PURE_NUMERIC_WAV_RE.fullmatch(fname):
                raise RuntimeError(f"SAFETY BLOCK: Refused to delete non-numeric-wav file: {fp}")
            if fname.lower().startswith("m") or fname.lower().endswith(".ini"):
                raise RuntimeError(f"SAFETY BLOCK: Refused to delete protected system file: {fp}")

        payload = {"token": self.token, "action": "delete"}
        for i, p in enumerate(full_paths):
            payload[f"what{i}"] = p

        for attempt in range(3):
            t_req = time.time()
            try:
                r = self.sess().post(f"{API}/FileAction", data=payload, timeout=120)
                dt = time.time() - t_req
                d = r.json()
                if d.get("responseStatus") == "OK":
                    return True, d, dt
                msg = str(d.get("message", ""))
                if "token" in msg.lower() or d.get("responseStatus") == "FORBIDDEN":
                    self.login()
                    payload["token"] = self.token
                    continue
                if isinstance(d.get("reports"), list):
                    print(f"  delete partial (n={len(full_paths)}, {dt:.1f}s): status={d.get('responseStatus')}")
                    return False, d, dt
                # If Yemot returned Invalid WS request near 60s, wait briefly for backend lock to clear
                print(f"  delete non-OK (n={len(full_paths)}, {dt:.1f}s, attempt {attempt + 1}): {d}")
                if dt >= 55 or d.get("exceptionClass") == "IllegalStateException":
                    time.sleep(8)
                    return False, d, dt
            except Exception as e:
                dt = time.time() - t_req
                print(f"  delete retry {attempt + 1} (n={len(full_paths)}, {dt:.1f}s): {e}")
            time.sleep(3 * (attempt + 1))
        return False, {"responseStatus": "FAILED"}, 0.0


def select_wave_extensions(ext_list, wave_index, wave_total):
    """Deterministically partition sorted extensions across waves (exact disjoint union)."""
    if wave_total <= 1:
        return ext_list
    ordered = sorted(ext_list)
    chosen = ordered[wave_index::wave_total]
    print(f"Wave {wave_index + 1}/{wave_total}: selected {len(chosen)}/{len(ordered)} extensions.")
    return chosen


def main():
    mode = os.environ.get("MODE", "audit").strip()
    explicit_paths = [p.strip().strip("/") for p in os.environ.get("PATHS", "").split(",") if p.strip()]
    workers = max(1, min(10, int(os.environ.get("WORKERS", "1"))))
    batch_size = max(1, min(100, int(os.environ.get("BATCH_SIZE", "35"))))
    reset_state_flag = os.environ.get("RESET_STATE", "true").lower() == "true"
    wave_index = int(os.environ.get("WAVE_INDEX", "0"))
    wave_total = max(1, int(os.environ.get("WAVE_TOTAL", "1")))

    channels_map = load_channels_from_sync()
    ext_to_channel = {ext.strip("/"): ch for ch, ext in channels_map.items()}
    print(f"Loaded {len(channels_map)} Telegram bot channels from sync.py.")

    client = YemotClient(
        os.environ["YEMOT_NAME"].strip(),
        os.environ["YEMOT_PASS"].strip(),
        use_login=(mode != "audit"),
    )

    if explicit_paths:
        target_exts = explicit_paths
    else:
        target_exts = select_wave_extensions(list(ext_to_channel.keys()), wave_index, wave_total)

    if mode == "audit":
        total_wav, total_ini, total_m = 0, 0, 0
        other_by_ext = {}
        rows = []

        def audit_one(ext):
            path = f"ivr2:{ext}" if not ext.startswith("ivr2:") else ext
            data = client.get_dir(path)
            if not data:
                return ext, None
            return ext, classify_files(data.get("files"))

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            for ext, res in ex.map(audit_one, target_exts):
                ch = ext_to_channel.get(ext, "?")
                if res is None:
                    print(f"  [ERROR] {ext} ({ch})")
                    continue
                nw, ini, mf, oth = res
                total_wav += len(nw)
                total_ini += len(ini)
                total_m += len(mf)
                rows.append((len(nw), ext, ch, len(ini), len(mf), oth))
                if oth:
                    other_by_ext[ext] = (ch, oth)

        rows.sort(reverse=True)
        print(f"\n=== AUDIT SUMMARY: {len(rows)}/{len(target_exts)} dirs | numeric_wav={total_wav} | ini={total_ini} | M*={total_m} | other_dirs={len(other_by_ext)} ===")
        for cnt, ext, ch, c_ini, c_m, oth in rows:
            extra = f" | OTHER={oth}" if oth else ""
            print(f"  {ext:12s} ({ch:26s}): wav={cnt:4d}, ini={c_ini}, M*={c_m}{extra}")
        return

    print(f"Starting SAFE RESET on {len(target_exts)} extensions (wave={wave_index + 1}/{wave_total}, workers={workers}, batch_size={batch_size})...")
    print("RULE: Deleting ONLY pure numeric ^\\d+\\.wav$ files. All *.ini, M*, and any other files are strictly untouched.")

    t0 = time.time()
    results = []

    for idx, ext in enumerate(target_exts, 1):
        ch = ext_to_channel.get(ext, "?")
        path = f"ivr2:{ext}" if not ext.startswith("ivr2:") else ext
        data = client.get_dir(path)
        if not data:
            results.append({"ext": ext, "ch": ch, "ok": False, "err": "get_dir failed"})
            print(f"  [{idx:2d}/{len(target_exts)}] [ERR ] {ext:12s} ({ch}): get_dir failed")
            continue

        nw, ini, mf, oth = classify_files(data.get("files"))
        before_protected = sorted(ini + mf + oth)
        if not nw:
            print(f"  [{idx:2d}/{len(target_exts)}] [SKIP] {ext:12s} ({ch:24s}): already 0 numeric wavs | M*={len(mf)}, other={oth}")
            results.append({
                "ext": ext, "ch": ch, "ok": True,
                "initial_wav": 0, "deleted": 0, "remaining_wav": 0,
                "ini": len(ini), "m": len(mf), "other": oth,
                "protected_intact": True,
            })
            continue

        t_ext = time.time()
        full_targets = [f"{path}/{name}" for name in sorted(nw)]
        for i in range(0, len(full_targets), batch_size):
            batch = full_targets[i:i + batch_size]
            client.delete_numeric_wavs(batch)

        # Verify directory after deletion and do up to 3 cleanup passes for any stragglers
        after = client.get_dir(path)
        if not after:
            results.append({"ext": ext, "ch": ch, "ok": False, "err": "verify get_dir failed", "initial_wav": len(nw)})
            print(f"  [{idx:2d}/{len(target_exts)}] [ERR ] {ext:12s} ({ch}): verify get_dir failed")
            continue

        after_nw, after_ini, after_mf, after_oth = classify_files(after.get("files"))
        for retry_pass in range(3):
            if not after_nw:
                break
            sub_bs = min(20, batch_size)
            print(f"    Retry pass {retry_pass + 1} on {ext}: {len(after_nw)} remaining...")
            rem_targets = [f"{path}/{name}" for name in sorted(after_nw)]
            for j in range(0, len(rem_targets), sub_bs):
                client.delete_numeric_wavs(rem_targets[j:j + sub_bs])
            after = client.get_dir(path)
            after_nw, after_ini, after_mf, after_oth = classify_files((after or {}).get("files"))

        after_protected = sorted(after_ini + after_mf + after_oth)
        protected_intact = set(before_protected).issubset(set(after_protected))
        ok_final = (len(after_nw) == 0 and protected_intact)
        ext_sec = time.time() - t_ext
        print(
            f"  [{idx:2d}/{len(target_exts)}] [{'OK  ' if ok_final else 'WARN'}] {ext:12s} ({ch:24s}): "
            f"before={len(nw):4d} -> remaining={len(after_nw):3d} ({ext_sec:.1f}s) | "
            f"M*={len(after_mf)}, other={after_oth} | intact={protected_intact}"
        )
        results.append({
            "ext": ext, "ch": ch, "ok": ok_final,
            "initial_wav": len(nw), "deleted": len(nw) - len(after_nw),
            "remaining_wav": len(after_nw),
            "ini": len(after_ini), "m": len(after_mf), "other": after_oth,
            "protected_intact": protected_intact,
        })

    elapsed = time.time() - t0
    ok_exts = [r for r in results if r.get("ok")]
    bad_exts = [r for r in results if not r.get("ok")]
    total_deleted = sum(r.get("deleted", 0) for r in results)
    total_remaining = sum(r.get("remaining_wav", 0) for r in results)
    all_others = {r["ext"]: (r["ch"], r["other"]) for r in results if r.get("other")}

    print(f"\n=== WAVE {wave_index + 1}/{wave_total} COMPLETE in {elapsed:.1f}s ===")
    print(f"Verified clean extensions: {len(ok_exts)}/{len(results)} | Incomplete/warn: {len(bad_exts)}")
    print(f"Total numeric *.wav deleted: {total_deleted} | Remaining numeric *.wav: {total_remaining}")
    if bad_exts:
        print("INCOMPLETE EXTENSIONS:", [r["ext"] for r in bad_exts])
    if all_others:
        print("UNTOUCHED OTHER FILES (not numeric .wav, not .ini, not M*):")
        for ext, (ch, oth) in sorted(all_others.items()):
            print(f"  {ext} ({ch}): {oth}")

    if reset_state_flag and os.path.exists("channels_state.json"):
        with open("channels_state.json", "r", encoding="utf-8") as f:
            state = json.load(f)
        clean_channels = {r["ch"] for r in ok_exts if r["ch"] != "?"}
        reset_count = 0
        for ch_name in clean_channels:
            if ch_name in state:
                state[ch_name]["next_file_num"] = 0
                state[ch_name]["last_post_id"] = 0
                state[ch_name]["seen_post_ids"] = []
                state[ch_name]["recent_fingerprints"] = []
                state[ch_name]["tts_failures"] = {}
                reset_count += 1
        with open("channels_state.json", "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        print(f"Reset channels_state.json for {reset_count} verified clean channels (preserved learned_endings).")


if __name__ == "__main__":
    main()
