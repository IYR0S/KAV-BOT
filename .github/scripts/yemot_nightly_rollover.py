#!/usr/bin/env python3
"""Nightly Yemot rollover maintenance script for IYR0S/KAV-BOT.

Runs daily at 05:00 Israel time (Asia/Jerusalem) via sync.yml / GitHub Actions schedule or on-demand.
For every Telegram bot extension in sync.py with > THRESHOLD recordings (default 200):
  1. Keeps the newest KEEP_RECENT (default 200) numeric *.wav recordings.
  2. Deletes ONLY older pure-numeric *.wav files in safe batches (default 30).
  3. Renumbers the kept newest files chronologically starting from 000.wav .. {N-1:03d}.wav.
  4. Sets next_file_num in channels_state.json to verified (new_max + 1), WITHOUT touching
     last_post_id, seen_post_ids, recent_fingerprints, or learned_endings.

STRICT SAFETY RULES:
  - ONLY pure numeric ^\\d+\\.wav$ files may ever be deleted or moved.
  - NEVER touches *.ini, M* (e.g. M1000.wav), LogRouting.ymgr, or any other system file.
  - NEVER deletes a kept recent file if FileAction(move) fails.
  - NEVER moves a file onto an occupied slot if an earlier move failed.
"""
import ast
import concurrent.futures
from datetime import datetime, timezone
import json
import os
import re
import threading
import time
from zoneinfo import ZoneInfo
import requests

API = "https://www.call2all.co.il/ym/api"
ISRAEL_TZ = ZoneInfo("Asia/Jerusalem")
PURE_NUMERIC_WAV_RE = re.compile(r"^(\d+)\.wav$", re.IGNORECASE)
NIGHTLY_STATE_FILE = "last_nightly_run.txt"


def read_last_nightly_date(state_file=NIGHTLY_STATE_FILE):
    if not os.path.exists(state_file):
        return ""
    try:
        with open(state_file, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def write_last_nightly_date(date_str, state_file=NIGHTLY_STATE_FILE):
    with open(state_file, "w", encoding="utf-8") as f:
        f.write(f"{date_str}\n")


def should_run_at_israel_hour(event_name, now_utc=None, target_hour=5, max_hour=9, state_file=NIGHTLY_STATE_FILE):
    """Ensure scheduled/auto runs execute once per Israel calendar day in the 05:00-09:59 IL window,
    running right at 05:00 via sync.yml and remaining resilient even if GitHub cron is delayed."""
    current_utc = now_utc or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)
    now_il = current_utc.astimezone(ISRAEL_TZ)
    if event_name in ("schedule", "auto"):
        today_str = now_il.strftime("%Y-%m-%d")
        if not (target_hour <= now_il.hour <= max_hour):
            return False, now_il
        if read_last_nightly_date(state_file) == today_str:
            return False, now_il
    return True, now_il


def extension_actions_needed(nw, threshold, keep_recent, renumber_threshold=700):
    """Return (needs_delete, needs_renumber) for a directory's sorted numeric wavs.

    - needs_delete: True when count exceeds the cap (e.g. >200 for threshold=200, keep_recent=200).
    - needs_renumber: True when highest file number reaches renumber_threshold (default 700),
      so filenames stay safely below Yemot's 999 limit without spending 8-10 min/channel
      moving 200 files every single morning.
    """
    if not nw:
        return False, False
    cnt = len(nw)
    max_n = nw[-1][0]
    if threshold <= keep_recent:
        needs_delete = cnt > threshold
    else:
        needs_delete = cnt >= threshold
    needs_renumber = max_n >= renumber_threshold
    return needs_delete, needs_renumber


def extension_qualifies(nw, threshold, keep_recent, renumber_threshold=700):
    needs_delete, needs_renumber = extension_actions_needed(
        nw, threshold, keep_recent, renumber_threshold=renumber_threshold
    )
    return needs_delete or needs_renumber


def load_extension_targets(sync_path="sync.py"):
    """Load (ext_to_channel, ext_to_state_key) matching sync.py CHANNEL_ENTRIES/CHANNELS."""
    with open(sync_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=sync_path)

    entries = None
    channels_dict = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    if target.id == "CHANNEL_ENTRIES":
                        entries = ast.literal_eval(node.value)
                    elif target.id == "CHANNELS":
                        channels_dict = ast.literal_eval(node.value)

    if entries is None and channels_dict is not None:
        entries = list(channels_dict.items())
    elif entries is None:
        raise RuntimeError(f"Could not find CHANNEL_ENTRIES or CHANNELS in {sync_path}")

    ext_to_channel = {}
    ext_to_state_key = {}
    seen_channel_names = set()
    for ch_name, raw_ext in entries:
        ext = str(raw_ext).strip("/")
        if ch_name in seen_channel_names:
            state_key = f"{ch_name}__{ext.replace('/', '_')}"
        else:
            state_key = ch_name
            seen_channel_names.add(ch_name)
        ext_to_channel[ext] = ch_name
        ext_to_state_key[ext] = state_key
    return ext_to_channel, ext_to_state_key


def load_channels_from_sync(sync_path="sync.py"):
    _, ext_to_state_key = load_extension_targets(sync_path)
    return {state_key: ext for ext, state_key in ext_to_state_key.items()}


def classify_files(files):
    numeric_wavs, ini_files, m_files, other_files = [], [], [], []
    for f in (files or []):
        name = f.get("name", "")
        if not name:
            continue
        m = PURE_NUMERIC_WAV_RE.fullmatch(name)
        if m:
            numeric_wavs.append((int(m.group(1)), name))
        elif name.lower().endswith(".ini"):
            ini_files.append(name)
        elif name.lower().startswith("m"):
            m_files.append(name)
        else:
            other_files.append(name)
    numeric_wavs.sort(key=lambda x: (x[0], x[1]))
    return numeric_wavs, ini_files, m_files, other_files


def _assert_safe_numeric_wav_path(fp):
    fname = fp.rsplit("/", 1)[-1]
    if not PURE_NUMERIC_WAV_RE.fullmatch(fname):
        raise RuntimeError(f"SAFETY BLOCK: Refused non-numeric-wav path: {fp}")
    if fname.lower().startswith("m") or fname.lower().endswith(".ini"):
        raise RuntimeError(f"SAFETY BLOCK: Refused protected system path: {fp}")


class YemotClient:
    def __init__(self, username, password, use_login=True, api_key=""):
        self.username = username
        self.password = password
        self.api_key = api_key.strip()
        self.use_login = use_login and not self.api_key
        self.fallback_token = f"{username}:{password}"
        self.token = self.api_key or self.fallback_token
        self.token_lock = threading.Lock()
        self.tls = threading.local()
        self.last_write = 0.0
        self.write_attempts = 0
        self.write_failed = False
        if self.use_login:
            self.login()

    def auth(self, payload):
        params = dict(payload)
        if self.api_key:
            return params, {"Authorization": self.api_key}
        params["token"] = self.token
        return params, {}

    def sess(self):
        if not hasattr(self.tls, "sess"):
            self.tls.sess = requests.Session()
        return self.tls.sess

    def login(self):
        if self.api_key:
            return self.api_key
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
                print(f"Login error ({type(e).__name__}); using direct token.")
            self.token = self.fallback_token
            return self.token

    def get_dir(self, path):
        for attempt in range(1):
            try:
                params, headers = self.auth({"path": path})
                r = self.sess().get(
                    f"{API}/GetIVR2Dir",
                    params=params, headers=headers,
                    timeout=45,
                )
                d = r.json()
                if d.get("responseStatus") == "OK":
                    return d
                msg = str(d.get("message", ""))
                if self.use_login and ("token" in msg.lower() or d.get("responseStatus") == "FORBIDDEN"):
                    self.login()
                status, code = d.get("responseStatus"), d.get("messageCode")
                safe_status = status if status in ("OK", "ERROR", "FORBIDDEN", "EXCEPTION") else "unknown"
                print(f"  get_dir non-OK on {path} (attempt {attempt + 1}): status={safe_status} code={code if isinstance(code, int) else 'unknown'}")
            except Exception as e:
                print(f"  get_dir error on {path}: {type(e).__name__}")
            time.sleep(2 * (attempt + 1))
        return None

    def pace_write(self):
        delay = 2.0 - (time.monotonic() - self.last_write)
        if delay > 0:
            time.sleep(delay)
        self.last_write = time.monotonic()
        self.write_attempts += 1

    def can_write(self):
        if self.write_attempts >= 60:
            print("Maintenance write budget reached; deferring remaining work.", flush=True)
            self.write_failed = True
        return not self.write_failed

    def delete_numeric_wavs(self, full_paths):
        if not self.can_write():
            return False, {"responseStatus": "DEFERRED"}, 0.0
        for fp in full_paths:
            _assert_safe_numeric_wav_path(fp)

        payload, headers = self.auth({"action": "delete"})
        for i, p in enumerate(full_paths):
            payload[f"what{i}"] = p

        # A timeout can mean the write actually happened. Do not repeat it
        # blindly or hold the account lock for minutes.
        for attempt in range(1):
            self.pace_write()
            t_req = time.time()
            try:
                r = self.sess().post(f"{API}/FileAction", data=payload, headers=headers, timeout=(5, 60))
                dt = time.time() - t_req
                d = r.json()
                if d.get("responseStatus") == "OK":
                    return True, d, dt
                msg = str(d.get("message", ""))
                if self.use_login and ("token" in msg.lower() or d.get("responseStatus") == "FORBIDDEN"):
                    self.login()
                    payload["token"] = self.token
                    continue
                if isinstance(d.get("reports"), list):
                    print(f"  delete partial (n={len(full_paths)}, {dt:.1f}s): status={d.get('responseStatus')}")
                    self.write_failed = True
                    return False, d, dt
                print(f"  delete non-OK (n={len(full_paths)}, {dt:.1f}s, attempt {attempt + 1}): {d.get('responseStatus')}")
                if dt >= 55 or d.get("exceptionClass") == "IllegalStateException":
                    self.write_failed = True
                    return False, d, dt
            except Exception as e:
                dt = time.time() - t_req
                print(f"  delete error (n={len(full_paths)}, {dt:.1f}s): {type(e).__name__}")
        self.write_failed = True
        return False, {"responseStatus": "FAILED"}, 0.0

    def move_numeric_wav(self, src_path, dst_path):
        if not self.can_write():
            return False, {"responseStatus": "DEFERRED"}
        _assert_safe_numeric_wav_path(src_path)
        _assert_safe_numeric_wav_path(dst_path)

        payload, headers = self.auth({
            "action": "move",
            "what0": src_path,
            "target": dst_path,
        })
        for attempt in range(1):
            self.pace_write()
            try:
                r = self.sess().post(f"{API}/FileAction", data=payload, headers=headers, timeout=(5, 60))
                d = r.json()
                if d.get("responseStatus") == "OK":
                    return True, d
                msg = str(d.get("message", ""))
                if self.use_login and ("token" in msg.lower() or d.get("responseStatus") == "FORBIDDEN"):
                    self.login()
                    payload["token"] = self.token
                    continue
                print(f"  move non-OK {src_path} -> {dst_path}: {d.get('responseStatus')}")
            except Exception as e:
                print(f"  move error {src_path} -> {dst_path}: {type(e).__name__}")
        self.write_failed = True
        return False, {"responseStatus": "FAILED"}


def rollover_single_extension(
    client, ext, ch_name, threshold, keep_recent, batch_size, state_key=None, renumber_threshold=700
):
    effective_key = state_key or ch_name
    path = f"ivr2:{ext}" if not ext.startswith("ivr2:") else ext
    data = client.get_dir(path)
    if not data:
        return {"ext": ext, "ch": ch_name, "state_key": effective_key, "ok": False, "err": "get_dir failed", "next_file_num": None}

    nw, ini, mf, oth = classify_files(data.get("files"))
    before_protected = sorted(ini + mf + oth)
    needs_delete, needs_renumber = extension_actions_needed(
        nw, threshold, keep_recent, renumber_threshold=renumber_threshold
    )
    if not (needs_delete or needs_renumber):
        return {
            "ext": ext, "ch": ch_name, "state_key": effective_key, "ok": True, "skipped": True,
            "count": len(nw), "max_num": nw[-1][0] if nw else -1,
            "next_file_num": (nw[-1][0] + 1) if nw else 0,
        }

    t_ext = time.time()
    to_keep = nw[-keep_recent:]
    keep_names = {name for _, name in to_keep}
    to_delete = [f"{path}/{name}" for _, name in nw if name not in keep_names]

    # Step 1: Delete older files outside keep_names in safe batches
    for i in range(0, len(to_delete), batch_size):
        ok, _, _ = client.delete_numeric_wavs(to_delete[i:i + batch_size])
        if not ok:
            return {"ext": ext, "ch": ch_name, "state_key": effective_key, "ok": False, "err": "delete deferred", "next_file_num": None}

    # Step 2: Re-fetch directory and run up to 3 cleanup passes for any un-deleted old files
    if to_delete:
        after_del = client.get_dir(path)
        if not after_del:
            return {"ext": ext, "ch": ch_name, "state_key": effective_key, "ok": False, "err": "post-delete get_dir failed", "next_file_num": None}
        cur_nw, cur_ini, cur_mf, cur_oth = classify_files(after_del.get("files"))
        for retry_pass in range(3):
            stragglers_old = [f"{path}/{name}" for _, name in cur_nw if name not in keep_names]
            if not stragglers_old:
                break
            print(f"    Old-file cleanup pass {retry_pass + 1} on {ext}: {len(stragglers_old)} remaining...")
            sub_bs = min(15, batch_size)
            for j in range(0, len(stragglers_old), sub_bs):
                ok, _, _ = client.delete_numeric_wavs(stragglers_old[j:j + sub_bs])
                if not ok:
                    return {"ext": ext, "ch": ch_name, "state_key": effective_key, "ok": False, "err": "cleanup deferred", "next_file_num": None}
            after_del = client.get_dir(path)
            if not after_del:
                return {"ext": ext, "ch": ch_name, "state_key": effective_key, "ok": False, "err": "cleanup get_dir failed", "next_file_num": None}
            cur_nw, cur_ini, cur_mf, cur_oth = classify_files(after_del.get("files"))
    else:
        after_del = data
        cur_nw, cur_ini, cur_mf, cur_oth = nw, ini, mf, oth

    # Safety collision & chronological-order check before optional renumbering:
    kept_remaining = [(num, name) for num, name in cur_nw if name in keep_names]
    non_kept_nums = sorted(num for num, name in cur_nw if name not in keep_names)
    blocked_slots = sorted(set(range(len(kept_remaining))) & set(non_kept_nums))

    move_failed = False
    did_renumber = False
    if non_kept_nums:
        print(
            f"  [WARN] {ext} ({ch_name}): {len(non_kept_nums)} old files failed to delete "
            f"(blocked_slots={blocked_slots[:10]}, sample={non_kept_nums[:10]}); "
            "skipping rename to avoid overwriting or inverting chronological order."
        )
        move_failed = True
    elif needs_renumber:
        # Step 3: Only renumber kept files chronologically ascending 000.wav .. {k-1:03d}.wav
        # when max_num >= renumber_threshold, keeping filenames safely below Yemot's 999 cap.
        did_renumber = True
        occupied_slots = {num for num, _ in kept_remaining}
        for new_slot, (old_num, old_name) in enumerate(kept_remaining):
            src = f"{path}/{old_name}"
            dst_name = f"{new_slot:03d}.wav"
            dst = f"{path}/{dst_name}"
            if old_name == dst_name:
                continue
            if new_slot in occupied_slots:
                print(
                    f"  [WARN] {ext} ({ch_name}): target slot {dst_name} still occupied; "
                    f"refusing overwrite for {old_name}."
                )
                move_failed = True
                continue
            ok_mv, _ = client.move_numeric_wav(src, dst)
            if ok_mv:
                occupied_slots.discard(old_num)
                occupied_slots.add(new_slot)
            else:
                # NEVER delete src when move fails or retry more writes under overload.
                move_failed = True
                break

    # Step 4: Final directory verification
    if did_renumber:
        after_mv = client.get_dir(path)
        if not after_mv:
            return {"ext": ext, "ch": ch_name, "state_key": effective_key, "ok": False, "err": "post-move get_dir failed", "next_file_num": None}
        after_nw, after_ini, after_mf, after_oth = classify_files(after_mv.get("files"))
    else:
        after_nw, after_ini, after_mf, after_oth = cur_nw, cur_ini, cur_mf, cur_oth

    after_protected = sorted(after_ini + after_mf + after_oth)
    protected_intact = set(before_protected).issubset(set(after_protected))
    new_max = after_nw[-1][0] if after_nw else -1
    new_next_num = new_max + 1

    ok_final = protected_intact and (not non_kept_nums) and (not move_failed) and (len(after_nw) == len(to_keep))
    ext_sec = time.time() - t_ext
    action_tag = "DEL+RENUM" if (to_delete and did_renumber) else ("RENUM" if did_renumber else "DEL-ONLY")
    print(
        f"  [{'OK  ' if ok_final else 'WARN'}] {ext:12s} ({ch_name:24s}) [{action_tag:9s}]: "
        f"before={len(nw):4d} (max={nw[-1][0]:3d}) -> deleted={len(to_delete) - len(non_kept_nums):4d}, "
        f"kept={len(after_nw):3d}, new_max={new_max:3d}, next={new_next_num:3d} ({ext_sec:.1f}s) | intact={protected_intact}"
    )
    return {
        "ext": ext,
        "ch": ch_name,
        "state_key": effective_key,
        "ok": ok_final,
        "skipped": False,
        "deleted": len(to_delete) - len(non_kept_nums),
        "kept": len(after_nw),
        "new_max": new_max,
        "next_file_num": new_next_num,
        "protected_intact": protected_intact,
    }


def update_state_dict(state, rollover_results, scanned_next_map=None):
    """Update ONLY next_file_num in state; never reset last_post_id or learned_endings."""
    desired_next = dict(scanned_next_map or {})
    for res in rollover_results:
        state_key = res.get("state_key") or res.get("ch")
        next_num = res.get("next_file_num")
        if state_key and next_num is not None:
            desired_next[state_key] = next_num

    updated = 0
    for state_key, next_num in desired_next.items():
        if state_key in state and state[state_key].get("next_file_num") != next_num:
            state[state_key]["next_file_num"] = next_num
            updated += 1
    return updated


def parse_delete_ranges(spec):
    """Parse comma-separated 'ext:start-end' numeric wav delete ranges."""
    ranges = []
    for raw in (spec or "").split(","):
        item = raw.strip()
        if not item:
            continue
        if ":" not in item:
            raise ValueError(f"Invalid delete range (missing ':'): {item}")
        ext, span = item.rsplit(":", 1)
        ext = ext.strip().strip("/")
        if "-" in span:
            s_str, e_str = span.split("-", 1)
            start_n, end_n = int(s_str.strip()), int(e_str.strip())
        else:
            start_n = end_n = int(span.strip())
        if start_n < 0 or end_n < start_n or end_n > 9999:
            raise ValueError(f"Invalid numeric range {start_n}-{end_n} for {ext}")
        ranges.append((ext, start_n, end_n))
    return ranges


def run_delete_ranges(client, ranges, ext_to_channel, ext_to_state_key, batch_size, dry_run):
    results = []
    for ext, start_n, end_n in ranges:
        if ext not in ext_to_channel:
            raise RuntimeError(f"SAFETY BLOCK: Extension {ext} is not in sync.py CHANNEL_ENTRIES")
        ch_name = ext_to_channel[ext]
        state_key = ext_to_state_key[ext]
        path = f"ivr2:{ext}"
        data = client.get_dir(path)
        if not data:
            print(f"  [ERR ] {ext} ({ch_name}): get_dir failed")
            results.append({"ext": ext, "ch": ch_name, "state_key": state_key, "ok": False, "next_file_num": None})
            continue
        nw, ini, mf, oth = classify_files(data.get("files"))
        before_protected = sorted(ini + mf + oth)
        to_delete = [f"{path}/{name}" for num, name in nw if start_n <= num <= end_n]
        print(f"  [RANGE] {ext:12s} ({ch_name:24s}): range={start_n}-{end_n}, matching={len(to_delete)}, total_before={len(nw)}")
        if dry_run or not to_delete:
            new_max = nw[-1][0] if nw else -1
            results.append({"ext": ext, "ch": ch_name, "state_key": state_key, "ok": True, "next_file_num": new_max + 1})
            continue
        for i in range(0, len(to_delete), batch_size):
            client.delete_numeric_wavs(to_delete[i:i + batch_size])
        after = client.get_dir(path)
        if not after:
            results.append({"ext": ext, "ch": ch_name, "state_key": state_key, "ok": False, "next_file_num": None})
            continue
        after_nw, a_ini, a_mf, a_oth = classify_files(after.get("files"))
        remaining_in_range = [name for num, name in after_nw if start_n <= num <= end_n]
        protected_intact = set(before_protected).issubset(set(a_ini + a_mf + a_oth))
        new_max = after_nw[-1][0] if after_nw else -1
        ok = protected_intact and not remaining_in_range
        print(
            f"  [{'OK  ' if ok else 'WARN'}] {ext:12s} ({ch_name:24s}): deleted={len(to_delete) - len(remaining_in_range)}, "
            f"remaining={len(after_nw)}, new_max={new_max}, next={new_max + 1} | intact={protected_intact}"
        )
        results.append({
            "ext": ext, "ch": ch_name, "state_key": state_key,
            "ok": ok, "next_file_num": new_max + 1,
        })
    return results


def main():
    event_name = (os.environ.get("RUN_MODE") or os.environ.get("GITHUB_EVENT_NAME") or "").strip().lower()
    should_run, now_il = should_run_at_israel_hour(event_name, target_hour=5, max_hour=9)
    if not should_run:
        last_ran = read_last_nightly_date()
        print(
            f"Israel time is {now_il.strftime('%Y-%m-%d %H:%M %Z')} "
            f"(window=05:00-09:59 IL, last_run={last_ran or 'never'}). Skipping."
        )
        return

    threshold = max(1, int(os.environ.get("THRESHOLD") or "200"))
    keep_recent = max(1, int(os.environ.get("KEEP_RECENT") or "200"))
    renumber_threshold = max(keep_recent, int(os.environ.get("RENUMBER_THRESHOLD") or "700"))
    batch_size = max(1, min(15, int(os.environ.get("BATCH_SIZE") or "30")))
    dry_run = os.environ.get("DRY_RUN", "false").lower() == "true"
    explicit_paths = [p.strip().strip("/") for p in os.environ.get("PATHS", "").split(",") if p.strip()]
    delete_ranges_raw = (os.environ.get("DELETE_RANGES") or "").strip()

    ext_to_channel, ext_to_state_key = load_extension_targets()
    target_exts = explicit_paths if explicit_paths else list(ext_to_channel.keys())
    deferred_pending = []
    # Do not move an ambiguous upload before the publisher can reconcile it.
    if not dry_run and not delete_ranges_raw and os.path.exists("channels_state.json"):
        with open("channels_state.json", "r", encoding="utf-8") as f:
            current_state = json.load(f)
        health = current_state.get("__sync_health__", {})
        if float(health.get("cooldown_until", 0)) > time.time():
            print("Nightly maintenance deferred while Yemot is in cooldown; no writes.")
            return
        deferred_pending = [ext for ext in target_exts if current_state.get(ext_to_state_key.get(ext, ""), {}).get("pending_upload")]
        target_exts = [ext for ext in target_exts if ext not in deferred_pending]
        if deferred_pending:
            print(f"Deferring {len(deferred_pending)} extensions with unverified uploads.")

    print(
        f"Nightly Yemot Maintenance | IL time: {now_il.strftime('%Y-%m-%d %H:%M %Z')} | "
        f"threshold={threshold} | keep_recent={keep_recent} | renumber_at={renumber_threshold} | "
        f"batch_size={batch_size} | dry_run={dry_run} | dirs={len(target_exts)}"
    )

    username = os.environ.get("YEMOT_NAME", "").strip()
    password = os.environ.get("YEMOT_PASS", "").strip()
    api_key = os.environ.get("YEMOT_API_KEY", "").strip()
    if not api_key and not (username and password):
        raise RuntimeError("Missing YEMOT_API_KEY or legacy YEMOT_NAME/YEMOT_PASS")
    client = YemotClient(username, password, use_login=(not dry_run), api_key=api_key)

    if delete_ranges_raw:
        if event_name in ("schedule", "auto"):
            raise RuntimeError("DELETE_RANGES is only allowed for manual workflow_dispatch runs.")
        ranges = parse_delete_ranges(delete_ranges_raw)
        print(f"Running surgical DELETE_RANGES on {len(ranges)} range(s)...")
        range_results = run_delete_ranges(
            client, ranges, ext_to_channel, ext_to_state_key, batch_size, dry_run
        )
        ok_cnt = sum(1 for r in range_results if r.get("ok"))
        print(f"=== DELETE_RANGES COMPLETE: ok={ok_cnt}/{len(range_results)} ===")
        if not dry_run and os.path.exists("channels_state.json"):
            with open("channels_state.json", "r", encoding="utf-8") as f:
                state = json.load(f)
            updated = update_state_dict(state, range_results)
            if updated > 0:
                with open("channels_state.json", "w", encoding="utf-8") as f:
                    json.dump(state, f, ensure_ascii=False, indent=2)
                print(f"Updated next_file_num in channels_state.json for {updated} channels.")
        return

    # Read-only parallel scan to find extensions exceeding threshold or renumber_threshold
    scan_rows = []
    qualifying = []
    scan_errors = []
    scanned_next_map = {}

    def scan_one(ext):
        path = f"ivr2:{ext}" if not ext.startswith("ivr2:") else ext
        data = client.get_dir(path)
        if not data:
            return ext, None
        return ext, classify_files(data.get("files"))

    # One directory request at a time: the telephony account shares server resources.
    for target in target_exts:
        ext, res = scan_one(target)
        ch_name = ext_to_channel.get(ext, "?")
        state_key = ext_to_state_key.get(ext, ch_name)
        if res is None:
            scan_errors.append(ext)
            print(f"  [SCAN_ERR] {ext} ({ch_name})")
            break
        nw, ini, mf, oth = res
        cnt = len(nw)
        max_n = nw[-1][0] if nw else -1
        scanned_next_map[state_key] = (max_n + 1) if nw else 0
        needs_del, needs_renum = extension_actions_needed(
            nw, threshold, keep_recent, renumber_threshold=renumber_threshold
        )
        qualifies = needs_del or needs_renum
        scan_rows.append((cnt, max_n, ext, ch_name, qualifies))
        if qualifies:
            qualifying.append((ext, ch_name, state_key, cnt, max_n, needs_del, needs_renum))

    scan_rows.sort(reverse=True)
    # Process fast delete-only extensions first, then renumber extensions
    qualifying.sort(key=lambda r: (r[6], -r[3], -r[4], r[0]))
    op_label = ">" if threshold <= keep_recent else ">="
    print(
        f"\n=== SCAN COMPLETE: {len(scan_rows)}/{len(target_exts)} dirs (errors={len(scan_errors)}) | "
        f"qualifying ({op_label}{threshold} or max>={renumber_threshold})={len(qualifying)} ==="
    )
    for ext, ch_name, state_key, cnt, max_n, needs_del, needs_renum in qualifying:
        to_del_cnt = max(0, cnt - keep_recent) if needs_del else 0
        to_keep_cnt = min(cnt, keep_recent)
        mode_str = "delete+renumber" if (to_del_cnt and needs_renum) else ("renumber-only" if needs_renum else "delete-only (fast)")
        print(
            f"  [QUALIFIES] {ext:12s} ({state_key:26s}): count={cnt:4d}, max={max_n:3d} -> "
            f"{mode_str}: delete {to_del_cnt:4d}, keep {to_keep_cnt:3d}"
        )

    if dry_run:
        print("\nTop 15 extensions by count / max file number:")
        for cnt, max_n, ext, ch_name, qualifies in scan_rows[:15]:
            print(f"  {ext:12s} ({ch_name:24s}): count={cnt:4d}, max={max_n:3d}, qualifies={qualifies}")
        print("\n=== DRY RUN COMPLETE: No files modified and no state changed. ===")
        return

    today_str = now_il.strftime("%Y-%m-%d")

    results = []
    if scan_errors:
        print("Nightly maintenance deferred: directory scan failed; no writes attempted.")
        if os.path.exists("channels_state.json"):
            with open("channels_state.json", "r", encoding="utf-8") as f:
                state = json.load(f)
            health = state.setdefault("__sync_health__", {})
            health["cooldown_until"] = max(float(health.get("cooldown_until", 0)), time.time() + 600)
            health["last_failure"] = "nightly directory read failed"
            with open("channels_state.json.tmp", "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            os.replace("channels_state.json.tmp", "channels_state.json")
        return
    if not qualifying:
        print("No extensions exceeded the threshold. Syncing state if needed.")
    else:
        print(f"\nStarting sequential maintenance on {len(qualifying)} qualifying extensions...")
        for ext, ch_name, state_key, _, _, _, _ in qualifying:
            res = rollover_single_extension(
                client,
                ext,
                ch_name,
                threshold,
                keep_recent,
                batch_size,
                state_key=state_key,
                renumber_threshold=renumber_threshold,
            )
            results.append(res)
            if client.write_failed:
                print("Nightly maintenance stopped after failed write; will rescan later.")
                break

    ok_count = sum(1 for r in results if r.get("ok"))
    warn_count = sum(1 for r in results if not r.get("ok"))
    print(f"\n=== NIGHTLY MAINTENANCE COMPLETE: ok={ok_count}/{len(results)}, warn={warn_count} ===")

    if os.path.exists("channels_state.json"):
        with open("channels_state.json", "r", encoding="utf-8") as f:
            state = json.load(f)
        updated = update_state_dict(state, results, scanned_next_map=scanned_next_map)
        if client.write_failed:
            health = state.setdefault("__sync_health__", {})
            health["cooldown_until"] = max(float(health.get("cooldown_until", 0)), time.time() + 600)
            health["last_failure"] = "nightly maintenance write failed"
        if updated > 0 or client.write_failed:
            with open("channels_state.json.tmp", "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            os.replace("channels_state.json.tmp", "channels_state.json")
            print(f"Updated next_file_num in channels_state.json for {updated} channels (last_post_id preserved).")
        else:
            print("No channels_state.json changes needed.")

    if not explicit_paths and warn_count == 0 and not scan_errors and not deferred_pending and not client.write_failed and len(results) == len(qualifying):
        write_last_nightly_date(today_str)
        print(f"Recorded nightly completion date: {today_str}")


if __name__ == "__main__":
    main()
