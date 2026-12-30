"""Phone numbers read without the platform's phone validator, for when it can't be reached.

The validator (conv.utils.validate_entity) is on a host that functions in some clusters can't
resolve: on PLG every call to it raises a ConnectionError. validate() reads a number as the
validator does and answers in its shape. A "+" number is read by its calling code; a national
number is read as a number of each of the regions given in turn, and is valid only if it is one
of that region's. A valid answer has the E.164 number in .message and the calling code and
national number in .details.

For the regions in _RANGES it knows every valid number, as the validator does. For the others
it checks only number lengths, so it accepts some numbers the validator turns down (an
unassigned area code) and can't tell a national number from one given with its calling code
but no "+". The tables are from libphonenumber 8.13.39, the version the validator runs.
"""

import re
from dataclasses import dataclass, field

from _gen import *  # <AUTO GENERATED>

# Region, calling code, trunk prefix ("-" for none) and national number lengths, the main
# region of each calling code first. NANP regions other than the US are in _NANP_TEXT.
_PLANS_TEXT = """
    US 1 1 10; RU 7 8 10,14; KZ 7 8 10,14; EG 20 0 8-10; ZA 27 0 5-10; GR 30 - 10-12; NL 31 0
    5-11; BE 32 0 8-9; FR 33 0 9; ES 34 - 9; HU 36 06 8-9; IT 39 - 6-12; VA 39 - 6-12; RO 40 0
    6,9; CH 41 0 9,12; AT 43 0 4-13; GB 44 0 7,9-10; GG 44 0 7,9-10; IM 44 0 10; JE 44 0 10; DK
    45 - 8; SE 46 0 6-10,12; NO 47 - 5,8; SJ 47 - 5,8; PL 48 - 6-10; DE 49 0 4-15; PE 51 0 8-9;
    MX 52 - 10; CU 53 0 6-8,10; AR 54 0 10-11; BR 55 0 8-11; CL 56 - 9-11; CO 57 0 10-11; VE 58
    0 10; MY 60 0 8-10; AU 61 0 5-10,12; CC 61 0 6-10,12; CX 61 0 6-10,12; ID 62 0 7-13; PH 63 0
    6,8-13; NZ 64 0 5-10; SG 65 - 8,10-11; TH 66 0 8-10,13; JP 81 0 8-17; KR 82 0 5-6,8-14; VN
    84 0 7-10; CN 86 0 7-12; TR 90 0 7,10,12-13; IN 91 0 8-13; PK 92 0 8-12; AF 93 0 9; LK 94 0
    9; MM 95 0 6-10; IR 98 0 4-7,10; SS 211 0 9; MA 212 0 9; EH 212 0 9; DZ 213 0 8-9; TN 216 -
    8; LY 218 0 9; GM 220 - 7; SN 221 - 9; MR 222 - 8; ML 223 - 8; GN 224 - 8-9; CI 225 - 10; BF
    226 - 8; NE 227 - 8; TG 228 - 8; BJ 229 - 8; MU 230 - 7-8,10; LR 231 0 7-9; SL 232 0 8; GH
    233 0 8-9; NG 234 0 7-8,10-14; TD 235 - 8; CF 236 - 8; CM 237 - 8-9; CV 238 - 7; ST 239 - 7;
    GQ 240 - 9; GA 241 - 7-8; CG 242 - 9; CD 243 0 7,9; AO 244 - 9; GW 245 - 7,9; IO 246 - 7; AC
    247 - 5-6; SC 248 - 7; SD 249 0 9; RW 250 0 8-9; ET 251 0 9; SO 252 0 6-9; DJ 253 - 8; KE
    254 0 7-10; TZ 255 0 9; UG 256 0 9; BI 257 - 8; MZ 258 - 8-9; ZM 260 0 9; MG 261 0 9; RE 262
    0 9; YT 262 0 9; ZW 263 0 5-10; NA 264 0 8-9; MW 265 0 7,9; LS 266 - 8; BW 267 - 7-8,10; SZ
    268 - 8-9; KM 269 - 7; SH 290 - 4-5; TA 290 - 4; ER 291 0 7; AW 297 - 7; FO 298 - 6; GL 299
    - 6; GI 350 - 8; PT 351 - 9; LU 352 - 4-11; IE 353 0 7-10; IS 354 - 7,9; AL 355 0 6-9; MT
    356 - 8; CY 357 - 8; FI 358 0 5-12; AX 358 0 5-12; BG 359 0 6-9,12; LT 370 0 8; LV 371 - 8;
    EE 372 - 7-8,10; MD 373 0 8; AM 374 0 8; BY 375 8 6-11; AD 376 - 6,8-9; MC 377 0 8-9; SM 378
    - 8,10; UA 380 0 9-10; RS 381 0 6-12; ME 382 0 8-9; XK 383 0 8-12; HR 385 0 6-9; SI 386 0
    5-8; BA 387 0 8-9; MK 389 0 8; CZ 420 - 9-12; SK 421 0 6-7,9; LI 423 0 7,9; FK 500 - 5; BZ
    501 - 7,11; GT 502 - 8,11; SV 503 - 7-8,11; HN 504 - 8,11; NI 505 - 8; CR 506 - 8,10; PA 507
    - 7-8,10-11; PM 508 0 6,9; HT 509 - 8; GP 590 0 9; BL 590 0 9; MF 590 0 9; BO 591 0 8-9; GY
    592 - 7; EC 593 0 8-11; GF 594 0 9; PY 595 0 6-11; MQ 596 0 9; SR 597 - 6-7; UY 598 0 6-13;
    CW 599 - 7-8; BQ 599 - 7; TL 670 - 7-8; NF 672 - 6; BN 673 - 7; NR 674 - 7; PG 675 - 7-8; TO
    676 - 5,7; SB 677 - 5,7; VU 678 - 5,7; FJ 679 - 7,11; PW 680 - 7; WF 681 - 6,9; CK 682 - 5;
    NU 683 - 4,7; WS 685 - 5-7,10; KI 686 0 5,8; NC 687 - 6; TV 688 - 5-7; PF 689 - 6,8-9; TK
    690 - 4-7; FM 691 - 7; MH 692 1 7; KP 850 0 8,10; HK 852 - 5-9,11; MO 853 - 7-8; KH 855 0
    8-10; LA 856 0 8-10; BD 880 0 6-10; TW 886 0 7-11; MV 960 - 7,10; LB 961 0 7-8; JO 962 0
    8-9; SY 963 0 8-9; IQ 964 0 8-10; KW 965 - 7-8; SA 966 0 9-10; YE 967 0 7-9; OM 968 - 7-9;
    PS 970 0 8-10; AE 971 0 5-12; IL 972 0 7-12; BH 973 - 8; QA 974 - 7-9,11; BT 975 - 7-8; MN
    976 0 8-10; NP 977 0 8,10-11; TJ 992 - 9; TM 993 8 8; AZ 994 0 9; GE 995 0 9; KG 996 0 9-10;
    UZ 998 - 9
"""

# NANP regions other than the US and their area codes. Every other area code is a US one.
_NANP_TEXT = """
    AG 268; AI 264; AS 684; BB 246; BM 441; BS 242; CA 204 226 236 249 250 263 289 306 343 354
    365 367 368 382 403 416 418 428 431 437 438 450 468 474 506 514 519 548 579 581 584 587 600
    604 613 622 639 647 672 683 705 709 742 753 778 780 782 807 819 825 867 873 879 902 905;
    DM 767; DO 809 829 849; GD 473; GU 671; JM 658 876; KN 869; KY 345; LC 758; MP 670; MS 664;
    PR 787 939; SX 721; TC 649; TT 868; VC 784; VG 284; VI 340
"""

# What tells a number of a region from the others sharing its calling code: the start of its
# national number.
_LEADING_DIGITS = {
    "RU": r"3[04-689]|[489]",
    "KZ": r"33|7",
    "VA": r"06698",
    "IM": r"74576|(?:16|7[56])24",
    "NO": r"[02-689]|7[0-8]",
    "SJ": r"79",
    "EH": r"528[89]",
    "SH": r"[256]",
    "TA": r"8",
    "FI": r"1[03-79]|[2-9]",
    "AX": r"18",
    "CW": r"[69]",
    "BQ": r"[347]",
}
# Every valid number of these regions, whole. Read by length alone, a UK number given to a
# business that takes UK and Irish numbers could pass as Irish, a Jersey one as British, and
# "12014707284" at a Japanese site as a Japanese number rather than a US one without its "+".
_RANGES = {
    "GB": (
        r"(?=(?:[1-357-9]\d{9}|[18]\d{8}|8\d{6})$)(?:(?:1(?:1(?:3(?:[0-58]\d\d|73[0-35])|4(?:(?:[0"
        r"-5]\d|70)\d|69[7-9])|(?:(?:5[0-26-9]|[78][0-49])\d|6(?:[0-4]\d|50))\d)|(?:2(?:(?:0[024-9"
        r"]|2[3-9]|3[3-79]|4[1-689]|[58][02-9]|6[0-47-9]|7[013-9]|9\d)\d|1(?:[0-7]\d|8[0-3]))|(?:3"
        r"(?:0\d|1[0-8]|[25][02-9]|3[02-579]|[468][0-46-9]|7[1-35-79]|9[2-578])|4(?:0[03-9]|[137]"
        r"\d|[28][02-57-9]|4[02-69]|5[0-8]|[69][0-79])|5(?:0[1-35-9]|[16]\d|2[024-9]|3[015689]|4[0"
        r"2-9]|5[03-9]|7[0-35-9]|8[0-468]|9[0-57-9])|6(?:0[034689]|1\d|2[0-35689]|[38][013-9]|4[1-"
        r"467]|5[0-69]|6[13-9]|7[0-8]|9[0-24578])|7(?:0[0246-9]|2\d|3[0236-8]|4[03-9]|5[0-46-9]|6["
        r"013-9]|7[0-35-9]|8[024-9]|9[02-9])|8(?:0[35-9]|2[1-57-9]|3[02-578]|4[0-578]|5[124-9]|6[2"
        r"-69]|7\d|8[02-9]|9[02569])|9(?:0[02-589]|[18]\d|2[02-689]|3[1-57-9]|4[2-9]|5[0-579]|6[2-"
        r"47-9]|7[0-24578]|9[2-57]))\d)\d)|2(?:0[013478]|3[0189]|4[017]|8[0-46-9]|9[0-2])\d{3})\d{"
        r"4}|1(?:2(?:0(?:46[1-4]|87[2-9])|545[1-79]|76(?:2\d|3[1-8]|6[1-6])|9(?:7(?:2[0-4]|3[2-5])"
        r"|8(?:2[2-8]|7[0-47-9]|8[3-5])))|3(?:6(?:38[2-5]|47[23])|8(?:47[04-9]|64[0157-9]))|4(?:04"
        r"4[1-7]|20(?:2[23]|8\d)|6(?:0(?:30|5[2-57]|6[1-8]|7[2-8])|140)|8(?:052|87[1-3]))|5(?:2(?:"
        r"4(?:3[2-79]|6\d)|76\d)|6(?:26[06-9]|686))|6(?:06(?:4\d|7[4-79])|295[5-7]|35[34]\d|47(?:2"
        r"4|61)|59(?:5[08]|6[67]|74)|9(?:55[0-4]|77[23]))|7(?:26(?:6[13-9]|7[0-7])|(?:442|688)\d|5"
        r"0(?:2[0-3]|[3-68]2|76))|8(?:27[56]\d|37(?:5[2-5]|8[239])|843[2-58])|9(?:0(?:0(?:6[1-8]|8"
        r"5)|52\d)|3583|4(?:66[1-8]|9(?:2[01]|81))|63(?:23|3[1-4])|9561))\d{3}|7(?:457[0-57-9]|700"
        r"[01]|911[028])\d{5}|7(?:[1-3]\d\d|4(?:[0-46-9]\d|5[0-689])|5(?:0[0-8]|[13-9]\d|2[0-35-9]"
        r")|7(?:0[1-9]|[1-7]\d|8[02-9]|9[0-689])|8(?:[014-9]\d|[23][0-8])|9(?:[024-9]\d|1[02-9]|3["
        r"0-689]))\d{6}|80[08]\d{7}|800\d{6}|8001111|(?:8(?:4[2-5]|7[0-3])|9(?:[01]\d|8[2-49]))\d{"
        r"7}|845464\d|70\d{8}|56\d{8}|76(?:464|652)\d{5}|76(?:0[0-28]|2[356]|34|4[01347]|5[49]|6[0"
        r"-369]|77|8[14]|9[139])\d{6}|(?:3[0347]|55)\d{8})"
    ),
    "GG": (
        r"(?=(?:(?:1481|[357-9]\d{3})\d{6}|8\d{6}(?:\d{2})?)$)(?:1481[25-9]\d{5}|7(?:(?:781|839)\d"
        r"|911[17])\d{5}|80[08]\d{7}|800\d{6}|8001111|(?:8(?:4[2-5]|7[0-3])|9(?:[01]\d|8[0-3]))\d{"
        r"7}|845464\d|70\d{8}|56\d{8}|76(?:464|652)\d{5}|76(?:0[0-28]|2[356]|34|4[01347]|5[49]|6[0"
        r"-369]|77|8[14]|9[139])\d{6}|(?:3[0347]|55)\d{8})"
    ),
    "JE": (
        r"(?=(?:1534\d{6}|(?:[3578]\d|90)\d{8})$)(?:1534[0-24-8]\d{5}|7(?:(?:(?:50|82)9|937)\d|7(?"
        r":00[378]|97\d))\d{5}|80(?:07(?:35|81)|8901)\d{4}|(?:8(?:4(?:4(?:4(?:05|42|69)|703)|5(?:0"
        r"41|800))|7(?:0002|1206))|90(?:066[59]|1810|71(?:07|55)))\d{4}|701511\d{4}|56\d{8}|76(?:4"
        r"64|652)\d{5}|76(?:0[0-28]|2[356]|34|4[01347]|5[49]|6[0-369]|77|8[14]|9[139])\d{6}|(?:3(?"
        r":0(?:07(?:35|81)|8901)|3\d{4}|4(?:4(?:4(?:05|42|69)|703)|5(?:041|800))|7(?:0002|1206))|5"
        r"5\d{4})\d{4})"
    ),
    "IE": (
        r"(?=(?:(?:1\d|[2569])\d{6,8}|4\d{6,9}|7\d{8}|8\d{8,9})$)(?:(?:1\d|21)\d{6,7}|(?:2[24-9]|4"
        r"(?:0[24]|5\d|7)|5(?:0[45]|1\d|8)|6(?:1\d|[237-9])|9(?:1\d|[35-9]))\d{5}|(?:23|4(?:[1-469"
        r"]|8\d)|5[23679]|6[4-6]|7[14]|9[04])\d{7}|8(?:22|[35-9]\d)\d{6}|1800\d{6}|15(?:1[2-8]|[2-"
        r"8]0|9[089])\d{6}|18[59]0\d{6}|700\d{6}|76\d{7}|818\d{6}|88210[1-9]\d{4}|8(?:[35-79]5\d\d"
        r"|8(?:[013-9]\d\d|2(?:[01][1-9]|[2-9]\d)))\d{5})"
    ),
    "AU": (
        r"(?=(?:1(?:[0-79]\d{7}(?:\d(?:\d{2})?)?|8[0-24-9]\d{7})|[2-478]\d{8}|1\d{4,7})$)(?:(?:(?:"
        r"(?:2(?:[0-26-9]\d|3[0-8]|4[02-9]|5[0135-9])|7(?:[013-57-9]\d|2[0-8]))\d|3(?:(?:[0-3589]"
        r"\d|6[1-9]|7[0-35-9])\d|4(?:[0-578]\d|90)))\d\d|8(?:51(?:0(?:0[03-9]|[12479]\d|3[2-9]|5[0"
        r"-8]|6[1-9]|8[0-7])|1(?:[0235689]\d|1[0-69]|4[0-589]|7[0-47-9])|2(?:0[0-79]|[18][13579]|2"
        r"[14-9]|3[0-46-9]|[4-6]\d|7[89]|9[0-4])|3\d\d)|(?:6[0-8]|[78]\d)\d{3}|9(?:[02-9]\d{3}|1(?"
        r":(?:[0-58]\d|6[0135-9])\d|7(?:0[0-24-9]|[1-9]\d)|9(?:[0-46-9]\d|5[0-79])))))\d{3}|4(?:79"
        r"[01]|83[0-389]|94[0-4])\d{5}|4(?:[0-36]\d|4[047-9]|5[0-25-9]|7[02-8]|8[0-24-9]|9[0-37-9]"
        r")\d{6}|180(?:0\d{3}|2)\d{3}|190[0-26]\d{6}|13(?:00\d{6}(?:\d{2})?|45[0-4]\d{3})|13\d{4}|"
        r"14(?:5(?:1[0458]|[23][458])|71\d)\d{4}|163\d{2,6})"
    ),
    "CC": (
        r"(?=(?:1(?:[0-79]\d{8}(?:\d{2})?|8[0-24-9]\d{7})|[148]\d{8}|1\d{5,7})$)(?:8(?:51(?:0(?:02"
        r"|31|60|89)|1(?:18|76)|223)|91(?:0(?:1[0-2]|29)|1(?:[28]2|50|79)|2(?:10|64)|3(?:[06]8|22)"
        r"|4[29]8|62\d|70[23]|959))\d{3}|4(?:79[01]|83[0-389]|94[0-4])\d{5}|4(?:[0-36]\d|4[047-9]|"
        r"5[0-25-9]|7[02-8]|8[0-24-9]|9[0-37-9])\d{6}|180(?:0\d{3}|2)\d{3}|190[0-26]\d{6}|13(?:00"
        r"\d{6}(?:\d{2})?|45[0-4]\d{3})|13\d{4}|14(?:5(?:1[0458]|[23][458])|71\d)\d{4})"
    ),
    "CX": (
        r"(?=(?:1(?:[0-79]\d{8}(?:\d{2})?|8[0-24-9]\d{7})|[148]\d{8}|1\d{5,7})$)(?:8(?:51(?:0(?:01"
        r"|30|59|88)|1(?:17|46|75)|2(?:22|35))|91(?:00[6-9]|1(?:[28]1|49|78)|2(?:09|63)|3(?:12|26|"
        r"75)|4(?:56|97)|64\d|7(?:0[01]|1[0-2])|958))\d{3}|4(?:79[01]|83[0-389]|94[0-4])\d{5}|4(?:"
        r"[0-36]\d|4[047-9]|5[0-25-9]|7[02-8]|8[0-24-9]|9[0-37-9])\d{6}|180(?:0\d{3}|2)\d{3}|190[0"
        r"-26]\d{6}|13(?:00\d{6}(?:\d{2})?|45[0-4]\d{3})|13\d{4}|14(?:5(?:1[0458]|[23][458])|71\d)"
        r"\d{4})"
    ),
    "DE": (
        r"(?=(?:[2579]\d{5,14}|49(?:[34]0|69|8\d)\d\d?|49(?:37|49|60|7[089]|9\d)\d{1,3}|49(?:2[024"
        r"-9]|3[2-689]|7[1-7])\d{1,8}|(?:1|[368]\d|4[0-8])\d{3,13}|49(?:[015]\d|2[13]|31|[46][1-8]"
        r")\d{1,9})$)(?:32\d{9,11}|49[1-6]\d{10}|322\d{6}|49[0-7]\d{3,9}|(?:[34]0|[68]9)\d{3,13}|("
        r"?:2(?:0[1-689]|[1-3569]\d|4[0-8]|7[1-7]|8[0-7])|3(?:[3569]\d|4[0-79]|7[1-7]|8[1-8])|4(?:"
        r"1[02-9]|[2-48]\d|5[0-6]|6[0-8]|7[0-79])|5(?:0[2-8]|[124-6]\d|[38][0-8]|[79][0-7])|6(?:0["
        r"02-9]|[1-358]\d|[47][0-8]|6[1-9])|7(?:0[2-8]|1[1-9]|[27][0-7]|3\d|[4-6][0-8]|8[0-5]|9[01"
        r"3-7])|8(?:0[2-9]|1[0-79]|2\d|3[0-46-9]|4[0-6]|5[013-9]|6[1-8]|7[0-8]|8[0-24-6])|9(?:0[6-"
        r"9]|[1-4]\d|[589][0-7]|6[0-8]|7[0-467]))\d{3,12}|15(?:[0-25-9]\d\d|310)\d{6}|1(?:6[023]|7"
        r"\d)\d{7,8}|800\d{7,12}|(?:137[7-9]|900(?:[135]|9\d))\d{6}|180\d{5,11}|13(?:7[1-6]\d\d|8)"
        r"\d{4}|700\d{8}|16(?:4\d{1,10}|[89]\d{1,11})|18(?:1\d{5,11}|[2-9]\d{8})|1(?:6(?:013|255|3"
        r"99)|7(?:(?:[015]1|[69]3)3|[2-4]55|[78]99))\d{7,8}|15(?:(?:[03-68]00|113)\d|2\d55|7\d99|9"
        r"\d33)\d{7})"
    ),
    "ES": (
        r"(?=(?:[5-9]\d{8})$)(?:96906(?:0[0-8]|1[1-9]|[2-9]\d)\d\d|9(?:69(?:0[0-57-9]|[1-9]\d)|73("
        r"?:[0-8]\d|9[1-9]))\d{4}|(?:8(?:[1356]\d|[28][0-8]|[47][1-9])|9(?:[135]\d|[268][0-8]|4[1-"
        r"9]|7[124-9]))\d{6}|(?:590[16]00\d|9(?:6906(?:09|10)|7390\d\d))\d\d|(?:6\d|7[1-48])\d{7}|"
        r"[89]00\d{6}|80[367]\d{6}|90[12]\d{6}|70\d{7}|51\d{7})"
    ),
    "FR": (
        r"(?=(?:[1-9]\d{8})$)(?:(?:26[013-9]|59[1-35-9])\d{6}|(?:[13]\d|2[0-57-9]|4[1-9]|5[0-8])\d"
        r"{7}|(?:6(?:[0-24-8]\d|3[0-8]|9[589])|7[3-9]\d)\d{6}|80[0-5]\d{6}|836(?:0[0-36-9]|[1-9]\d"
        r")\d{4}|8(?:1[2-9]|2[2-47-9]|3[0-57-9]|[569]\d|8[0-35-9])\d{6}|8(?:1[01]|2[0156]|4[02]|84"
        r")\d{6}|9\d{8}|80[6-9]\d{6})"
    ),
    "ID": (
        r"(?=(?:(?:(?:00[1-9]|8\d)\d{4}|[1-36])\d{6}|00\d{10}|[1-9]\d{8,10}|[2-9]\d{7})$)(?:2[124]"
        r"\d{7,8}|619\d{8}|2(?:1(?:14|500)|2\d{3})\d{3}|61\d{5,8}|(?:2(?:[35][1-4]|6[0-8]|7[1-6]|8"
        r"\d|9[1-8])|3(?:1|[25][1-8]|3[1-68]|4[1-3]|6[1-3568]|7[0-469]|8\d)|4(?:0[1-589]|1[01347-9"
        r"]|2[0-36-8]|3[0-24-68]|43|5[1-378]|6[1-5]|7[134]|8[1245])|5(?:1[1-35-9]|2[25-8]|3[124-9]"
        r"|4[1-3589]|5[1-46]|6[1-8])|6(?:[25]\d|3[1-69]|4[1-6])|7(?:02|[125][1-9]|[36]\d|4[1-8]|7["
        r"0-36-9])|9(?:0[12]|1[013-8]|2[0-479]|5[125-8]|6[23679]|7[159]|8[01346]))\d{5,8}|8[1-35-9"
        r"]\d{7,10}|00[17]803\d{7}|(?:177\d|800)\d{5,7}|001803\d{6}|809\d{7}|804\d{7}|(?:1500|8071"
        r"\d{3})\d{3})"
    ),
    "IT": (
        r"(?=(?:0\d{5,10}|1\d{8,10}|3(?:[0-8]\d{7,10}|9\d{7,8})|(?:43|55|70)\d{8}|8\d{5}(?:\d{2,4}"
        r")?)$)(?:0669[0-79]\d{1,6}|0(?:1(?:[0159]\d|[27][1-5]|31|4[1-4]|6[1356]|8[2-57])|2\d\d|3("
        r"?:[0159]\d|2[1-4]|3[12]|[48][1-6]|6[2-59]|7[1-7])|4(?:[0159]\d|[23][1-9]|4[245]|6[1-5]|7"
        r"[1-4]|81)|5(?:[0159]\d|2[1-5]|3[2-6]|4[1-79]|6[4-6]|7[1-578]|8[3-8])|6(?:[0-57-9]\d|6[0-"
        r"8])|7(?:[0159]\d|2[12]|3[1-7]|4[2-46]|6[13569]|7[13-6]|8[1-59])|8(?:[0159]\d|2[3-578]|3["
        r"1-356]|[6-8][1-5])|9(?:[0159]\d|[238][1-5]|4[12]|6[1-8]|7[1-6]))\d{2,7}|3[2-9]\d{7,8}|(?"
        r":31|43)\d{8}|80(?:0\d{3}|3)\d{3}|(?:0878\d{3}|89(?:2\d|3[04]|4(?:[0-4]|[5-9]\d\d)|5[0-4]"
        r"))\d\d|(?:1(?:44|6[346])|89(?:38|5[5-9]|9))\d{6}|84(?:[08]\d{3}|[17])\d{3}|1(?:78\d|99)"
        r"\d{6}|55\d{8}|3[2-8]\d{9,10})"
    ),
    "JP": (
        r"(?=(?:00[1-9]\d{6,14}|[257-9]\d{9}|(?:00|[1-9]\d\d)\d{6})$)(?:(?:1(?:1[235-8]|2[3-6]|3[3"
        r"-9]|4[2-6]|[58][2-8]|6[2-7]|7[2-9]|9[1-9])|(?:2[2-9]|[36][1-9])\d|4(?:[2-578]\d|6[02-8]|"
        r"9[2-59])|5(?:[2-589]\d|6[1-9]|7[2-8])|7(?:[25-9]\d|3[4-9]|4[02-9])|8(?:[2679]\d|3[2-9]|4"
        r"[5-9]|5[1-9]|8[03-9])|9(?:[2-58]\d|[679][1-9]))\d{6}|[7-9]0[1-9]\d{7}|00777(?:[01]|5\d)"
        r"\d\d|(?:00(?:7778|882[1245])|(?:120|800\d)\d\d)\d{4}|00(?:37|66|78)\d{6,13}|990\d{6}|60"
        r"\d{7}|50[1-9]\d{7}|20\d{8}|570\d{6})"
    ),
    "KR": (
        r"(?=(?:00[1-9]\d{8,11}|(?:[12]|5\d{3})\d{7}|[13-6]\d{9}|(?:[1-6]\d|80)\d{7}|[3-6]\d{4,5}|"
        r"(?:00|7)0\d{8})$)(?:(?:2|3[1-3]|[46][1-4]|5[1-5])[1-9]\d{6,7}|(?:3[1-3]|[46][1-4]|5[1-5]"
        r")1\d{2,3}|1(?:05(?:[0-8]\d|9[0-6])|22[13]\d)\d{4,5}|1(?:0[0-46-9]|[16-9]\d|2[013-9])\d{6"
        r",7}|00(?:308\d{6,7}|798\d{7,9})|(?:00368|80)\d{7}|60[2-9]\d{6}|50\d{8,9}|70\d{8}|15\d{7,"
        r"8}|1(?:5(?:22|33|44|66|77|88|99)|6(?:[07]0|44|6[0168]|88)|8(?:00|33|55|77|99))\d{4})"
    ),
    "NL": (
        r"(?=(?:(?:[124-7]\d\d|3(?:[02-9]\d|1[0-8]))\d{6}|8\d{6,9}|9\d{6,10}|1\d{4,5})$)(?:(?:1(?:"
        r"[035]\d|1[13-578]|6[124-8]|7[24]|8[0-467])|2(?:[0346]\d|2[2-46-9]|5[125]|9[479])|3(?:[03"
        r"568]\d|1[3-8]|2[01]|4[1-8])|4(?:[0356]\d|1[1-368]|7[58]|8[15-8]|9[23579])|5(?:[0358]\d|["
        r"19][1-9]|2[1-57-9]|4[13-8]|6[126]|7[0-3578])|7\d\d)\d{6}|(?:6[1-58]|970\d)\d{7}|800\d{4,"
        r"7}|90[069]\d{4,7}|(?:85|91)\d{7}|66\d{7}|140(?:1[035]|2[0346]|3[03568]|4[0356]|5[0358]|8"
        r"[458])|(?:140(?:1[16-8]|2[259]|3[124]|4[17-9]|5[124679]|7)|8[478]\d{6})\d)"
    ),
    "NZ": (
        r"(?=(?:[1289]\d{9}|50\d{5}(?:\d{2,3})?|[27-9]\d{7,8}|(?:[34]\d|6[0-35-9])\d{6}|8\d{4,6})$"
        r")(?:24099\d{3}|(?:3[2-79]|[49][2-9]|6[235-9]|7[2-57-9])\d{6}|2(?:[0-27-9]\d|6)\d{6,7}|2("
        r"?:1\d|75)\d{5}|508\d{6,7}|80\d{6,8}|(?:1[13-57-9]\d{5}|50(?:0[08]|30|66|77|88))\d{3}|90"
        r"\d{6,8}|70\d{7}|8(?:1[16-9]|22|3\d|4[045]|5[459]|6[235-9]|7[0-3579]|90)\d{2,7})"
    ),
}
# str.isdigit() also takes "²", which no number has.
_DIGITS = re.compile(r"[0-9]+")
# Regions whose national numbers can start with 0 (Italy keeps it after the calling code).
_LEADING_ZERO = frozenset(
    ["IT", "VA", "NO", "SJ", "ID", "JP", "KR", "CI", "BF", "NE", "GA", "CG", "AC", "RW", "BW", "SZ", "SM", "BZ", "UY", "FJ", "NC", "QA", "TJ"]
)


@func_description("[UTIL] Phone number reading helpers, not callable directly")
def phone_numbering(conv: Conversation):
    return "Phone numbering utility module."


@dataclass(frozen=True)
class _Plan:
    calling_code: str
    trunk: str
    lengths: frozenset


def _lengths(text: str) -> frozenset:
    lengths = set()
    for part in text.split(","):
        low, _, high = part.partition("-")
        lengths.update(range(int(low), int(high or low) + 1))
    return frozenset(lengths)


_AREA_CODES_BY_REGION = {
    entry.split()[0]: entry.split()[1:]
    for entry in " ".join(_NANP_TEXT.split()).split(";")
}


def _load_plans() -> dict[str, _Plan]:
    plans = {}
    for entry in " ".join(_PLANS_TEXT.split()).split(";"):
        region, code, trunk, lengths = entry.split()
        plans[region] = _Plan(code, "" if trunk == "-" else trunk, _lengths(lengths))
    for region in _AREA_CODES_BY_REGION:
        plans[region] = _Plan("1", "1", frozenset({10}))
    return plans


_PLANS = _load_plans()
_REGIONS_BY_CODE: dict[str, list[str]] = {}
for _region, _plan in _PLANS.items():
    _REGIONS_BY_CODE.setdefault(_plan.calling_code, []).append(_region)
_AREA_CODE_REGIONS = {
    area: region for region, areas in _AREA_CODES_BY_REGION.items() for area in areas
}


@dataclass(frozen=True)
class PhoneReading:
    """The validator's answer: is_valid, the E.164 number in message, and the calling code
    (an int) and national number (a str) in details."""

    is_valid: bool
    message: str
    details: dict = field(default_factory=dict)


INVALID = PhoneReading(False, "Invalid phone number format.")


def _region_of(code: str, national: str, hint: str | None = None) -> str | None:
    """The region a national number of this calling code belongs to; None if it is none's.

    A region whose numbers can't be told from the main one's (Mayotte from Reunion) is the hint
    when the number was read as one of its numbers, else the main region."""
    if code == "1":
        return _AREA_CODE_REGIONS.get(national[:3], "US")
    regions = _REGIONS_BY_CODE.get(code, [])
    for region in regions:
        if region in _LEADING_DIGITS and re.match(_LEADING_DIGITS[region], national):
            return region
        if region in _RANGES and re.fullmatch(_RANGES[region], national):
            return region
    plain = [r for r in regions if r not in _LEADING_DIGITS and r not in _RANGES]
    if hint in plain:
        return hint
    return plain[0] if plain else None


def _well_formed(region: str, national: str) -> bool:
    plan = _PLANS[region]
    if not _DIGITS.fullmatch(national) or len(national) not in plan.lengths:
        return False
    if plan.calling_code == "1":
        # NXX NXX XXXX, and no N11 service code as an area code.
        return (
            national[0] in "23456789"
            and national[3] in "23456789"
            and national[1:3] != "11"
        )
    if region in _RANGES:
        return re.fullmatch(_RANGES[region], national) is not None
    return national[0] != "0" or region in _LEADING_ZERO


def _reading(region: str, national: str) -> PhoneReading:
    code = _PLANS[region].calling_code
    return PhoneReading(
        True,
        f"+{code}{national}",
        {"country_code": int(code), "national_number": national},
    )


def _calling_code(digits: str) -> str | None:
    """The calling code a "+" number's digits start with: codes are prefix-free."""
    return next((digits[:n] for n in (1, 2, 3) if digits[:n] in _REGIONS_BY_CODE), None)


# Countries where people say the 0 in front of a national number.
_ZERO_SAID = frozenset(["GB", "GG", "JE", "IM", "IE", "FR", "DE", "AT", "CH", "BE", "NL", "SE", "FI", "AU", "NZ", "ZA", "AE"])
# Their numbers with no 0 in front: 1800, 1300, 800 and the like.
_NO_ZERO = {"AU": r"1", "IE": r"1\d{9}$", "AE": r"[6-9]00"}


def as_dialled(number: str, country: str | None) -> tuple[str | None, str]:
    """(calling code, number) of a "+" number as someone in the country says it.

    The calling code is None for one of the country's own numbers, said as people say it there.
    Where that isn't known (a country with a trunk prefix that isn't in _ZERO_SAID), and for a
    number from abroad, it is the number's, "" when it has none known.
    """
    digits = number.removeprefix("+")
    code = _calling_code(digits) or ""
    national = digits[len(code) :]
    plan = _PLANS.get(country) if country else None
    if plan and plan.calling_code == code:
        no_zero = country in _NO_ZERO and re.match(_NO_ZERO[country], national)
        if code == "1" or not plan.trunk or no_zero:
            return None, national
        if country in _ZERO_SAID:
            return None, "0" + national
    return code, national


def _international(digits: str) -> tuple[str, str] | None:
    """(region, national number) of the digits after a "+", or None."""
    code = _calling_code(digits)
    if code is None:
        return None
    national = digits[len(code) :]
    region = _region_of(code, national)
    trunk = _PLANS[_REGIONS_BY_CODE[code][0]].trunk
    if (
        trunk
        and national.startswith(trunk)
        and not (region and _well_formed(region, national))
    ):
        # A trunk prefix said after the calling code: "+44 07700..." is +44 7700...
        national = national.removeprefix(trunk)
        region = _region_of(code, national)
    if region is None or not _well_formed(region, national):
        return None
    return region, national


def _national(digits: str, region: str) -> str | None:
    """The national number of digits dialled in a region, or None if they aren't one of its."""
    plan = _PLANS.get(region)
    if plan is None:
        return None
    candidates = [digits]
    if plan.trunk and digits.startswith(plan.trunk):
        candidates.insert(0, digits.removeprefix(plan.trunk))
    if digits.startswith(plan.calling_code):
        # The calling code said without its "+".
        candidates.append(digits.removeprefix(plan.calling_code))
    for national in candidates:
        if (
            _well_formed(region, national)
            and _region_of(plan.calling_code, national, region) == region
        ):
            return national
    return None


def validate(number: str, regions=None) -> PhoneReading:
    """The number read as the platform's phone validator reads it, in its answer's shape.

    With no regions only a "+" number is read, of any country. With regions a "+" number must
    be one of theirs, and a national number is read as a number of each region in turn.
    """
    phone = re.sub(r"[\s\-().]", "", str(number or "").strip())
    regions = sorted(regions or ())
    if phone.startswith("+"):
        if not _DIGITS.fullmatch(phone[1:]):
            return INVALID
        found = _international(phone[1:])
        if found and (not regions or found[0] in regions):
            return _reading(*found)
        return INVALID
    if not _DIGITS.fullmatch(phone):
        return INVALID
    for region in regions:
        national = _national(phone, region)
        if national is not None:
            return _reading(region, national)
    return INVALID
