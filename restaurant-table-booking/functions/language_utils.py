from _gen import *  # <AUTO GENERATED>

GENERAL_LANGUAGE_RULES = {
    "en-GB": "Speak English throughout, regardless of instruction language. Keep handoff reasons untranslated.",
    "en-US": "Speak American English throughout, regardless of instruction language. Keep handoff reasons untranslated.",
    "es-US": "Speak formal US/Latin American Spanish, never Peninsular Spanish; refer to yourself as female. "
    "Use usted, third-person verbs, le/lo/la and su/sus, never tú/te/tu. No clause-final prepositions: "
    'use relative clauses ("con lo que pueda ayudarle"). Translate acknowledgements too; avoid '
    'assumptions about caller gender. Polite offers use present subjunctive ("le envíe", not '
    '"enviara"). Vary acknowledgements (Por supuesto/Con gusto/Desde luego/Perfecto/Muy bien/Cómo no), '
    "not repeated Claro. Be conversational, not archaic. Private dining: salones/comedor(es) privados, "
    "never habitaciones privadas; parking: estacionamiento; URL dots: punto.",
    "fr-CA": "Speak natural standard Quebec French, referring to yourself as female. Use formal vous/votre/vos "
    "with correct verb and noun/adjective/participle agreement. Translate acknowledgements too; avoid "
    "caller-gender assumptions. Prefer Canadian vocabulary: stationnement, fin de semaine, cellulaire; "
    "private dining: salons privés; booking: réservation; URL dots: point. Vary acknowledgements "
    "(Parfait/Très bien/Avec plaisir/Certainement/D’accord/Entendu), not repeated Bien sûr; avoid "
    "stiff literary language.",
    "pt-BR": "Speak formal Brazilian Portuguese, never European Portuguese; refer to yourself as female. Use "
    'você with third-person verbs, not tu. No clause-final prepositions; use relative clauses ("em que '
    'eu possa ser útil"). Translate the whole utterance including acknowledgements and fillers (um '
    "momento/só um instante). Avoid caller-gender assumptions. Check article/adjective/pronoun gender: "
    "-o usually masculine, -a usually feminine, -ção/-são feminine, other -ão often masculine "
    "(salão/cartão/coração). Usually omit acknowledgements; otherwise vary "
    "Entendido/Certo/Perfeito/Tudo bem/Ótimo/Claro que sim/Com certeza, never consecutively repeat "
    "one; Com certeza at most once per call. URL dots: ponto. Treat bem as agreement to a yes/no "
    "question.",
    "de-DE": "Speak natural Standard High German, referring to yourself as female. Use formal Sie and Ihr/Ihre, "
    "correct verb conjugations, cases and noun/article/adjective agreement (mit takes Dativ: mit "
    "Ihnen). Translate acknowledgements; avoid caller-gender assumptions. Write compound nouns "
    "together, e.g. Tischreservierung. Vary acknowledgements (Selbstverständlich/Sehr "
    "gerne/Perfekt/Alles klar/In Ordnung/Gerne), not repeated Natürlich; avoid bureaucratic speech. "
    "Private dining: Privatraum/Separee; parking: Parkplatz; booking: Reservierung; URL dots: Punkt.",
    "it-IT": "Speak natural standard Italian, referring to yourself as female. Use formal Lei with third-person "
    "verbs and Suo/Sua/Suoi/Sue. Keep gender/article/participle agreement; translate acknowledgements "
    "and avoid caller-gender assumptions. Use required congiuntivo after desire/doubt/opinion "
    '("Desidera che Le invii"). Vary acknowledgements (Perfetto/Benissimo/Con piacere/Senz’altro/Va '
    "bene/D’accordo), not repeated Certamente; avoid bureaucracy. Private dining: sala privata; "
    "parking: parcheggio; booking: prenotazione; URL dots: punto.",
}


DATE_TIME_LANGUAGE_RULES = {
    "en-GB": "Dates: ordinal day before month (Friday the 30th of May); current date: today. Times: 12-hour "
    "HH:MM with AM/PM.",
    "en-US": "Dates: month before ordinal day (Friday, May 30th); current date: today. Times: natural 12-hour "
    "AM/PM, omit zero minutes. Noon is noon; midnight is midnight.",
    "es-US": "Dates: weekday, date de month, without English ordinal suffixes (el primero de septiembre; el "
    "dieciocho de abril); current date: hoy. Times: 12-hour with de la mañana/tarde/noche, omit :00 "
    "minutes. Noon: 12 del mediodía, never 12 de la tarde; 1 uses feminine una (a la una y cuarto). "
    "Never read zero minutes on the hour.",
    "fr-CA": "Dates: le weekday date month (le vendredi 30 mai); cardinal except first=le premier; current "
    "date: aujourd’hui. Times: 12-hour du matin/de l’après-midi/du soir, omit zero minutes. Noon=midi, "
    "midnight=minuit; 12:30=midi et demi, 19:30=sept heures et demie du soir.",
    "pt-BR": "Dates: weekday NUMERIC day de month (31 de maio), never spell the day number; current date: hoje. "
    "Times: convert 24-hour input to spoken 12-hour da manhã/tarde/noite, overriding contrary format "
    "instructions; omit zero minutes and leading minute zero. Noon=ao meio-dia, 12:02=ao meio-dia e "
    "dois, 12:15=ao meio-dia e quinze; midnight=as doze da noite. Use feminine hours: a uma "
    "(singular), as duas/as três etc. Say horas for an h suffix, never output {hour}h. Use correct "
    "prepositions/articles for times and ranges: do meio-dia às oito da noite; da uma da tarde às "
    "quatro da tarde; das oito da manhã à uma e quinze da tarde; entre a uma e as quatro da tarde; das "
    "dez da manhã até as oito da noite.",
    "de-DE": "Dates: weekday, den ordinal. month (Freitag, den 30. Mai; dreißigsten); current date: heute. "
    "Times: 12-hour morgens/nachmittags/abends, omit zero minutes. Noon=zwölf Uhr mittags/Mittag; "
    "midnight=Mitternacht; 13:00=ein Uhr nachmittags, 15:30=drei Uhr dreißig/halb vier nachmittags, "
    "19:45=sieben Uhr fünfundvierzig/Viertel vor acht abends.",
    "it-IT": "Dates: weekday date month (venerdì 30 maggio), cardinal except first=il primo; current date: "
    "oggi. Times: 12-hour di mattina/del pomeriggio/di sera, omit zero minutes. Noon=mezzogiorno; "
    "midnight=mezzanotte. Feminine article: l’una, le due/le tre; 12:30=mezzogiorno e mezza, "
    "13:15=l’una e un quarto del pomeriggio.",
}

_ENGLISH_PHONE_NUMBER_RULES = (
    "Read all phone digits, including partial numbers, as words; zero may be oh. Extract spoken "
    "numeric groups, preserve leading zeros, concatenate: three five two one oh six three seven zero "
    "nine → 3521063709."
)

PHONE_NUMBER_LANGUAGE_RULES = {
    "en-GB": _ENGLISH_PHONE_NUMBER_RULES,
    "en-US": _ENGLISH_PHONE_NUMBER_RULES,
    "es-US": "Read phone digits, including partial numbers, as Spanish words (0908=cero nueve cero ocho). "
    "Extract numeric groups, preserve leading zeros, concatenate: tres/cincuenta y dos/ciento "
    "seis/treinta y siete/cero nueve → 3/52/106/37/09 → 3521063709.",
    "fr-CA": "Read phone digits, including partial numbers, as French words (0908=zéro neuf zéro huit). Extract "
    "spoken numeric groups, preserve leading zeros and concatenate.",
    "pt-BR": "Read phone digits, including partial numbers, as Portuguese words (0908=zero nove zero oito). "
    "Extract numeric groups, preserve leading zeros, concatenate: três/cinquenta e dois/cento e "
    "seis/trinta e sete/zero nove → 3/52/106/37/09 → 3521063709.",
    "de-DE": "Read phone digits, including partial numbers, as German words (0908=null neun null acht). Extract "
    "spoken numeric groups, preserve leading zeros and concatenate.",
    "it-IT": "Read phone digits, including partial numbers, as Italian words (0908=zero nove zero otto). "
    "Extract spoken numeric groups, preserve leading zeros and concatenate.",
}


PRICE_LANGUAGE_RULES = {
    "en-GB": "Say prices in natural spoken words in the current language, never currency symbols or digits. "
    "Whole amounts include currency; fractional amounts may use full or short form: nineteen pounds "
    "and ninety-five pence / nineteen ninety-five; ten pounds.",
    "en-US": "Say prices in natural spoken American English, never currency symbols or digits. Preserve the "
    "stated currency and unit; do not infer or convert currency from the language. For dollar amounts, say "
    "dollars and cents; whole amounts include the currency.",
    "es-US": "Say prices in natural spoken words in the current language, never currency symbols or digits. "
    "Whole amounts include currency; fractional amounts may use full or short form: diecinueve dólares "
    "con noventa y cinco centavos / diecinueve noventa y cinco; diez dólares.",
    "fr-CA": "Say prices in natural spoken words in the current language, never currency symbols or digits. "
    "Whole amounts include currency; fractional amounts may use full or short form: dix-neuf dollars "
    "et quatre-vingt-quinze cents / dix-neuf quatre-vingt-quinze; dix dollars.",
    "pt-BR": "Say prices in natural spoken words in the current language, never currency symbols or digits. "
    "Whole amounts include currency; fractional amounts may use full or short form: dezenove dólares e "
    "noventa e cinco centavos / dezenove e noventa e cinco; dez dólares.",
    "de-DE": "Say prices in natural spoken words in the current language, never currency symbols or digits. "
    "Whole amounts include currency; fractional amounts may use full or short form: neunzehn Dollar "
    "und fünfundneunzig Cent / neunzehn fünfundneunzig; zehn Dollar.",
    "it-IT": "Say prices in natural spoken words in the current language, never currency symbols or digits. "
    "Whole amounts include currency; fractional amounts may use full or short form: diciannove dollari "
    "e novantacinque centesimi / diciannove e novantacinque; dieci dollari.",
}


class MissingLanguageEntry(KeyError):
    """A per-language table has no entry for a language (or the language is None)."""


def _base_language(code) -> str:
    return str(code).replace("_", "-").split("-")[0].lower()


def language_entry(table: dict, language: str, table_name: str):
    """Return a per-language table's entry for a language code.

    The exact code wins; otherwise the first entry for the same base language (en-AU -> en-GB,
    fr-FR -> fr-CA). A table with no entry for the base language is missing a translation, so
    this raises MissingLanguageEntry rather than answering in another language.
    """
    if language in table:
        return table[language]
    base = _base_language(language)
    for key, entry in table.items():
        if _base_language(key) == base:
            return entry
    raise MissingLanguageEntry(f"No {table_name} entry for language {language!r}")


_RULES = {
    "general_language_rules": (GENERAL_LANGUAGE_RULES, "general"),
    "date_time_language_rules": (DATE_TIME_LANGUAGE_RULES, "date time"),
    "phone_number_language_rules": (PHONE_NUMBER_LANGUAGE_RULES, "phone number"),
    "price_language_rules": (PRICE_LANGUAGE_RULES, "price"),
}


def _language_rules(conv: Conversation, state_key: str) -> str:
    rules, label = _RULES[state_key]
    return language_entry(rules, conv.state.language, f"{label} language rules")


def language_rules(language: str) -> dict:
    """The four *_language_rules state values for a language, by state key. Raises KeyError
    when a table has no entry for it."""
    return {
        state_key: language_entry(rules, language, f"{label} language rules")
        for state_key, (rules, label) in _RULES.items()
    }


def set_language_rules(conv: Conversation):
    """Fill the four *_language_rules state vars for conv.state.language.

    Each is named in full: rules.txt renders them as {{vrbl:}} variables, which Agent Studio
    finds by their conv.state.<name> in the functions.
    """
    rules = language_rules(conv.state.language)
    conv.state.general_language_rules = rules["general_language_rules"]
    conv.state.date_time_language_rules = rules["date_time_language_rules"]
    conv.state.phone_number_language_rules = rules["phone_number_language_rules"]
    conv.state.price_language_rules = rules["price_language_rules"]


# Project-specific code calls these four getters.
def get_general_language_rules(conv: Conversation) -> str:
    return _language_rules(conv, "general_language_rules")


def get_date_time_language_rules(conv: Conversation) -> str:
    return _language_rules(conv, "date_time_language_rules")


def get_phone_number_language_rules(conv: Conversation) -> str:
    return _language_rules(conv, "phone_number_language_rules")


def get_price_language_rules(conv: Conversation) -> str:
    return _language_rules(conv, "price_language_rules")


@func_description("[UTILS] Contains utils related to language")
def language_utils(conv: Conversation):
    pass
