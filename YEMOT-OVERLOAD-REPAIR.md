# Yemot overload protection (staged only)

Observed in existing completed runs: UploadFile returned unsuccessful responses and timed out; Actions incorrectly reported overall success. The ingestion script could also perform bulk file deletion and renumbering inline, while maintenance scanned six directories in parallel and repeatedly retried writes.

Changes: limit publishing bursts (12 attempts/run, 3 posts/channel, soft 240s budget, round-robin cursor), pace writes, persist a ten-minute cooldown after an uncertain server error, and reconcile pending uploads using the exact file digest before retry. Do not overwrite or delete ambiguous files. Move bulk maintenance out of the hot path; sequential, fail-fast maintenance with smaller batches and bounded write budget. Preserve current Telegram channels, voice, filtering, passwords/secret names, scheduled interval and intended newest-200 retention. State is saved atomically.

The offline tests stub all network and speech calls, and use fake bytes, not audio. Run manually with `python .github/tests/test_yemot_safety.py` if reviewing locally; no workflow or live run was started. All 10 cases passed in isolation. Actual call setup delay, remote API behavior and full end-to-end operation require authorized account access and testing. This branch is deliberately not merged into main because existing dispatches can run automatically.
