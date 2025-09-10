#!/usr/bin/env python3
"""
Merge multiple nbnf.json files into one.

This script takes multiple nbnf.json files as input and merges them into a single
output file. Rules from later files will override rules from earlier files if there
are conflicts.

Usage:
    python merge_rules.py -o output.nbnf.json input1.nbnf.json input2.nbnf.json ...
"""

import json
import argparse
import os
import sys
from loguru import logger
from typing import Dict, List, Any, Union


def load_nbnf_file(file_path: str) -> Dict[str, Any]:
    """
    Load a nbnf.json file and return its content.
    
    Args:
        file_path: Path to the nbnf.json file
        
    Returns:
        Dictionary containing the grammar rules
        
    Raises:
        FileNotFoundError: If the file doesn't exist
        json.JSONDecodeError: If the file is not valid JSON
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise json.JSONDecodeError(f"Invalid JSON in file {file_path}: {e}")


def merge_grammar_rules(grammars: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Merge multiple grammar dictionaries.
    
    Rules from later dictionaries will override rules from earlier ones.
    
    Args:
        grammars: List of grammar dictionaries to merge
        
    Returns:
        Merged grammar dictionary
    """
    merged = {}
    
    for i, grammar in enumerate(grammars):
        logger.info(f"Merging grammar {i+1}/{len(grammars)} with {len(grammar)} rules")
        
        for rule_name, rule_definitions in grammar.items():
            if rule_name in merged:
                logger.debug(f"Overriding rule '{rule_name}' from previous grammar")
            
            merged[rule_name] = rule_definitions
    
    logger.info(f"Merged result contains {len(merged)} total rules")
    return merged


def save_nbnf_file(grammar: Dict[str, Any], output_path: str) -> None:
    """
    Save the merged grammar to a nbnf.json file.
    
    Args:
        grammar: The grammar dictionary to save
        output_path: Path where to save the output file
    """
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(grammar, f, indent=4, ensure_ascii=False)
        logger.info(f"Successfully saved merged grammar to {output_path}")
    except Exception as e:
        logger.error(f"Failed to save output file {output_path}: {e}")
        raise


def validate_grammar_format(grammar: Dict[str, Any], file_path: str) -> bool:
    """
    Validate that a grammar dictionary has the expected format.
    
    Args:
        grammar: Grammar dictionary to validate
        file_path: Path of the file (for error reporting)
        
    Returns:
        True if valid, False otherwise
    """
    if not isinstance(grammar, dict):
        logger.error(f"Invalid format in {file_path}: Expected dictionary at root level")
        return False
    
    for rule_name, rule_definitions in grammar.items():
        if not isinstance(rule_name, str):
            logger.error(f"Invalid format in {file_path}: Rule name must be string, got {type(rule_name)}")
            return False
        
        if not isinstance(rule_definitions, list):
            logger.error(f"Invalid format in {file_path}: Rule '{rule_name}' definitions must be list, got {type(rule_definitions)}")
            return False
    
    return True


def main():
    """Main function to handle command line arguments and orchestrate the merge."""
    parser = argparse.ArgumentParser(
        description="Merge multiple nbnf.json files into one",
        epilog="Example: python merge_rules.py -o merged.nbnf.json file1.nbnf.json file2.nbnf.json"
    )
    
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="Output file path for the merged nbnf.json"
    )
    
    parser.add_argument(
        "input_files",
        nargs="+",
        help="Input nbnf.json files to merge"
    )
    
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    
    args = parser.parse_args()
    
    # Configure logging
    if args.verbose:
        logger.remove()
        logger.add(sys.stderr, level="DEBUG")
    else:
        logger.remove()
        logger.add(sys.stderr, level="INFO")
    
    logger.info(f"Starting merge of {len(args.input_files)} files")
    logger.info(f"Input files: {', '.join(args.input_files)}")
    logger.info(f"Output file: {args.output}")
    
    # Load and validate all input files
    grammars = []
    for file_path in args.input_files:
        try:
            logger.info(f"Loading {file_path}")
            grammar = load_nbnf_file(file_path)
            
            if not validate_grammar_format(grammar, file_path):
                logger.error(f"Validation failed for {file_path}")
                sys.exit(1)
            
            grammars.append(grammar)
            logger.info(f"Successfully loaded {file_path} with {len(grammar)} rules")
            
        except Exception as e:
            logger.error(f"Failed to load {file_path}: {e}")
            sys.exit(1)
    
    # Merge all grammars
    try:
        merged_grammar = merge_grammar_rules(grammars)
    except Exception as e:
        logger.error(f"Failed to merge grammars: {e}")
        sys.exit(1)
    
    # Save the result
    try:
        save_nbnf_file(merged_grammar, args.output)
    except Exception as e:
        logger.error(f"Failed to save merged result: {e}")
        sys.exit(1)
    
    logger.info("Merge completed successfully")


if __name__ == "__main__":
    main() 