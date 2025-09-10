import argparse
import json
import os
import sys
import traceback


from extractor import update_grammar_with_rfctext
from extractor import parser


if __name__ == "__main__":

    args_parser = argparse.ArgumentParser(description="Extract ABNF rules from RFC text")

    args_parser.add_argument('-o', '--output', required=True, help='Output JSON file')
    args_parser.add_argument('input_files', nargs='+', help='Input text files to merge')

    args = args_parser.parse_args()

    abnf_grammar = None

    for input_file in args.input_files:
        text = open(input_file).read()
        abnf_grammar = update_grammar_with_rfctext(text,grammar=abnf_grammar)
        # with open(input_file,"r") as f:
        #     text = f.read()
        #     text_lines = cut_page_header_and_footer(text)
        #     rules = extract_abnf(text_lines)
        #     for name, definition in rules:
        #         try:
        #             parital_grammar = parser.parse_abnf(token=name,rule=definition)
        #         except Exception as e:
        #             logger.error(f"Error: {name} {definition}")
        #             traceback.print_exc()

        #         abnf_grammar.update(parital_grammar)


    json.dump(abnf_grammar, open(args.output, "w"), indent=4)