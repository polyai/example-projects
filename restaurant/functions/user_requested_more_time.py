from _gen import *  # <AUTO GENERATED>
from functions.config_utils import is_web_chat
from functions.utterances import get_utterance

LISTEN = {"asr": {"timeout": 30}}
STILL_WAITING = "STILL WAITING: the caller asked for time and is still quiet. Say nothing this turn; wait for them to speak."
ALREADY_ANSWERED = "STILL WAITING, and this turn is already answered: don't call user_requested_more_time again this turn. Say nothing; wait for them to speak."
# A caller who has gone away gets the ordinary silence handling after this.
MAX_WAIT_SECONDS = 120
NOT_WAITING = "user_requested_more_time was called without user indicating they wanted time. Follow the silence rules under WAIT AND END instead of calling this function."


@func_description(
    "Wait on caller-requested time and subsequent silence; never on agent-requested time or unrelated silence."
)
def user_requested_more_time(conv: Conversation):
    user_turns = [event for event in conv.history if event.role == "user"]
    spoken_turns = sum(1 for event in user_turns if event.text)
    # A silent turn is in the history when the tool runs, and so is a spoken one on chat; on
    # voice a spoken turn is added after the turn.
    this_turn_listed = bool(conv.history) and conv.history[-1].role == "user"
    user_silent = this_turn_listed and not conv.history[-1].text
    now = conv.clock.now_utc().timestamp()
    # The wait holds until the caller next speaks: it is the number of turns they had spoken,
    # this request included, and no later words are in the history while it holds.
    wait = conv.state.get("user_requested_wait")
    quiet = wait is not None and spoken_turns <= wait
    started = conv.state.get("user_requested_wait_started_at")

    if not user_silent and not (quiet and this_turn_listed):
        conv.state.user_requested_wait = spoken_turns + (0 if this_turn_listed else 1)
        conv.state.user_requested_wait_started_at = now
        conv.state.pop("user_requested_wait_turn", None)
        return {
            "content": "Acknowledge that you're happy to wait and let the user know to tell you when they're ready.",
            "listen": LISTEN,
        }
    if not quiet or started is None or now - started >= MAX_WAIT_SECONDS:
        _end_wait(conv)
        return NOT_WAITING
    conv.log.info(
        "Caller-requested wait continues", wait_elapsed_seconds=round(now - started, 1)
    )
    if is_web_chat(conv):
        # Chat gets a fixed line: it ends the turn, so the tool isn't called again in it.
        return {
            "utterance": get_utterance(conv, "WAIT_TAKE_YOUR_TIME"),
            "listen": LISTEN,
        }
    if conv.state.get("user_requested_wait_turn") == len(conv.history):
        # Called again in the same silent turn: the answer is already given.
        return {"content": ALREADY_ANSWERED, "listen": LISTEN}
    conv.state.user_requested_wait_turn = len(conv.history)
    # Text, not a <break> pause cue: on voice the cue never finishes playing, so the turn never ends.
    return {"content": STILL_WAITING, "listen": LISTEN}


def _end_wait(conv):
    conv.state.pop("user_requested_wait", None)
    conv.state.pop("user_requested_wait_started_at", None)
    conv.state.pop("user_requested_wait_turn", None)
