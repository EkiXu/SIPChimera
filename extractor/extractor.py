import re
import os
from loguru import logger

def cut_page_header_and_footer(text:str) -> list[str]:
    new_text_lines:list[str] = []
    PAGE_SPLIT_TOKEN = "\x0c"
    cutting_page_header = None
    for i, line in enumerate(text.split("\n")):
        #logging.debug(f"Line {i}: {line.encode()}")
        if line == PAGE_SPLIT_TOKEN:
            #logging.debug(f"Page split token found at line {i}")
            new_text_lines.pop()
            while len(new_text_lines[-1].strip()) == 0:
                new_text_lines.pop()
            cutting_page_header = 0
            continue
        # cut page header
        if cutting_page_header == 0:
            cutting_page_header = 1
            continue
        # cut white space line
        if cutting_page_header == 1:
            if len(line.strip()) != 0:
                cutting_page_header = None
            else:
                continue
        #logging.debug(f"Append line {i}: {line.encode()}")
        new_text_lines.append(line)
    return new_text_lines


def extract_abnf(text:str|list[str]) -> list[tuple[str, str]]:
    # Regular expression to match ABNF rules
    # exclude = in examples like nonce="1234", which no space before =

    #FIRSTLINE_PATTERN = re.compile(r'^\s*([A-Za-z-]+)\s+=\s+(.*?)(\s*\\s*|$)')
    FIRSTLINE_PATTERN = re.compile(r'^\s*([A-Za-z-]+)\s+=\s+(.*)')

    # Find all matches
    rules = []

    last_abnf = None

    text_lines = None

    if isinstance(text, str):
        text_lines = text.splitlines()
    elif isinstance(text, list):
        text_lines = text
    else:
        #logging.debug(type(text))
        raise ValueError("text must be str or list[str]")

    for line in text_lines:
        #abnf = FIRSTLINE_PATTERN.match(line)
        #get abnf position

        abnf = FIRSTLINE_PATTERN.search(line)

        if abnf:
            #logging.debug(f"ABNF: {abnf}")
            rule_name = abnf.group(1)
            rule_def = abnf.group(2).strip()
            rules.append((rule_name, rule_def))
            # calculate the left padding util '='
            left_padding = line.find("=")
            last_abnf = {
                "name": rule_name,
                "definition": rule_def,
                "left_padding": left_padding
            }
        else:
            '''
            match multi-line ABNF like
                     generic-message  =  start-line
                             *message-header
                             CRLF
                             [ message-body ]
            '''

            if last_abnf:
                logger.debug(f"Last ABNF: {last_abnf}")
                left_whitespace_padding = len(line) - len(line.lstrip())
                logger.debug(f"Line: {line} legft padding: {left_whitespace_padding}")
                if left_whitespace_padding >= last_abnf["left_padding"]:
                    rules[-1] = (last_abnf["name"], rules[-1][1] + " " + line.strip())
                else:
                    # line cannot be part of the last ABNF
                    last_abnf = None
    return rules


# get inital piority of rule with llm help
def extract_rfc_sections(cutted_rfc_text:str) -> dict[str,str]:
    if isinstance(cutted_rfc_text, str):
        cutted_rfc_text = cutted_rfc_text.splitlines()
    elif isinstance(cutted_rfc_text, list):
        pass
    else:
        raise ValueError("cutted_rfc_text must be str or list[str]")

    section_rfc = {}
    section_buf = ""
    section_name = None
    title_nextline_count = 2

    '''
    Section start with title line and next line is empty line
    '''

    for line in cutted_rfc_text:
            if title_nextline_count > 0 and line.strip() == "":
                title_nextline_count -= 1
                continue
            if len(line.strip()) == 0:
                continue
            if not line.startswith(" "):
                if len(section_buf)>0:
                    if section_name is not None:
                        section_rfc[section_name] = section_buf
                section_buf = ""
                section_name = line.strip()
            else:
                section_buf += line.strip() + "\n"
    
    return section_rfc

def initiliaze_weights(grammar:dict[str,list[list[str]]]) -> dict[str,list[dict[str,float|list[str]]]]:
    for token in grammar.keys():
        if isinstance(grammar[token][0],list):
            grammar[token] = [{"rule":rule,"weight":1} for rule in grammar[token]]
        else:
            grammar[token] = [{"rule":rule,"weight":1} for rule in grammar[token]]

    return grammar


if __name__ == "__main__":
    import json
    import parser
    for file in os.listdir("rfcs"):
        with open(os.path.join("rfcs", file), "r") as f:
            text = f.read()
            cutted_rfc_text = cut_page_header_and_footer(text)
            abnf_text = extract_abnf(cutted_rfc_text)
            json.dump(abnf_text, open(os.path.join("abnfs", file.replace(".txt", ".json")), "w"))
            #print(abnf_rules)

            grammar = {}

            for name, definition in abnf_text:
                try:
                    name_grammr = parser.parse_abnf(token=name,rule=definition)
                except Exception:
                    print(f"Error: {name} {definition}")
                grammar.update(name_grammr)

            weighted_grammar = initiliaze_weights(grammar)

            json.dump(weighted_grammar, open(os.path.join("rules", file.replace(".txt", ".nbnf.json")), "w"), indent=4)