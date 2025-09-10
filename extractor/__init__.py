import json
import string
import queue

from .extractor import cut_page_header_and_footer, extract_abnf, extract_rfc_sections
from .parser import parse_abnf
from loguru import logger


GRAMMAR_TYPE = dict[str,list[list[str]]]
WIEGHTED_GRAMMAR_TYPE = dict[str,list[dict[str,float|list[str]]]]
SCORE_TYPE = dict[str,dict[str,int|str]]

# refer to rfc5234 B.1.  Core Rules

BASE_GRAMMAR = {
    "<ALPHA>": [
        [x] for x in string.ascii_letters
    ],
    "<BIT>":[
        ["0"],
        ["1"]
    ],
    "<CHAR>":[
        [chr(x)] for x in range(0,128)
    ],
    "<CR>" :[
        ["\r"]
    ],
    "<CRLF>":[
        ["\r\n"]
    ],
    "<CTL>":[
        [chr(x)] for x in [0,1,2,3,4,5,6,7,8,11,12,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,127]
    ],
    "<DIGIT>":[
        [str(x)] for x in range(0,10)
    ],
    "<DQUOTE>":[
        ["\""]
    ],
    "<HEXDIG>":[
        [x] for x in string.hexdigits
    ],
    "<HTAB>":[
        ["\t"]
    ],
    "<LF>":[
        ["\n"]
    ],
    "<LWSP>":[
        ["<_or_WSP_CRLF__WSP_s>"]
    ],
    "<or_WSP_CRLF>":[
        ["<WSP>"],
        ["<CRLF>"]
    ],
    "<_or_WSP_CRLF__WSP_s>":[
        ["<_or_WSP_CRLF__WSP>","<_or_WSP_CRLF__WSP_s>"],
        [""]
    ],
    "<_or_WSP_CRLF__WSP":[
        ["<_or_WSP_CRLF_>","<CRLF>"],
    ],
    "<OCTET>":[
        [chr(x)] for x in range(0,256)
    ],
    "<SP>":[
        [" "]
    ],
    "<VCHAR>":[
        [chr(x)] for x in range(33,127)
    ],
    "<WSP>":[
        ["<SP>"],
        ["<HTAB>"]
    ]
}


def update_grammar_with_rfctext(rfc_text:str,grammar:GRAMMAR_TYPE|None=None) -> GRAMMAR_TYPE:
    text_lines = cut_page_header_and_footer(rfc_text)

    rules = extract_abnf(text_lines)

    if grammar == None:
        grammar = BASE_GRAMMAR.copy()

    for name, definition in rules:
        name_grammr = parse_abnf(token=name,rule=definition)
        grammar.update(name_grammr)

    return grammar