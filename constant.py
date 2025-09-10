TESTCASE_DIR = "./testcase"
CORPUS_DIR = "./corpus"


GRAMMAR_FILE = "./grammar/final.grammar.json"




INITIAL_TEMPATURE = 1
INITIAL_PRIORITY = 5

MAX_PRIORITY = 100
MAX_TEMPERATURE = 3

__FAKESENDER__ = b"__FAKESENDER__"
__SENDER__ = b"__SENDER__"
__AUTHHEADER__ = b"__AUTHHEADER__"
__DUMMYHEADERS__ = b"__DUMMYHEADERS__"


MUST_HAVE_SYMBOLS = ["__FAKESENDER__","<fake_sender>"]
FORZEN_SYMBOLS = ["<fake_sender>","<sender>","<host>","<port>","__FAKESENDER__","__SENDER__","__HOST__","__PORT__"]