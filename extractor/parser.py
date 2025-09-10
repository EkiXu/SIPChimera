import re
from loguru import logger


class Literal:
    def __init__(self, value):
        self.value = value

    def __repr__(self):
        return f'Literal({self.value})'

class Identifier:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return f'Identifier({self.name})'

class Sequence:
    def __init__(self, elements):
        self.elements = elements  

    def __repr__(self):
        return f'Sequence({self.elements})'

class Alternative:
    def __init__(self, alternatives):
        self.alternatives = alternatives  

    def __repr__(self):
        return f'Alternative({self.alternatives})'

class Repetition:
    def __init__(self, min_rep, max_rep, element):
        self.min = min_rep      
        self.max = max_rep      
        self.element = element  

    def __repr__(self):
        return f'Repetition({self.min}, {self.max}, {self.element})'

class Optional:
    def __init__(self, element):
        self.element = element

    def __repr__(self):
        return f'Optional({self.element})'


class Numeric:
    def __init__(self, base, start, end=None):
        self.base = base.lower()
        self.start = start
        self.end = end 

    def __repr__(self):
        if self.end is not None:
            return f'Numeric({self.base}, {self.start}-{self.end})'
        else:
            return f'Numeric({self.base}, {self.start})'


class ConcatNumeric:
    def __init__(self, base, parts):
        self.base = base.lower()
        self.parts = parts 

    def __repr__(self):
        return f'ConcatNumeric({self.base}, {self.parts})'


TOKEN_REGEX = re.compile(
    r'(?P<NUMERIC>%[bdxBDX][0-9A-Fa-f]+(?:[-.][0-9A-Fa-f]+)*)|'
    r'(?P<NUMBER>\d+)|'
    r'(?P<LITERAL>"[^"]*")|'
    r'(?P<ID>[A-Za-z][A-Za-z0-9-]*)|'
    r'(?P<SYMBOL>[:*/()\[\]/|])'
)

def tokenize(text):
    pos = 0
    tokens = []
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        if text[pos] == ';':
            while pos < len(text) and text[pos] != "\n":
                pos += 1
            continue
        m = TOKEN_REGEX.match(text, pos)
        if m:
            typ = m.lastgroup
            val = m.group(typ)
            tokens.append((typ, val))
            pos = m.end()
        else:
            logger.error(text)
            raise SyntaxError(f"Unrecognized character: {text[pos]}")
    return tokens


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def next(self):
        tok = self.peek()
        if tok:
            self.pos += 1
        return tok

    def expect(self, typ, val=None):
        tok = self.next()
        if tok is None:
            raise SyntaxError("Unexpected end of input")
        t, v = tok
        if t != typ or (val is not None and v.upper() != val.upper()):
            raise SyntaxError(f"Expected {typ}:{val} but got {t}:{v}")
        return tok

    def accept(self, typ, val=None):
        tok = self.peek()
        if tok and tok[0] == typ and (val is None or tok[1].upper() == val.upper()):
            return self.next()
        return None


    def parse_rule_def(self):
        expr = self.parse_expression()
        return expr

    def parse_expression(self):
        seq = self.parse_sequence()
        alternatives = [seq]
        while self.accept("SYMBOL", "/") or self.accept("SYMBOL", "|"):
            seq = self.parse_sequence()
            alternatives.append(seq)
        if len(alternatives) == 1:
            return alternatives[0]
        else:
            return Alternative(alternatives)

    def parse_sequence(self):
        elements = []
        while True:
            tok = self.peek()
            if tok is None:
                break
            if tok[0] == "SYMBOL" and tok[1] in ["/", ")", "]","|"]:
                break
            term = self.parse_term()
            if term is not None:
                elements.append(term)
            else:
                break

        return Sequence(elements)

    def parse_term(self):
        tok = self.peek()
        rep_min = None
        rep_max = None
        if tok and tok[0] == "NUMBER":
            num_tok = self.next()
            rep_min = int(num_tok[1])
            if self.accept("SYMBOL", "*"):
                tok2 = self.peek()
                if tok2 and tok2[0] == "NUMBER":
                    num_tok2 = self.next()
                    rep_max = int(num_tok2[1])
                else:
                    rep_max = None
            else:
                rep_max = rep_min
                elem = self.parse_element()
                return Repetition(rep_min, rep_max, elem)
        elif tok and tok[0] == "SYMBOL" and tok[1] == "*":
            self.next()
            rep_min = 0
            rep_max = None

        elem = self.parse_element()
        if rep_min is not None:
            return Repetition(rep_min, rep_max, elem)
        else:
            return elem


    def parse_element(self):
        tok = self.peek()
        if tok is None:
            return None
        if tok[0] == "LITERAL":
            self.next()
            return Literal(tok[1])
        elif tok[0] == "ID":
            self.next()
            return Identifier(tok[1])
        elif tok[0] == "SYMBOL":
            if tok[1] == "(":
                self.next()  
                expr = self.parse_expression()
                self.expect("SYMBOL", ")")
                return expr 
            elif tok[1] == "[":
                self.next()  
                expr = self.parse_expression()
                self.expect("SYMBOL", "]")
                return Optional(expr)
        elif tok[0] == "NUMERIC":
            self.next()
            val = tok[1]
            base = val[1].lower()
            rest = val[2:]
            if '-' in rest and '.' in rest:
                raise SyntaxError("Mixed '-' and '.' in numeric literal is not supported")
            if '.' in rest:
                parts = rest.split('.')
                return ConcatNumeric(base, parts)
            elif '-' in rest:
                start, end = rest.split('-', 1)
                return Numeric(base, start, end)
            else:
                return Numeric(base, rest)
        raise SyntaxError(f"Unable to parse element: {tok}")

def is_simple(node):
    return isinstance(node, Identifier) or isinstance(node, Literal) or (isinstance(node, Numeric) and node.end is None)

def canonical(node):
    if isinstance(node, Literal):
        return ("Literal", node.value)
    elif isinstance(node, Identifier):
        return ("Identifier", node.name)
    elif isinstance(node, Sequence):
        return ("Sequence", tuple(canonical(e) for e in node.elements))
    elif isinstance(node, Alternative):
        return ("Alternative", tuple(canonical(seq) for seq in node.alternatives))
    elif isinstance(node, Repetition):
        return ("Repetition", node.min, node.max, canonical(node.element))
    elif isinstance(node, Optional):
        return ("Optional", canonical(node.element))
    elif isinstance(node, Numeric):
        return ("Numeric", node.base, node.start, node.end)
    elif isinstance(node, ConcatNumeric):
        return ("ConcatNumeric", node.base, tuple(node.parts))
    else:
        return str(node)

def strip_angle(s):
    if s.startswith("<") and s.endswith(">"):
        return s[1:-1]
    return s


grammar = {}
generated_rule_cache = {}

def generate_symbol(node):
    if is_simple(node):
        if isinstance(node, Identifier):
            return f"<{node.name}>"
        elif isinstance(node, Literal):  # Literal
            return node.value.strip('"')
        elif isinstance(node, Numeric):
            if node.base == 'x':
                code = int(node.start, 16)
            elif node.base == 'd':
                code = int(node.start, 10)
            elif node.base == 'b':
                code = int(node.start, 2)
            else:
                raise ValueError("Unknown numeric base")
            return chr(code)

    if isinstance(node, ConcatNumeric):
        if node.base == 'x':
            s = ''.join(chr(int(part, 16)) for part in node.parts)
        elif node.base == 'd':
            s = ''.join(chr(int(part, 10)) for part in node.parts)
        elif node.base == 'b':
            s = ''.join(chr(int(part, 2)) for part in node.parts)
        else:
            raise ValueError("Unknown numeric base")
        return s
    can = canonical(node)
    if can in generated_rule_cache:
        return generated_rule_cache[can]


    if isinstance(node, Numeric):
        start = 0
        end = 0
        if node.base == 'x':
            start = int(node.start, 16)
            end = int(node.end, 16)
        elif node.base == 'd':
            start = int(node.start, 10)
            end = int(node.end, 10)
        elif node.base == 'b':
            start = int(node.start, 2)
            end = int(node.end, 2)
        symbols = [ [chr(i)] for i in range(start,end+1) ]
        new_name = f"<_num_{node.base}_{node.start}_{node.end}>"
        grammar[new_name] = symbols
        generated_rule_cache[can] = new_name
        return new_name

    if isinstance(node, Repetition):
        base_sym = generate_symbol(node.element)
        if node.min == 0:
            new_name = f"<_rep_{strip_angle(base_sym)}_s>"
            grammar[new_name] = [
                [base_sym, new_name],
                [""]
            ]
        else:
            new_name = f"<_rep_{strip_angle(base_sym)}_{node.min}>"
            grammar[new_name] = [
                [base_sym] * node.min
            ]
        generated_rule_cache[can] = new_name
        return new_name

    if isinstance(node, Alternative):
        alts = []
        names = []
        for seq in node.alternatives:
            symbols = []
            for elem in seq.elements:
                symbols.append(generate_symbol(elem))
            alts.append(symbols)
            names.append("_".join(strip_angle(s) for s in symbols))
        new_name = f"<_or_{'_'.join(names)}>"
        grammar[new_name] = alts
        generated_rule_cache[can] = new_name
        return new_name

    if isinstance(node, Sequence):
        if len(node.elements) == 1:
            new_sym = generate_symbol(node.elements[0])
            generated_rule_cache[can] = new_sym
            return new_sym
        else:
            symbols = [generate_symbol(e) for e in node.elements]
            new_name = f"<_seq_{'_'.join(strip_angle(s) for s in symbols)}>"
            grammar[new_name] = [symbols]
            generated_rule_cache[can] = new_name
            return new_name

    if isinstance(node, Optional):
        sym = generate_symbol(node.element)
        new_name = f"<_opt_{strip_angle(sym)}>"
        grammar[new_name] = [
            [sym],
            [""]
        ]
        generated_rule_cache[canonical(node)] = new_name
        return new_name

    new_name = "<unknown>"
    generated_rule_cache[canonical(node)] = new_name
    return new_name


def compile_sequence(seq):
    if len(seq.elements) == 1 and isinstance(seq.elements[0], Numeric) and seq.elements[0].end is not None:
        numeric_node = seq.elements[0]
        if numeric_node.base == 'x':
            start_val = int(numeric_node.start, 16)
            end_val = int(numeric_node.end, 16)
        elif numeric_node.base == 'd':
            start_val = int(numeric_node.start, 10)
            end_val = int(numeric_node.end, 10)
        elif numeric_node.base == 'b':
            start_val = int(numeric_node.start, 2)
            end_val = int(numeric_node.end, 2)
        else:
            raise ValueError("Unknown numeric base")
        result = []
        for code in range(start_val, end_val + 1):
            lit = chr(code)
            result.append([lit])
        return result, True
    else:
        symbols = [ generate_symbol(e) for e in seq.elements ]
        return [symbols], False

def compile_top_level(node):
    alternatives = []
    if isinstance(node, Alternative):
        for seq in node.alternatives:
            seq_alts, expanded = compile_sequence(seq)
            alternatives.extend(seq_alts)
    elif isinstance(node, Sequence):
        seq_alts, expanded = compile_sequence(node)
        alternatives.extend(seq_alts)
    else:
        alternatives.append([ generate_symbol(node) ])
    return alternatives



def parse_abnf(token, rule):
    global grammar, generated_rule_cache
    grammar = {}  
    generated_rule_cache = {}
    tokens = tokenize(rule)
    parser = Parser(tokens)

    while parser.pos < len(tokens):
        expr = parser.parse_rule_def()
        rule_name = f"<{token}>"
        grammar[rule_name] = compile_top_level(expr)
    return grammar


if __name__ == "__main__":
    # test 1
    result = parse_abnf(token="A",rule='B 2*(C / D)')
    print(result)

    assert result == {'<or_C_D>': [['<C>'], ['<D>']], '<or_or_C_D_2>': [['<or_C_D>', '<or_C_D>']], '<A>': [['<B>', '<or_or_C_D_2>']]}

    # test 2
    result = parse_abnf(token="A",rule='B *(C / D)')
    print(result)

    assert result == {'<or_C_D>': [['<C>'], ['<D>']], '<or_or_C_D_s>': [['<or_C_D>', '<or_or_C_D_s>'], ['']], '<A>': [['<B>', '<or_or_C_D_s>']]}


    # test 3
    result = parse_abnf(token="INVITEm",rule='%x49.4E.56.49.54.45 ; INVITE in caps')

    print(result)

    assert result == {'<INVITEm>': [['INVITE']]}




