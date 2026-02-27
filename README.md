# SIPChimera

![](docs/assets/banner.png)

SIPChimera is a SIP (Session Initiation Protocol) fuzzer designed to identify parsing ambiguity vulnerabilities between User Agents and Proxy servers. It focuses on fuzzing ambiguous-based identity spoofing vulnerabilities among SIP implementations.

# How to cite us?
This framework is based on our latest research,"SIPConfusion: Exploiting SIP Semantic Ambiguities for Caller ID and SMS Spoofing", accepted at NDSS '26.

If you want to cite us, please use the following (BibTeX) reference:

```
@inproceedings{wang2026sipconfusion,
  title     = {SIPconfusion: Exploiting SIP Semantic Ambiguities for Caller ID and SMS Spoofing},
  author    = {Wang, Qi and Chen, Jianjun and Yang, Jingcheng and Zhang, Jiahe and Yang, Yaru and Duan, Haixin},
  booktitle = {Proceedings of the 33rd Network and Distributed System Security Symposium (NDSS)},
  year      = {2026},
  publisher = {Internet Society},
  url       = {https://www.ndss-symposium.org/ndss-paper/sipconfusion-exploiting-sip-semantic-ambiguities-for-caller-id-and-sms-spoofing/}
}
```

## Features

- Grammar-based fuzzing using RFC specifications
- Support for multiple SIP methods (MESSAGE, INVITE, UPDATE, REGISTER, PUBLISH)
- Parsing ambiguity detection between SIP components
- Configurable authentication and connection parameters
- Comprehensive logging and result tracking

## Installation

Ensure you have Python 3.13+ installed

Install dependencies:
```bash
pip install -r requirements.txt
```

or use `uv` to manage virtualenv

```bash
uv sync
```

## Usage

### Basic Command Structure

```bash
python main.py -u <username> -p <password> --domain <domain> [options] receiver1 [receiver2 ...]
```

### Required Arguments

- `-u, --username`: Authentication username for SIP connection (default: "attacker")
- `-p, --password`: Authentication password (default: "attacker")
- `-d, --domain`: SIP proxy server domain or IP address (required)
- `receivers`: One or more target receivers for SIP communication (positional argument, required)

### Optional Arguments

- `-au, --auth_username`: Alternative authentication username (if different from username)
- `-f, --fake_user`: Fake user identity for spoofing tests (default: "admin")
- `-s, --server_ip`: Server IP address (if different from domain)
- `-P, --port`: SIP server port (default: 5060)
- `-m, --method`: SIP method to test (default: "MESSAGE")
  - Supported methods: MESSAGE, INVITE, UPDATE, REGISTER, PUBLISH
- `-t, --type`: Test type - "text" or "call" (optional, auto-set for some methods)
- `--limit`: Limit number of test iterations (integer)
- `-c, --corpus_dir`: Directory for corpus seeds (default: as set in code)
- `-sd, --seed_dir`: Directory for initial seed files
- `-lf, --log_file`: Log file path (default: "logs/fuzz.log")
- `-l, --log_level`: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL; default: DEBUG)
- `-ls, --log_file_size`: Log file rotation size (default: "4 MB")

**Note:** At least one of `--corpus_dir` or `--seed_dir` must be provided.

## Examples

### Example 1: Fuzzing with a single receiver

```bash
python main.py -u testuser -p testpass --domain 192.168.77.111 winzoiper5 --method UPDATE --type call
```

### Example 2: Fuzzing with multiple receivers

```bash
python main.py -u alice -p secret123 --domain sip.example.com bob charlie --method MESSAGE --type text
```

### Example 3: Limiting test iterations

```bash
python main.py -u newuser -p newpass --domain voip.company.com registration_server --method REGISTER --type text --limit 100
```

### Example 4: Custom log file and size

```bash
python main.py -u fuzzer -p fuzzpass --domain proxy.sip.net --server_ip 10.0.0.50 --port 5061 testclient --method PUBLISH --type call --log_level DEBUG --log_file logs/custom.log --log_file_size "8 MB"
```

### Example 3: Evaluate exist seeds without mutation

```bash
python main.py -u legitimate_user -p mypassword --domain 192.168.1.100 --seed_dir seeds/ target_phone --method INVITE --type call
```

## RFC Grammar Extraction

To extract ABNF grammar rules from RFC text files for use in SIPAnt:

```bash
python extract.py -o <output_json> <rfc_file1> [<rfc_file2> ...]
```

- `-o, --output`: Output JSON file to save the extracted grammar.
- `<rfc_file1> [<rfc_file2> ...]`: One or more RFC text files to process.

**Example:**

```bash
python extract.py -o sip.nbnf.json rfcs/rfc3261.txt rfcs/rfc4474.txt
```

## Sending Probe Messages

You can use `probe.py` to send a probe SIP message or call to test connectivity and how the identitiy will show on the receiver's side.

```bash
python probe.py -u <username> -p <password> -d <domain> -r <receiver> [options]
```

### Arguments

- `-u, --username`: Username for authentication (default: "admin")
- `-p, --password`: Password for authentication (default: "admin")
- `-d, --domain`: SIP server domain or IP address (required)
- `-r, --receiver`: Target receiver (required)
- `-P, --port`: SIP server port (default: 5060)
- `-t, --type`: Message type: "text" (default) or "call"
- `-s, --message`: Message content for text type (default: "This is a probe message")

**Examples:**

Send a text message:
```bash
python probe.py -u alice -p secret123 -d sip.example.com -r bob -t text -s "Hello, this is a probe"
```

Initiate a call:
```bash
python probe.py -u alice -p secret123 -d sip.example.com -r bob -t call
```

## Recall: Extracting Seeds from Message History

The `recall.py` tool is used to parse message history logs and extract corresponding seed files for convenient retesting or reproduction of test cases. It supports both text and call scenarios.

### Usage

```bash
python recall.py <mode> [options]
```

- `<mode>`: Extraction mode, either `text` or `call`.

### Arguments

#### Text Mode
Extract seeds from a text message history file:

```bash
python recall.py text --history_file <history_log> [--output_dir <output_dir>]
```
- `--history_file, -f`: Path to the message history log file (required)
- `--output_dir, -o`: Directory to save extracted seeds (default: solutions)

#### Call Mode
Extract seeds for call scenarios based on timestamp and log file:

```bash
python recall.py call --time <timestamp> --log_file <log_file> [--output_dir <output_dir>] [--delta <seconds>]
```
- `--time, -t`: Target timestamp in format `YYYY-MM-DD_HH:MM:SS` (required)
- `--log_file, -f`: Path to the log file (required)
- `--output_dir, -o`: Directory to save extracted seeds (default: solutions)
- `--delta, -d`: Time window in seconds to match log entries (default: 4)

### Example

Extract all text seeds from a message history file:
```bash
python recall.py text --history_file result/message_history.txt --output_dir seeds/
```

Extract call seeds around a specific time from a log file:
```bash
python recall.py call --time 2025-07-14_09:29:53 --log_file logs/fuzz.log --output_dir seeds/ --delta 5
```

The extracted seeds can then be used for targeted retesting or reproduction of specific fuzzing cases.

## Logging

- Default log location: `logs/fuzz.log`
- Logs rotate at configurable size (default: 4MB) with 1-day retention
- Configurable log levels for debugging and monitoring
- Comprehensive test case tracking and result analysis


## Disclaimer

Do not attempt to use these tools to violate the law. The author is not responsible for any illegal action. Misuse of the provided information can result in criminal charges.
