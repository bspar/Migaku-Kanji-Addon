import time

import anki
import aqt
from aqt.qt import *

from . import util
from . import config
from .card_type import CardType
from .bridge_actions import handle_bridge_action


# Handler for interactive card buttons


def reviewer_bridge_hook(reviewer: aqt.reviewer.Reviewer, cmd, _old):
    if not handle_bridge_action(cmd, reviewer=reviewer):
        return _old(reviewer, cmd)


aqt.reviewer.Reviewer._linkHandler = anki.hooks.wrap(
    aqt.reviewer.Reviewer._linkHandler, reviewer_bridge_hook, "around"
)


# Handler for reviewing new cards


def check_learn_ahead(did):
    deck = aqt.mw.col.decks.get(did)

    for ct in CardType:
        ct_max = 0
        for e in config.get("card_type_learn_ahead", {}).get(ct.label, []):
            if e["deck"] == deck["name"]:
                ct_max = max(ct_max, e["num"])

        new = aqt.mw.migaku_kanji_db.new_learn_ahead_kanji(ct, did, ct_max)
        if len(new):
            util.error_msg_on_error(
                aqt.mw, aqt.mw.migaku_kanji_db.make_cards_from_characters, ct, new, None
            )


def reviewer_will_answer_hook(status, reviewer, card: anki.collection.Card):
    proceed, ease = status

    # Learning card?
    if card.type == 0:
        check_learn_ahead(card.did)
        aqt.mw.migaku_kanji_db.on_note_update(card.nid, card.did, is_new=False)

    return status


aqt.gui_hooks.reviewer_will_answer_card.append(reviewer_will_answer_hook)


# Learn ahead has to run whenever the new card queue may have moved, not only when
# the reviewer is entered. Answering existing review cards, finishing a session, or
# syncing changes made on another device all leave the look ahead window stale, which
# means kanji cards are silently not created until the next time the reviewer happens
# to be opened. Throttled so that navigating between screens does not run it
# repeatedly.

LEARN_AHEAD_MIN_INTERVAL_SECS = 60

_learn_ahead_last_run = 0.0


def refresh_learn_ahead(force=False):
    global _learn_ahead_last_run

    db = getattr(aqt.mw, "migaku_kanji_db", None)
    if db is None or aqt.mw.col is None:
        return

    now = time.monotonic()
    if not force and (now - _learn_ahead_last_run) < LEARN_AHEAD_MIN_INTERVAL_SECS:
        return
    _learn_ahead_last_run = now

    db.refresh_learn_ahead()


def learn_ahead_refresh_on_state_change(state, old_state):
    # "review": entering the reviewer.
    # "overview"/"deckBrowser": returning after studying, when the queue has just moved.
    if state in ("review", "overview", "deckBrowser"):
        refresh_learn_ahead()


aqt.gui_hooks.state_will_change.append(learn_ahead_refresh_on_state_change)
aqt.gui_hooks.sync_did_finish.append(lambda: refresh_learn_ahead(force=True))
