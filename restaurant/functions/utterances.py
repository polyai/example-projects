import random
from typing import Any

from _gen import *  # <AUTO GENERATED>
from functions.language_utils import language_entry

UTTERANCES = {
    "JUST_A_SECOND": {
        "en-GB": "Just a second.",
        "es-US": "Un momento.",
        "fr-CA": "Un instant.",
        "pt-BR": "Um momento, por favor.",
        "de-DE": "Einen Moment bitte.",
        "it-IT": "Un momento, per favore.",
    },
    "WAIT_TAKE_YOUR_TIME": {
        "en-GB": "Take your time.",
        "es-US": "Tómese su tiempo.",
        "fr-CA": "Prenez votre temps.",
        "pt-BR": "Leve o tempo que precisar.",
        "de-DE": "Lassen Sie sich Zeit.",
        "it-IT": "Faccia con calma.",
    },
    "CHOOSE_SUPPORTED_LANGUAGE": {
        "en-GB": "I can speak {languages}. Which would you prefer?",
        "es-US": "Puedo hablar {languages}. ¿Cuál prefiere?",
        "fr-CA": "Je peux parler {languages}. Quelle langue préférez-vous?",
        "pt-BR": "Posso falar {languages}. Qual idioma você prefere?",
        "de-DE": "Ich kann {languages} sprechen. Welche Sprache bevorzugen Sie?",
        "it-IT": "Posso parlare {languages}. Quale lingua preferisce?",
    },
    "CONFIRM_LANGUAGE": {
        "en-GB": "Would you prefer to speak in {language}?",
        "es-US": "¿Prefiere hablar en {language}?",
        "fr-CA": "Préférez-vous parler en {language}?",
        "pt-BR": "Prefere falar em {language}?",
        "de-DE": "Möchten Sie lieber auf {language} sprechen?",
        "it-IT": "Preferisce parlare in {language}?",
    },
    "CSAT_GOODBYE": {
        "en-GB": "Enjoy the rest of your day! Goodbye!",
        "es-US": "¡Que tenga una buena jornada! ¡Hasta luego!",
        "fr-CA": "Bonne fin de journée! Au revoir!",
        "pt-BR": "Tenha um ótimo dia! Até logo!",
        "de-DE": "Einen schönen Tag noch! Auf Wiedersehen!",
        "it-IT": "Buona giornata! Arrivederci!",
    },
    "DELAY_CONTROL_LANGUAGE_SWITCHING_1": {
        "en-GB": "OK",
        "es-US": "OK",
        "fr-CA": "OK",
        "pt-BR": "OK",
        "de-DE": "OK",
        "it-IT": "OK",
    },
    "DELAY_CONTROL_LANGUAGE_SWITCHING_2": {
        "en-GB": "Just a second",
        "es-US": "Un momento",
        "fr-CA": "Un instant",
        "pt-BR": "Um momento",
        "de-DE": "Einen Moment",
        "it-IT": "Un momento",
    },
    "DELAY_CONTROL_AVAILABILITY_1": {
        "en-GB": "Let me just check what space we have...",
        "es-US": "Permítame revisar qué espacio tenemos…",
        "fr-CA": "Laissez-moi vérifier les disponibilités…",
        "pt-BR": "Só um momento, vou conferir o nosso espaço e ver como estamos de vagas...",
        "de-DE": "Lassen Sie mich kurz nachsehen, was wir frei haben…",
        "it-IT": "Mi permetta di controllare la disponibilità…",
    },
    "DELAY_CONTROL_AVAILABILITY_2": {
        "en-GB": "One more moment...",
        "es-US": "Un momentito más...",
        "fr-CA": "Encore un petit moment…",
        "pt-BR": "Só mais um momento, por favor.",
        "de-DE": "Noch einen kleinen Moment…",
        "it-IT": "Ancora un attimo…",
    },
    "DELAY_CONTROL_AVAILABILITY_3": {
        "en-GB": "Sorry, this is taking a bit longer",
        "es-US": "Disculpe, esto está tardando un poquito más de lo esperado.",
        "fr-CA": "Excusez-moi, ça prend un peu plus de temps que prévu.",
        "pt-BR": "Peço desculpa pela demora, está demorando um pouco mais do que o esperado.",
        "de-DE": "Entschuldigung, das dauert etwas länger als erwartet.",
        "it-IT": "Mi scusi, sta richiedendo un po' più tempo del previsto.",
    },
    "DELAY_CONTROL_FINALISE_1": {
        "en-GB": "One moment while I check the details...",
        "es-US": "Un momento mientras reviso los datos.",
        "fr-CA": "Un moment pendant que je vérifie les détails…",
        "pt-BR": "Um momento enquanto verifico os detalhes.",
        "de-DE": "Einen Moment, ich prüfe kurz die Angaben…",
        "it-IT": "Un momento mentre controllo i dettagli…",
    },
    "DELAY_CONTROL_FINALISE_2": {
        "en-GB": "One more moment...",
        "es-US": "Un momentito más...",
        "fr-CA": "Encore un instant…",
        "pt-BR": "Peço só mais um instante.",
        "de-DE": "Noch einen Moment…",
        "it-IT": "Ancora un istante…",
    },
    "DELAY_CONTROL_BOOKING_SLOT_1": {
        "en-GB": "Okay.",
        "es-US": "Está bien.",
        "fr-CA": "D'accord.",
        "pt-BR": "Tudo bem.",
        "de-DE": "In Ordnung.",
        "it-IT": "Va bene.",
    },
    "DELAY_CONTROL_BOOKING_CANCELLATION_1": {
        "en-GB": "One moment please...",
        "es-US": "Un momento, por favor...",
        "fr-CA": "Un moment s'il vous plaît…",
        "pt-BR": "Um momento, por favor...",
        "de-DE": "Einen Moment bitte…",
        "it-IT": "Un momento per favore…",
    },
    "DELAY_CONTROL_BOOKING_CANCELLATION_2": {
        "en-GB": "Just a second...",
        "es-US": "Un segundo, por favor...",
        "fr-CA": "Juste un instant…",
        "pt-BR": "Só um segundo...",
        "de-DE": "Nur eine Sekunde…",
        "it-IT": "Solo un secondo…",
    },
    "DELAY_CONTROL_MODIFY_BOOKING_1": {
        "en-GB": "One moment please...",
        "es-US": "Un segundito, por favor...",
        "fr-CA": "Un moment, je vous prie…",
        "pt-BR": "Só um momentinho, por favor...",
        "de-DE": "Einen Moment bitte…",
        "it-IT": "Un momento, per favore…",
    },
    "DELAY_CONTROL_MODIFY_BOOKING_2": {
        "en-GB": "Just a second.",
        "es-US": "Un segundo por favor...",
        "fr-CA": "Juste une seconde…",
        "pt-BR": "Um segundo por favor...",
        "de-DE": "Nur eine Sekunde bitte…",
        "it-IT": "Solo un secondo…",
    },
    "DELAY_CONTROL_CCA_LOOKUP_1": {
        "en-GB": "Just checking if I can find your booking.",
        "es-US": "Un momento, voy a ver si encuentro su reserva.",
        "fr-CA": "Je vérifie si je trouve votre réservation.",
        "pt-BR": "Um momento, vou verificar se consigo localizar a sua reserva.",
        "de-DE": "Ich schaue kurz nach, ob ich Ihre Reservierung finden kann.",
        "it-IT": "Verifico se riesco a trovare la Sua prenotazione.",
    },
    "DELAY_CONTROL_CCA_OKAY": {
        "en-GB": "Okay...",
        "es-US": "Bien...",
        "fr-CA": "D'accord…",
        "pt-BR": "Certo...",
        "de-DE": "Alles klar…",
        "it-IT": "Va bene…",
    },
    "DELAY_CONTROL_SMS_1": {
        "en-GB": "One moment while I send that...",
        "es-US": "Un momento mientras envío eso...",
        "fr-CA": "Un moment pendant que j'envoie cela…",
        "pt-BR": "Um momento enquanto envio isso...",
        "de-DE": "Einen Moment, während ich das sende…",
        "it-IT": "Un momento mentre invio il messaggio…",
    },
    "DELAY_CONTROL_NAME_COLLECTION_1": {
        "en-GB": "Okay",
        "es-US": "De acuerdo",
        "fr-CA": "D'accord",
        "pt-BR": "Certo",
        "de-DE": "Okay",
        "it-IT": "Va bene",
    },
    "DELAY_CONTROL_NAME_COLLECTION_2": {
        "en-GB": "Thanks",
        "es-US": "Gracias",
        "fr-CA": "Merci",
        "pt-BR": "Obrigado",
        "de-DE": "Danke",
        "it-IT": "Grazie",
    },
    "DELAY_CONTROL_NAME_COLLECTION_3": {
        "en-GB": "Lovely",
        "es-US": "Perfecto",
        "fr-CA": "Parfait",
        "pt-BR": "Ótimo",
        "de-DE": "Wunderbar",
        "it-IT": "Perfetto",
    },
    "DELAY_CONTROL_NAME_COLLECTION_4": {
        "en-GB": "Just noting that down",
        "es-US": "Solo un momento mientras lo anoto",
        "fr-CA": "Je note ça",
        "pt-BR": "Só anotando aqui",
        "de-DE": "Ich notiere das kurz",
        "it-IT": "Lo annoto subito",
    },
    "ALL_SITES_DECLINED_OFFER_DAY": {
        "en-GB": "I've checked {sites}, and none of them has a table that works for you on that date. Would you like me to check another day?",
        "es-US": "He consultado {sites}, y ninguno tiene una mesa que le venga bien para esa fecha. ¿Quiere que consulte otro día?",
        "fr-CA": "J'ai vérifié {sites}, et aucun n'a de table qui vous convienne à cette date. Voulez-vous que je vérifie un autre jour?",
        "pt-BR": "Verifiquei {sites}, e nenhum tem uma mesa que funcione para você nessa data. Quer que eu verifique outro dia?",
        "de-DE": "Ich habe {sites} geprüft, und keines hat an diesem Datum einen passenden Tisch für Sie. Soll ich einen anderen Tag prüfen?",
        "it-IT": "Ho controllato {sites}, e nessuno ha un tavolo adatto a lei in quella data. Vuole che controlli un altro giorno?",
    },
    "NO_OTHER_OPTIONS": {
        "en-GB": "I'm sorry there's nothing that suits you on that date. Would you like me to check another day?",
        "es-US": "Lamento que no haya nada que le venga bien para esa fecha. ¿Quiere que consulte otro día?",
        "fr-CA": "Je suis désolé qu'il n'y ait rien qui vous convienne à cette date. Voulez-vous que je vérifie un autre jour?",
        "pt-BR": "Sinto muito que não haja nada que funcione para você nessa data. Quer que eu verifique outro dia?",
        "de-DE": "Es tut mir leid, dass an diesem Datum nichts Passendes für Sie dabei ist. Soll ich einen anderen Tag prüfen?",
        "it-IT": "Mi dispiace che non ci sia nulla di adatto a lei in quella data. Vuole che controlli un altro giorno?",
    },
    "HANDOFF_UNAVAILABLE": {
        "en-GB": "I'm sorry, I can't connect you to the team on this call. Is there anything else I can help with?",
        "es-US": "Lo siento, no puedo comunicarle con el equipo en esta llamada. ¿Hay algo más en lo que pueda ayudarle?",
        "fr-CA": "Je suis désolé, je ne peux pas vous mettre en communication avec l'équipe pendant cet appel. Puis-je vous aider avec autre chose?",
        "pt-BR": "Sinto muito, não consigo conectar você à equipe nesta ligação. Posso ajudar com mais alguma coisa?",
        "de-DE": "Es tut mir leid, ich kann Sie in diesem Anruf nicht mit dem Team verbinden. Kann ich Ihnen sonst noch helfen?",
        "it-IT": "Mi dispiace, non posso metterLa in contatto con il team durante questa chiamata. Posso aiutarLa con qualcos'altro?",
    },
    "HANDOFF_ALREADY_REQUESTED": {
        "en-GB": "I've already requested the connection to the team.",
        "es-US": "Ya he solicitado la comunicación con el equipo.",
        "fr-CA": "J'ai déjà demandé la mise en communication avec l'équipe.",
        "pt-BR": "Já solicitei a conexão com a equipe.",
        "de-DE": "Ich habe die Verbindung zum Team bereits angefordert.",
        "it-IT": "Ho già richiesto il collegamento con il team.",
    },
    "HANDOFF_NO_FURTHER_UPDATE": {
        "en-GB": "I don't have another connection update on this call.",
        "es-US": "No tengo más novedades sobre la comunicación en esta llamada.",
        "fr-CA": "Je n'ai pas d'autre mise à jour sur la communication pendant cet appel.",
        "pt-BR": "Não tenho outra atualização sobre a conexão nesta ligação.",
        "de-DE": "Ich habe in diesem Anruf keine weitere Neuigkeit zur Verbindung.",
        "it-IT": "Non ho altri aggiornamenti sul collegamento durante questa chiamata.",
    },
    "HANDOFF_TRANSFER": {
        "en-GB": "Let me transfer you to someone who can help. One moment please.",
        "es-US": "Permítame transferirle con alguien que pueda ayudarle. Un momento, por favor.",
        "fr-CA": "Je vais vous transférer à quelqu'un qui peut vous aider. Un moment, s'il vous plaît.",
        "pt-BR": "Vou transferir você para alguém que possa ajudar. Um momento, por favor.",
        "de-DE": "Ich leite Sie an jemanden weiter, der Ihnen helfen kann. Einen Moment bitte.",
        "it-IT": "La trasferisco a qualcuno che potrà aiutarLa. Un momento, per favore.",
    },
}


def get_utterance(conv, utterance_id: str, **format_kwargs: Any) -> str:
    if not utterance_id or utterance_id not in UTTERANCES:
        return ""
    text = language_entry(
        UTTERANCES[utterance_id], conv.state.language, f"{utterance_id} utterance"
    )
    if format_kwargs:
        try:
            text = text.format(**format_kwargs)
        except KeyError:
            pass
    return text


def check_utterances(language: str) -> None:
    """Raise KeyError when a fixed line has no entry for the language."""
    for utterance_id, entry in UTTERANCES.items():
        language_entry(entry, language, f"{utterance_id} utterance")


def shuffle_delay_group(conv, prefix, count):
    """Shuffle a numbered delay control group and assign to state vars."""
    utterances = [get_utterance(conv, f"{prefix}_{i}") for i in range(1, count + 1)]
    random.shuffle(utterances)
    for i, utterance in enumerate(utterances, 1):
        setattr(conv.state, f"{prefix.lower()}_{i}", utterance)


def sync_delay_control_vars(conv):
    """Re-sync all delay_control state vars to match conv.state.language, shuffling multi-variant groups."""
    conv.state.just_a_second_utterance = get_utterance(conv, "JUST_A_SECOND")
    conv.state.delay_control_language_switching_1 = get_utterance(
        conv, "DELAY_CONTROL_LANGUAGE_SWITCHING_1"
    )
    conv.state.delay_control_language_switching_2 = get_utterance(
        conv, "DELAY_CONTROL_LANGUAGE_SWITCHING_2"
    )
    shuffle_delay_group(conv, "DELAY_CONTROL_AVAILABILITY", 3)
    shuffle_delay_group(conv, "DELAY_CONTROL_FINALISE", 2)
    conv.state.delay_control_booking_slot_1 = get_utterance(
        conv, "DELAY_CONTROL_BOOKING_SLOT_1"
    )
    shuffle_delay_group(conv, "DELAY_CONTROL_BOOKING_CANCELLATION", 2)
    shuffle_delay_group(conv, "DELAY_CONTROL_MODIFY_BOOKING", 2)
    conv.state.delay_control_cca_lookup_1 = get_utterance(
        conv, "DELAY_CONTROL_CCA_LOOKUP_1"
    )
    conv.state.delay_control_cca_okay = get_utterance(conv, "DELAY_CONTROL_CCA_OKAY")
    conv.state.delay_control_sms_1 = get_utterance(conv, "DELAY_CONTROL_SMS_1")
    shuffle_delay_group(conv, "DELAY_CONTROL_NAME_COLLECTION", 4)


@func_description("[DO NOT CALL] Internal utterance mappings.")
def utterances(conv: Conversation):
    pass
