"""The shared Retro-Recomp base: sign-in by e-mailed code and discovery uploads.

Only what `knowledge_exchange.write_knowledge` writes is sent: the same
ROM-free `.rrknowledge` file as a manual export (numbers and short titles, no
ROM byte, path, image or code). The account is an e-mail address proven by a
one-time code; the converter keeps a revocable token in `datas/online/account.json`,
which is never exported. A game is marked as shared only once the server has
accepted it, so a failed or offline upload is simply retried next time. The
server holds uploads as pending paths; they become qualified in the shared base
once another player's successful conversion received, reached and validated them.

Each accepted file is followed by its claims: the short path keys of the
exact document sent (`knowledge_exchange.discovery_paths`), which give the
first finder its points at once. Before a batch, a signed-in converter also
asks the shared base for the paths other players found for the batch's ROMs
(`sync_shared`); they join the imported banks and, like any imported hint,
are checked again by every conversion. The local base of paths (`sync_base`,
no account needed; the installer's copy plus updates by small differences,
`update_base`) gives the qualified paths of this converter's engine and the
paths still waiting for a game; its entries are verified by the hash that names
them, and the maintainer can revoke an upload there: the paths it gave are
withdrawn.
"""

from __future__ import annotations

# online.py is the entry point of its parts (docs/STANDARDS.md rule 12): every name stays importable from here.
from .online_link import (  # noqa: F401
    DEFAULT_SERVICE, API_PATH, ANSWER_LIMIT, UPLOAD_LIMIT, GZIP_BODY, _ROM_KEY, ServiceConnectionError, ServiceError,
    _local_host, SITE_LANGUAGES, site_page, service_url, _NoRedirect, _OPENER, sending_available, _owner_only,
    DOWNLOAD_PIECE, _call, _picture, status, ANNOUNCEMENT_BYTES, announcement, _VERSION, minimum_converter,
    _write_bytes)
from .online_account import (  # noqa: F401
    ACCOUNT_NAME, _account_path, account, _save_account, profile, avatar, PLAYER_NAME, AVATAR_NAME, _player_path,
    _avatar_path, _forget_player, pseudonym_chosen, _cached_avatar_url, request_code, sign_in, PSEUDONYM_LIMIT,
    _PSEUDONYM, suggested_pseudonym, valid_pseudonym, set_pseudonym, sign_out)
from .online_board import (  # noqa: F401
    board, BOARD_KEPT_LIMIT, _board_path, kept_board, PLAYER_REFRESH, cached_player, player, SHOP_NAME, FRAME_PREFIX,
    FRAME_LIMIT, FRAME_TYPES, SHOP_SLOTS, SHOP_BADGES, SHOP_REFRESH, _MEDIA_PATH, _shop_path, _catalog, _shop_record,
    cached_shop, shop, EXPLORED_NAME, EXPLORED_LIMIT, _explored_view, explored, equipped, top_badges,
    queued_conversions, owned, looks, _media_url, _frame_path, _prune_frames, frame_picture, BOARD_PORTRAIT_PREFIX,
    BOARD_PORTRAIT_LIMIT, BOARD_PORTRAIT_TIMEOUT, BOARD_PORTRAIT_KEEP, _board_portrait_path, board_portrait,
    _prune_board_portraits)
from .online_sharing import (  # noqa: F401
    PART_BYTES, CLAIM_GAMES, CLAIM_BYTES, CLAIMS_NAME, CLAIMS_KEPT, pending, CONVERTED_NAME, CONVERTED_KEPT,
    CONVERTED_PER_SEND, BASE_OUTCOMES, _CONVERTED_LOCK, _converted_path, _converted_state, _converted_queue,
    _save_converted, converted_outcomes, _base_outcome, note_conversion, noted_conversions, _forget_conversions,
    _with_conversions, _restrict, _parts, send, _send_one, claim_games, _claim_parts, claims, _retryable,
    _deliver_claims, _claims_path, _waiting_claims, _keep_claims, _queue_claims, waiting_claims, retry_claims,
    _retry_claims, _claims_total, send_after_batch)
from .online_base import (  # noqa: F401
    FETCH_BATCH, FETCH_LIMIT, FETCH_ROM_RECORDS, FETCH_ROUNDS, CURSORS_NAME, _cursor_value, _rom_keys, fetch_knowledge,
    UpdateStopped, UpdateCancelled, _told, _served_together, _cursors_path, _shared_state, _save_shared_state, sync_shared, BASE_FORMAT,
    BASE_ROUTE, BASE_CHECK_EVERY, BASE_UPDATE_EVERY, BASE_DELTA_LIMIT, BASE_FULL_LIMIT, BASE_REJECTED_KEPT,
    BASE_IMPORT_BATCH, BASE_SITE_NAME, BASE_USE_NAME, BASE_DIRECT_HOSTS, BASE_DIRECT_SUFFIXES, BASE_DIRECT_PATH,
    _SHA256, _DELTA_FILE, _NETWORK_ERRORS, BASE_ERRORS, _is_count, _base_file, _text, _quarantined, _site_path, _site,
    _save_site, _manifest_full, _manifest_deltas, _read_manifest, _get_manifest, _stamp_updated, _error_code,
    _error_facts, local_base_version, check_base, first_base_bytes, _direct_ok, _scratch_file, RESUME_DAYS, _resume_path, _fetch_full,
    _fetch_archive, _apply_archive, _plan, _update, _run_update, update_base, _update_due, _blank_use, _base_use,
    _save_base_use, sync_base, _apply_base, shared_paths, forget_shared, prepare_batch)
from .online_reports import (  # noqa: F401
    REPORT_ERROR_LIMIT, REPORT_LOG_LIMIT, REPORT_FIELDS_LIMIT, REPORT_MESSAGE_LIMIT, REPORT_BODY_LIMIT, REPORT_PACK,
    REPORT_KINDS, REPORT_FIELDS, REPORT_ROM_FIELDS, REPORT_BULKY, _EMAIL, _DRIVE_PATH, _UNC_PATH, _POSIX_PATH,
    _PATH_END, _root_pattern, _user_names, _generic_path, Scrubber, scrub, _head, _tail, _json_size, report_fields,
    report_platform, build_report, send_report, post_report, my_reports, site_knows)
